"""Tests for QualificationExtraction Pydantic schema, JSON repair, and evidence verification."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.agents.confidence import assess_extraction_confidence
from app.agents.context_builder import QualificationContext
from app.agents.extraction_parser import (
    parse_qualification_json,
    verify_and_reconcile_extraction,
)
from app.agents.qualification_agent import QualificationAgent
from app.providers.base import ProviderResponseError, ProviderResult
from app.schemas.qualification import (
    DecisionMakerStatus,
    EvidenceItem,
    EvidenceSourceType,
    NormalizedTimeline,
    PurchaseIntent,
    QualificationExtraction,
    StatusAvailability,
)


class _StubProvider:
    """Deterministic stub QualificationProvider for unit testing agent validation."""

    def __init__(self, responses: list[str], model_name: str = "gemini-test-model") -> None:
        self._responses = list(responses)
        self._model_name = model_name
        self.calls: int = 0
        self.repair_calls: int = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate_structured_extraction(self, **kwargs) -> ProviderResult:
        self.calls += 1
        return ProviderResult(
            raw_text=self._responses.pop(0),
            model_name=self._model_name,
            latency_ms=12.5,
            input_tokens=100,
            output_tokens=50,
            total_tokens=150,
        )

    def repair_structured_extraction(self, **kwargs) -> ProviderResult:
        self.repair_calls += 1
        return ProviderResult(
            raw_text=self._responses.pop(0),
            model_name=self._model_name,
            latency_ms=8.0,
            input_tokens=80,
            output_tokens=40,
            total_tokens=120,
        )


def _sample_context(*, message: str = "We need an AI chatbot for support.") -> QualificationContext:
    return QualificationContext(
        lead_id=1,
        lead_name="Rahul Sharma",
        lead_email="rahul@example.com",
        lead_phone="+919876543210",
        lead_company=None,
        lead_primary_source="instagram",
        lead_status="new",
        webhook_event_id=10,
        event_source="instagram",
        external_event_id="ig_evt_1",
        external_contact_id="ig_sender_1",
        original_message=message,
        source_metadata={"username": "rahul_biz"},
        received_at=datetime.now(UTC),
    )


def test_schema_valid_and_null_fields() -> None:
    """QualificationExtraction accepts valid structured payloads and null unknowns."""
    full = QualificationExtraction(
        business_need="AI customer support chatbot",
        service_category="Conversational AI",
        requirement_summary="Automate L1 support queries.",
        budget_amount=Decimal("200000"),
        currency="inr",
        budget_period="one_time",
        budget_status=StatusAvailability.KNOWN,
        raw_timeline="next month",
        normalized_timeline=NormalizedTimeline.ONE_TO_THREE_MONTHS,
        timeline_status=StatusAvailability.KNOWN,
        decision_maker=DecisionMakerStatus.YES,
        purchase_intent=PurchaseIntent.HIGH,
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="AI chatbot",
            )
        ],
        extraction_confidence=0.85,
    )
    assert full.currency == "INR"
    assert full.budget_amount == Decimal("200000")

    minimal = QualificationExtraction()
    assert minimal.business_need is None
    assert minimal.budget_amount is None
    assert minimal.budget_status == StatusAvailability.UNKNOWN
    assert minimal.normalized_timeline == NormalizedTimeline.UNKNOWN


def test_schema_rejects_invalid_values_and_extra_fields() -> None:
    """Schema enforces confidence bounds, non-negative finite budget, enums, and extra='forbid'."""
    with pytest.raises(ValidationError):
        QualificationExtraction(extraction_confidence=1.2)

    with pytest.raises(ValidationError):
        QualificationExtraction(extraction_confidence=-0.1)

    with pytest.raises(ValidationError):
        QualificationExtraction(budget_amount=Decimal("-50"))

    with pytest.raises(ValidationError):
        QualificationExtraction(budget_amount=Decimal("NaN"))

    with pytest.raises(ValidationError):
        QualificationExtraction.model_validate({"purchase_intent": "super_hot"})

    with pytest.raises(ValidationError):
        QualificationExtraction.model_validate(
            {"clarification_questions": ["Q1?", "Q2?", "Q3?"]}
        )

    with pytest.raises(ValidationError):
        QualificationExtraction.model_validate({"unexpected_field": "nope"})


def test_evidence_verification_rejects_fabricated_quotes() -> None:
    """Fabricated original_message quotes are rejected and affected fields downgraded."""
    context = _sample_context(message="Hi, I need an AI chatbot for my company.")
    extraction = QualificationExtraction(
        business_need="AI chatbot",
        budget_amount=Decimal("500000"),
        currency="USD",
        budget_status=StatusAvailability.KNOWN,
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="I need an AI chatbot",
            ),
            EvidenceItem(
                field_name="budget_amount",
                observed_value="500000",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="Our approved budget is 500000 USD",
            ),
        ],
    )

    verification = verify_and_reconcile_extraction(extraction, context)
    assert len(verification.verified_evidence) == 1
    assert len(verification.rejected_evidence) == 1
    assert "budget_amount" in verification.unsupported_fields
    assert verification.extraction.budget_amount is None
    assert verification.extraction.budget_status == StatusAvailability.UNKNOWN
    assert "budget_amount" in verification.extraction.missing_fields

    confidence = assess_extraction_confidence(verification)
    assert 0.0 <= confidence.score <= 1.0
    assert confidence.factors["rejected_evidence_count"] == 1


def test_agent_repair_success_and_failure() -> None:
    """Malformed JSON triggers one repair attempt; second failure raises ProviderResponseError."""
    valid_json = QualificationExtraction(
        business_need="AI chatbot for support",
        requirement_summary="Support chatbot",
        purchase_intent=PurchaseIntent.MEDIUM,
        evidence=[
            EvidenceItem(
                field_name="business_need",
                observed_value="AI chatbot for support",
                source_type=EvidenceSourceType.ORIGINAL_MESSAGE,
                exact_quote="AI chatbot for support",
            )
        ],
    ).model_dump_json()

    repair_ok_provider = _StubProvider(["{not valid json", valid_json])
    agent = QualificationAgent(provider=repair_ok_provider, prompt_version="v1")
    result = agent.qualify(_sample_context())

    assert repair_ok_provider.calls == 1
    assert repair_ok_provider.repair_calls == 1
    assert result.repair_attempted is True
    assert result.extraction.business_need == "AI chatbot for support"
    assert result.confidence.factors["repair_attempted"] is True

    # Invalid enum / malformed even after repair raises ProviderResponseError
    repair_fail_provider = _StubProvider(
        ['{"purchase_intent": "hot_lead"}', '{"still": "broken"']
    )
    failing_agent = QualificationAgent(provider=repair_fail_provider, prompt_version="v1")
    with pytest.raises(ProviderResponseError):
        failing_agent.qualify(_sample_context())
    assert repair_fail_provider.repair_calls == 1


def test_parse_qualification_json_strips_markdown_fences() -> None:
    """Parser strips optional ```json code fences before Pydantic validation."""
    raw = '```json\n{"business_need": "Lead automation", "purchase_intent": "high"}\n```'
    parsed = parse_qualification_json(raw)
    assert parsed.business_need == "Lead automation"
    assert parsed.purchase_intent == PurchaseIntent.HIGH
