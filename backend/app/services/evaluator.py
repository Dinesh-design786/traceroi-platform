"""Transaction ingestion, deduplication, evaluation, and Digital Twin trace service."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config_engine import get_active_configuration
from app.core.cost_engine import attribute_transaction_costs
from app.core.outcome_engine import classify_transaction_outcome
from app.core.roi_engine import calculate_aggregate_roi, calculate_transaction_roi
from app.core.value_engine import get_business_value
from app.database import (
    CostRecordModel,
    ROIEvaluationModel,
    TransactionEventModel,
    TransactionModel,
)
from app.schemas import EventIngestRequest, OutcomeClass, TransactionCreateRequest


def register_transaction(db: Session, req: TransactionCreateRequest) -> tuple[TransactionModel, bool]:
    """Register a transaction or return existing if ID already exists."""
    tx_id = req.id or f"tx_{uuid.uuid4().hex[:12]}"
    existing = db.query(TransactionModel).filter(TransactionModel.id == tx_id).first()
    if existing is not None:
        return existing, False

    tx = TransactionModel(
        id=tx_id,
        organization_id=req.organization_id,
        journey_id=req.journey_id,
        industry=req.industry,
        transaction_type=req.transaction_type,
        channel=req.channel,
        team=req.team,
        status="ingested",
        metadata_json=json.dumps(req.metadata),
        started_at=req.started_at or datetime.now(timezone.utc),
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx, True


def ingest_event(db: Session, req: EventIngestRequest) -> tuple[TransactionEventModel, bool]:
    """Ingest a transaction event idempotently (duplicate idempotency_key does not create duplicate charges)."""
    existing = (
        db.query(TransactionEventModel)
        .filter(
            TransactionEventModel.organization_id == req.organization_id,
            TransactionEventModel.idempotency_key == req.idempotency_key,
        )
        .first()
    )
    if existing is not None:
        return existing, True  # deduplicated

    tx = db.query(TransactionModel).filter(TransactionModel.id == req.transaction_id).first()
    if tx is None:
        raise ValueError(f"Transaction '{req.transaction_id}' not found")

    ev = TransactionEventModel(
        id=req.id or f"evt_{uuid.uuid4().hex[:12]}",
        organization_id=req.organization_id,
        transaction_id=req.transaction_id,
        idempotency_key=req.idempotency_key,
        event_type=req.event_type,
        source=req.source,
        actor_type=req.actor_type,
        usage_json=json.dumps({k: str(v) for k, v in req.usage.items()}),
        payload_json=json.dumps(req.payload),
        timestamp=req.timestamp or datetime.now(timezone.utc),
    )
    db.add(ev)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = (
            db.query(TransactionEventModel)
            .filter(
                TransactionEventModel.organization_id == req.organization_id,
                TransactionEventModel.idempotency_key == req.idempotency_key,
            )
            .first()
        )
        return existing, True

    db.refresh(ev)
    return ev, False


def evaluate_transaction(
    db: Session,
    transaction_id: str,
    override_outcome: Optional[OutcomeClass] = None,
    reviewer: Optional[str] = None,
    review_notes: Optional[str] = None,
) -> ROIEvaluationModel:
    """Run the universal evaluation pipeline and store an append-only ROI evaluation."""
    tx = db.query(TransactionModel).filter(TransactionModel.id == transaction_id).first()
    if tx is None:
        raise ValueError(f"Transaction '{transaction_id}' not found")

    cfg_record, config = get_active_configuration(db, tx.organization_id, tx.industry)

    events_data: List[Dict[str, Any]] = []
    for ev in tx.events:
        events_data.append(
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "source": ev.source,
                "actor_type": ev.actor_type,
                "usage": json.loads(ev.usage_json or "{}"),
                "payload": json.loads(ev.payload_json or "{}"),
                "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
            }
        )

    tx_meta = json.loads(tx.metadata_json or "{}")

    if override_outcome is not None:
        outcome = override_outcome
        method = "human_review"
        confidence = 1.0
        needs_review = False
        evidence = {"reviewed_by": reviewer, "notes": review_notes or "Manual review override"}
    else:
        classification = classify_transaction_outcome(events_data, config, tx_meta)
        outcome = classification.outcome
        method = classification.method
        confidence = classification.confidence
        needs_review = classification.needs_review
        evidence = classification.evidence

    cost_result = attribute_transaction_costs(events_data, config)
    business_value = get_business_value(outcome, config)
    roi_calc = calculate_transaction_roi(business_value, cost_result.total_cost)

    # Mark previous evaluations as not latest (append-only audit history preserved)
    (
        db.query(ROIEvaluationModel)
        .filter(
            ROIEvaluationModel.transaction_id == tx.id,
            ROIEvaluationModel.is_latest.is_(True),
        )
        .update({"is_latest": False})
    )

    eval_id = f"eval_{uuid.uuid4().hex[:12]}"
    evaluation = ROIEvaluationModel(
        id=eval_id,
        transaction_id=tx.id,
        organization_id=tx.organization_id,
        config_version_id=cfg_record.id,
        policy_version=config.version,
        outcome=outcome.value,
        classification_method=method,
        confidence=Decimal(str(confidence)),
        needs_review=needs_review,
        reviewed_by=reviewer,
        evidence_json=json.dumps(evidence),
        infrastructure_cost=cost_result.infrastructure_cost,
        labour_cost=cost_result.labour_cost,
        other_cost=cost_result.other_cost,
        measured_cost=cost_result.measured_cost,
        allocated_cost=cost_result.allocated_cost,
        estimated_cost=cost_result.estimated_cost,
        total_cost=roi_calc.total_cost,
        business_value=roi_calc.business_value,
        net_return=roi_calc.net_return,
        roi_pct=roi_calc.roi_pct,
        currency=cost_result.currency,
        is_latest=True,
    )
    db.add(evaluation)

    for item in cost_result.line_items:
        db.add(
            CostRecordModel(
                id=item.id,
                evaluation_id=eval_id,
                transaction_id=tx.id,
                event_id=item.event_id,
                driver=item.driver,
                category=item.category,
                cost_basis=item.cost_basis,
                quantity=item.quantity,
                unit_rate=item.unit_rate,
                amount=item.amount,
                currency=item.currency,
                provenance=item.provenance,
            )
        )

    tx.status = "needs_review" if needs_review else "evaluated"
    db.commit()
    db.refresh(evaluation)
    return evaluation


def aggregate_roi_metrics(
    db: Session,
    organization_id: str = "default-org",
    industry: Optional[str] = None,
    group_by: str = "channel",
) -> Dict[str, Any]:
    """Aggregate ROI by journey, channel, team, industry, outcome, or day."""
    query = (
        db.query(ROIEvaluationModel, TransactionModel)
        .join(TransactionModel, ROIEvaluationModel.transaction_id == TransactionModel.id)
        .filter(
            ROIEvaluationModel.organization_id == organization_id,
            ROIEvaluationModel.is_latest.is_(True),
        )
    )
    if industry:
        query = query.filter(TransactionModel.industry == industry)

    rows = query.all()
    if not rows:
        return {
            "summary": {
                "total_transactions": 0,
                "total_cost": 0.0,
                "total_business_value": 0.0,
                "total_net_return": 0.0,
                "overall_roi_pct": None,
                "needs_review_count": 0,
            },
            "outcome_distribution": {},
            "breakdown": [],
        }

    net_returns = [Decimal(str(ev.net_return)) for ev, _ in rows]
    costs = [Decimal(str(ev.total_cost)) for ev, _ in rows]
    bvals = [Decimal(str(ev.business_value)) for ev, _ in rows]
    overall_roi = calculate_aggregate_roi(net_returns, costs)

    outcome_counts: Dict[str, int] = {}
    groups: Dict[str, Dict[str, Any]] = {}

    for ev, tx in rows:
        outcome_counts[ev.outcome] = outcome_counts.get(ev.outcome, 0) + 1

        if group_by == "journey":
            key = tx.journey_id
        elif group_by == "team":
            key = tx.team
        elif group_by == "industry":
            key = tx.industry
        elif group_by == "outcome":
            key = ev.outcome
        elif group_by == "time":
            key = tx.started_at.strftime("%Y-%m-%d") if tx.started_at else "unknown"
        else:
            key = tx.channel

        if key not in groups:
            groups[key] = {"nets": [], "costs": [], "bvals": [], "count": 0}
        groups[key]["nets"].append(Decimal(str(ev.net_return)))
        groups[key]["costs"].append(Decimal(str(ev.total_cost)))
        groups[key]["bvals"].append(Decimal(str(ev.business_value)))
        groups[key]["count"] += 1

    breakdown = []
    for key, data in groups.items():
        grp_roi = calculate_aggregate_roi(data["nets"], data["costs"])
        breakdown.append(
            {
                "group": key,
                "transactions": data["count"],
                "total_cost": float(round(sum(data["costs"], Decimal("0")), 4)),
                "business_value": float(round(sum(data["bvals"], Decimal("0")), 4)),
                "net_return": float(round(sum(data["nets"], Decimal("0")), 4)),
                "roi_pct": float(grp_roi) if grp_roi is not None else None,
            }
        )

    breakdown.sort(key=lambda x: x["net_return"], reverse=True)

    return {
        "summary": {
            "total_transactions": len(rows),
            "total_cost": float(round(sum(costs, Decimal("0")), 4)),
            "total_business_value": float(round(sum(bvals, Decimal("0")), 4)),
            "total_net_return": float(round(sum(net_returns, Decimal("0")), 4)),
            "overall_roi_pct": float(overall_roi) if overall_roi is not None else None,
            "needs_review_count": sum(1 for ev, _ in rows if ev.needs_review),
        },
        "outcome_distribution": outcome_counts,
        "breakdown": breakdown,
    }
