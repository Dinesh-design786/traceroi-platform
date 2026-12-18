"""Load industry configurations and synthetic multi-industry demo transactions using raw evidence."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

from sqlalchemy.orm import Session

from app.core.config_engine import create_configuration_version, list_configurations
from app.database import TransactionModel
from app.schemas import EventIngestRequest, IndustryConfigSchema, TransactionCreateRequest
from app.services.evaluator import evaluate_transaction, ingest_event, register_transaction

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configurations"


def ensure_default_configurations(db: Session, organization_id: str = "default-org") -> int:
    """Load and publish all JSON configurations from /configurations if not already present."""
    existing = list_configurations(db, organization_id=organization_id)
    existing_keys = {(c.industry, c.version) for c in existing}
    loaded = 0

    if not CONFIGS_DIR.exists():
        return 0

    for path in sorted(CONFIGS_DIR.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        cfg = IndustryConfigSchema.model_validate(raw)
        if (cfg.industry, cfg.version) not in existing_keys:
            create_configuration_version(db, organization_id, cfg, publish_immediately=True)
            loaded += 1
    return loaded


def seed_demo_transactions(db: Session, organization_id: str = "default-org") -> Dict[str, int]:
    """Seed realistic synthetic transactions across chatbot, ecommerce, insurance, and healthcare."""
    ensure_default_configurations(db, organization_id)

    now = datetime.now(timezone.utc)
    demo_cases: List[dict] = [
        # 1. Chatbot - Success (raw HTTP 200 + resolved=True)
        {
            "tx": TransactionCreateRequest(
                id="tx_chat_001",
                organization_id=organization_id,
                journey_id="jrn_order_help_101",
                industry="chatbot",
                transaction_type="order_query",
                channel="web_chat",
                team="support_ai",
                started_at=now - timedelta(days=2, hours=3),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_chat_001",
                    idempotency_key="demo_chat_001_e1",
                    event_type="user_message",
                    actor_type="customer",
                    payload={"query": "Where is my order #4821?"},
                    timestamp=now - timedelta(days=2, hours=3),
                ),
                EventIngestRequest(
                    transaction_id="tx_chat_001",
                    idempotency_key="demo_chat_001_e2",
                    event_type="ai_response",
                    actor_type="ai",
                    usage={"input_token": 650, "output_token": 180, "api_request": 1},
                    payload={"http_status": 200, "resolved": True, "answer": "Order #4821 is out for delivery."},
                    timestamp=now - timedelta(days=2, hours=3, minutes=-1),
                ),
            ],
        },
        # 2. Chatbot - Looped (raw repeated identical queries + human escalation)
        {
            "tx": TransactionCreateRequest(
                id="tx_chat_002",
                organization_id=organization_id,
                journey_id="jrn_refund_loop_102",
                industry="chatbot",
                transaction_type="refund_request",
                channel="web_chat",
                team="support_ai",
                started_at=now - timedelta(days=2, hours=1),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_chat_002",
                    idempotency_key="demo_chat_002_e1",
                    event_type="user_message",
                    actor_type="customer",
                    payload={"query": "Cancel my subscription and refund"},
                    timestamp=now - timedelta(days=2, hours=1),
                ),
                EventIngestRequest(
                    transaction_id="tx_chat_002",
                    idempotency_key="demo_chat_002_e2",
                    event_type="ai_response",
                    actor_type="ai",
                    usage={"input_token": 1400, "output_token": 420, "api_request": 3},
                    payload={"query": "Cancel my subscription and refund", "http_status": 200},
                    timestamp=now - timedelta(days=2, hours=1, minutes=-1),
                ),
                EventIngestRequest(
                    transaction_id="tx_chat_002",
                    idempotency_key="demo_chat_002_e3",
                    event_type="ai_response",
                    actor_type="ai",
                    usage={"input_token": 1800, "output_token": 450, "api_request": 3},
                    payload={"query": "Cancel my subscription and refund", "http_status": 200},
                    timestamp=now - timedelta(days=2, hours=1, minutes=-2),
                ),
                EventIngestRequest(
                    transaction_id="tx_chat_002",
                    idempotency_key="demo_chat_002_e4",
                    event_type="human_escalation",
                    actor_type="human",
                    usage={"human_hour": 0.15},
                    payload={"reason": "Customer stuck in loop", "is_estimated": True},
                    timestamp=now - timedelta(days=2, hours=1, minutes=-5),
                ),
            ],
        },
        # 3. Chatbot - Wrong outcome (raw QA failure / correction requested)
        {
            "tx": TransactionCreateRequest(
                id="tx_chat_003",
                organization_id=organization_id,
                journey_id="jrn_policy_qa_103",
                industry="chatbot",
                transaction_type="customer_support",
                channel="mobile_chat",
                team="support_ai",
                started_at=now - timedelta(days=1, hours=6),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_chat_003",
                    idempotency_key="demo_chat_003_e1",
                    event_type="ai_response",
                    actor_type="ai",
                    usage={"input_token": 900, "output_token": 300, "api_request": 2},
                    payload={
                        "http_status": 200,
                        "qa_passed": False,
                        "correction_requested": True,
                        "note": "Gave outdated return window",
                    },
                    timestamp=now - timedelta(days=1, hours=6),
                ),
            ],
        },
        # 4. Chatbot - Errored (raw HTTP 504 timeout)
        {
            "tx": TransactionCreateRequest(
                id="tx_chat_004",
                organization_id=organization_id,
                journey_id="jrn_checkout_help_104",
                industry="chatbot",
                transaction_type="order_query",
                channel="web_chat",
                team="platform_ops",
                started_at=now - timedelta(days=1, hours=4),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_chat_004",
                    idempotency_key="demo_chat_004_e1",
                    event_type="error",
                    actor_type="system",
                    usage={"api_request": 4, "compute_second": 12},
                    payload={"http_status": 504, "error": "Upstream order API 504 timeout"},
                    timestamp=now - timedelta(days=1, hours=4),
                ),
            ],
        },
        # 5. Chatbot - No Answer (raw customer message + abandoned=True, no response event)
        {
            "tx": TransactionCreateRequest(
                id="tx_chat_005",
                organization_id=organization_id,
                journey_id="jrn_billing_105",
                industry="chatbot",
                transaction_type="customer_support",
                channel="whatsapp",
                team="support_ai",
                started_at=now - timedelta(days=1, hours=2),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_chat_005",
                    idempotency_key="demo_chat_005_e1",
                    event_type="user_message",
                    actor_type="customer",
                    usage={"api_request": 1},
                    payload={"query": "Can I split payment across two cards?", "abandoned": True},
                    timestamp=now - timedelta(days=1, hours=2),
                ),
            ],
        },
        # 6. E-commerce - Add-to-cart Success
        {
            "tx": TransactionCreateRequest(
                id="tx_ecom_001",
                organization_id=organization_id,
                journey_id="jrn_shop_201",
                industry="ecommerce",
                transaction_type="add_to_cart",
                channel="web_store",
                team="growth_eng",
                started_at=now - timedelta(days=1, hours=1),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_ecom_001",
                    idempotency_key="demo_ecom_001_e1",
                    event_type="fulfillment",
                    actor_type="system",
                    usage={"api_request": 3, "compute_second": 4},
                    payload={"http_status": 200, "completed": True, "sku": "SKU-991"},
                    timestamp=now - timedelta(days=1, hours=1),
                ),
            ],
        },
        # 7. E-commerce - Checkout Errored
        {
            "tx": TransactionCreateRequest(
                id="tx_ecom_002",
                organization_id=organization_id,
                journey_id="jrn_shop_202",
                industry="ecommerce",
                transaction_type="checkout",
                channel="mobile_app",
                team="payments_team",
                started_at=now - timedelta(hours=18),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_ecom_002",
                    idempotency_key="demo_ecom_002_e1",
                    event_type="error",
                    actor_type="system",
                    usage={"api_request": 5, "compute_second": 8},
                    payload={"http_status": 502, "error": "Payment gateway timeout"},
                    timestamp=now - timedelta(hours=18),
                ),
            ],
        },
        # 8. Insurance - Claim Adjudication Success
        {
            "tx": TransactionCreateRequest(
                id="tx_ins_001",
                organization_id=organization_id,
                journey_id="jrn_claim_301",
                industry="insurance",
                transaction_type="claim_adjudication",
                channel="claims_portal",
                team="claims_ops",
                started_at=now - timedelta(hours=12),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_ins_001",
                    idempotency_key="demo_ins_001_e1",
                    event_type="decision",
                    actor_type="human",
                    usage={"adjuster_hour": 0.4, "api_request": 4},
                    payload={"approved": True, "claim_id": "CLM-7741"},
                    timestamp=now - timedelta(hours=12),
                ),
            ],
        },
        # 9. Insurance - Misrouted / Wrong Claim (raw expected_department != actual_department)
        {
            "tx": TransactionCreateRequest(
                id="tx_ins_002",
                organization_id=organization_id,
                journey_id="jrn_claim_302",
                industry="insurance",
                transaction_type="claim_triage",
                channel="voice_intake",
                team="claims_ops",
                started_at=now - timedelta(hours=8),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_ins_002",
                    idempotency_key="demo_ins_002_e1",
                    event_type="decision",
                    actor_type="ai",
                    usage={"input_token": 2200, "output_token": 500, "adjuster_hour": 0.25},
                    payload={
                        "misrouted": True,
                        "expected_department": "auto_claims",
                        "actual_department": "property_claims",
                    },
                    timestamp=now - timedelta(hours=8),
                ),
            ],
        },
        # 10. Healthcare - Appointment Scheduling Success
        {
            "tx": TransactionCreateRequest(
                id="tx_med_001",
                organization_id=organization_id,
                journey_id="jrn_patient_401",
                industry="healthcare",
                transaction_type="appointment_scheduling",
                channel="patient_portal",
                team="care_coordination",
                started_at=now - timedelta(hours=4),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_med_001",
                    idempotency_key="demo_med_001_e1",
                    event_type="fulfillment",
                    actor_type="human",
                    usage={"clinician_hour": 0.1, "api_request": 2},
                    payload={"completed": True, "department": "Cardiology"},
                    timestamp=now - timedelta(hours=4),
                ),
            ],
        },
        # 11. Healthcare - Prior Authorization Errored (raw timeout > 90s)
        {
            "tx": TransactionCreateRequest(
                id="tx_med_002",
                organization_id=organization_id,
                journey_id="jrn_patient_402",
                industry="healthcare",
                transaction_type="prior_authorization",
                channel="ehr_gateway",
                team="care_coordination",
                started_at=now - timedelta(hours=2),
            ),
            "events": [
                EventIngestRequest(
                    transaction_id="tx_med_002",
                    idempotency_key="demo_med_002_e1",
                    event_type="api_call",
                    actor_type="system",
                    usage={"api_request": 6, "clinician_hour": 0.05},
                    payload={"duration_seconds": 145, "http_status": 504},
                    timestamp=now - timedelta(hours=2),
                ),
            ],
        },
    ]

    created_txs = 0
    evaluated_txs = 0
    for item in demo_cases:
        existing = db.query(TransactionModel).filter(TransactionModel.id == item["tx"].id).first()
        if existing is not None:
            continue
        tx, created = register_transaction(db, item["tx"])
        if created:
            created_txs += 1
        for ev in item["events"]:
            ingest_event(db, ev)
        evaluate_transaction(db, tx.id)
        evaluated_txs += 1

    return {"transactions_created": created_txs, "transactions_evaluated": evaluated_txs}
