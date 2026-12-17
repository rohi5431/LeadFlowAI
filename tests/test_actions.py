"""Tests for constrained message templates and simulated outbound persistence."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.actions.message_generator import generate_followup_message
from app.database.models import Lead, LeadScore, Qualification
from app.services.action_orchestrator import route_lead


def test_message_templates_fallbacks_and_no_unsupported_promises() -> None:
    """Templates handle missing names safely and never invent dates or discounts."""
    hot_with_url = generate_followup_message(
        template_name="hot",
        lead_name=None,
        business_need="AI support chatbot",
        booking_url="https://book.example.com/team",
    )
    assert hot_with_url.startswith("Hi there,")
    assert "AI support chatbot" in hot_with_url
    assert "https://book.example.com/team" in hot_with_url
    assert "discount" not in hot_with_url.lower()
    assert "available tomorrow" not in hot_with_url.lower()

    hot_no_url = generate_followup_message(
        template_name="hot",
        lead_name="Rahul",
        business_need=None,
        booking_url=None,
    )
    assert "Hi Rahul," in hot_no_url
    assert "our AI automation solutions" in hot_no_url

    warm_msg = generate_followup_message(
        template_name="warm",
        lead_name="Ananya",
        business_need="Lead qualification workflow",
        clarification_question="What is your approximate project budget?",
    )
    assert "Hi Ananya," in warm_msg
    assert "What is your approximate project budget?" in warm_msg


def test_simulated_delivery_persistence_and_outbound_api(
    client: TestClient, db_session: Session
) -> None:
    """Simulated outbound messages persist with delivery_status='simulated' and remain queryable."""
    lead = Lead(
        name=None,
        email="warm.lead@example.com",
        normalized_email="warm.lead@example.com",
        primary_source="website",
        status="scored",
    )
    db_session.add(lead)
    db_session.flush()

    qual = Qualification(
        lead_id=lead.id,
        need="CRM automation",
        extracted_fields={
            "business_requirement": {"business_need": "CRM automation"},
            "budget": {"budget_status": "unknown"},
            "timeline": {"timeline_status": "known"},
            "clarification_questions": ["What is your approximate project budget?"],
            "risk_flags": {},
            "conflicts": {},
        },
        evidence={"items": [{"field_name": "need"}]},
        extraction_confidence=0.88,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db_session.add(qual)
    db_session.flush()

    score = LeadScore(
        lead_id=lead.id,
        qualification_id=qual.id,
        numerical_score=58,
        category="warm",
        reason="Warm lead.",
        confidence=0.88,
        signals={},
        rubric_version="lead_scoring_v1",
    )
    db_session.add(score)
    db_session.commit()

    route_res = route_lead(db_session, lead_id=lead.id)
    assert route_res.action.is_simulated is True
    assert route_res.action.external_delivery_executed is False
    assert route_res.action.outbound_message is not None
    assert route_res.action.outbound_message.delivery_status == "simulated"
    assert route_res.action.outbound_message.delivered_at is None
    assert route_res.action.outbound_message.message_body.startswith("Hi there,")

    outbound_resp = client.get(f"/api/v1/leads/{lead.id}/outbound-messages")
    assert outbound_resp.status_code == 200
    items = outbound_resp.json()["items"]
    assert len(items) == 1
    assert items[0]["delivery_status"] == "simulated"
    assert items[0]["is_simulated"] is True
    assert items[0]["external_delivery_executed"] is False

    assert client.get("/api/v1/leads/999999/outbound-messages").status_code == 404
