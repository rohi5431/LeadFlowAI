"""Tests for cross-channel deduplication, idempotency, rollbacks, and CRM APIs."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Activity, Lead, WebhookEvent
from app.schemas.ingestion import WebsiteWebhookRequest
from app.services.lead_ingestion import ingest_normalized_lead
from app.services.normalization import compute_payload_hash, normalize_website_payload


def test_cross_channel_deduplication_by_email_preserves_primary_source(
    client: TestClient, db_session: Session
) -> None:
    """Same email via Instagram then Website updates one lead and keeps primary_source."""
    ig_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_dedup_1",
            "sender_id": "ig_user_dedup",
            "name": "Rahul Sharma",
            "email": "Rahul@Example.com",
            "message": "Need chatbot on Instagram.",
        },
    )
    assert ig_resp.status_code == 201
    lead_id = ig_resp.json()["data"]["lead_id"]

    web_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_dedup_1",
            "name": "Different Name Should Not Overwrite",
            "email": "rahul@example.com",
            "phone": "+91 98765-43210",
            "company": "ABC Technologies",
            "message": "Following up via website form.",
        },
    )
    assert web_resp.status_code == 200
    assert web_resp.json()["data"]["lead_id"] == lead_id
    assert web_resp.json()["data"]["is_new_lead"] is False

    db_session.expire_all()
    lead = db_session.get(Lead, lead_id)
    assert lead is not None
    assert lead.primary_source == "instagram"
    assert lead.name == "Rahul Sharma"
    assert lead.normalized_phone == "+919876543210"
    assert lead.company == "ABC Technologies"
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 1


def test_cross_channel_deduplication_by_phone(
    client: TestClient, db_session: Session
) -> None:
    """Same normalized phone across different sources resolves to a single CRM lead."""
    web_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_phone_1",
            "phone": "+91 98765-43210",
            "message": "Website inquiry.",
        },
    )
    assert web_resp.status_code == 201
    lead_id = web_resp.json()["data"]["lead_id"]

    ig_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_phone_1",
            "sender_id": "ig_phone_sender",
            "phone": "+919876543210",
            "email": "phone.match@example.com",
            "message": "Instagram inquiry.",
        },
    )
    assert ig_resp.status_code == 200
    assert ig_resp.json()["data"]["lead_id"] == lead_id
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 1


def test_similar_names_and_missing_contacts_do_not_merge_unsafely(
    client: TestClient, db_session: Session
) -> None:
    """Customers sharing only names/companies or missing contact info stay separate."""
    r1 = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_name_1",
            "name": "Ananya Gupta",
            "company": "Acme Corp",
            "message": "First inquiry.",
        },
    )
    r2 = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_name_2",
            "sender_id": "ig_ananya_2",
            "name": "Ananya Gupta",
            "company": "Acme Corp",
            "message": "Second inquiry from different person.",
        },
    )
    r3 = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_anon_3",
            "message": "Anonymous inquiry without contact details.",
        },
    )

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r3.status_code == 201
    ids = {
        r1.json()["data"]["lead_id"],
        r2.json()["data"]["lead_id"],
        r3.json()["data"]["lead_id"],
    }
    assert len(ids) == 3
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 3


def test_identity_conflict_returns_409_and_preserves_audit_record(
    client: TestClient, db_session: Session
) -> None:
    """Incoming email matching Lead A and phone matching Lead B returns 409 Conflict."""
    lead_a_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_conflict_a",
            "name": "Lead A",
            "email": "leada@example.com",
            "message": "Lead A inquiry.",
        },
    )
    lead_b_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_conflict_b",
            "name": "Lead B",
            "phone": "+919999888877",
            "message": "Lead B inquiry.",
        },
    )
    lead_a_id = lead_a_resp.json()["data"]["lead_id"]
    lead_b_id = lead_b_resp.json()["data"]["lead_id"]
    assert lead_a_id != lead_b_id

    conflict_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_conflict_evt",
            "sender_id": "ig_conflict_sender",
            "email": "leada@example.com",
            "phone": "+91 99998-88877",
            "message": "Conflicting identity inquiry.",
        },
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["error"]["code"] == "conflict"

    # Repeated conflicting webhook event must also return 409 without duplicating activities.
    repeat_conflict = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_conflict_evt",
            "sender_id": "ig_conflict_sender",
            "email": "leada@example.com",
            "phone": "+91 99998-88877",
            "message": "Conflicting identity inquiry.",
        },
    )
    assert repeat_conflict.status_code == 409

    db_session.expire_all()
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 2
    conflict_event = db_session.execute(
        select(WebhookEvent).where(WebhookEvent.external_event_id == "ig_conflict_evt")
    ).scalar_one()
    assert conflict_event.processing_status == "identity_conflict"
    assert conflict_event.lead_id is None

    conflict_activities = db_session.execute(
        select(Activity).where(Activity.event_type == "lead.identity_conflict")
    ).scalars().all()
    assert {a.lead_id for a in conflict_activities} == {lead_a_id, lead_b_id}


def test_webhook_idempotency_multiple_retries_and_cross_source_event_ids(
    client: TestClient, db_session: Session
) -> None:
    """Repeated (source, external_event_id) calls are idempotent across sources."""
    payload = {
        "event_id": "shared_evt_001",
        "sender_id": "ig_idem_user",
        "email": "idem@example.com",
        "message": "Idempotency test message.",
    }
    first = client.post("/api/v1/webhooks/instagram", json=payload)
    second = client.post("/api/v1/webhooks/instagram", json=payload)
    third = client.post("/api/v1/webhooks/instagram", json=payload)

    assert first.status_code == 201
    assert first.json()["data"]["is_new_lead"] is True
    assert first.json()["data"]["is_duplicate_event"] is False

    lead_id = first.json()["data"]["lead_id"]
    for retry_resp in (second, third):
        assert retry_resp.status_code == 200
        assert retry_resp.json()["data"]["lead_id"] == lead_id
        assert retry_resp.json()["data"]["is_new_lead"] is False
        assert retry_resp.json()["data"]["is_duplicate_event"] is True

    # Same event_id from website is valid and creates its own WebhookEvent record.
    web_same_id = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "shared_evt_001",
            "email": "other.person@example.com",
            "message": "Website message sharing only event_id string.",
        },
    )
    assert web_same_id.status_code == 201
    assert web_same_id.json()["data"]["lead_id"] != lead_id

    db_session.expire_all()
    ig_events = db_session.execute(
        select(WebhookEvent).where(
            WebhookEvent.source == "instagram",
            WebhookEvent.external_event_id == "shared_evt_001",
        )
    ).scalars().all()
    assert len(ig_events) == 1

    activities = db_session.execute(
        select(Activity).where(Activity.lead_id == lead_id)
    ).scalars().all()
    assert len(activities) == 1


def test_concurrent_integrity_error_falls_back_to_idempotent_response(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If a concurrent request wins the unique constraint race, IntegrityError returns duplicate."""
    req = WebsiteWebhookRequest(
        event_id="race_evt_1",
        email="race@example.com",
        message="Concurrent webhook test.",
    )
    normalized = normalize_website_payload(req)
    payload_hash = compute_payload_hash(normalized, explicit_timestamp=req.timestamp)

    first = ingest_normalized_lead(db_session, normalized, payload_hash)
    assert first.is_new_lead is True

    # Simulate pre-check race miss so INSERT hits the DB unique constraint directly.
    calls = {"count": 0}
    from app.services import lead_ingestion as ingestion_module

    real_lookup = ingestion_module._get_webhook_event

    def _racy_lookup(db: Session, source: str, external_event_id: str):
        calls["count"] += 1
        if calls["count"] == 1:
            return None
        return real_lookup(db, source, external_event_id)

    monkeypatch.setattr(ingestion_module, "_get_webhook_event", _racy_lookup)

    second = ingest_normalized_lead(db_session, normalized, payload_hash)
    assert second.lead_id == first.lead_id
    assert second.is_duplicate_event is True
    assert second.is_new_lead is False

    # Direct duplicate insert still raises IntegrityError at the DB layer.
    db_session.add(
        WebhookEvent(
            source="website",
            external_event_id="race_evt_1",
            payload_hash=payload_hash,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_transaction_rollback_on_unexpected_failure(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unexpected DB/service errors roll back all partial writes and return sanitized 500."""
    from app.services import lead_ingestion as ingestion_module

    def _boom(*_args, **_kwargs):
        raise RuntimeError("Simulated mid-transaction failure")

    monkeypatch.setattr(ingestion_module, "_find_lead_by_instagram_sender", _boom)

    with TestClient(client.app, raise_server_exceptions=False) as safe_client:
        response = safe_client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "ig_rollback_1",
                "sender_id": "ig_rollback_user",
                "email": "rollback@example.com",
                "message": "Should roll back cleanly.",
            },
        )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_server_error"
    assert "Simulated mid-transaction failure" not in response.text

    db_session.expire_all()
    assert db_session.execute(select(func.count(Lead.id))).scalar_one() == 0
    assert db_session.execute(select(func.count(WebhookEvent.id))).scalar_one() == 0


def test_crm_read_endpoints_pagination_filtering_and_404s(
    client: TestClient,
) -> None:
    """CRM read endpoints support filtering, pagination, activities, messages, and 404s."""
    ig_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "crm_ig_1",
            "sender_id": "crm_sender_1",
            "name": "Alice",
            "email": "alice@example.com",
            "message": "Instagram message 1",
            "timestamp": "2026-12-17T09:00:00Z",
        },
    )
    web_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "crm_web_1",
            "name": "Bob",
            "email": "bob@example.com",
            "message": "Website message 1",
            "timestamp": "2026-12-17T10:00:00Z",
        },
    )
    alice_id = ig_resp.json()["data"]["lead_id"]
    bob_id = web_resp.json()["data"]["lead_id"]

    # Enrich Alice via website
    client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "crm_web_2",
            "email": "alice@example.com",
            "company": "Alice Ventures",
            "message": "Website follow-up from Alice",
            "timestamp": "2026-12-17T11:00:00Z",
        },
    )

    list_resp = client.get("/api/v1/leads?limit=1&offset=0")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"] == {"total": 2, "limit": 1, "offset": 0}
    assert len(list_resp.json()["items"]) == 1

    filtered_resp = client.get("/api/v1/leads?source=instagram&status=new")
    assert filtered_resp.status_code == 200
    assert filtered_resp.json()["pagination"]["total"] == 1
    assert filtered_resp.json()["items"][0]["id"] == alice_id

    detail_resp = client.get(f"/api/v1/leads/{bob_id}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["email"] == "bob@example.com"

    activities_resp = client.get(f"/api/v1/leads/{alice_id}/activities")
    assert activities_resp.status_code == 200
    assert [a["event_type"] for a in activities_resp.json()["items"]] == [
        "lead.created",
        "lead.updated",
    ]

    messages_resp = client.get(f"/api/v1/leads/{alice_id}/messages")
    assert messages_resp.status_code == 200
    assert [m["external_event_id"] for m in messages_resp.json()["items"]] == [
        "crm_ig_1",
        "crm_web_2",
    ]

    assert client.get("/api/v1/leads/999999").status_code == 404
    assert client.get("/api/v1/leads/999999/activities").status_code == 404
    assert client.get("/api/v1/leads/999999/messages").status_code == 404
