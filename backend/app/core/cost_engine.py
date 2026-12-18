"""Deterministic Cost Attribution Engine with Explainable Cost Ledger provenance."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List

from app.schemas import IndustryConfigSchema

QUANT = Decimal("0.000001")

DEFAULT_DRIVER_CATEGORIES = {
    "human_hour": "labour",
    "human_minute": "labour",
    "agent_hour": "labour",
    "clinician_hour": "labour",
    "adjuster_hour": "labour",
    "consultant_hour": "labour",
    "shared_overhead": "other",
}


@dataclass
class CostLineItem:
    id: str
    event_id: str | None
    driver: str
    category: str
    quantity: Decimal
    unit_rate: Decimal
    amount: Decimal
    currency: str
    provenance: str


@dataclass
class CostAttributionResult:
    infrastructure_cost: Decimal
    labour_cost: Decimal
    other_cost: Decimal
    total_cost: Decimal
    currency: str
    line_items: List[CostLineItem]


def _resolve_category(driver: str, config: IndustryConfigSchema) -> str:
    if driver in config.driver_categories:
        return config.driver_categories[driver]
    if driver in DEFAULT_DRIVER_CATEGORIES:
        return DEFAULT_DRIVER_CATEGORIES[driver]
    if "human" in driver or "labour" in driver or "hour" in driver:
        return "labour"
    if "overhead" in driver:
        return "other"
    return "infrastructure"


def attribute_transaction_costs(
    events: List[Dict[str, Any]],
    config: IndustryConfigSchema,
) -> CostAttributionResult:
    """Calculate deterministic activity-based costs from event usage and configured rates."""
    line_items: List[CostLineItem] = []
    infra = Decimal("0")
    labour = Decimal("0")
    other = Decimal("0")

    for ev in events:
        usage = ev.get("usage") or {}
        event_id = ev.get("id")
        event_type = ev.get("event_type", "event")
        source = ev.get("source", "api")

        for driver, raw_qty in usage.items():
            if driver not in config.cost_drivers:
                continue
            qty = Decimal(str(raw_qty))
            if qty <= Decimal("0"):
                continue
            rate = Decimal(str(config.cost_drivers[driver]))
            amount = (qty * rate).quantize(QUANT, rounding=ROUND_HALF_UP)
            category = _resolve_category(driver, config)

            if category == "labour":
                labour += amount
            elif category == "other":
                other += amount
            else:
                infra += amount

            line_items.append(
                CostLineItem(
                    id=f"cost_{uuid.uuid4().hex[:12]}",
                    event_id=event_id,
                    driver=driver,
                    category=category,
                    quantity=qty,
                    unit_rate=rate,
                    amount=amount,
                    currency=config.currency,
                    provenance=f"{config.industry}@{config.version} | {source}:{event_type} | {qty} * {rate}",
                )
            )

    if config.shared_overhead_per_tx > Decimal("0"):
        overhead = Decimal(str(config.shared_overhead_per_tx)).quantize(QUANT, rounding=ROUND_HALF_UP)
        other += overhead
        line_items.append(
            CostLineItem(
                id=f"cost_{uuid.uuid4().hex[:12]}",
                event_id=None,
                driver="shared_overhead",
                category="other",
                quantity=Decimal("1"),
                unit_rate=overhead,
                amount=overhead,
                currency=config.currency,
                provenance=f"{config.industry}@{config.version} | policy_allocated_overhead",
            )
        )

    total = (infra + labour + other).quantize(QUANT, rounding=ROUND_HALF_UP)
    return CostAttributionResult(
        infrastructure_cost=infra.quantize(QUANT, rounding=ROUND_HALF_UP),
        labour_cost=labour.quantize(QUANT, rounding=ROUND_HALF_UP),
        other_cost=other.quantize(QUANT, rounding=ROUND_HALF_UP),
        total_cost=total,
        currency=config.currency,
        line_items=line_items,
    )
