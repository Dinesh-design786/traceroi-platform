"""Value & Penalty Engine: maps classified outcomes to signed business values."""

from __future__ import annotations

from decimal import Decimal

from app.schemas import IndustryConfigSchema, OutcomeClass


def get_business_value(outcome: OutcomeClass, config: IndustryConfigSchema) -> Decimal:
    """Return the configured signed business value (positive or penalty) for an outcome."""
    mapping = {
        OutcomeClass.SUCCESS: config.outcome_values.success,
        OutcomeClass.WRONG: config.outcome_values.wrong,
        OutcomeClass.LOOPED: config.outcome_values.looped,
        OutcomeClass.ERRORED: config.outcome_values.errored,
        OutcomeClass.NO_ANSWER: config.outcome_values.no_answer,
    }
    return Decimal(str(mapping[outcome]))
