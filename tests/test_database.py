"""Tests for database connectivity, ORM models, constraints, and migrations."""

from datetime import UTC
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import (
    Activity,
    FailedEvent,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
    WebhookEvent,
)
from app.database.session import check_database_connection


def test_database_connection_and_sqlite_foreign_keys(
    test_engine: Engine, db_session: Session
) -> None:
    """Database readiness helper succeeds and SQLite foreign_keys pragma is enabled."""
    assert check_database_connection(test_engine) is True
    fk_enabled = db_session.execute(text("PRAGMA foreign_keys")).scalar_one()
    assert fk_enabled == 1


def test_model_creation_and_relationships(db_session: Session) -> None:
    """All eight foundational models persist cleanly with relationships and UTC timestamps."""
    lead = Lead(
        name="Aarav Mehta",
        email="Aarav@Example.com",
        normalized_email="aarav@example.com",
        phone="+91-9876543210",
        normalized_phone="+919876543210",
        company="Acme Logistics",
        primary_source="instagram",
        status="new",
        owner="sales-team",
    )
    db_session.add(lead)
    db_session.flush()

    qualification = Qualification(
        lead_id=lead.id,
        need="Automated enterprise CRM onboarding",
        budget_amount=Decimal("25000.00"),
        currency="USD",
        timeline="Q2 2027",
        decision_maker=True,
        location="Bengaluru",
        purchase_intent="high",
        missing_fields=["company_size"],
        extracted_fields={"industry": "logistics"},
        evidence={"need": "We need automated enterprise CRM onboarding by Q2."},
        extraction_confidence=0.92,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    score = LeadScore(
        lead_id=lead.id,
        numerical_score=88,
        category="hot",
        reason="Strong budget, clear timeline, and decision maker confirmed.",
        confidence=0.9,
        signals={"budget": True, "timeline": True},
        rubric_version="v1",
    )
    activity = Activity(
        lead_id=lead.id,
        event_type="lead_created",
        description="Lead created from inbound webhook.",
        event_metadata={"source": "instagram", "channel_id": "ig-101"},
    )
    webhook_event = WebhookEvent(
        source="instagram",
        external_event_id="evt-001",
        payload_hash="a" * 64,
        processing_status="processed",
        lead_id=lead.id,
        attempt_count=1,
    )
    outbound = OutboundMessage(
        lead_id=lead.id,
        action_key="lead-1-initial-followup",
        channel="email",
        message_type="initial_followup",
        message_body="Thanks for reaching out to LeadFlow AI.",
        delivery_status="pending",
        attempt_count=0,
    )
    handoff = HumanHandoff(
        lead_id=lead.id,
        reason="Enterprise pricing request requires AE approval.",
        status="pending",
        assigned_to="senior-ae",
    )
    failed_event = FailedEvent(
        event_type="webhook_ingestion",
        event_reference="evt-failed-001",
        error_type="TimeoutError",
        error_message="Upstream webhook verification timed out.",
        retry_count=1,
        status="open",
    )

    db_session.add_all(
        [qualification, score, activity, webhook_event, outbound, handoff, failed_event]
    )
    db_session.commit()
    db_session.refresh(lead)

    assert lead.id is not None
    assert lead.created_at.tzinfo == UTC
    assert lead.updated_at.tzinfo == UTC
    assert len(lead.qualifications) == 1
    assert lead.qualifications[0].budget_amount == Decimal("25000.00")
    assert lead.qualifications[0].missing_fields == ["company_size"]
    assert len(lead.scores) == 1
    assert lead.scores[0].category == "hot"
    assert len(lead.activities) == 1
    assert lead.activities[0].event_metadata == {"source": "instagram", "channel_id": "ig-101"}
    assert len(lead.webhook_events) == 1
    assert len(lead.outbound_messages) == 1
    assert len(lead.human_handoffs) == 1
    assert failed_event.id is not None


def test_foreign_key_enforcement_and_cascade_behavior(db_session: Session) -> None:
    """Invalid foreign keys fail and lead deletion cascades / sets null appropriately."""
    orphan_qualification = Qualification(
        lead_id=999999,
        need="Invalid lead reference",
    )
    db_session.add(orphan_qualification)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    lead = Lead(primary_source="website_form", status="new")
    db_session.add(lead)
    db_session.flush()

    activity = Activity(
        lead_id=lead.id,
        event_type="lead_captured",
        description="Captured from website form.",
        event_metadata={},
    )
    webhook = WebhookEvent(
        source="website_form",
        external_event_id="web-evt-1",
        payload_hash="b" * 64,
        lead_id=lead.id,
    )
    db_session.add_all([activity, webhook])
    db_session.commit()

    webhook_id = webhook.id
    activity_id = activity.id

    db_session.delete(lead)
    db_session.commit()
    db_session.expire_all()

    assert db_session.get(Activity, activity_id) is None
    persisted_webhook = db_session.get(WebhookEvent, webhook_id)
    assert persisted_webhook is not None
    assert persisted_webhook.lead_id is None


def test_unique_webhook_event_constraint(db_session: Session) -> None:
    """Duplicate (source, external_event_id) raises IntegrityError while cross-source succeeds."""
    first = WebhookEvent(
        source="instagram",
        external_event_id="shared-evt-1",
        payload_hash="c" * 64,
    )
    db_session.add(first)
    db_session.commit()

    duplicate = WebhookEvent(
        source="instagram",
        external_event_id="shared-evt-1",
        payload_hash="d" * 64,
    )
    db_session.add(duplicate)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    different_source = WebhookEvent(
        source="website_form",
        external_event_id="shared-evt-1",
        payload_hash="e" * 64,
    )
    db_session.add(different_source)
    db_session.commit()
    assert different_source.id is not None


def test_unique_outbound_action_key_constraint(db_session: Session) -> None:
    """Duplicate OutboundMessage.action_key raises IntegrityError."""
    lead = Lead(primary_source="instagram")
    db_session.add(lead)
    db_session.flush()

    first_msg = OutboundMessage(
        lead_id=lead.id,
        action_key="idempotent-action-001",
        channel="email",
        message_type="followup",
        message_body="Hello from LeadFlow AI.",
    )
    db_session.add(first_msg)
    db_session.commit()

    duplicate_msg = OutboundMessage(
        lead_id=lead.id,
        action_key="idempotent-action-001",
        channel="email",
        message_type="followup",
        message_body="Duplicate delivery attempt.",
    )
    db_session.add(duplicate_msg)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_creates_fresh_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Alembic upgrade head builds all tables in a fresh database without manual SQL."""
    fresh_db = tmp_path / "fresh_alembic.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{fresh_db.as_posix()}")
    get_settings.cache_clear()

    try:
        alembic_cfg = Config("alembic.ini")
        command.upgrade(alembic_cfg, "head")

        from app.database.session import create_db_engine

        fresh_engine = create_db_engine(f"sqlite:///{fresh_db.as_posix()}")
        try:
            table_names = set(inspect(fresh_engine).get_table_names())
            expected_tables = {
                "alembic_version",
                "leads",
                "qualifications",
                "lead_scores",
                "activities",
                "webhook_events",
                "outbound_messages",
                "human_handoffs",
                "failed_events",
            }
            assert expected_tables.issubset(table_names)
        finally:
            fresh_engine.dispose()
    finally:
        get_settings.cache_clear()
