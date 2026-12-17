"""Tests for per-lead automated message rate limits and human message exclusion."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    Activity,
    HumanHandoff,
    Lead,
    OutboundMessage,
    Qualification,
)
from app.services.action_orchestrator import process_lead_pipeline


def test_automated_message_limit_and_human_message_exclusion(
    db_session: Session,
) -> None:
    """MAX_AUTOMATED_MESSAGES_PER_LEAD=3 blocks 4th automated message and creates handoff."""
    lead = Lead(
        name="Sana Khan",
        email="sana@example.com",
        normalized_email="sana@example.com",
        primary_source="website",
        status="qualifying",
    )
    db_session.add(lead)
    db_session.flush()

    # Human-authored message must NOT count toward the automated message cap.
    db_session.add(
        OutboundMessage(
            lead_id=lead.id,
            action_key="human-msg-1",
            channel="email",
            message_type="human_authored",
            message_body="Manual intro from AE.",
            delivery_status="simulated",
            attempt_count=1,
        )
    )
    db_session.commit()

    qualifications: list[Qualification] = []
    for idx in range(4):
        q = Qualification(
            lead_id=lead.id,
            need=f"AI automation phase {idx + 1}",
            budget_amount=Decimal("250000"),
            currency="INR",
            timeline="Immediate",
            decision_maker=True,
            purchase_intent="high",
            extracted_fields={
                "business_requirement": {
                    "business_need": f"AI automation phase {idx + 1}",
                    "service_category": "AI",
                },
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
        db_session.add(q)
        db_session.flush()
        qualifications.append(q)
    db_session.commit()

    # First 3 automated messages succeed.
    for idx in range(3):
        res = process_lead_pipeline(
            db_session,
            lead_id=lead.id,
            qualification_id=qualifications[idx].id,
            max_automated_messages=3,
        )
        assert res.action.executed is True
        assert res.action.suppressed is False
        assert res.action.outbound_message is not None

    # 4th automated attempt is suppressed and routed to human review.
    fourth = process_lead_pipeline(
        db_session,
        lead_id=lead.id,
        qualification_id=qualifications[3].id,
        max_automated_messages=3,
    )
    assert fourth.routing.route.value == "human_review"
    assert fourth.action.suppressed is True
    assert fourth.action.suppression_reason == "message_limit_exceeded"
    assert fourth.action.handoff is not None
    assert fourth.action.handoff.reason == "message_limit_exceeded"
    assert fourth.action.lead_status == "handed_over"

    # Total OutboundMessages = 1 human_authored + 3 automated = 4
    assert db_session.execute(select(func.count(OutboundMessage.id))).scalar_one() == 4
    assert db_session.execute(select(func.count(HumanHandoff.id))).scalar_one() == 1
    suppressed_events = db_session.execute(
        select(Activity).where(
            Activity.lead_id == lead.id, Activity.event_type == "action.suppressed"
        )
    ).scalars().all()
    assert len(suppressed_events) == 1
