"""Financial Leakage Detector: ranks recurring value-destroying failure patterns."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.database import ROIEvaluationModel, TransactionModel

RECOMMENDATIONS_BY_OUTCOME = {
    "looped": "Enable semantic response cache, duplicate-query guard, and max-retry circuit breaker.",
    "wrong": "Add pre-response validation rules and route ambiguous intents to higher-accuracy model or human.",
    "errored": "Add idempotent retry with exponential backoff and deterministic fallback handler.",
    "no_answer": "Configure timeout fallback and automated escalation to backup channel/agent.",
}


def detect_financial_leakage(
    db: Session,
    organization_id: str = "default-org",
    industry: Optional[str] = None,
) -> Dict[str, Any]:
    """Group negative-return or non-success evaluations into prioritized leakage clusters."""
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
    clusters: Dict[tuple[str, str, str, str], Dict[str, Any]] = defaultdict(
        lambda: {
            "count": 0,
            "total_cost": Decimal("0"),
            "total_business_value": Decimal("0"),
            "total_net_return": Decimal("0"),
            "sample_transaction_ids": [],
        }
    )

    total_leakage_loss = Decimal("0")
    total_wasted_cost = Decimal("0")
    leaking_count = 0

    for ev, tx in rows:
        net_ret = Decimal(str(ev.net_return))
        cost = Decimal(str(ev.total_cost))
        bval = Decimal(str(ev.business_value))

        if ev.outcome != "success" or net_ret < Decimal("0"):
            leaking_count += 1
            loss_magnitude = abs(net_ret) if net_ret < Decimal("0") else Decimal("0")
            total_leakage_loss += loss_magnitude
            total_wasted_cost += cost

            key = (tx.industry, tx.transaction_type, tx.channel, ev.outcome)
            bucket = clusters[key]
            bucket["count"] += 1
            bucket["total_cost"] += cost
            bucket["total_business_value"] += bval
            bucket["total_net_return"] += net_ret
            if len(bucket["sample_transaction_ids"]) < 5:
                bucket["sample_transaction_ids"].append(tx.id)

    ranked_clusters: List[Dict[str, Any]] = []
    for (ind, tx_type, channel, outcome), data in clusters.items():
        avg_cost = data["total_cost"] / data["count"]
        ranked_clusters.append(
            {
                "industry": ind,
                "transaction_type": tx_type,
                "channel": channel,
                "outcome": outcome,
                "occurrences": data["count"],
                "total_cost": float(round(data["total_cost"], 4)),
                "avg_cost": float(round(avg_cost, 4)),
                "total_business_value": float(round(data["total_business_value"], 4)),
                "cumulative_net_return": float(round(data["total_net_return"], 4)),
                "leakage_impact": float(round(abs(min(Decimal("0"), data["total_net_return"])), 4)),
                "recommended_action": RECOMMENDATIONS_BY_OUTCOME.get(
                    outcome, "Review workflow rules and cost drivers."
                ),
                "sample_transaction_ids": data["sample_transaction_ids"],
            }
        )

    ranked_clusters.sort(key=lambda x: x["leakage_impact"], reverse=True)

    return {
        "total_evaluated": len(rows),
        "leaking_transactions": leaking_count,
        "total_leakage_loss": float(round(total_leakage_loss, 4)),
        "total_wasted_cost": float(round(total_wasted_cost, 4)),
        "clusters": ranked_clusters,
    }
