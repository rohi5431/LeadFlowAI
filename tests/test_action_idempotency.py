"""Tests for action idempotency, concurrency races, opt-out races, and rollbacks."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import Lead, LeadScore, OutboundMessage, Qualification
from app.schemas.routing import RouteDecisionType, RoutingDecision
from app.services.action_orchestrator import ActionOrchestrator, build_action_key


def _create_hot_lead_bundle(
    db: Session, *, email: str = "idem.hot@example.com"
) -> tuple[Lead, Qualification, LeadScore]:
    lead = Lead(
        name="Kabir Sen",
        email=email,
        normalized_email=email,
        primary_source="website",
        status="scored",
    )
    db.add(lead)
    db.flush()

    qual = Qualification(
        lead_id=lead.id,
        need="AI automation",
        budget_amount=Decimal("300000"),
        currency="INR",
        timeline="Immediate",
        decision_maker=True,
        purchase_intent="high",
        extracted_fields={
            "business_requirement": {"business_need": "AI automation", "service_category": "AI"},
            "budget": {"budget_status": "known"},
            "timeline": {"normalized_timeline": "immediate", "timeline_status": "known"},
            "decision_maker": "yes",
            "risk_flags": {},
            "conflicts": {},
        },
        evidence={"items": [{"field_name": "need"}]},
        extraction_confidence=0.95,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db.add(qual)
    db.flush()

    score = LeadScore(
        lead_id=lead.id,
        qualification_id=qual.id,
        numerical_score=90,
        category="hot",
        reason="Strong fit",
        confidence=0.95,
        signals={},
        rubric_version="lead_scoring_v1",
    )
    db.add(score)
    db.commit()
    return lead, qual, score


def test_repeated_process_endpoint_and_new_qualification_action(
    client: TestClient, db_session: Session
) -> None:
    """Repeated /process calls are idempotent; a new Qualification enables a new action."""
    lead, qual1, _ = _create_hot_lead_bundle(db_session)

    r1 = client.post(f"/api/v1/leads/{lead.id}/process")
    r2 = client.post(f"/api/v1/leads/{lead.id}/process")
    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["action"]["is_duplicate_action"] is False
    assert r2.json()["action"]["is_duplicate_action"] is True
    assert db_session.execute(select(func.count(OutboundMessage.id))).scalar_one() == 1

    # New Qualification snapshot creates a new eligible action_key.
    qual2 = Qualification(
        lead_id=lead.id,
        need="Phase 2 AI agents",
        budget_amount=Decimal("400000"),
        currency="INR",
        timeline="Immediate",
        decision_maker=True,
        purchase_intent="high",
        extracted_fields=qual1.extracted_fields,
        evidence=qual1.evidence,
        extraction_confidence=0.95,
        model_name="gemini-2.5-flash",
        prompt_version="v1",
    )
    db_session.add(qual2)
    db_session.commit()

    r3 = client.post(
        f"/api/v1/leads/{lead.id}/process",
        json={"qualification_id": qual2.id},
    )
    assert r3.status_code == 200
    assert r3.json()["action"]["is_duplicate_action"] is False
    assert db_session.execute(select(func.count(OutboundMessage.id))).scalar_one() == 2


def test_concurrent_action_key_integrity_error_recovery(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Concurrent IntegrityError on OutboundMessage.action_key returns existing message cleanly."""
    lead, qual, score = _create_hot_lead_bundle(db_session, email="race.act@example.com")
    action_key = build_action_key(
        lead_id=lead.id,
        qualification_id=qual.id,
        rubric_version="lead_scoring_v1",
        action_type="consultation_invitation",
    )
    winner = OutboundMessage(
        lead_id=lead.id,
        action_key=action_key,
        channel="email",
        message_type="consultation_invitation",
        message_body="Existing simulated invite",
        delivery_status="simulated",
        attempt_count=1,
    )
    db_session.add(winner)
    db_session.commit()

    # Force pre-check miss so INSERT hits unique constraint uq_outbound_messages_action_key.
    real_execute = db_session.execute
    calls = {"n": 0}

    def _racy_execute(stmt, *args, **kwargs):
        if "outbound_messages" in str(stmt) and calls["n"] == 0:
            calls["n"] += 1

            class _EmptyResult:
                def scalar_one_or_none(self):
                    return None

            return _EmptyResult()
        return real_execute(stmt, *args, **kwargs)

    monkeypatch.setattr(db_session, "execute", _racy_execute)

    decision = RoutingDecision(
        route=RouteDecisionType.HOT_CONSULTATION,
        action_type="consultation_invitation",
        reason="HOT lead",
    )
    result = ActionOrchestrator.execute(
        db_session, lead=lead, score=score, qualification=qual, decision=decision
    )
    assert result.is_duplicate_action is True
    assert result.outbound_message is not None
    assert result.outbound_message.id == winner.id


def test_opt_out_race_protection_and_transaction_rollback(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Opt-out recheck blocks outbound message; DB failures roll back cleanly."""
    lead, qual, score = _create_hot_lead_bundle(db_session, email="opt.race@example.com")

    # Simulate lead opted out concurrently right before ActionOrchestrator persists message.
    lead.status = "opted_out"
    db_session.commit()

    decision = RoutingDecision(
        route=RouteDecisionType.HOT_CONSULTATION,
        action_type="consultation_invitation",
        reason="HOT lead",
    )
    res = ActionOrchestrator.execute(
        db_session, lead=lead, score=score, qualification=qual, decision=decision
    )
    assert res.suppressed is True
    assert res.outbound_message is None
    assert db_session.execute(select(func.count(OutboundMessage.id))).scalar_one() == 0

    # Simulate unexpected failure during outbound message persistence -> full rollback.
    lead2, qual2, score2 = _create_hot_lead_bundle(db_session, email="rb.act@example.com")
    monkeypatch.setattr(
        "app.actions.simulated_delivery.SimulatedDeliveryService.record_simulated_message",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("Simulated DB failure")),
    )
    with pytest.raises(RuntimeError):
        ActionOrchestrator.execute(
            db_session, lead=lead2, score=score2, qualification=qual2, decision=decision
        )
    db_session.expire_all()
    assert db_session.get(Lead, lead2.id).status == "scored"
    assert db_session.execute(select(func.count(OutboundMessage.id))).scalar_one() == 0
