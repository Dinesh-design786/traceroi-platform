"""Deterministic tests for TraceROI Financial Calculation Contract, idempotency, and multi-industry evaluation."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config_engine import create_configuration_version
from app.core.roi_engine import calculate_aggregate_roi, calculate_transaction_roi
from app.database import Base
from app.schemas import (
    EventIngestRequest,
    IndustryConfigSchema,
    OutcomeValuesSchema,
    TransactionCreateRequest,
)
from app.services.evaluator import evaluate_transaction, ingest_event, register_transaction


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
    """PRD Page 2: Zero cost yields undefined ROI (None) rather than dividing by zero."""
    res = calculate_transaction_roi(business_value=Decimal("20"), total_cost=Decimal("0"))
    assert res.net_return == Decimal("20.000000")
    assert res.roi_pct is None


def test_aggregate_roi_uses_summed_net_over_summed_cost():
    """PRD Page 2: Aggregate ROI uses summed net return divided by summed cost, not average of percentages."""
    # Tx1: net +9, cost 1 (900% ROI); Tx2: net -12, cost 2 (-600% ROI)
    # Average of percentages would be +150%, true aggregate ROI = (-3 / 3) * 100 = -100%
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
        payload={"outcome_hint": "resolved"},
    )
    _, dedup1 = ingest_event(db_session, ev_req)
    _, dedup2 = ingest_event(db_session, ev_req)

    assert dedup1 is False
    assert dedup2 is True

    eval_res = evaluate_transaction(db_session, "tx_dup_1")
    assert Decimal(str(eval_res.total_cost)) == Decimal("1.000000")
    assert eval_res.outcome == "success"


def test_multi_industry_evaluation_and_all_five_outcomes(db_session):
    """Same core engine evaluates chatbot and insurance policies across all 5 outcome classes."""
    chat_cfg = IndustryConfigSchema(
        industry="chatbot",
        version="1.0.0",
        currency="USD",
        transaction_types=["customer_support"],
        outcome_values=OutcomeValuesSchema(success=20, wrong=-5, looped=-10, errored=-3, no_answer=-2),
        cost_drivers={"api_request": Decimal("1.00")},
    )
    ins_cfg = IndustryConfigSchema(
        industry="insurance",
        version="2.0.0",
        currency="USD",
        transaction_types=["claim_adjudication"],
        outcome_values=OutcomeValuesSchema(success=65, wrong=-45, looped=-25, errored=-15, no_answer=-10),
        cost_drivers={"adjuster_hour": Decimal("40.00")},
    )
    create_configuration_version(db_session, "default-org", chat_cfg, publish_immediately=True)
    create_configuration_version(db_session, "default-org", ins_cfg, publish_immediately=True)

    cases = [
        ("tx_s", "chatbot", "customer_support", "ai_response", {"outcome_hint": "resolved"}),
        ("tx_w", "insurance", "claim_adjudication", "decision", {"outcome_hint": "wrong_outcome"}),
        ("tx_e", "chatbot", "customer_support", "error", {"error": "timeout"}),
        ("tx_n", "chatbot", "customer_support", "user_message", {"outcome_hint": "no_answer"}),
    ]
    expected = {"tx_s": "success", "tx_w": "wrong", "tx_e": "errored", "tx_n": "no_answer"}

    for tid, ind, ttype, etype, payload in cases:
        register_transaction(
            db_session,
            TransactionCreateRequest(
                id=tid,
                journey_id=f"j_{tid}",
                industry=ind,
                transaction_type=ttype,
                channel="api",
                team="ops",
            ),
        )
        ingest_event(
            db_session,
            EventIngestRequest(
                transaction_id=tid,
                idempotency_key=f"k_{tid}",
                event_type=etype,
                usage={"api_request": Decimal("1")} if ind == "chatbot" else {"adjuster_hour": Decimal("0.5")},
                payload=payload,
            ),
        )
        res = evaluate_transaction(db_session, tid)
        assert res.outcome == expected[tid]

    # Test looped outcome via repeated query threshold
    register_transaction(
        db_session,
        TransactionCreateRequest(
            id="tx_l",
            journey_id="j_tx_l",
            industry="chatbot",
            transaction_type="customer_support",
            channel="api",
            team="ops",
        ),
    )
    for idx in range(3):
        ingest_event(
            db_session,
            EventIngestRequest(
                transaction_id="tx_l",
                idempotency_key=f"k_loop_{idx}",
                event_type="ai_response",
                usage={"api_request": Decimal("1")},
                payload={"query": "repeat question"},
            ),
        )
    loop_res = evaluate_transaction(db_session, "tx_l")
    assert loop_res.outcome == "looped"
    assert Decimal(str(loop_res.business_value)) == Decimal("-10.000000")
    assert Decimal(str(loop_res.total_cost)) == Decimal("3.000000")
    assert Decimal(str(loop_res.net_return)) == Decimal("-13.000000")
