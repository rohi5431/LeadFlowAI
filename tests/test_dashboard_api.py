"""Tests for dashboard overview, lead filters, global activities, settings, and eval API."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import (
    Activity,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
)


def test_dashboard_overview_activities_settings_and_enriched_leads(
    client: TestClient, db_session: Session
) -> None:
    """Dashboard overview, global activities, enriched leads, and sanitized settings work."""
    # Empty state returns clean zeros.
    empty_overview = client.get("/api/v1/dashboard/overview")
    assert empty_overview.status_code == 200
    assert empty_overview.json()["total_leads"] == 0
    assert empty_overview.json()["qualification_trends"] == []

    # Populate sample records directly.
    lead_hot = Lead(
        name="Aarav Verma",
        email="aarav@example.com",
        normalized_email="aarav@example.com",
        company="SynthRetail Labs",
        primary_source="instagram",
        status="follow_up_sent",
    )
    lead_warm = Lead(
        name="Pooja Bhat",
        email="pooja@example.com",
        normalized_email="pooja@example.com",
        company="NorthStar Realty",
        primary_source="website",
        status="handed_over",
    )
    db_session.add_all([lead_hot, lead_warm])
    db_session.flush()

    q1 = Qualification(
        lead_id=lead_hot.id,
        need="AI customer support chatbot",
        budget_amount=Decimal("250000"),
        currency="INR",
        timeline="Within 30 days",
        decision_maker=True,
        purchase_intent="high",
        extracted_fields={"business_requirement": {"business_need": "AI customer support chatbot"}},
        evidence={"items": [{"field_name": "business_need"}]},
        extraction_confidence=0.95,
        model_name="gemini-2.5-flash",
        prompt_version="v2",
    )
    db_session.add(q1)
    db_session.flush()

    db_session.add(
        LeadScore(
            lead_id=lead_hot.id,
            qualification_id=q1.id,
            numerical_score=90,
            category="hot",
            reason="Strong signals.",
            confidence=0.95,
            signals={},
            rubric_version="lead_scoring_v1",
        )
    )
    db_session.add(
        OutboundMessage(
            lead_id=lead_hot.id,
            action_key="act_1",
            channel="instagram",
            message_type="consultation_invitation",
            message_body="Hi Aarav, invite link.",
            delivery_status="simulated",
            attempt_count=1,
        )
    )
    db_session.add(
        HumanHandoff(
            lead_id=lead_warm.id,
            reason="low_confidence",
            status="pending",
            context_snapshot={"numerical_score": 45},
        )
    )
    db_session.add(
        Activity(
            lead_id=lead_hot.id,
            event_type="action.simulated",
            description="Simulated consultation invitation saved.",
            event_metadata={"channel": "instagram"},
        )
    )
    db_session.commit()

    overview = client.get("/api/v1/dashboard/overview")
    assert overview.status_code == 200
    data = overview.json()
    assert data["total_leads"] == 2
    assert data["hot_leads"] == 1
    assert data["unscored_leads"] == 1
    assert data["pending_human_reviews"] == 1
    assert data["automated_actions_simulated"] == 1
    assert len(data["recent_activities"]) == 1

    # Enriched /leads filters + sorting work.
    hot_list = client.get("/api/v1/leads?classification=hot&search=SynthRetail")
    assert hot_list.status_code == 200
    items = hot_list.json()["items"]
    assert len(items) == 1
    assert items[0]["classification"] == "hot"
    assert items[0]["numerical_score"] == 90
    assert items[0]["requirement"] == "AI customer support chatbot"

    # Global activities endpoint works.
    acts = client.get("/api/v1/activities?event_type=action.simulated")
    assert acts.status_code == 200
    assert acts.json()["pagination"]["total"] == 1
    assert acts.json()["items"][0]["lead_name"] == "Aarav Verma"

    # Sanitized settings endpoint never exposes secrets or DB file paths.
    settings_resp = client.get("/api/v1/dashboard/settings")
    assert settings_resp.status_code == 200
    s_body = settings_resp.json()
    assert "llm_api_key_configured" in s_body
    assert "LLM_API_KEY" not in s_body
    assert "DATABASE_URL" not in s_body


def test_evaluation_reports_endpoint_exposes_verified_artifacts(client: TestClient) -> None:
    """Evaluation reports endpoint reads existing reports safely without fabricating live runs."""
    resp = client.get("/api/v1/evaluation/reports")
    assert resp.status_code == 200
    body = resp.json()
    assert "dataset_summary" in body
    assert body["dataset_summary"]["total_cases"] == 38
    assert body["dataset_summary"]["unique_canonical_leads"] == 33
    assert body["available"] is True
    assert body["evaluation_mode"] == "mock"
    assert body["live_evaluation_status"] in (
        "pending_credentials",
        "ready_to_run",
        "sample_completed",
        "completed",
    )
    assert body["comparison"]["recommended_prompt"] == "v2"
