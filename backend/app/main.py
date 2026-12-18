"""TraceROI FastAPI Application — Universal Transaction Financial Intelligence & Optimization."""

from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.core.config_engine import (
    ConfigNotFoundError,
    create_configuration_version,
    list_configurations,
    parse_config,
    publish_configuration_version,
)
from app.database import (
    CostRecordModel,
    ROIEvaluationModel,
    SessionLocal,
    TransactionModel,
    get_db,
    init_db,
)
from app.demo_seed import ensure_default_configurations, seed_demo_transactions
from app.intelligence.leakage_detector import detect_financial_leakage
from app.intelligence.simulator import run_what_if_simulation
from app.schemas import (
    BatchIngestRequest,
    ConfigurationCreateRequest,
    EventIngestRequest,
    ReviewRequest,
    SimulationRequest,
    TransactionCreateRequest,
)
from app.services.evaluator import (
    aggregate_roi_metrics,
    evaluate_transaction,
    ingest_event,
    register_transaction,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    db = SessionLocal()
    try:
        ensure_default_configurations(db)
        # Auto-seed demo data if database is empty so prototype works immediately
        if db.query(TransactionModel).count() == 0:
            seed_demo_transactions(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="TraceROI API",
    description="Universal Transaction Economics, ROI Attribution, Leakage Detection & Optimization Engine",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _serialize_evaluation(ev: ROIEvaluationModel, cost_records: List[CostRecordModel]) -> Dict[str, Any]:
    return {
        "id": ev.id,
        "transaction_id": ev.transaction_id,
        "config_version_id": ev.config_version_id,
        "policy_version": ev.policy_version,
        "outcome": ev.outcome,
        "classification_method": ev.classification_method,
        "confidence": float(ev.confidence),
        "needs_review": ev.needs_review,
        "reviewed_by": ev.reviewed_by,
        "evidence": json.loads(ev.evidence_json or "{}"),
        "infrastructure_cost": float(ev.infrastructure_cost),
        "labour_cost": float(ev.labour_cost),
        "other_cost": float(ev.other_cost),
        "measured_cost": float(ev.measured_cost),
        "allocated_cost": float(ev.allocated_cost),
        "estimated_cost": float(ev.estimated_cost),
        "total_cost": float(ev.total_cost),
        "business_value": float(ev.business_value),
        "net_return": float(ev.net_return),
        "roi_pct": float(ev.roi_pct) if ev.roi_pct is not None else None,
        "roi_status": "undefined" if ev.roi_pct is None else "defined",
        "currency": ev.currency,
        "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
        "cost_records": [
            {
                "id": c.id,
                "driver": c.driver,
                "category": c.category,
                "cost_basis": c.cost_basis,
                "quantity": float(c.quantity),
                "unit_rate": float(c.unit_rate),
                "amount": float(c.amount),
                "currency": c.currency,
                "provenance": c.provenance,
            }
            for c in cost_records
        ],
    }


@app.get("/health")
def health_check() -> Dict[str, str]:
    return {"status": "ok", "service": "traceroi-api"}


@app.post("/api/v1/demo/seed")
def trigger_demo_seed(
    organization_id: str = "default-org",
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    result = seed_demo_transactions(db, organization_id=organization_id)
    return {"status": "seeded", **result}


@app.post("/api/v1/transactions")
def create_transaction(req: TransactionCreateRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    tx, created = register_transaction(db, req)
    return {
        "id": tx.id,
        "created": created,
        "industry": tx.industry,
        "transaction_type": tx.transaction_type,
        "channel": tx.channel,
        "team": tx.team,
        "journey_id": tx.journey_id,
        "status": tx.status,
    }


@app.get("/api/v1/transactions")
def list_transactions(
    organization_id: str = "default-org",
    industry: Optional[str] = None,
    outcome: Optional[str] = None,
    needs_review: Optional[bool] = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    query = db.query(TransactionModel).filter(TransactionModel.organization_id == organization_id)
    if industry:
        query = query.filter(TransactionModel.industry == industry)
    txs = query.order_by(TransactionModel.started_at.desc()).limit(limit).all()

    items = []
    for tx in txs:
        latest_eval = next((e for e in reversed(tx.evaluations) if e.is_latest), None)
        if outcome and (latest_eval is None or latest_eval.outcome != outcome):
            continue
        if needs_review is not None and (latest_eval is None or latest_eval.needs_review != needs_review):
            continue

        items.append(
            {
                "id": tx.id,
                "journey_id": tx.journey_id,
                "industry": tx.industry,
                "transaction_type": tx.transaction_type,
                "channel": tx.channel,
                "team": tx.team,
                "status": tx.status,
                "started_at": tx.started_at.isoformat() if tx.started_at else None,
                "event_count": len(tx.events),
                "latest_evaluation": (
                    {
                        "id": latest_eval.id,
                        "policy_version": latest_eval.policy_version,
                        "outcome": latest_eval.outcome,
                        "needs_review": latest_eval.needs_review,
                        "total_cost": float(latest_eval.total_cost),
                        "business_value": float(latest_eval.business_value),
                        "net_return": float(latest_eval.net_return),
                        "roi_pct": float(latest_eval.roi_pct) if latest_eval.roi_pct is not None else None,
                        "currency": latest_eval.currency,
                    }
                    if latest_eval
                    else None
                ),
            }
        )
    return {"count": len(items), "transactions": items}


@app.get("/api/v1/transactions/{transaction_id}/trace")
def get_transaction_trace(transaction_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Transaction Digital Twin: full event timeline, cost ledger, classification evidence, and ROI."""
    tx = db.query(TransactionModel).filter(TransactionModel.id == transaction_id).first()
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found")

    latest_eval = next((e for e in reversed(tx.evaluations) if e.is_latest), None)
    cost_records: List[CostRecordModel] = []
    if latest_eval:
        cost_records = (
            db.query(CostRecordModel).filter(CostRecordModel.evaluation_id == latest_eval.id).all()
        )

    return {
        "transaction": {
            "id": tx.id,
            "organization_id": tx.organization_id,
            "journey_id": tx.journey_id,
            "industry": tx.industry,
            "transaction_type": tx.transaction_type,
            "channel": tx.channel,
            "team": tx.team,
            "status": tx.status,
            "metadata": json.loads(tx.metadata_json or "{}"),
            "started_at": tx.started_at.isoformat() if tx.started_at else None,
        },
        "events": [
            {
                "id": ev.id,
                "idempotency_key": ev.idempotency_key,
                "event_type": ev.event_type,
                "source": ev.source,
                "actor_type": ev.actor_type,
                "usage": json.loads(ev.usage_json or "{}"),
                "payload": json.loads(ev.payload_json or "{}"),
                "timestamp": ev.timestamp.isoformat() if ev.timestamp else None,
            }
            for ev in tx.events
        ],
        "latest_evaluation": _serialize_evaluation(latest_eval, cost_records) if latest_eval else None,
        "evaluation_history_count": len(tx.evaluations),
    }


@app.post("/api/v1/events")
def post_event(req: EventIngestRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        ev, deduplicated = ingest_event(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": ev.id,
        "transaction_id": ev.transaction_id,
        "idempotency_key": ev.idempotency_key,
        "deduplicated": deduplicated,
    }


@app.post("/api/v1/ingest/batch")
def ingest_batch(req: BatchIngestRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    results = []
    for item in req.items:
        tx, _ = register_transaction(db, item.transaction)
        dedup_count = 0
        for ev_req in item.events:
            ev_req.transaction_id = tx.id
            _, deduplicated = ingest_event(db, ev_req)
            if deduplicated:
                dedup_count += 1
        eval_summary = None
        if item.auto_evaluate:
            try:
                ev_res = evaluate_transaction(db, tx.id)
                eval_summary = {"outcome": ev_res.outcome, "net_return": float(ev_res.net_return)}
            except ConfigNotFoundError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        results.append(
            {
                "transaction_id": tx.id,
                "events_ingested": len(item.events) - dedup_count,
                "events_deduplicated": dedup_count,
                "evaluation": eval_summary,
            }
        )
    return {"processed": len(results), "results": results}


@app.post("/api/v1/ingest/csv")
async def ingest_csv(
    file: UploadFile = File(...),
    organization_id: str = "default-org",
    auto_evaluate: bool = True,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Ingest transactions and events from CSV with columns:
    transaction_id,journey_id,industry,transaction_type,channel,team,idempotency_key,event_type,actor_type,usage_json,payload_json
    """
    content = (await file.read()).decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))
    tx_ids = set()
    ingested_events = 0
    dedup_events = 0

    for row in reader:
        tx_req = TransactionCreateRequest(
            id=row["transaction_id"],
            organization_id=organization_id,
            journey_id=row.get("journey_id", row["transaction_id"]),
            industry=row["industry"],
            transaction_type=row["transaction_type"],
            channel=row.get("channel", "csv"),
            team=row.get("team", "operations"),
        )
        tx, _ = register_transaction(db, tx_req)
        tx_ids.add(tx.id)

        ev_req = EventIngestRequest(
            organization_id=organization_id,
            transaction_id=tx.id,
            idempotency_key=row["idempotency_key"],
            event_type=row["event_type"],
            source="csv",
            actor_type=row.get("actor_type", "system"),
            usage=json.loads(row.get("usage_json") or "{}"),
            payload=json.loads(row.get("payload_json") or "{}"),
        )
        _, deduplicated = ingest_event(db, ev_req)
        if deduplicated:
            dedup_events += 1
        else:
            ingested_events += 1

    evaluated = 0
    if auto_evaluate:
        for tid in tx_ids:
            evaluate_transaction(db, tid)
            evaluated += 1

    return {
        "transactions": len(tx_ids),
        "events_ingested": ingested_events,
        "events_deduplicated": dedup_events,
        "evaluated": evaluated,
    }


@app.post("/api/v1/transactions/{transaction_id}/evaluate")
def run_evaluation(transaction_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        ev = evaluate_transaction(db, transaction_id)
    except (ValueError, ConfigNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cost_records = db.query(CostRecordModel).filter(CostRecordModel.evaluation_id == ev.id).all()
    return _serialize_evaluation(ev, cost_records)


@app.post("/api/v1/transactions/{transaction_id}/review")
def review_transaction(
    transaction_id: str, req: ReviewRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    try:
        ev = evaluate_transaction(
            db,
            transaction_id,
            override_outcome=req.outcome,
            reviewer=req.reviewer,
            review_notes=req.notes,
        )
    except (ValueError, ConfigNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    cost_records = db.query(CostRecordModel).filter(CostRecordModel.evaluation_id == ev.id).all()
    return _serialize_evaluation(ev, cost_records)


@app.get("/api/v1/analytics/roi")
def get_roi_analytics(
    organization_id: str = "default-org",
    industry: Optional[str] = None,
    group_by: str = Query(default="channel", pattern="^(journey|channel|team|industry|outcome|time)$"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return aggregate_roi_metrics(db, organization_id=organization_id, industry=industry, group_by=group_by)


@app.get("/api/v1/analytics/leakage")
def get_leakage_analytics(
    organization_id: str = "default-org",
    industry: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return detect_financial_leakage(db, organization_id=organization_id, industry=industry)


@app.get("/api/v1/configurations")
def get_configurations(
    organization_id: str = "default-org",
    industry: Optional[str] = None,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    records = list_configurations(db, organization_id=organization_id, industry=industry)
    return {
        "count": len(records),
        "configurations": [
            {
                "id": r.id,
                "organization_id": r.organization_id,
                "industry": r.industry,
                "version": r.version,
                "currency": r.currency,
                "status": r.status,
                "is_active": r.is_active,
                "config": parse_config(r).model_dump(mode="json"),
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "published_at": r.published_at.isoformat() if r.published_at else None,
            }
            for r in records
        ],
    }


@app.post("/api/v1/configurations")
def create_configuration(
    req: ConfigurationCreateRequest, db: Session = Depends(get_db)
) -> Dict[str, Any]:
    try:
        r = create_configuration_version(
            db, req.organization_id, req.config, publish_immediately=req.publish_immediately
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "id": r.id,
        "industry": r.industry,
        "version": r.version,
        "status": r.status,
        "is_active": r.is_active,
    }


@app.post("/api/v1/configurations/{config_id}/publish")
def publish_configuration(config_id: str, db: Session = Depends(get_db)) -> Dict[str, Any]:
    try:
        r = publish_configuration_version(db, config_id)
    except ConfigNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "id": r.id,
        "industry": r.industry,
        "version": r.version,
        "status": r.status,
        "is_active": r.is_active,
        "published_at": r.published_at.isoformat() if r.published_at else None,
    }


@app.post("/api/v1/simulations")
def simulate_what_if(req: SimulationRequest, db: Session = Depends(get_db)) -> Dict[str, Any]:
    return run_what_if_simulation(db, req)
