"""Integration tests for POST /api/v1/webhooks/website."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Lead, WebhookEvent


def test_valid_website_webhook_creates_lead(
    client: TestClient, db_session: Session
) -> None:
    """Valid website contact payload creates Lead and stores budget/timeline metadata."""
    payload = {
        "event_id": "web_evt_001",
        "name": "Rahul Sharma",
        "email": "rahul@example.com",
        "phone": "+919876543210",
        "company": "ABC Technologies",
        "message": "We are looking for an AI automation solution for our organization.",
        "budget": 200000,
        "timeline": "Within 30 days",
        "timestamp": "2026-12-17T10:30:00Z",
    }

    response = client.post("/api/v1/webhooks/website", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["source"] == "website"
    assert body["data"]["is_new_lead"] is True
    assert body["data"]["is_duplicate_event"] is False

    lead = db_session.get(Lead, body["data"]["lead_id"])
    assert lead is not None
    assert lead.company == "ABC Technologies"
    assert lead.primary_source == "website"

    event = db_session.execute(
        select(WebhookEvent).where(WebhookEvent.external_event_id == "web_evt_001")
    ).scalar_one()
    assert event.source_metadata == {"budget": 200000, "timeline": "Within 30 days"}


def test_website_webhook_without_optional_contact_details(
    client: TestClient, db_session: Session
) -> None:
    """Website enquiry with only event_id and message succeeds without inventing fields."""
    response = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_evt_minimal",
            "message": "Please reach out regarding enterprise automation.",
        },
    )

    assert response.status_code == 201
    lead_id = response.json()["data"]["lead_id"]
    lead = db_session.get(Lead, lead_id)
    assert lead is not None
    assert lead.name is None
    assert lead.email is None
    assert lead.phone is None
    assert lead.company is None


def test_website_validation_errors(client: TestClient) -> None:
    """Invalid email, invalid phone, negative budget, and missing message return HTTP 422."""
    invalid_email = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_bad_email",
            "email": "invalid-email",
            "message": "Hello",
        },
    )
    assert invalid_email.status_code == 422

    invalid_phone = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_bad_phone",
            "phone": "abc-123",
            "message": "Hello",
        },
    )
    assert invalid_phone.status_code == 422

    short_phone = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_short_phone",
            "phone": "12345",
            "message": "Hello",
        },
    )
    assert short_phone.status_code == 422

    negative_budget = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_neg_budget",
            "budget": -100,
            "message": "Hello",
        },
    )
    assert negative_budget.status_code == 422

    missing_message = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_no_msg",
            "name": "Priya",
        },
    )
    assert missing_message.status_code == 422
