"""Tests for Instagram/Website extraction, data precedence, Hinglish, and clarification."""

from decimal import Decimal

from fastapi.testclient import TestClient

from app.agents.context_builder import QualificationContextBuilder
from app.agents.qualification_agent import QualificationAgent
from app.dependencies import get_qualification_provider
from app.providers.base import ProviderResult
from app.schemas.qualification import (
    DecisionMakerStatus,
    EvidenceItem,
    EvidenceSourceType,
    NormalizedTimeline,
    PurchaseIntent,
    QualificationExtraction,
    StatusAvailability,
)


class _ScriptedFakeProvider:
    """Fake QualificationProvider returning scripted structured JSON extractions."""

    def __init__(self, json_payload: str, model_name: str = "gemini-2.5-flash-test") -> None:
        self._payload = json_payload
        self._model_name = model_name

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate_structured_extraction(self, **kwargs) -> ProviderResult:
        return ProviderResult(
            raw_text=self._payload,
            model_name=self._model_name,
            latency_ms=21.0,
            input_tokens=150,
            output_tokens=90,
            total_tokens=240,
        )

    def repair_structured_extraction(self, **kwargs) -> ProviderResult:
        return self.generate_structured_extraction(**kwargs)


def test_instagram_enquiry_without_contact_details_and_clarification(
    client: TestClient,
) -> None:
    """Instagram message without contacts preserves null fields and caps at 2 questions."""
    ingest_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_q_1",
            "sender_id": "ig_sender_q1",
            "username": "founder_ig",
            "message": "Hi, I need an AI chatbot for my company.",
        },
    )
    assert ingest_resp.status_code == 201
    lead_id = ingest_resp.json()["data"]["lead_id"]

    llm_json = QualificationExtraction(
        business_need="AI chatbot for company",
        service_category="Conversational AI",
        requirement_summary="Customer wants an AI chatbot.",
        purchase_intent=PurchaseIntent.MEDIUM,
        name="Invented Name",
        email="invented@example.com",
        phone="+19999999999",
        clarification_questions=[
            "What is your approximate project budget?",
        ],
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot for my company",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="I need an AI chatbot for my company",
            )
        ],
    ).model_dump_json()

    client.app.dependency_overrides[get_qualification_provider] = (
        lambda: _ScriptedFakeProvider(llm_json)
    )
    try:
        qual_resp = client.post(f"/api/v1/leads/{lead_id}/qualify")
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)

    assert qual_resp.status_code == 200
    body = qual_resp.json()
    assert body["lead_id"] == lead_id
    # Verified CRM contacts were null on Instagram and must NOT be overwritten with LLM guesses.
    assert body["extracted_information"]["contact_info"] == {
        "name": None,
        "email": None,
        "phone": None,
    }
    assert len(body["clarification_questions"]) == 2
    assert "budget" in body["missing_fields"]
    assert "timeline" in body["missing_fields"]


def test_website_structured_budget_and_timeline_precedence(
    client: TestClient,
) -> None:
    """Authoritative website form budget and timeline are preserved and never re-asked."""
    ingest_resp = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_q_1",
            "name": "Rahul Sharma",
            "email": "rahul@example.com",
            "company": "ABC Technologies",
            "message": "I need an AI chatbot.",
            "budget": 200000,
            "timeline": "Within 30 days",
        },
    )
    lead_id = ingest_resp.json()["data"]["lead_id"]

    # Simulate LLM forgetting budget/timeline and even asking redundant questions.
    llm_json = QualificationExtraction(
        business_need="AI chatbot",
        service_category="AI Chatbot",
        decision_maker=DecisionMakerStatus.YES,
        purchase_intent=PurchaseIntent.HIGH,
        clarification_questions=[
            "What is your approximate budget?",
            "What is your target timeline?",
        ],
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="I need an AI chatbot",
            )
        ],
    ).model_dump_json()

    client.app.dependency_overrides[get_qualification_provider] = (
        lambda: _ScriptedFakeProvider(llm_json)
    )
    try:
        qual_resp = client.post(f"/api/v1/leads/{lead_id}/qualify")
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)

    assert qual_resp.status_code == 200
    body = qual_resp.json()
    assert body["extracted_information"]["budget"]["budget_amount"] == "200000"
    assert body["extracted_information"]["budget"]["budget_status"] == "known"
    assert body["extracted_information"]["timeline"]["raw_timeline"] == "Within 30 days"
    assert body["extracted_information"]["timeline"]["normalized_timeline"] == "within_30_days"
    assert body["extracted_information"]["timeline"]["timeline_status"] == "known"
    # Redundant budget & timeline questions must be stripped!
    assert body["clarification_questions"] == []
    assert "budget" not in body["missing_fields"]
    assert "timeline" not in body["missing_fields"]


def test_message_based_budget_timeline_hinglish_and_typos(
    client: TestClient,
) -> None:
    """Message-derived budget, timeline, Hinglish, and noisy typos extract cleanly with evidence."""
    ingest_resp = client.post(
        "/api/v1/webhooks/instagram",
        json={
            "event_id": "ig_hinglish_1",
            "sender_id": "ig_hinglish_sender",
            "message": (
                "Bhai mujhe ek AI chatbt chahiye apni dukan k liye, "
                "budget 2 lakh INR h aur next month start krna h."
            ),
        },
    )
    lead_id = ingest_resp.json()["data"]["lead_id"]

    llm_json = QualificationExtraction(
        business_need="AI chatbot for retail store",
        service_category="Conversational AI",
        budget_amount=Decimal("200000"),
        currency="INR",
        budget_status=StatusAvailability.KNOWN,
        raw_timeline="next month",
        normalized_timeline=NormalizedTimeline.ONE_TO_THREE_MONTHS,
        timeline_status=StatusAvailability.KNOWN,
        purchase_intent=PurchaseIntent.HIGH,
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="AI chatbt chahiye apni dukan k liye",
            ),
            EvidenceItem(
                field_name="budget_amount",
                observed_value="200000 INR",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="budget 2 lakh INR h",
            ),
            EvidenceItem(
                field_name="raw_timeline",
                observed_value="next month",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="next month start krna h",
            ),
        ],
    ).model_dump_json()

    client.app.dependency_overrides[get_qualification_provider] = (
        lambda: _ScriptedFakeProvider(llm_json)
    )
    try:
        qual_resp = client.post(f"/api/v1/leads/{lead_id}/qualify")
    finally:
        client.app.dependency_overrides.pop(get_qualification_provider, None)

    assert qual_resp.status_code == 200
    body = qual_resp.json()
    assert body["extracted_information"]["budget"]["budget_amount"] == "200000"
    assert body["extracted_information"]["budget"]["currency"] == "INR"
    assert body["extracted_information"]["timeline"]["normalized_timeline"] == "one_to_three_months"


def test_conflicting_website_budgets_marked_conflicting(
    client: TestClient, db_session
) -> None:
    """Conflicting structured website budgets across events mark budget as conflicting."""
    first = client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_c_1",
            "email": "conflict.budget@example.com",
            "budget": 100000,
            "timeline": "Within 30 days",
            "message": "Initial inquiry.",
        },
    )
    lead_id = first.json()["data"]["lead_id"]

    client.post(
        "/api/v1/webhooks/website",
        json={
            "event_id": "web_c_2",
            "email": "conflict.budget@example.com",
            "budget": 500000,
            "timeline": "Within 30 days",
            "message": "Updated inquiry.",
        },
    )

    context = QualificationContextBuilder().build(db_session, lead_id=lead_id)
    assert context.budget_conflict is not None
    assert len(context.budget_conflict["observations"]) == 2

    llm_json = QualificationExtraction(
        business_need="AI automation",
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="Updated inquiry",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="Updated inquiry",
            )
        ],
    ).model_dump_json()

    output = QualificationAgent(provider=_ScriptedFakeProvider(llm_json)).qualify(context)
    assert output.extraction.budget_status == StatusAvailability.CONFLICTING
    assert output.extraction.budget_amount is None
    assert "budget" in output.extraction.missing_fields
    assert "budget" in output.verification.conflicts
