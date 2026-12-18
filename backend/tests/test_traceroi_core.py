"""Comprehensive deterministic tests for TraceROI core contracts, raw evidence classification,
multi-industry policies, cost basis attribution, idempotency, versioning, and simulation."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config_engine import create_configuration_version
from app.core.roi_engine import calculate_aggregate_roi, calculate_transaction_roi
from app.database import Base, CostRecordModel
from app.intelligence.simulator import run_what_if_simulation
from app.schemas import (
    EventIngestRequest,
    IndustryConfigSchema,
    OutcomeClass,
    OutcomeValuesSchema,
    SimulationRequest,
    TransactionCreateRequest,
)
from app.services.evaluator import (
    aggregate_roi_metrics,
    evaluate_transaction,
    ingest_event,
    register_transaction,
)


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_financial_calculation_contract_looped_example():
    """PRD Page 2: looped outcome value -$10 and cost $2 -> net return -$12 and ROI -600%."""
    res = calculate_transaction_roi(business_value=Decimal("-10"), total_cost=Decimal("2"))
    assert res.net_return == Decimal("-12.000000")
    assert res.roi_pct == Decimal("-600.0000")


def test_financial_calculation_contract_zero_cost_undefined_roi():
    """Zero cost yields undefined ROI (None) rather than dividing by zero."""
    res = calculate_transaction_roi(business_value=Decimal("20"), total_cost=Decimal("0"))
    assert res.net_return == Decimal("20.000000")
    assert res.roi_pct is None


def test_aggregate_roi_uses_summed_net_over_summed_cost():
    """Aggregate ROI uses summed net return divided by summed cost, not average of percentages."""
    agg = calculate_aggregate_roi(
        net_returns=[Decimal("9"), Decimal("-12")],
        total_costs=[Decimal("1"), Decimal("2")],
    )
    assert agg == Decimal("-100.0000")


def test_idempotent_event_ingestion_prevents_duplicate_charges(db_session):
    """Duplicate events with the same idempotency_key must not create duplicate cost charges."""
    cfg = IndustryConfigSchema(
        industry="chatbot",
        version="1.0.0",
        currency="USD",
        transaction_types=["order_query"],
        outcome_values=OutcomeValuesSchema(success=20, wrong=-5, looped=-10, errored=-3, no_answer=-2),
        cost_drivers={"api_request": Decimal("0.50")},
    )
    create_configuration_version(db_session, "default-org", cfg, publish_immediately=True)

    register_transaction(
        db_session,
        TransactionCreateRequest(
            id="tx_dup_1",
            journey_id="jrn_dup",
            industry="chatbot",
            transaction_type="order_query",
            channel="web_chat",
            team="support_ai",
        ),
    )

    ev_req = EventIngestRequest(
        transaction_id="tx_dup_1",
        idempotency_key="unique_evt_key_1",
        event_type="ai_response",
        usage={"api_request": Decimal("2")},
        payload={"http_status": 200, "resolved": True},
    )
    _, dedup1 = ingest_event(db_session, ev_req)
    _, dedup2 = ingest_event(db_session, ev_req)

    assert dedup1 is False
    assert dedup2 is True

    # Genuine repeated resource consumption with a distinct idempotency_key MUST still be counted
    genuine_repeat = EventIngestRequest(
        transaction_id="tx_dup_1",
        idempotency_key="unique_evt_key_2",
        event_type="ai_response",
        usage={"api_request": Decimal("2")},
        payload={"http_status": 200, "resolved": True},
    )
    _, dedup3 = ingest_event(db_session, genuine_repeat)
    assert dedup3 is False

    eval_res = evaluate_transaction(db_session, "tx_dup_1")
    assert Decimal(str(eval_res.total_cost)) == Decimal("2.000000")
    assert eval_res.outcome == "success"


def test_raw_evidence_classification_across_chatbot_insurance_healthcare(db_session):
    """Same core engine classifies all 5 outcomes from raw evidence across chatbot, insurance, and healthcare."""
    for ind, ver, drv, rate in [
        ("chatbot", "1.0.0", "api_request", Decimal("1.00")),
        ("insurance", "1.0.0", "adjuster_hour", Decimal("40.00")),
        ("healthcare", "1.0.0", "clinician_hour", Decimal("55.00")),
    ]:
        cfg = IndustryConfigSchema(
            industry=ind,
            version=ver,
            currency="USD",
            transaction_types=["general_op"],
            outcome_values=OutcomeValuesSchema(success=20, wrong=-5, looped=-10, errored=-3, no_answer=-2),
            cost_drivers={drv: rate},
            shared_overhead_per_tx=Decimal("0.25"),
        )
        create_configuration_version(db_session, "default-org", cfg, publish_immediately=True)

    # 1. Success (chatbot raw HTTP 200 + resolved)
    register_transaction(db_session, TransactionCreateRequest(id="tx_raw_s", journey_id="j1", industry="chatbot", transaction_type="general_op", channel="web", team="t1"))
    ingest_event(db_session, EventIngestRequest(transaction_id="tx_raw_s", idempotency_key="k_s", event_type="ai_response", usage={"api_request": Decimal("1")}, payload={"http_status": 200, "resolved": True}))
    assert evaluate_transaction(db_session, "tx_raw_s").outcome == "success"

    # 2. Wrong (insurance raw misrouted department mismatch)
    register_transaction(db_session, TransactionCreateRequest(id="tx_raw_w", journey_id="j2", industry="insurance", transaction_type="general_op", channel="portal", team="t2"))
    ingest_event(db_session, EventIngestRequest(transaction_id="tx_raw_w", idempotency_key="k_w", event_type="decision", usage={"adjuster_hour": Decimal("0.5")}, payload={"misrouted": True, "expected_department": "auto", "actual_department": "home"}))
    assert evaluate_transaction(db_session, "tx_raw_w").outcome == "wrong"

    # 3. Errored (healthcare raw duration > timeout)
    register_transaction(db_session, TransactionCreateRequest(id="tx_raw_e", journey_id="j3", industry="healthcare", transaction_type="general_op", channel="ehr", team="t3"))
    ingest_event(db_session, EventIngestRequest(transaction_id="tx_raw_e", idempotency_key="k_e", event_type="api_call", usage={"clinician_hour": Decimal("0.1")}, payload={"duration_seconds": 120}))
    assert evaluate_transaction(db_session, "tx_raw_e").outcome == "errored"

    # 4. No answer (chatbot raw abandoned with no response event)
    register_transaction(db_session, TransactionCreateRequest(id="tx_raw_n", journey_id="j4", industry="chatbot", transaction_type="general_op", channel="whatsapp", team="t1"))
    ingest_event(db_session, EventIngestRequest(transaction_id="tx_raw_n", idempotency_key="k_n", event_type="user_message", usage={"api_request": Decimal("1")}, payload={"query": "help?", "abandoned": True}))
    assert evaluate_transaction(db_session, "tx_raw_n").outcome == "no_answer"

    # 5. Looped (chatbot raw 3x repeated query)
    register_transaction(db_session, TransactionCreateRequest(id="tx_raw_l", journey_id="j5", industry="chatbot", transaction_type="general_op", channel="web", team="t1"))
    for idx in range(3):
        ingest_event(db_session, EventIngestRequest(transaction_id="tx_raw_l", idempotency_key=f"k_l_{idx}", event_type="ai_response", usage={"api_request": Decimal("1")}, payload={"query": "repeat question", "http_status": 200}))
    loop_eval = evaluate_transaction(db_session, "tx_raw_l")
    assert loop_eval.outcome == "looped"
    # Verify measured vs allocated cost basis
    assert Decimal(str(loop_eval.measured_cost)) == Decimal("3.000000")
    assert Decimal(str(loop_eval.allocated_cost)) == Decimal("0.250000")
    assert Decimal(str(loop_eval.total_cost)) == Decimal("3.250000")


def test_immutable_versioning_and_no_double_counting_on_revision(db_session):
    """Historical evaluations preserve their policy version; revisions never double-count costs."""
    v1 = IndustryConfigSchema(
        industry="chatbot",
        version="1.0.0",
        currency="USD",
        transaction_types=["order_query"],
        outcome_values=OutcomeValuesSchema(success=20, wrong=-5, looped=-10, errored=-3, no_answer=-2),
        cost_drivers={"api_request": Decimal("1.00"), "human_hour": Decimal("20.00")},
    )
    create_configuration_version(db_session, "default-org", v1, publish_immediately=True)

    register_transaction(
        db_session,
        TransactionCreateRequest(
            id="tx_hist",
            journey_id="jrn_hist",
            industry="chatbot",
            transaction_type="order_query",
            channel="web_chat",
            team="support_ai",
            started_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        ),
    )
    ingest_event(
        db_session,
        EventIngestRequest(
            transaction_id="tx_hist",
            idempotency_key="k_hist_1",
            event_type="ai_response",
            usage={"api_request": Decimal("2")},
            payload={"http_status": 200, "resolved": True, "is_estimated": True},
        ),
    )
    eval_v1 = evaluate_transaction(db_session, "tx_hist")
    assert eval_v1.policy_version == "1.0.0"
    assert Decimal(str(eval_v1.estimated_cost)) == Decimal("2.000000")

    # Publish v1.1.0; historical eval_v1 stays 1.0.0
    v2 = IndustryConfigSchema(
        industry="chatbot",
        version="1.1.0",
        currency="USD",
        transaction_types=["order_query"],
        outcome_values=OutcomeValuesSchema(success=30, wrong=-5, looped=-10, errored=-3, no_answer=-2),
        cost_drivers={"api_request": Decimal("1.00")},
    )
    create_configuration_version(db_session, "default-org", v2, publish_immediately=True)

    # Revise tx_hist via human review -> appends new evaluation, marks old is_latest=False
    eval_revised = evaluate_transaction(
        db_session, "tx_hist", override_outcome=OutcomeClass.WRONG, reviewer="qa-lead"
    )
    assert eval_revised.policy_version == "1.1.0"
    assert eval_revised.outcome == "wrong"

    # Aggregation must NOT double-count cost ($2.00 once, not $4.00)
    for grp in ("journey", "channel", "team", "time"):
        agg = aggregate_roi_metrics(db_session, group_by=grp)
        assert agg["summary"]["total_transactions"] == 1
        assert agg["summary"]["total_cost"] == 2.0
        assert len(agg["breakdown"]) == 1

    # Audit history retains both evaluations and their respective cost records
    assert db_session.query(CostRecordModel).filter(CostRecordModel.evaluation_id == eval_v1.id).count() == 1
    assert db_session.query(CostRecordModel).filter(CostRecordModel.evaluation_id == eval_revised.id).count() == 1


def test_simulator_distinguishes_projected_from_actual(db_session):
    """What-if simulator explicitly reports actual_realized_savings == 0 alongside projected lift."""
    cfg = IndustryConfigSchema(
        industry="chatbot",
        version="1.0.0",
        currency="USD",
        transaction_types=["order_query"],
        outcome_values=OutcomeValuesSchema(success=20, wrong=-5, looped=-10, errored=-3, no_answer=-2),
        cost_drivers={"api_request": Decimal("1.00")},
    )
    create_configuration_version(db_session, "default-org", cfg, publish_immediately=True)
    register_transaction(db_session, TransactionCreateRequest(id="tx_sim", journey_id="j_sim", industry="chatbot", transaction_type="order_query", channel="web", team="ops"))
    for idx in range(2):
        ingest_event(db_session, EventIngestRequest(transaction_id="tx_sim", idempotency_key=f"k_sim_{idx}", event_type="ai_response", usage={"api_request": Decimal("1")}, payload={"query": "same"}))
    evaluate_transaction(db_session, "tx_sim")

    sim = run_what_if_simulation(db_session, SimulationRequest(loop_reduction_pct=50.0, monthly_transaction_volume=100))
    assert sim["delta"]["actual_realized_savings"] is None
    assert sim["delta"]["actual_realized_savings_label"] == "Not measured — simulation only."
    assert sim["delta"]["savings_classification"] == "projected_scenario_estimate_not_actual"
    assert sim["delta"]["projected_monthly_lift"] > 0
