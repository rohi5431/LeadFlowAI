"""Pydantic v2 schemas for structured AI lead qualification and API responses."""

from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StatusAvailability(StrEnum):
    """Availability and consistency state for extracted budget or timeline fields."""

    KNOWN = "known"
    UNKNOWN = "unknown"
    CONFLICTING = "conflicting"


class NormalizedTimeline(StrEnum):
    """Standardized project timeline buckets."""

    IMMEDIATE = "immediate"
    WITHIN_30_DAYS = "within_30_days"
    ONE_TO_THREE_MONTHS = "one_to_three_months"
    THREE_TO_SIX_MONTHS = "three_to_six_months"
    MORE_THAN_SIX_MONTHS = "more_than_six_months"
    FLEXIBLE = "flexible"
    UNKNOWN = "unknown"


class DecisionMakerStatus(StrEnum):
    """Whether the lead holds purchasing or decision-making authority."""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class PurchaseIntent(StrEnum):
    """Observed level of commercial purchase intent."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"


class EvidenceSourceType(StrEnum):
    """Originating evidence source supporting an extracted qualification claim."""

    ORIGINAL_MESSAGE = "original_message"
    WEBSITE_FORM = "website_form"
    INSTAGRAM_METADATA = "instagram_metadata"
    VERIFIED_CRM = "verified_crm"


def _clean_optional_string(value: object) -> object:
    """Trim whitespace and convert blank strings to None."""
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


class EvidenceItem(BaseModel):
    """Evidence citation linking an extracted field to a verified input source."""

    model_config = ConfigDict(extra="forbid")

    field_name: str = Field(..., min_length=1, max_length=100)
    observed_value: str = Field(..., min_length=1, max_length=1000)
    source_type: EvidenceSourceType
    source_field: str | None = Field(default=None, max_length=100)
    exact_quote: str | None = Field(default=None, max_length=1000)

    @field_validator("field_name", "observed_value", mode="before")
    @classmethod
    def trim_required(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("source_field", "exact_quote", mode="before")
    @classmethod
    def trim_optional(cls, value: object) -> object:
        return _clean_optional_string(value)


class FieldConfidence(BaseModel):
    """Confidence score and brief rationale for an individual extracted field."""

    model_config = ConfigDict(extra="forbid")

    field_name: str = Field(..., min_length=1, max_length=100)
    confidence: float = Field(..., ge=0.0, le=1.0)
    rationale: str | None = Field(default=None, max_length=500)


class RiskSignals(BaseModel):
    """Structured flags for sensitive cases, opt-outs, and prompt injection."""

    model_config = ConfigDict(extra="forbid")

    complaint: bool = False
    legal_threat: bool = False
    abusive_content: bool = False
    human_requested: bool = False
    opt_out_requested: bool = False
    prompt_injection_attempt: bool = False


class QualificationExtraction(BaseModel):
    """Strict structured qualification output schema enforced across LLM responses."""

    model_config = ConfigDict(extra="forbid")

    # A. Business Requirement
    business_need: str | None = Field(
        default=None,
        max_length=1000,
        description="Customer's stated business need or problem to solve.",
    )
    service_category: str | None = Field(
        default=None,
        max_length=255,
        description="Requested service or AI solution category.",
    )
    requirement_summary: str | None = Field(
        default=None,
        max_length=1000,
        description="Concise factual summary of the customer's requirements.",
    )

    # B. Budget
    budget_amount: Decimal | None = Field(
        default=None,
        ge=0,
        description="Numeric budget amount when explicitly known and non-conflicting.",
    )
    currency: str | None = Field(
        default=None,
        max_length=10,
        description="Explicit currency code (e.g., INR, USD, EUR) if stated.",
    )
    budget_period: str | None = Field(
        default=None,
        max_length=100,
        description="Budget cadence such as one_time, monthly, or annual if stated.",
    )
    budget_status: StatusAvailability = Field(
        default=StatusAvailability.UNKNOWN,
        description="Whether budget is known, unknown, or conflicting across sources.",
    )

    # C. Timeline
    raw_timeline: str | None = Field(
        default=None,
        max_length=255,
        description="Exact timeline phrase provided by the customer or form.",
    )
    normalized_timeline: NormalizedTimeline = Field(
        default=NormalizedTimeline.UNKNOWN,
        description="Normalized timeline bucket without over-committing vague dates.",
    )
    timeline_status: StatusAvailability = Field(
        default=StatusAvailability.UNKNOWN,
        description="Whether timeline is known, unknown, or conflicting across sources.",
    )

    # D. Decision Maker
    decision_maker: DecisionMakerStatus = Field(
        default=DecisionMakerStatus.UNKNOWN,
        description="Whether the contact is the decision maker.",
    )

    # E. Business Information
    company_name: str | None = Field(default=None, max_length=255)
    company_location: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=100)
    industry: str | None = Field(default=None, max_length=150)

    # F. Contact Information
    name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)

    # G. Purchase Intent
    purchase_intent: PurchaseIntent = Field(default=PurchaseIntent.UNKNOWN)

    # H. Missing Information
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Critical business qualification fields currently missing or conflicting.",
    )

    # I. Clarification Questions
    clarification_questions: list[str] = Field(
        default_factory=list,
        max_length=2,
        description="At most two natural, personalized follow-up questions for missing info.",
    )

    # J. Evidence
    evidence: list[EvidenceItem] = Field(default_factory=list)

    # K. Confidence
    extraction_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    field_confidences: list[FieldConfidence] = Field(default_factory=list)
    confidence_explanation: str | None = Field(default=None, max_length=1000)

    # L. Risk Signals
    risk_signals: RiskSignals = Field(default_factory=RiskSignals)
    review_reasons: list[str] = Field(default_factory=list)

    @field_validator(
        "business_need",
        "service_category",
        "requirement_summary",
        "currency",
        "budget_period",
        "raw_timeline",
        "company_name",
        "company_location",
        "country",
        "industry",
        "name",
        "email",
        "phone",
        "confidence_explanation",
        mode="before",
    )
    @classmethod
    def clean_optional_fields(cls, value: object) -> object:
        """Trim whitespace and convert empty strings to None."""
        return _clean_optional_string(value)

    @field_validator("currency")
    @classmethod
    def normalize_currency_code(cls, value: str | None) -> str | None:
        """Normalize explicit currency identifiers to uppercase."""
        return value.upper() if value is not None else None

    @field_validator("budget_amount")
    @classmethod
    def validate_finite_budget(cls, value: Decimal | None) -> Decimal | None:
        """Reject non-finite Decimal values."""
        if value is not None and not value.is_finite():
            raise ValueError("budget_amount must be finite.")
        return value


class QualifyLeadRequest(BaseModel):
    """Optional request body when triggering AI qualification on a lead."""

    webhook_event_id: int | None = Field(default=None, ge=1)


class QualificationRunResponse(BaseModel):
    """API response returned after executing lead qualification."""

    lead_id: int
    qualification_id: int
    webhook_event_id: int | None
    extracted_information: dict[str, Any]
    missing_fields: list[str]
    clarification_questions: list[str]
    extraction_confidence: float
    confidence_explanation: str
    confidence_factors: dict[str, Any]
    model_name: str
    prompt_version: str
    risk_flags: RiskSignals
    review_reasons: list[str]
    created_at: datetime


class QualificationSnapshotSummary(BaseModel):
    """Summary item for qualification history listings."""

    id: int
    lead_id: int
    webhook_event_id: int | None
    need: str | None
    budget_amount: Decimal | None
    currency: str | None
    timeline: str | None
    decision_maker: bool | None
    location: str | None
    purchase_intent: str | None
    missing_fields: list[str]
    clarification_questions: list[str]
    extraction_confidence: float | None
    model_name: str | None
    prompt_version: str | None
    risk_flags: RiskSignals
    created_at: datetime


class QualificationHistoryResponse(BaseModel):
    """Chronological qualification history for a lead."""

    lead_id: int
    items: list[QualificationSnapshotSummary]


class QualificationDetailResponse(BaseModel):
    """Detailed qualification snapshot including structured evidence and metadata."""

    id: int
    lead_id: int
    webhook_event_id: int | None
    need: str | None
    budget_amount: Decimal | None
    currency: str | None
    timeline: str | None
    decision_maker: bool | None
    location: str | None
    purchase_intent: str | None
    missing_fields: list[str]
    extracted_fields: dict[str, Any]
    evidence: dict[str, Any]
    clarification_questions: list[str]
    extraction_confidence: float | None
    confidence_explanation: str | None
    confidence_factors: dict[str, Any]
    model_name: str | None
    prompt_version: str | None
    risk_flags: RiskSignals
    review_reasons: list[str]
    created_at: datetime
