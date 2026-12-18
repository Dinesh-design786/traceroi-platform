"""ROI Engine implementing the PRD Financial Calculation Contract."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Optional

ROI_QUANT = Decimal("0.0001")
MONEY_QUANT = Decimal("0.000001")


@dataclass
class ROICalculation:
    total_cost: Decimal
    business_value: Decimal
    net_return: Decimal
    roi_pct: Optional[Decimal]  # None represents undefined ROI when total_cost == 0


def calculate_transaction_roi(business_value: Decimal, total_cost: Decimal) -> ROICalculation:
    """Compute Net Return and ROI (%) per the Financial Calculation Contract.

    - net_return = signed business value - total cost
    - roi_pct = 100 * net_return / total_cost
    - Zero cost yields undefined ROI (None) rather than dividing by zero.
    """
    bv = Decimal(str(business_value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    tc = Decimal(str(total_cost)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    net_return = (bv - tc).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    if tc == Decimal("0"):
        roi_pct = None
    else:
        roi_pct = ((net_return / tc) * Decimal("100")).quantize(ROI_QUANT, rounding=ROUND_HALF_UP)

    return ROICalculation(
        total_cost=tc,
        business_value=bv,
        net_return=net_return,
        roi_pct=roi_pct,
    )


def calculate_aggregate_roi(net_returns: Iterable[Decimal], total_costs: Iterable[Decimal]) -> Optional[Decimal]:
    """Aggregate ROI uses summed net return divided by summed cost, never an average of percentages."""
    sum_net = sum((Decimal(str(x)) for x in net_returns), Decimal("0"))
    sum_cost = sum((Decimal(str(x)) for x in total_costs), Decimal("0"))
    if sum_cost == Decimal("0"):
        return None
    return ((sum_net / sum_cost) * Decimal("100")).quantize(ROI_QUANT, rounding=ROUND_HALF_UP)
