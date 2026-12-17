"""Tests for deterministic lead status lifecycle transitions and enforcement."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.database.models import Activity, Lead
from app.services.status_manager import LeadStatus, StatusManager


def test_valid_status_lifecycle_and_audit_activities(db_session: Session) -> None:
    """Valid transitions update lead status and record lead.status_changed activities."""
    lead = Lead(primary_source="website", status=LeadStatus.NEW.value)
    db_session.add(lead)
    db_session.flush()

    StatusManager.transition(db_session, lead, LeadStatus.QUALIFYING, reason="start")
    StatusManager.transition(db_session, lead, LeadStatus.SCORED, reason="scored")
    StatusManager.transition(
        db_session, lead, LeadStatus.FOLLOW_UP_SENT, reason="simulated_invite"
    )
    StatusManager.transition(db_session, lead, LeadStatus.CLOSED, reason="won")
    db_session.commit()

    assert lead.status == "closed"
    events = db_session.execute(
        select(Activity).where(
            Activity.lead_id == lead.id, Activity.event_type == "lead.status_changed"
        )
    ).scalars().all()
    assert len(events) == 4


def test_invalid_transitions_and_opt_out_protection(db_session: Session) -> None:
    """Invalid lifecycle transitions and unauthorized opt-out/closed reactivations raise 409."""
    lead = Lead(primary_source="instagram", status=LeadStatus.NEW.value)
    db_session.add(lead)
    db_session.flush()

    with pytest.raises(ConflictError):
        StatusManager.transition(
            db_session, lead, LeadStatus.FOLLOW_UP_SENT, reason="skip_steps"
        )

    StatusManager.transition(db_session, lead, LeadStatus.OPTED_OUT, reason="opt_out")
    db_session.commit()

    with pytest.raises(ConflictError):
        StatusManager.transition(
            db_session, lead, LeadStatus.QUALIFYING, reason="unauthorized_resume"
        )

    # Authorized resubscribe works explicitly.
    assert StatusManager.transition(
        db_session,
        lead,
        LeadStatus.QUALIFYING,
        reason="explicit_resubscribe",
        authorized_resubscribe=True,
    )

    # Closed lead cannot reopen without authorized_reopen=True.
    StatusManager.transition(db_session, lead, LeadStatus.HANDED_OVER, reason="review")
    StatusManager.transition(db_session, lead, LeadStatus.CLOSED, reason="resolved")
    with pytest.raises(ConflictError):
        StatusManager.transition(
            db_session, lead, LeadStatus.QUALIFYING, reason="unauthorized_reopen"
        )
    assert StatusManager.transition(
        db_session,
        lead,
        LeadStatus.QUALIFYING,
        reason="authorized_reopen",
        authorized_reopen=True,
    )
