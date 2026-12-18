"""Configuration Engine: validates, versions, publishes, and resolves industry policies."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.database import ConfigurationVersionModel
from app.schemas import IndustryConfigSchema


class ConfigNotFoundError(Exception):
    """Raised when no published configuration exists for an organization/industry."""


def create_configuration_version(
    db: Session,
    organization_id: str,
    config: IndustryConfigSchema,
    publish_immediately: bool = False,
) -> ConfigurationVersionModel:
    """Create a new configuration version; optionally publish and activate it."""
    existing = (
        db.query(ConfigurationVersionModel)
        .filter(
            ConfigurationVersionModel.organization_id == organization_id,
            ConfigurationVersionModel.industry == config.industry,
            ConfigurationVersionModel.version == config.version,
        )
        .first()
    )
    if existing is not None:
        raise ValueError(
            f"Configuration version {config.industry}@{config.version} already exists for {organization_id}"
        )

    record = ConfigurationVersionModel(
        id=f"cfg_{uuid.uuid4().hex[:12]}",
        organization_id=organization_id,
        industry=config.industry,
        version=config.version,
        currency=config.currency,
        status="draft",
        is_active=False,
        config_json=config.model_dump_json(),
    )
    db.add(record)
    db.flush()

    if publish_immediately:
        return publish_configuration_version(db, record.id)

    db.commit()
    db.refresh(record)
    return record


def publish_configuration_version(db: Session, config_id: str) -> ConfigurationVersionModel:
    """Publish a configuration version as immutable and set it active for its industry."""
    record = db.query(ConfigurationVersionModel).filter(ConfigurationVersionModel.id == config_id).first()
    if record is None:
        raise ConfigNotFoundError(f"Configuration '{config_id}' not found")

    # Deactivate previously active versions for this org + industry (historical records remain immutable)
    (
        db.query(ConfigurationVersionModel)
        .filter(
            ConfigurationVersionModel.organization_id == record.organization_id,
            ConfigurationVersionModel.industry == record.industry,
            ConfigurationVersionModel.is_active.is_(True),
        )
        .update({"is_active": False})
    )

    now = datetime.now(timezone.utc)
    record.status = "published"
    record.is_active = True
    record.published_at = record.published_at or now
    record.effective_from = record.effective_from or now
    db.commit()
    db.refresh(record)
    return record


def get_active_configuration(
    db: Session, organization_id: str, industry: str
) -> tuple[ConfigurationVersionModel, IndustryConfigSchema]:
    """Resolve the active published configuration for an organization and industry."""
    record = (
        db.query(ConfigurationVersionModel)
        .filter(
            ConfigurationVersionModel.organization_id == organization_id,
            ConfigurationVersionModel.industry == industry,
            ConfigurationVersionModel.is_active.is_(True),
            ConfigurationVersionModel.status == "published",
        )
        .order_by(ConfigurationVersionModel.published_at.desc())
        .first()
    )
    if record is None:
        raise ConfigNotFoundError(
            f"No active published configuration found for industry '{industry}' in org '{organization_id}'"
        )
    return record, IndustryConfigSchema.model_validate_json(record.config_json)


def list_configurations(
    db: Session, organization_id: str = "default-org", industry: Optional[str] = None
) -> List[ConfigurationVersionModel]:
    """List configuration versions ordered by newest first."""
    q = db.query(ConfigurationVersionModel).filter(
        ConfigurationVersionModel.organization_id == organization_id
    )
    if industry:
        q = q.filter(ConfigurationVersionModel.industry == industry)
    return q.order_by(ConfigurationVersionModel.industry.asc(), ConfigurationVersionModel.created_at.desc()).all()


def parse_config(record: ConfigurationVersionModel) -> IndustryConfigSchema:
    """Parse stored JSON into a validated IndustryConfigSchema."""
    return IndustryConfigSchema.model_validate_json(record.config_json)
