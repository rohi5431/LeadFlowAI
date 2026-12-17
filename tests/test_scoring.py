"""Tests for deterministic LeadScoringEngine, scoring confidence, and scoring APIs."""

from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Lead, LeadScore, Qualification
from app.schemas.scoring import LeadCategory
from app.scoring.rubric import BudgetTargetRange, get_scoring_rubric
from app.scoring.scoring_engine import LeadScoringEngine
from app.services.lead_scoring import score_lead


def _create_lead_and_qualification(
    db: Session,
    *,
    need: str | None = "AI support chatbot",
    service_category: str | None = "Conversational AI",
    requirement_summary: str | None = "Automate customer support.",
    budget_amount: Decimal | None = Decimal("200000"),
    currency: str | None = "INR",
    budget_status: str = "known",
    raw_timeline: str | None = "Within 30 days",
    normalized_timeline: str = "within_30_days",
    timeline_status: str = "known",
    decision_maker: bool | None = True,
    dm_raw: str = "yes",
    purchase_intent: str = "high",
    extraction_confidence: float | None = 0.92,
    missing_fields: list[str] | None = None,
    evidence_items: list[dict] | None = None,
    rejected_evidence: list[dict] | None = None,
    conflicts: dict | None = None,
    repair_attempted: bool = False,
    out_of_scope: bool = False,
    risk_flags: dict | None = None,
) -> tuple[Lead, Qualification]:
    lead = Lead(
        name="Rahul Sharma",
        email="rahul@example.com",
        normalized_email="rahul@example.com",
        primary_source="website",
        status="qualifying",
    )
    db.add(lead)
    db.flush()

    qual = Qualification(
        lead_id=lead.id,
        need=need,
        budget_amount=budget_amount,
        currency=currency,
        timeline=raw_timeline,
        decision_maker=decision_maker,
        location="Bengaluru",
        purchase_intent=purchase_intent,
        missing_fields=missing_fields or [],
        extracted_fields={
            "business_requirement": {
                "business_need": need,
                "service_category": service_category,
                "requirement_summary": requirement_summary,
            },
            "budget": {
                "budget_amount": str(budget_amount) if budget_amount is not None else None,
                "currency": currency,
                "budget_status": budget_status,
            },
            "timeline": {
                "raw_timeline": raw_timeline,
                "normalized_timeline": normalized_timeline,
                "timeline_status": timeline_status,
            },
            "decision_maker": dm_raw,
            "purchase_intent": purchase_intent,
            "clarification_questions": [],
            "risk_flags": risk_flags or {},
            "conflicts": conflicts or {},
            "out_of_scope": out_of_scope,
            "telemetry": {"repair_attempted": repair_attempted},
        },
        evidence={
            "items": (
                evidence_items
                if evidence_items is not None
                else [{"field_name": "business_need", "source_type": "original_message"}]
            ),
            "rejected": rejected_evidence or [],
            "unsupported_fields": [],
        },
        extraction_confidence=extraction_confidence,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db.add(qual)
    db.commit()
    return lead, qual


def test_scoring_max_min_and_categories(db_session: Session) -> None:
    """Engine computes exact max (100), min (12), HOT, WARM, and COLD classifications."""
    configured_rubric = get_scoring_rubric(
        budget_ranges={
            "conversational_ai": BudgetTargetRange(
                min_amount=Decimal("100000"), max_amount=Decimal("500000")
            )
        }
    )
    engine_with_range = LeadScoringEngine(configured_rubric)
    default_engine = LeadScoringEngine()

    lead_hot, qual_hot = _create_lead_and_qualification(db_session)
    max_result = engine_with_range.score(lead_hot, qual_hot)
    assert max_result.numerical_score == 100
    assert max_result.category == LeadCategory.HOT
    assert max_result.signals.budget_readiness.points == 30

    # Without configured target range, known budget scores 20/30 -> 90 (HOT).
    unconfigured_result = default_engine.score(lead_hot, qual_hot)
    assert unconfigured_result.numerical_score == 90
    assert unconfigured_result.category == LeadCategory.HOT
    assert unconfigured_result.signals.budget_readiness.points == 20
    assert "commercial fit not configured" in unconfigured_result.signals.budget_readiness.reason

    # Minimum score: below budget min (0), >6m (8), out-of-scope (0), no DM (2), low (2) = 12
    lead_min, qual_min = _create_lead_and_qualification(
        db_session,
        need=None,
        service_category="Conversational AI",
        requirement_summary=None,
        budget_amount=Decimal("1000"),
        raw_timeline="next year",
        normalized_timeline="more_than_six_months",
        decision_maker=False,
        dm_raw="no",
        purchase_intent="low",
        out_of_scope=True,
    )
    min_result = engine_with_range.score(lead_min, qual_min)
    assert min_result.numerical_score == 12
    assert min_result.category == LeadCategory.COLD

    # WARM: unknown budget (10), 1-3m (20), partial req (12), unknown DM (5), medium (7) = 54
    lead_warm, qual_warm = _create_lead_and_qualification(
        db_session,
        need="Chatbot",
        service_category=None,
        requirement_summary=None,
        budget_amount=None,
        budget_status="unknown",
        raw_timeline="next month",
        normalized_timeline="one_to_three_months",
        decision_maker=None,
        dm_raw="unknown",
        purchase_intent="medium",
        missing_fields=["budget", "decision_maker"],
    )
    warm_result = default_engine.score(lead_warm, qual_warm)
    assert warm_result.numerical_score == 54
    assert warm_result.category == LeadCategory.WARM
    assert "WARM (54/100)" in warm_result.reason


def test_scoring_confidence_penalties(db_session: Session) -> None:
    """Scoring confidence separates quality score from extraction reliability penalties."""
    lead_high, qual_high = _create_lead_and_qualification(
        db_session, extraction_confidence=0.95
    )
    high_res = LeadScoringEngine().score(lead_high, qual_high)
    assert high_res.confidence >= 0.90

    lead_bad, qual_bad = _create_lead_and_qualification(
        db_session,
        need=None,
        service_category=None,
        requirement_summary=None,
        budget_amount=None,
        budget_status="conflicting",
        timeline_status="conflicting",
        extraction_confidence=0.60,
        missing_fields=["budget", "timeline", "business_need"],
        evidence_items=[],
        rejected_evidence=[{"field_name": "budget"}],
        conflicts={"budget": {"observations": []}},
        repair_attempted=True,
    )
    bad_res = LeadScoringEngine().score(lead_bad, qual_bad)
    assert bad_res.confidence < 0.70
    assert bad_res.confidence_factors["conflict_count"] == 1
    assert bad_res.confidence_factors["repair_attempted"] is True

    # Explicit low-intent Cold lead with verified evidence retains >= 0.70 confidence.
    lead_cold, qual_cold = _create_lead_and_qualification(
        db_session,
        need=None,
        service_category=None,
        requirement_summary=None,
        budget_amount=None,
        budget_status="unknown",
        raw_timeline=None,
        normalized_timeline="unknown",
        timeline_status="unknown",
        decision_maker=False,
        dm_raw="no",
        purchase_intent="low",
        extraction_confidence=0.80,
        missing_fields=["business_need", "budget", "timeline"],
        evidence_items=[{"field_name": "purchase_intent", "source_type": "original_message"}],
    )
    cold_res = LeadScoringEngine().score(lead_cold, qual_cold)
    assert cold_res.category == LeadCategory.COLD
    assert cold_res.confidence >= 0.70
    assert cold_res.confidence_factors["is_explicit_cold"] is True
    assert cold_res.confidence_factors["classification_confidence"] >= 0.70

    # Ambiguous insufficient-evidence lead with unknown intent stays < 0.70 for human review.
    lead_ambig, qual_ambig = _create_lead_and_qualification(
        db_session,
        need=None,
        service_category=None,
        requirement_summary=None,
        budget_amount=None,
        budget_status="unknown",
        raw_timeline=None,
        normalized_timeline="unknown",
        timeline_status="unknown",
        decision_maker=None,
        dm_raw="unknown",
        purchase_intent="unknown",
        extraction_confidence=0.25,
        missing_fields=["business_need", "budget", "timeline"],
        evidence_items=[],
    )
    ambig_res = LeadScoringEngine().score(lead_ambig, qual_ambig)
    assert ambig_res.confidence < 0.70
    assert ambig_res.confidence_factors["is_explicit_cold"] is False


def test_score_api_missing_qualification_and_historical_preservation(
    client: TestClient, db_session: Session
) -> None:
    """Missing qualification returns 422; multiple qualification runs preserve score history."""
    lead = Lead(primary_source="website", status="new")
    db_session.add(lead)
    db_session.commit()

    assert client.post(f"/api/v1/leads/{lead.id}/score").status_code == 422
    assert client.post("/api/v1/leads/999999/score").status_code == 404
    assert client.get("/api/v1/scores/999999").status_code == 404

    _, q1 = _create_lead_and_qualification(
        db_session,
        budget_amount=None,
        budget_status="unknown",
        purchase_intent="low",
        decision_maker=False,
        dm_raw="no",
    )
    s1 = score_lead(db_session, lead_id=q1.lead_id, qualification_id=q1.id)
    assert s1.is_duplicate_score is False

    # Re-scoring same qualification + rubric returns existing snapshot idempotently.
    s1_dup = score_lead(db_session, lead_id=q1.lead_id, qualification_id=q1.id)
    assert s1_dup.id == s1.id
    assert s1_dup.is_duplicate_score is True

    # Adding a new Qualification snapshot creates a second historical LeadScore.
    q2 = Qualification(
        lead_id=q1.lead_id,
        need="Enterprise AI agent",
        budget_amount=Decimal("300000"),
        currency="INR",
        timeline="Immediate",
        decision_maker=True,
        purchase_intent="high",
        extracted_fields={
            "business_requirement": {
                "business_need": "Enterprise AI agent",
                "service_category": "AI",
            },
            "budget": {"budget_amount": "300000", "currency": "INR", "budget_status": "known"},
            "timeline": {
                "raw_timeline": "Immediate",
                "normalized_timeline": "immediate",
                "timeline_status": "known",
            },
            "decision_maker": "yes",
        },
        evidence={"items": [{"field_name": "need"}]},
        extraction_confidence=0.90,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db_session.add(q2)
    db_session.commit()

    resp = client.post(f"/api/v1/leads/{q1.lead_id}/score")
    assert resp.status_code == 200
    assert resp.json()["id"] != s1.id
    assert resp.json()["category"] == "hot"

    history = client.get(f"/api/v1/leads/{q1.lead_id}/scores")
    assert history.status_code == 200
    assert len(history.json()["items"]) == 2
    assert len(db_session.execute(select(LeadScore)).scalars().all()) == 2

    detail = client.get(f"/api/v1/scores/{s1.id}")
    assert detail.status_code == 200
    assert "breakdown" in detail.json()["signals"]
