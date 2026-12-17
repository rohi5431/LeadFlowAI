"""Integration tests for POST /api/v1/webhooks/instagram."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Activity, Lead, WebhookEvent


def test_valid_instagram_webhook_creates_lead(
    client: TestClient, db_session: Session
) -> None:
    """Valid Instagram payload creates Lead, WebhookEvent, and Activity."""
    payload = {
        "event_id": "ig_evt_001",
        "sender_id": "instagram_user_101",
        "username": "rahul_business",
        "name": "Rahul Sharma",
        "email": "Rahul@Example.com",
        "phone": "+91 98765-43210",
        "message": "Hi, I need an AI chatbot for my company.",
        "timestamp": "2026-12-17T10:00:00Z",
    }

    response = client.post("/api/v1/webhooks/instagram", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "Lead successfully captured."
    assert body["data"]["source"] == "instagram"
    assert body["data"]["status"] == "new"
    assert body["data"]["is_new_lead"] is True
    assert body["data"]["is_duplicate_event"] is False

    lead = db_session.get(Lead, body["data"]["lead_id"])
    assert lead is not None
    assert lead.primary_source == "instagram"
    assert lead.normalized_email == "rahul@example.com"
    assert lead.normalized_phone == "+919876543210"

    event = db_session.execute(
        select(WebhookEvent).where(WebhookEvent.external_event_id == "ig_evt_001")
    ).scalar_one()
    assert event.external_contact_id == "instagram_user_101"
    assert event.processing_status == "processed"
    assert event.message_text == "Hi, I need an AI chatbot for my company."
    assert event.source_metadata == {"username": "rahul_business"}

    activities = db_session.execute(
        select(Activity).where(Activity.lead_id == lead.id)
    ).scalars().all()
    assert len(activities) == 1
    assert activities[0].event_type == "lead.created"


def test_instagram_payload_without_email_or_phone(
    client: TestClient, db_session: Session
) -> None:
    """Instagram enquiries without email or phone are accepted and preserve sender_id."""
    payload = {
        "event_id": "ig_evt_002",
        "sender_id": "instagram_user_202",
        "username": "prospect_ig",
        "message": "Can you share pricing details?",
    }

    response = client.post("/api/v1/webhooks/instagram", json=payload)
    assert response.status_code == 201
    lead_id = response.json()["data"]["lead_id"]

    lead = db_session.get(Lead, lead_id)
    assert lead is not None
    assert lead.email is None
    assert lead.phone is None


def test_instagram_validation_errors(client: TestClient) -> None:
    """Missing sender_id, missing message, or invalid email returns HTTP 422."""
    missing_sender = client.post(
        "/api/v1/webhooks/instagram",
        json={"event_id": "ig_bad_1", "message": "Hello"},
    )
    assert missing_sender.status_code == 422

    missing_message = client.post(
        "/api/v1/webhooks/instagram",
        json={"event_id": "ig_bad_2", "sender_id": "ig_u_1", "message": "   "},
    )
    assert missing_message.status_code == 422

    invalid_email = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_bad_3",
            "sender_id": "ig_u_1",
            "email": "not-an-email",
            "message": "Hello",
        },
    )
    assert invalid_email.status_code == 422


def test_repeated_instagram_sender_with_multiple_messages(
    client: TestClient,
) -> None:
    """Multiple Instagram events from the same sender resolve to one lead and keep all messages."""
    first = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_evt_multi_1",
            "sender_id": "ig_repeat_user",
            "username": "repeat_buyer",
            "message": "First DM: interested in automation.",
            "timestamp": "2026-12-17T10:00:00Z",
        },
    )
    assert first.status_code == 201
    lead_id = first.json()["data"]["lead_id"]

    second = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_evt_multi_2",
            "sender_id": "ig_repeat_user",
            "email": "repeat@example.com",
            "message": "Second DM: here is my email.",
            "timestamp": "2026-12-17T10:05:00Z",
        },
    )
    assert second.status_code == 200
    second_data = second.json()["data"]
    assert second_data["lead_id"] == lead_id
    assert second_data["is_new_lead"] is False
    assert second_data["is_duplicate_event"] is False

    messages_resp = client.get(f"/api/v1/leads/{lead_id}/messages")
    assert messages_resp.status_code == 200
    items = messages_resp.json()["items"]
    assert len(items) == 2
    assert [m["external_event_id"] for m in items] == [
        "ig_evt_multi_1",
        "ig_evt_multi_2",
    ]
