"""Integration tests for qualification persistence, history, and API endpoints."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Activity, Qualification
from app.dependencies import get_qualification_provider
from app.providers.base import ProviderResult
from app.schemas.qualification import (
    EvidenceItem,
    EvidenceSourceType,
    PurchaseIntent,
    QualificationExtraction,
)


class _CountingFakeProvider:
    def __init__(self, model_name: str = "gemini-2.5-flash-test") -> None:
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate_structured_extraction(self, **kwargs) -> ProviderResult:
        payload = QualificationExtraction(
            business_need="Enterprise lead automation",
            service_category="AI Automation",
            purchase_intent=PurchaseIntent.HIGH,
            evidence=[
                EvidenceItem(
                    field_name="business_need",
                    observed_value="AI automation",
                    source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                    exact_quote="AI automation",
                )
            ],
        ).model_dump_json()
        return ProviderResult(
            raw_text=payload,
            model_name=self._model_name,
            latency_ms=15.0,
            input_tokens=120,
            output_tokens=60,
            total_tokens=180,
        )

    def repair_structured_extraction(self, **kwargs) -> ProviderResult:
        return self.generate_structured_extraction(**kwargs)


def test_qualification_persistence_history_and_detail_endpoints(
    client: TestClient, db_session: Session
) -> None:
    """Multiple qualification snapshots are preserved, linked to events, and retrievable."""
    first_ingest = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_hist_1",
            "sender_id": "ig_hist_sender",
            "email": "hist@example.com",
            "message": "Looking for AI automation for support.",
        },
    )
    lead_id = first_ingest.json()["data"]["lead_id"]

    second_ingest = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_hist_2",
            "email": "hist@example.com",
            "budget": 150000,
            "timeline": "Within 30 days",
            "message": "Following up with AI automation budget details.",
        },
    )
    assert second_ingest.status_code == 200

    messages_resp = client.get(f"/api/v1/leads/{lead_id}/messages")
    first_event_id = messages_resp.json()["items"][0]["id"]
    second_event_id = messages_resp.json()["items"][1]["id"]

    client.app.dependency_overrides[get_qualification_provider] = (
        lambda: _CountingFakeProvider()
    )
    try:
        # Without webhook_event_id -> picks latest unqualified event (second_event_id).
        q1_resp = client.post(f"/api/v1/leads/{lead_id}/qualify")
        assert q1_resp.status_code == 200
        q1_id = q1_resp.json()["qualification_id"]
        assert q1_resp.json()["webhook_event_id"] == second_event_id

        # Explicit webhook_event_id -> qualifies first_event_id without overwriting q1.
        q2_resp = client.post(
            f"/api/v1/leads/{lead_id}/qualify",
            json={"webhook_event_id": first_event_id},
        )
        assert q2_resp.status_code == 200
        q2_id = q2_resp.json()["qualification_id"]
        assert q2_id != q1_id
        assert q2_resp.json()["webhook_event_id"] == first_event_id
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)

    history_resp = client.get(f"/api/v1/leads/{lead_id}/qualifications")
    assert history_resp.status_code == 200
    items = history_resp.json()["items"]
    assert [item["id"] for item in items] == [q1_id, q2_id]
    assert items[0]["model_name"] == "gemini-2.5-flash-test"
    assert items[0]["prompt_version"] == "v1"

    detail_resp = client.get(f"/api/v1/qualifications/{q1_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["id"] == q1_id
    assert len(detail["evidence"]["items"]) >= 1

    # Verify qualification activities persisted
    activities = db_session.execute(
        select(Activity.event_type).where(Activity.lead_id == lead_id)
    ).scalars().all()
    assert "qualification.started" in activities
    assert "qualification.completed" in activities
    assert "qualification.clarification_needed" in activities

    # Verify both Qualification snapshots remain in DB
    assert len(db_session.execute(select(Qualification)).scalars().all()) == 2


def test_qualification_error_cases_404_and_422(client: TestClient) -> None:
    """Nonexistent lead/qualification returns 404; mismatched or exhausted events return 422."""
    assert client.post("/api/v1/leads/999999/qualify").status_code == 404
    assert client.get("/api/v1/leads/999999/qualifications").status_code == 404
    assert client.get("/api/v1/qualifications/999999").status_code == 404

    lead_a = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_422_a",
            "email": "a422@example.com",
            "message": "AI automation A",
        },
    ).json()["data"]["lead_id"]
    lead_b = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_422_b",
            "email": "b422@example.com",
            "message": "AI automation B",
        },
    ).json()["data"]["lead_id"]

    lead_b_event_id = client.get(f"/api/v1/leads/{lead_b}/messages").json()["items"][0]["id"]

    client.app.dependency_overrides[get_qualification_provider] = (
        lambda: _CountingFakeProvider()
    )
    try:
        # Event belongs to lead_b, not lead_a -> 422
        mismatch = client.post(
            f"/api/v1/leads/{lead_a}/qualify",
            json={"webhook_event_id": lead_b_event_id},
        )
        assert mismatch.status_code == 422

        # Nonexistent webhook_event_id -> 404
        missing_ev = client.post(
            f"/api/v1/leads/{lead_a}/qualify",
            json={"webhook_event_id": 999999},
        )
        assert missing_ev.status_code == 404

        # First qualify succeeds; second auto-select without event ID returns 422
        assert client.post(f"/api/v1/leads/{lead_a}/qualify").status_code == 200
        already_done = client.post(f"/api/v1/leads/{lead_a}/qualify")
        assert already_done.status_code == 422
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)
