"""What-If Simulator: models financial impact of interventions before deploying them."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.config_engine import get_active_configuration
from app.core.roi_engine import calculate_aggregate_roi
from app.database import ROIEvaluationModel, TransactionModel
from app.schemas import SimulationRequest


def run_what_if_simulation(db: Session, req: SimulationRequest) -> Dict[str, Any]:
    """Simulate cost savings, net return lift, and projected ROI under intervention assumptions."""
    query = (
        db.query(ROIEvaluationModel, TransactionModel)
        .join(TransactionModel, ROIEvaluationModel.transaction_id == TransactionModel.id)
        .filter(
            ROIEvaluationModel.organization_id == req.organization_id,
            ROIEvaluationModel.is_latest.is_(True),
        )
    )
    if req.industry:
        query = query.filter(TransactionModel.industry == req.industry)

    rows = query.all()
    if not rows:
        return {
            "baseline": {"transactions": 0, "total_cost": 0.0, "total_net_return": 0.0, "roi_pct": None},
            "projected": {"transactions": 0, "total_cost": 0.0, "total_net_return": 0.0, "roi_pct": None},
            "delta": {"cost_savings": 0.0, "net_return_lift": 0.0, "annualized_savings": 0.0},
            "note": "No evaluated transactions available for simulation.",
        }

    baseline_costs = []
    baseline_nets = []
    projected_costs = []
    projected_nets = []

    loop_factor = Decimal(str(req.loop_reduction_pct)) / Decimal("100")
    wrong_factor = Decimal(str(req.wrong_reduction_pct)) / Decimal("100")
    cost_cut_factor = Decimal("1") - (Decimal(str(req.cache_hit_cost_reduction_pct)) / Decimal("100"))

    success_value_cache: Dict[str, Decimal] = {}

    for ev, tx in rows:
        cost = Decimal(str(ev.total_cost))
        bval = Decimal(str(ev.business_value))
        net = Decimal(str(ev.net_return))

        baseline_costs.append(cost)
        baseline_nets.append(net)

        if tx.industry not in success_value_cache:
            try:
                _, cfg = get_active_configuration(db, req.organization_id, tx.industry)
                success_value_cache[tx.industry] = Decimal(str(cfg.outcome_values.success))
            except Exception:
                success_value_cache[tx.industry] = Decimal("20")

        target_success_val = success_value_cache[tx.industry]

        # Apply general cost reduction (caching + model routing)
        new_cost = cost * cost_cut_factor

        # Expected value shift when a fraction of looped/wrong transactions convert to success
        if ev.outcome == "looped":
            new_bval = bval * (Decimal("1") - loop_factor) + target_success_val * loop_factor
            new_cost = new_cost * (Decimal("1") - (loop_factor * Decimal("0.5")))
        elif ev.outcome == "wrong":
            new_bval = bval * (Decimal("1") - wrong_factor) + target_success_val * wrong_factor
        else:
            new_bval = bval

        new_net = new_bval - new_cost
        projected_costs.append(new_cost)
        projected_nets.append(new_net)

    base_total_cost = sum(baseline_costs, Decimal("0"))
    base_total_net = sum(baseline_nets, Decimal("0"))
    base_roi = calculate_aggregate_roi(baseline_nets, baseline_costs)

    proj_total_cost = sum(projected_costs, Decimal("0"))
    proj_total_net = sum(projected_nets, Decimal("0"))
    proj_roi = calculate_aggregate_roi(projected_nets, projected_costs)

    sample_count = len(rows)
    scale = (
        Decimal(str(req.monthly_transaction_volume)) / Decimal(str(sample_count))
        if req.monthly_transaction_volume
        else Decimal("1")
    )

    sample_cost_savings = base_total_cost - proj_total_cost
    sample_net_lift = proj_total_net - base_total_net
    monthly_savings = sample_net_lift * scale
    annualized_savings = monthly_savings * Decimal("12")

    return {
        "assumptions": {
            "industry": req.industry or "all",
            "loop_reduction_pct": req.loop_reduction_pct,
            "wrong_reduction_pct": req.wrong_reduction_pct,
            "cache_hit_cost_reduction_pct": req.cache_hit_cost_reduction_pct,
            "monthly_transaction_volume": req.monthly_transaction_volume or sample_count,
        },
        "baseline": {
            "transactions": sample_count,
            "total_cost": float(round(base_total_cost, 4)),
            "total_net_return": float(round(base_total_net, 4)),
            "roi_pct": float(base_roi) if base_roi is not None else None,
        },
        "projected": {
            "transactions": sample_count,
            "total_cost": float(round(proj_total_cost, 4)),
            "total_net_return": float(round(proj_total_net, 4)),
            "roi_pct": float(proj_roi) if proj_roi is not None else None,
        },
        "delta": {
            "actual_realized_savings": None,
            "actual_realized_savings_label": "Not measured — simulation only.",
            "savings_classification": "projected_scenario_estimate_not_actual",
            "sample_cost_savings": float(round(sample_cost_savings, 4)),
            "sample_net_return_lift": float(round(sample_net_lift, 4)),
            "projected_monthly_lift": float(round(monthly_savings, 2)),
            "projected_annual_lift": float(round(annualized_savings, 2)),
        },
        "note": "Projected scenario estimates only. Actual realized savings: Not measured — simulation only.",
    }
