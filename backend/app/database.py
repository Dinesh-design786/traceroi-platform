"""Database configuration and SQLAlchemy ORM models for TraceROI."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    text,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./traceroi.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ConfigurationVersionModel(Base):
    """Immutable versioned industry policy configuration."""

    __tablename__ = "configuration_versions"
    __table_args__ = (
        UniqueConstraint("organization_id", "industry", "version", name="uq_org_industry_version"),
    )

    id = Column(String(64), primary_key=True)
    organization_id = Column(String(64), nullable=False, default="default-org", index=True)
    industry = Column(String(64), nullable=False, index=True)
    version = Column(String(32), nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    status = Column(String(24), nullable=False, default="draft")  # draft | published | archived
    is_active = Column(Boolean, nullable=False, default=False, index=True)
    config_json = Column(Text, nullable=False)
    effective_from = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    published_at = Column(DateTime(timezone=True), nullable=True)


class TransactionModel(Base):
    """Tracked business transaction across any industry or channel."""

    __tablename__ = "transactions"

    id = Column(String(128), primary_key=True)
    organization_id = Column(String(64), nullable=False, default="default-org", index=True)
    journey_id = Column(String(128), nullable=False, index=True)
    industry = Column(String(64), nullable=False, index=True)
    transaction_type = Column(String(64), nullable=False, index=True)
    channel = Column(String(64), nullable=False, index=True)
    team = Column(String(64), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="ingested")
    metadata_json = Column(Text, nullable=False, default="{}")
    started_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    events = relationship(
        "TransactionEventModel",
        back_populates="transaction",
        cascade="all, delete-orphan",
        order_by="TransactionEventModel.timestamp",
    )
    cost_records = relationship(
        "CostRecordModel",
        back_populates="transaction",
        cascade="all, delete-orphan",
    )
    evaluations = relationship(
        "ROIEvaluationModel",
        back_populates="transaction",
        cascade="all, delete-orphan",
        order_by="ROIEvaluationModel.evaluated_at",
    )


class TransactionEventModel(Base):
    """Normalized operational event linked to a transaction with idempotency."""

    __tablename__ = "transaction_events"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_org_idempotency_key"),
    )

    id = Column(String(128), primary_key=True)
    organization_id = Column(String(64), nullable=False, default="default-org", index=True)
    transaction_id = Column(String(128), ForeignKey("transactions.id"), nullable=False, index=True)
    idempotency_key = Column(String(128), nullable=False)
    event_type = Column(String(64), nullable=False)
    source = Column(String(64), nullable=False, default="api")
    actor_type = Column(String(32), nullable=False, default="system")  # system | ai | human | customer
    usage_json = Column(Text, nullable=False, default="{}")
    payload_json = Column(Text, nullable=False, default="{}")
    timestamp = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    transaction = relationship("TransactionModel", back_populates="events")


class CostRecordModel(Base):
    """Explainable cost ledger entry with provenance and unit rate."""

    __tablename__ = "cost_records"

    id = Column(String(128), primary_key=True)
    evaluation_id = Column(String(128), nullable=False, index=True)
    transaction_id = Column(String(128), ForeignKey("transactions.id"), nullable=False, index=True)
    event_id = Column(String(128), nullable=True)
    driver = Column(String(64), nullable=False)
    category = Column(String(32), nullable=False)  # infrastructure | labour | other
    cost_basis = Column(String(24), nullable=False, default="measured")  # measured | allocated | estimated
    quantity = Column(Numeric(18, 6), nullable=False)
    unit_rate = Column(Numeric(18, 8), nullable=False)
    amount = Column(Numeric(18, 6), nullable=False)
    currency = Column(String(8), nullable=False, default="USD")
    provenance = Column(String(256), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    transaction = relationship("TransactionModel", back_populates="cost_records")


class ROIEvaluationModel(Base):
    """Append-only immutable evaluation record for a transaction."""

    __tablename__ = "roi_evaluations"

    id = Column(String(128), primary_key=True)
    transaction_id = Column(String(128), ForeignKey("transactions.id"), nullable=False, index=True)
    organization_id = Column(String(64), nullable=False, default="default-org", index=True)
    config_version_id = Column(String(64), ForeignKey("configuration_versions.id"), nullable=False)
    policy_version = Column(String(32), nullable=False)
    outcome = Column(String(32), nullable=False, index=True)
    classification_method = Column(String(32), nullable=False, default="rules")
    confidence = Column(Numeric(5, 4), nullable=False, default=1.0)
    needs_review = Column(Boolean, nullable=False, default=False, index=True)
    reviewed_by = Column(String(64), nullable=True)
    evidence_json = Column(Text, nullable=False, default="{}")
    infrastructure_cost = Column(Numeric(18, 6), nullable=False)
    labour_cost = Column(Numeric(18, 6), nullable=False)
    other_cost = Column(Numeric(18, 6), nullable=False, default=0)
    measured_cost = Column(Numeric(18, 6), nullable=False, default=0)
    allocated_cost = Column(Numeric(18, 6), nullable=False, default=0)
    estimated_cost = Column(Numeric(18, 6), nullable=False, default=0)
    total_cost = Column(Numeric(18, 6), nullable=False)
    business_value = Column(Numeric(18, 6), nullable=False)
    net_return = Column(Numeric(18, 6), nullable=False)
    roi_pct = Column(Numeric(18, 4), nullable=True)  # NULL when total_cost == 0 (undefined ROI)
    currency = Column(String(8), nullable=False, default="USD")
    is_latest = Column(Boolean, nullable=False, default=True, index=True)
    evaluated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    transaction = relationship("TransactionModel", back_populates="evaluations")


def init_db() -> None:
    """Create all database tables and apply safe column migrations for existing SQLite DBs."""
    Base.metadata.create_all(bind=engine)
    if DATABASE_URL.startswith("sqlite"):
        with engine.begin() as conn:
            cost_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(cost_records)")).fetchall()
            }
            if "cost_basis" not in cost_cols:
                conn.execute(
                    text("ALTER TABLE cost_records ADD COLUMN cost_basis VARCHAR(24) NOT NULL DEFAULT 'measured'")
                )

            eval_cols = {
                row[1] for row in conn.execute(text("PRAGMA table_info(roi_evaluations)")).fetchall()
            }
            for col in ("measured_cost", "allocated_cost", "estimated_cost"):
                if col not in eval_cols:
                    conn.execute(
                        text(f"ALTER TABLE roi_evaluations ADD COLUMN {col} NUMERIC(18, 6) NOT NULL DEFAULT 0")
                    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
