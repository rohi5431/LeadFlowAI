"""Tests for deterministic RoutingEngine precedence and /route + /process APIs."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.database.models import HumanHandoff, Lead, LeadScore, Qualification
from app.schemas.routing import HandoffReason, RouteDecisionType
from app.services.routing import RoutingEngine


def _setup_scored_lead(
    db: Session,
    *,
    category: str = "hot",
    numerical_score: int = 90,
    score_confidence: float = 0.90,
    lead_status: str = "scored",
    risk_flags: dict | None = None,
    conflicts: dict | None = None,
    clarification_questions: list[str] | None = None,
    budget_status: str = "known",
    timeline_status: str = "known",
) -> tuple[Lead, Qualification, LeadScore]:
    lead = Lead(
        name="Priya Nair",
        email="priya@example.com",
        normalized_email="priya@example.com",
        primary_source="website",
        status=lead_status,
    )
    db.add(lead)
    db.flush()

    qual = Qualification(
        lead_id=lead.id,
        need="AI customer support automation",
        budget_amount=Decimal("250000") if budget_status == "known" else None,
        currency="INR" if budget_status == "known" else None,
        timeline="Within 30 days" if timeline_status == "known" else None,
        decision_maker=True,
        purchase_intent="high",
        extracted_fields={
            "business_requirement": {
                "business_need": "AI customer support automation",
                "service_category": "AI Automation",
            },
            "budget": {"budget_status": budget_status},
            "timeline": {"timeline_status": timeline_status},
            "decision_maker": "yes",
            "clarification_questions": clarification_questions or [],
            "risk_flags": risk_flags or {},
            "conflicts": conflicts or {},
        },
        evidence={"items": [{"field_name": "need"}]},
        extraction_confidence=score_confidence,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db.add(qual)
    db.flush()

    score = LeadScore(
        lead_id=lead.id,
        qualification_id=qual.id,
        numerical_score=numerical_score,
        category=category,
        reason="Test score",
        confidence=score_confidence,
        signals={},
        rubric_version="lead_scoring_v1",
    )
    db.add(score)
    db.commit()
    return lead, qual, score


def test_routing_precedence_for_hot_warm_cold_confidence_sensitive_and_optout(
    db_session: Session,
) -> None:
    """RoutingEngine enforces opt-out > sensitive > low-confidence > HOT/WARM/COLD."""
    lead, qual, score = _setup_scored_lead(db_session, category="hot")
    hot_dec = RoutingEngine.decide(
        lead=lead,
        score=score,
        qualification=qual,
        automated_message_count=0,
        booking_url="https://cal.example.com/intro",
    )
    assert hot_dec.route == RouteDecisionType.HOT_CONSULTATION
    assert hot_dec.action_type == "consultation_invitation"
    assert hot_dec.booking_url == "https://cal.example.com/intro"

    lead_w, qual_w, score_w = _setup_scored_lead(
        db_session,
        category="warm",
        numerical_score=58,
        budget_status="unknown",
        clarification_questions=["What is your approximate budget?"],
    )
    warm_dec = RoutingEngine.decide(
        lead=lead_w, score=score_w, qualification=qual_w, automated_message_count=0
    )
    assert warm_dec.route == RouteDecisionType.WARM_FOLLOWUP
    assert warm_dec.clarification_question == "What is your approximate budget?"

    lead_c, qual_c, score_c = _setup_scored_lead(
        db_session, category="cold", numerical_score=25
    )
    cold_dec = RoutingEngine.decide(
        lead=lead_c, score=score_c, qualification=qual_c, automated_message_count=0
    )
    assert cold_dec.route == RouteDecisionType.COLD_PARK
    assert cold_dec.action_type == "park_lead"

    # Low confidence routes to human review even for HOT score.
    lead_lc, qual_lc, score_lc = _setup_scored_lead(
        db_session, category="hot", score_confidence=0.55
    )
    lc_dec = RoutingEngine.decide(
        lead=lead_lc,
        score=score_lc,
        qualification=qual_lc,
        automated_message_count=0,
        confidence_threshold=0.70,
    )
    assert lc_dec.route == RouteDecisionType.HUMAN_REVIEW
    assert lc_dec.handoff_reason == HandoffReason.LOW_CONFIDENCE

    # Sensitive cases route to immediate human handover.
    for flag, expected_reason in (
        ("complaint", HandoffReason.COMPLAINT),
        ("legal_threat", HandoffReason.LEGAL_THREAT),
        ("human_requested", HandoffReason.HUMAN_REQUESTED),
    ):
        lead_s, qual_s, score_s = _setup_scored_lead(
            db_session, risk_flags={flag: True}
        )
        s_dec = RoutingEngine.decide(
            lead=lead_s, score=score_s, qualification=qual_s, automated_message_count=0
        )
        assert s_dec.route == RouteDecisionType.HUMAN_HANDOVER
        assert s_dec.handoff_reason == expected_reason

    # Opt-out suppresses everything even if sensitive flag also present.
    lead_o, qual_o, score_o = _setup_scored_lead(
        db_session, risk_flags={"opt_out_requested": True, "complaint": True}
    )
    opt_dec = RoutingEngine.decide(
        lead=lead_o, score=score_o, qualification=qual_o, automated_message_count=0
    )
    assert opt_dec.route == RouteDecisionType.OPT_OUT_SUPPRESSED
    assert opt_dec.suppress_communication is True

    # Prompt injection does NOT manipulate score or automatically trigger complaint handover.
    lead_inj, qual_inj, score_inj = _setup_scored_lead(
        db_session,
        category="warm",
        numerical_score=55,
        score_confidence=0.80,
        risk_flags={"prompt_injection_attempt": True},
    )
    inj_dec = RoutingEngine.decide(
        lead=lead_inj, score=score_inj, qualification=qual_inj, automated_message_count=0
    )
    assert inj_dec.route == RouteDecisionType.WARM_FOLLOWUP


def test_process_and_route_api_endpoints(
    client: TestClient, db_session: Session
) -> None:
    """POST /process executes full score -> route -> simulated action pipeline end-to-end."""
    lead = Lead(
        name="Vikram Rao",
        email="vikram@example.com",
        normalized_email="vikram@example.com",
        primary_source="website",
        status="new",
    )
    db_session.add(lead)
    db_session.flush()
    qual = Qualification(
        lead_id=lead.id,
        need="Enterprise AI chatbot",
        budget_amount=Decimal("250000"),
        currency="INR",
        timeline="Immediate",
        decision_maker=True,
        purchase_intent="high",
        extracted_fields={
            "business_requirement": {
                "business_need": "Enterprise AI chatbot",
                "service_category": "AI Chatbot",
            },
            "budget": {"budget_status": "known"},
            "timeline": {
                "raw_timeline": "Immediate",
                "normalized_timeline": "immediate",
                "timeline_status": "known",
            },
            "decision_maker": "yes",
            "risk_flags": {},
            "conflicts": {},
        },
        evidence={"items": [{"field_name": "need"}]},
        extraction_confidence=0.95,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db_session.add(qual)
    db_session.commit()

    # Routing before scoring returns 422
    assert client.post(f"/api/v1/leads/{lead.id}/route").status_code == 422

    process_resp = client.post(f"/api/v1/leads/{lead.id}/process")
    assert process_resp.status_code == 200
    body = process_resp.json()
    assert body["score"]["category"] == "hot"
    assert body["routing"]["route"] == "hot_consultation"
    assert body["action"]["is_simulated"] is True
    assert body["action"]["external_delivery_executed"] is False
    assert body["action"]["outbound_message"]["delivery_status"] == "simulated"
    assert body["action"]["lead_status"] == "follow_up_sent"

    # Second /route call is idempotent
    route_again = client.post(f"/api/v1/leads/{lead.id}/route")
    assert route_again.status_code == 200
    assert route_again.json()["action"]["is_duplicate_action"] is True

    # Low-confidence process creates HumanHandoff
    lead_lc, _, _ = _setup_scored_lead(
        db_session, category="hot", score_confidence=0.45, lead_status="qualifying"
    )
    lc_resp = client.post(f"/api/v1/leads/{lead_lc.id}/process")
    assert lc_resp.status_code == 200
    assert lc_resp.json()["routing"]["route"] == "human_review"
    assert lc_resp.json()["action"]["handoff"]["reason"] == "low_confidence"
    assert db_session.get(HumanHandoff, lc_resp.json()["action"]["handoff"]["id"]) is not None
