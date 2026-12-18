"""Pydantic schemas for TraceROI API and configuration validation."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class OutcomeClass(str, Enum):
    SUCCESS = "success"
    WRONG = "wrong"
    LOOPED = "looped"
    ERRORED = "errored"
    NO_ANSWER = "no_answer"


class OutcomeValuesSchema(BaseModel):
    success: Decimal
    wrong: Decimal
    looped: Decimal
    errored: Decimal
    no_answer: Decimal


class RulesSchema(BaseModel):
    max_repeated_responses: int = Field(default=3, ge=1)
    timeout_seconds: int = Field(default=60, ge=1)
    min_confidence_for_auto: float = Field(default=0.75, ge=0.0, le=1.0)
    error_event_types: List[str] = Field(default_factory=lambda: ["error", "exception", "timeout"])
    wrong_flags: List[str] = Field(default_factory=lambda: ["wrong_outcome", "incorrect", "rejected", "misrouted"])
    no_answer_flags: List[str] = Field(default_factory=lambda: ["no_answer", "unanswered", "abandoned"])
    success_flags: List[str] = Field(default_factory=lambda: ["resolved", "completed", "approved", "purchased", "delivered"])


class GuardrailsSchema(BaseModel):
    max_transaction_cost: Decimal = Field(default=Decimal("5.00"), ge=Decimal("0"))
    human_approval_required: bool = True
    protect_safety_critical: bool = True


class IndustryConfigSchema(BaseModel):
    industry: str = Field(..., min_length=1, max_length=64)
    version: str = Field(..., min_length=1, max_length=32)
    currency: str = Field(default="USD", min_length=3, max_length=8)
    transaction_types: List[str] = Field(..., min_length=1)
    outcome_categories: List[str] = Field(
        default_factory=lambda: ["success", "wrong", "looped", "errored", "no_answer"]
    )
    outcome_values: OutcomeValuesSchema
    cost_drivers: Dict[str, Decimal] = Field(..., min_length=1)
    driver_categories: Dict[str, str] = Field(default_factory=dict)
    allocated_drivers: List[str] = Field(default_factory=lambda: ["shared_overhead"])
    estimated_drivers: List[str] = Field(default_factory=list)
    shared_overhead_per_tx: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    rules: RulesSchema = Field(default_factory=RulesSchema)
    guardrails: GuardrailsSchema = Field(default_factory=GuardrailsSchema)

    @field_validator("cost_drivers")
    @classmethod
    def validate_non_negative_rates(cls, v: Dict[str, Decimal]) -> Dict[str, Decimal]:
        for k, rate in v.items():
            if rate < Decimal("0"):
                raise ValueError(f"Cost driver '{k}' rate must be non-negative")
        return v


class ConfigurationCreateRequest(BaseModel):
    organization_id: str = "default-org"
    config: IndustryConfigSchema
    publish_immediately: bool = False


class ConfigurationResponse(BaseModel):
    id: str
    organization_id: str
    industry: str
    version: str
    currency: str
    status: str
    is_active: bool
    config: IndustryConfigSchema
    created_at: datetime
    published_at: Optional[datetime] = None


class TransactionCreateRequest(BaseModel):
    id: Optional[str] = None
    organization_id: str = "default-org"
    journey_id: str = Field(..., min_length=1)
    industry: str = Field(..., min_length=1)
    transaction_type: str = Field(..., min_length=1)
    channel: str = Field(..., min_length=1)
    team: str = Field(..., min_length=1)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    started_at: Optional[datetime] = None


class EventIngestRequest(BaseModel):
    id: Optional[str] = None
    organization_id: str = "default-org"
    transaction_id: str = Field(..., min_length=1)
    idempotency_key: str = Field(..., min_length=1)
    event_type: str = Field(..., min_length=1)
    source: str = "api"
    actor_type: str = "system"
    usage: Dict[str, Decimal] = Field(default_factory=dict)
    payload: Dict[str, Any] = Field(default_factory=dict)
    timestamp: Optional[datetime] = None


class BatchIngestItem(BaseModel):
    transaction: TransactionCreateRequest
    events: List[EventIngestRequest] = Field(default_factory=list)
    auto_evaluate: bool = True


class BatchIngestRequest(BaseModel):
    items: List[BatchIngestItem] = Field(..., min_length=1)


class ReviewRequest(BaseModel):
    outcome: OutcomeClass
    reviewer: str = "ops-analyst"
    notes: Optional[str] = None


class CostRecordResponse(BaseModel):
    id: str
    driver: str
    category: str
    cost_basis: str = "measured"
    quantity: float
    unit_rate: float
    amount: float
    currency: str
    provenance: str


class EvaluationResponse(BaseModel):
    id: str
    transaction_id: str
    config_version_id: str
    policy_version: str
    outcome: OutcomeClass
    classification_method: str
    confidence: float
    needs_review: bool
    reviewed_by: Optional[str] = None
    evidence: Dict[str, Any]
    infrastructure_cost: float
    labour_cost: float
    other_cost: float
    total_cost: float
    business_value: float
    net_return: float
    roi_pct: Optional[float] = None
    roi_status: str = "defined"
    currency: str
    evaluated_at: datetime
    cost_records: List[CostRecordResponse] = Field(default_factory=list)


class SimulationRequest(BaseModel):
    organization_id: str = "default-org"
    industry: Optional[str] = None
    loop_reduction_pct: float = Field(default=50.0, ge=0.0, le=100.0)
    wrong_reduction_pct: float = Field(default=25.0, ge=0.0, le=100.0)
    cache_hit_cost_reduction_pct: float = Field(default=30.0, ge=0.0, le=100.0)
    monthly_transaction_volume: Optional[int] = Field(default=None, ge=1)
