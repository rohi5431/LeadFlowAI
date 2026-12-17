"""End-to-end regression tests for automatic post-capture workflow orchestration."""

from collections.abc import Callable
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import (
    FailedEvent,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
    WebhookEvent,
)
from app.dependencies import get_qualification_provider
from app.providers.base import ProviderResult, ProviderTimeoutError
from app.schemas.qualification import (
    DecisionMakerStatus,
    EvidenceItem,
    EvidenceSourceType,
    NormalizedTimeline,
    PurchaseIntent,
    QualificationExtraction,
    StatusAvailability,
)


class _RoutingFakeProvider:
    """Configurable fake QualificationProvider counting calls by user prompt content."""

    def __init__(self, handler: Callable[[str], QualificationExtraction | Exception]) -> None:
        self._handler = handler
        self.call_count = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3.5-flash-lite-test"

    def generate_structured_extraction(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict,
    ) -> ProviderResult:
        self.call_count += 1
        outcome = self._handler(user_prompt)
        if isinstance(outcome, Exception):
            raise outcome
        return ProviderResult(
            raw_text=outcome.model_dump_json(),
            model_name=self.model_name,
            latency_ms=12.5,
            input_tokens=140,
            output_tokens=75,
            total_tokens=215,
        )

    def repair_structured_extraction(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict,
        malformed_output: str,
        validation_error: str,
    ) -> ProviderResult:
        return self.generate_structured_extraction(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=json_schema,
        )


def _hot_extraction(*, quote: str, include_budget_currency: bool = True) -> QualificationExtraction:
    return QualificationExtraction(
        business_need="AI customer support chatbot",
        service_category="Conversational AI",
        requirement_summary="AI chatbot automation for customer inquiries",
        budget_amount=Decimal("250000"),
        currency="INR" if include_budget_currency else None,
        budget_status=StatusAvailability.KNOWN,
        raw_timeline="Within 30 days",
        normalized_timeline=NormalizedTimeline.WITHIN_30_DAYS,
        timeline_status=StatusAvailability.KNOWN,
        decision_maker=DecisionMakerStatus.YES,
        purchase_intent=PurchaseIntent.HIGH,
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote=quote,
            ),
            EvidenceItem(
                field_name="budget_amount",
                observed_value="250000",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="250000",
            ),
        ],
    )


def test_new_instagram_and_website_leads_automatically_qualify_score_route_and_act(
    client: TestClient, db_session: Session
) -> None:
    """Valid Instagram & website webhooks auto-execute Qualify -> Score -> Route -> Act."""
    provider = _RoutingFakeProvider(
        lambda prompt: (
            _hot_extraction(quote="AI chatbot", include_budget_currency=False)
            if "ig_auto_001" in prompt
            else _hot_extraction(quote="AI support chatbot")
        )
    )
    client.app.dependency_overrides[get_qualification_provider] = lambda: provider
    try:
        ig_resp = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "ig_auto_001",
                "sender_id": "ig_sender_auto_1",
                "username": "ananya_auto",
                "name": "Ananya Verma",
                "email": "ananya.auto@example.com",
                "message": (
                    "I am the founder and need an AI chatbot within 30 days. Budget is 250000."
                ),
            },
        )
        assert ig_resp.status_code == 201
        ig_data = ig_resp.json()["data"]
        assert ig_data["webhook_event_id"] is not None
        assert ig_data["workflow_execution_key"] == "wf:instagram:ig_auto_001"

        ig_status = client.get(
            f"/api/v1/webhooks/events/{ig_data['webhook_event_id']}/status"
        )
        assert ig_status.status_code == 200
        st1 = ig_status.json()
        assert st1["event_status"] == "completed"
        assert st1["lead_id"] == ig_data["lead_id"]
        assert st1["qualification_id"] is not None
        assert st1["score_id"] is not None
        assert st1["numerical_score"] >= 75
        assert st1["classification"] == "hot"
        assert st1["selected_route"] == "hot_consultation"
        assert st1["action_status"] == "action_simulated"
        assert st1["lead_status"] == "follow_up_sent"
        assert "ananya.auto@example.com" not in ig_status.text

        web_resp = client.post(
            "/api/v1/webhooks/website",
            json={
                "event_id": "web_auto_002",
                "name": "Vikram Joshi",
                "email": "vikram.auto@example.com",
                "company": "Joshi FinServe",
                "budget": 250000,
                "timeline": "Within 30 days",
                "message": "I am the CEO needing an AI support chatbot with budget 250000.",
            },
        )
        assert web_resp.status_code == 201
        web_data = web_resp.json()["data"]

        web_status = client.get(
            f"/api/v1/webhooks/events/{web_data['webhook_event_id']}/status"
        ).json()
        assert web_status["event_status"] == "completed"
        assert web_status["classification"] == "hot"
        assert web_status["selected_route"] == "hot_consultation"
        assert web_status["action_status"] == "action_simulated"
        assert web_status["lead_status"] == "follow_up_sent"
        assert provider.call_count == 2

        msgs = db_session.execute(select(OutboundMessage)).scalars().all()
        assert len(msgs) == 2
        assert all(m.message_type == "consultation_invitation" for m in msgs)
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)


def test_duplicate_webhook_does_not_rerun_workflow_and_existing_lead_requalifies(
    client: TestClient, db_session: Session
) -> None:
    """Duplicate replay skips workflow; new event on existing customer requalifies."""
    provider = _RoutingFakeProvider(
        lambda prompt: (
            QualificationExtraction(
                business_need="AI assistant inquiry",
                purchase_intent=PurchaseIntent.LOW,
                decision_maker=DecisionMakerStatus.NO,
                evidence=[
                    EvidenceItem(
                        field_name="purchase_intent",
                        observed_value="low",
                        source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                        exact_quote="student free",
                    )
                ],
            )
            if "student free" in prompt
            else _hot_extraction(quote="250000")
        )
    )
    client.app.dependency_overrides[get_qualification_provider] = lambda: provider
    try:
        # 1. Cold lead via Instagram
        first = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "ig_dup_wf_1",
                "sender_id": "ig_dup_sender",
                "email": "repeat.buyer@example.com",
                "message": "student free project inquiry only",
            },
        )
        assert first.status_code == 201
        lead_id = first.json()["data"]["lead_id"]
        event_id = first.json()["data"]["webhook_event_id"]

        # Exact duplicate replay -> must NOT increment provider.call_count or scores.
        dup = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "ig_dup_wf_1",
                "sender_id": "ig_dup_sender",
                "email": "repeat.buyer@example.com",
                "message": "student free project inquiry only",
            },
        )
        assert dup.status_code == 200
        assert dup.json()["data"]["is_duplicate_event"] is True
        assert provider.call_count == 1

        st_cold = client.get(f"/api/v1/webhooks/events/{event_id}/status").json()
        assert st_cold["classification"] == "cold"
        assert st_cold["selected_route"] == "cold_park"
        assert st_cold["lead_status"] == "parked"

        # 2. Same customer later submits Website enquiry with real enterprise budget -> requalifies!
        second = client.post(
            "/api/v1/webhooks/website",
            json={
                "event_id": "web_requal_2",
                "email": "repeat.buyer@example.com",
                "budget": 250000,
                "timeline": "Within 30 days",
                "message": (
                    "Actually our company needs an AI support chatbot; approved 250000 budget."
                ),
            },
        )
        assert second.status_code == 200
        assert second.json()["data"]["lead_id"] == lead_id
        assert second.json()["data"]["is_new_lead"] is False
        assert provider.call_count == 2

        st_hot = client.get("/api/v1/webhooks/events/web_requal_2/status").json()
        assert st_hot["event_status"] == "completed"
        assert st_hot["classification"] == "hot"
        assert st_hot["selected_route"] == "hot_consultation"
        assert st_hot["lead_status"] == "follow_up_sent"

        lead = db_session.get(Lead, lead_id)
        assert lead is not None
        assert lead.primary_source == "instagram"
        assert (
            db_session.execute(
                select(func.count(Qualification.id)).where(
                    Qualification.lead_id == lead_id
                )
            ).scalar_one()
            == 2
        )
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)


def test_low_confidence_legal_complaint_and_opt_out_policies(
    client: TestClient, db_session: Session
) -> None:
    """Low-confidence & legal threats route to HumanHandoff; opt-out suppresses all outbound."""
    def _policy_handler(prompt: str) -> QualificationExtraction:
        if "low_conf_01" in prompt:
            return QualificationExtraction(
                decision_maker=DecisionMakerStatus.UNKNOWN,
                purchase_intent=PurchaseIntent.UNKNOWN,
                missing_fields=["business_need", "budget", "timeline"],
                evidence=[],
            )
        if "legal_02" in prompt:
            return _hot_extraction(quote="lawyer", include_budget_currency=False)
        return _hot_extraction(quote="stop messaging", include_budget_currency=False)

    provider = _RoutingFakeProvider(_policy_handler)
    client.app.dependency_overrides[get_qualification_provider] = lambda: provider
    try:
        # 1. Low-confidence lead -> human_review
        r_low = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "low_conf_01",
                "sender_id": "ig_low_01",
                "message": "Hi??",
            },
        )
        st_low = client.get(
            f"/api/v1/webhooks/events/{r_low.json()['data']['webhook_event_id']}/status"
        ).json()
        assert st_low["event_status"] == "completed"
        assert st_low["selected_route"] == "human_review"
        assert st_low["human_review_required"] is True
        assert st_low["handoff_id"] is not None
        assert st_low["lead_status"] == "handed_over"

        # 2. Legal threat (even with HOT signals!) -> human_handover
        r_legal = client.post(
            "/api/v1/webhooks/website",
            json={
                "event_id": "legal_02",
                "email": "legal.case@example.com",
                "budget": 250000,
                "timeline": "Within 30 days",
                "message": (
                    "Unacceptable scam! I will contact my lawyer unless we fix this AI chatbot."
                ),
            },
        )
        st_legal = client.get(
            f"/api/v1/webhooks/events/{r_legal.json()['data']['webhook_event_id']}/status"
        ).json()
        assert st_legal["event_status"] == "completed"
        assert st_legal["selected_route"] == "human_handover"
        assert st_legal["human_review_required"] is True
        assert st_legal["lead_status"] == "handed_over"
        handoff = db_session.get(HumanHandoff, st_legal["handoff_id"])
        assert handoff is not None
        assert handoff.reason == "legal_threat"

        # 3. Opt-out -> suppressed, 0 OutboundMessages, subsequent event also suppressed
        r_opt = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "optout_03",
                "sender_id": "ig_optout_03",
                "email": "optout.person@example.com",
                "message": "Stop messaging me immediately, opt out! Need AI chatbot budget 250000.",
            },
        )
        opt_lead_id = r_opt.json()["data"]["lead_id"]
        st_opt = client.get(
            f"/api/v1/webhooks/events/{r_opt.json()['data']['webhook_event_id']}/status"
        ).json()
        assert st_opt["event_status"] == "completed"
        assert st_opt["selected_route"] == "opt_out_suppressed"
        assert st_opt["action_status"] == "suppressed"
        assert st_opt["lead_status"] == "opted_out"

        # Subsequent event on opted-out lead must remain suppressed with 0 outbound messages.
        r_opt_2 = client.post(
            "/api/v1/webhooks/website",
            json={
                "event_id": "optout_04",
                "email": "optout.person@example.com",
                "budget": 250000,
                "timeline": "Within 30 days",
                "message": "250000 AI chatbot followup",
            },
        )
        assert r_opt_2.status_code == 200
        assert (
            db_session.execute(
                select(func.count(OutboundMessage.id)).where(
                    OutboundMessage.lead_id.in_(
                        [
                            r_low.json()["data"]["lead_id"],
                            r_legal.json()["data"]["lead_id"],
                            opt_lead_id,
                        ]
                    )
                )
            ).scalar_one()
            == 0
        )
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)


def test_clarification_creates_awaiting_information_and_followup_completes(
    client: TestClient, db_session: Session
) -> None:
    """Missing commercial info triggers awaiting_information; reply completes scoring."""
    def _clarification_handler(prompt: str) -> QualificationExtraction:
        if "clarify_evt_1" in prompt:
            return QualificationExtraction(
                business_need="AI support chatbot",
                service_category="Conversational AI",
                budget_status=StatusAvailability.UNKNOWN,
                timeline_status=StatusAvailability.UNKNOWN,
                decision_maker=DecisionMakerStatus.UNKNOWN,
                purchase_intent=PurchaseIntent.MEDIUM,
                missing_fields=["budget", "timeline"],
                clarification_questions=[
                    "What is your approximate project budget?",
                    "When would you like to start?",
                ],
                evidence=[
                    EvidenceItem(
                        field_name="business_need",
                        observed_value="AI support chatbot",
                        source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                        exact_quote="AI support chatbot",
                    )
                ],
            )
        return _hot_extraction(quote="250000")

    provider = _RoutingFakeProvider(_clarification_handler)
    client.app.dependency_overrides[get_qualification_provider] = lambda: provider
    try:
        r1 = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "clarify_evt_1",
                "sender_id": "ig_clarify_user",
                "name": "Meera Nair",
                "message": "Hi, we want an AI support chatbot for our store.",
            },
        )
        assert r1.status_code == 201
        lead_id = r1.json()["data"]["lead_id"]
        ev1_id = r1.json()["data"]["webhook_event_id"]

        st1 = client.get(f"/api/v1/webhooks/events/{ev1_id}/status").json()
        assert st1["event_status"] == "awaiting_information"
        assert st1["lead_status"] == "awaiting_information"
        assert st1["selected_route"] == "awaiting_information"
        assert st1["action_status"] == "clarification_simulated"
        assert st1["qualification_id"] is not None
        assert st1["score_id"] is None
        assert st1["classification"] is None

        clarify_msgs = (
            db_session.execute(
                select(OutboundMessage).where(OutboundMessage.lead_id == lead_id)
            )
            .scalars()
            .all()
        )
        assert len(clarify_msgs) == 1
        assert clarify_msgs[0].message_type == "clarification_request"

        # Customer sends second DM answering budget & timeline -> full completion!
        r2 = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "clarify_evt_2",
                "sender_id": "ig_clarify_user",
                "message": (
                    "Our budget is 250000 INR and we want to launch within 30 days. "
                    "I am the founder."
                ),
            },
        )
        assert r2.status_code == 200
        assert r2.json()["data"]["lead_id"] == lead_id
        ev2_id = r2.json()["data"]["webhook_event_id"]

        st2 = client.get(f"/api/v1/webhooks/events/{ev2_id}/status").json()
        assert st2["event_status"] == "completed"
        assert st2["classification"] == "hot"
        assert st2["selected_route"] == "hot_consultation"
        assert st2["lead_status"] == "follow_up_sent"
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)


def test_gemini_failure_recoverable_and_retry_does_not_duplicate_qualification_or_action(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Provider failures mark workflow failed + FailedEvent; retries reuse Qualification."""
    # Phase A: Gemini timeout -> failed workflow + FailedEvent, retry succeeds cleanly.
    should_fail = {"flag": True}

    def _flaky_handler(_prompt: str) -> QualificationExtraction | Exception:
        if should_fail["flag"]:
            return ProviderTimeoutError("Gemini request timed out after 30s.")
        return _hot_extraction(quote="250000")

    provider = _RoutingFakeProvider(_flaky_handler)
    client.app.dependency_overrides[get_qualification_provider] = lambda: provider
    try:
        r_fail = client.post(
            "/api/v1/webhooks/website",
            json={
                "event_id": "retry_timeout_1",
                "name": "Dev Mehta",
                "email": "dev.retry@example.com",
                "budget": 250000,
                "timeline": "Within 30 days",
                "message": "Need an AI support chatbot with budget 250000.",
            },
        )
        assert r_fail.status_code == 201
        ev1_id = r_fail.json()["data"]["webhook_event_id"]
        lead1_id = r_fail.json()["data"]["lead_id"]

        st_fail = client.get(f"/api/v1/webhooks/events/{ev1_id}/status").json()
        assert st_fail["event_status"] == "failed"
        assert st_fail["lead_id"] == lead1_id
        assert st_fail["qualification_id"] is None
        assert st_fail["error_summary"] is not None

        failed_rows = db_session.execute(select(FailedEvent)).scalars().all()
        assert len(failed_rows) == 1
        assert failed_rows[0].status == "open"

        # Recover via controlled retry
        should_fail["flag"] = False
        retry_resp = client.post(f"/api/v1/webhooks/events/{ev1_id}/retry")
        assert retry_resp.status_code == 200
        st_recovered = retry_resp.json()
        assert st_recovered["event_status"] == "completed"
        assert st_recovered["classification"] == "hot"
        assert st_recovered["attempt_count"] == 2

        db_session.expire_all()
        assert db_session.get(FailedEvent, failed_rows[0].id).status == "resolved"  # type: ignore[union-attr]

        # Calling retry again on completed event is a pure idempotent no-op.
        calls_before = provider.call_count
        noop_retry = client.post(f"/api/v1/webhooks/events/{ev1_id}/retry")
        assert noop_retry.status_code == 200
        assert provider.call_count == calls_before
        assert (
            db_session.execute(
                select(func.count(OutboundMessage.id)).where(
                    OutboundMessage.lead_id == lead1_id
                )
            ).scalar_one()
            == 1
        )

        # Phase B: Qualification succeeds, downstream scoring crashes once;
        # retry must reuse Qualification without calling the provider again.
        from app.services import lead_workflow_orchestrator as orchestrator_mod

        real_process = orchestrator_mod.process_lead_pipeline
        boom_once = {"raise": True}

        def _failing_process(db: Session, **kwargs):
            if boom_once["raise"]:
                boom_once["raise"] = False
                raise RuntimeError("Transient scoring failure")
            return real_process(db, **kwargs)

        monkeypatch.setattr(orchestrator_mod, "process_lead_pipeline", _failing_process)

        r_down = client.post(
            "/api/v1/webhooks/instagram",
            json={
                "event_id": "retry_downstream_2",
                "sender_id": "ig_down_2",
                "email": "down.retry@example.com",
                "message": "I need an AI chatbot within 30 days, budget 250000.",
            },
        )
        assert r_down.status_code == 201
        ev2_id = r_down.json()["data"]["webhook_event_id"]
        lead2_id = r_down.json()["data"]["lead_id"]

        st_down = client.get(f"/api/v1/webhooks/events/{ev2_id}/status").json()
        assert st_down["event_status"] == "failed"
        assert st_down["qualification_id"] is not None
        assert st_down["score_id"] is None

        calls_before_retry2 = provider.call_count
        r_retry2 = client.post(f"/api/v1/webhooks/events/{ev2_id}/retry")
        assert r_retry2.status_code == 200
        st_done2 = r_retry2.json()
        assert st_done2["event_status"] == "completed"
        assert st_done2["qualification_id"] == st_down["qualification_id"]
        # Qualification was NOT re-executed on retry!
        assert provider.call_count == calls_before_retry2
        assert (
            db_session.execute(
                select(func.count(Qualification.id)).where(
                    Qualification.lead_id == lead2_id
                )
            ).scalar_one()
            == 1
        )
        assert (
            db_session.execute(
                select(func.count(LeadScore.id)).where(LeadScore.lead_id == lead2_id)
            ).scalar_one()
            == 1
        )
        assert (
            db_session.execute(
                select(func.count(OutboundMessage.id)).where(
                    OutboundMessage.lead_id == lead2_id
                )
            ).scalar_one()
            == 1
        )
        assert (
            db_session.execute(
                select(WebhookEvent.attempt_count).where(WebhookEvent.id == ev2_id)
            ).scalar_one()
            == 2
        )

        assert client.get("/api/v1/webhooks/events/nonexistent_evt/status").status_code == 404
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)
