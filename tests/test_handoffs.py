"""Tests for HandoffService deduplication, review queue API, and resolution."""

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Activity, HumanHandoff, Lead
from app.schemas.routing import HandoffReason
from app.services.handoff_service import HandoffService


def test_handoff_deduplication_queue_and_resolution(
    client: TestClient, db_session: Session
) -> None:
    """Identical active handoffs deduplicate; review queue lists and resolves cleanly."""
    lead = Lead(
        name="Meera Iyer",
        email="meera@example.com",
        normalized_email="meera@example.com",
        primary_source="instagram",
        status="handed_over",
    )
    db_session.add(lead)
    db_session.commit()

    h1, created1 = HandoffService.create_or_get_active_handoff(
        db_session,
        lead_id=lead.id,
        reason=HandoffReason.COMPLAINT,
        context_snapshot={"numerical_score": 65},
    )
    assert created1 is True

    h2, created2 = HandoffService.create_or_get_active_handoff(
        db_session,
        lead_id=lead.id,
        reason=HandoffReason.COMPLAINT,
        context_snapshot={"numerical_score": 65},
    )
    assert created2 is False
    assert h2.id == h1.id
    db_session.commit()

    assert db_session.execute(select(func.count(HumanHandoff.id))).scalar_one() == 1

    queue = client.get("/api/v1/review-queue?status=pending&reason=complaint")
    assert queue.status_code == 200
    assert queue.json()["pagination"]["total"] == 1
    assert queue.json()["items"][0]["id"] == h1.id

    resolve_resp = client.post(
        f"/api/v1/review-queue/{h1.id}/resolve",
        json={
            "reviewer_id": "ae_manager_01",
            "resolution_reason": "Addressed customer concern and scheduled manual call.",
            "target_status": "closed",
        },
    )
    assert resolve_resp.status_code == 200
    resolved = resolve_resp.json()
    assert resolved["status"] == "resolved"
    assert resolved["resolved_by"] == "ae_manager_01"
    assert resolved["resolved_at"] is not None

    db_session.expire_all()
    assert db_session.get(Lead, lead.id).status == "closed"
    activities = db_session.execute(
        select(Activity.event_type).where(Activity.lead_id == lead.id)
    ).scalars().all()
    assert "handoff.resolved" in activities

    # Re-resolving returns 409; resolving nonexistent returns 404.
    assert (
        client.post(
            f"/api/v1/review-queue/{h1.id}/resolve",
            json={"reviewer_id": "ae_1", "resolution_reason": "Duplicate"},
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/v1/review-queue/999999/resolve",
            json={"reviewer_id": "ae_1", "resolution_reason": "Missing"},
        ).status_code
        == 404
    )
