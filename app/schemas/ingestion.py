"""Pydantic v2 request and response schemas for webhook lead ingestion."""

import re
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, field_validator

PHONE_ALLOWED_RE = re.compile(r"^\+?[\d\s().-]+$")


def _strip_optional_text(value: object) -> object:
    """Trim whitespace on optional strings and convert blank values to None."""
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _strip_required_text(value: object) -> object:
    """Trim whitespace on required string fields before length validation."""
    if isinstance(value, str):
        return value.strip()
    return value


def _validate_phone_format(value: str | None) -> str | None:
    """Validate phone characters and digit count without assuming country codes."""
    if value is None:
        return None
    if not PHONE_ALLOWED_RE.match(value):
        raise ValueError("Phone number contains invalid characters.")
    digits = "".join(ch for ch in value if ch.isdigit())
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("Phone number must contain between 7 and 15 digits.")
    return value


class InstagramWebhookRequest(BaseModel):
    """Inbound payload schema for Instagram-style lead webhooks."""

    event_id: str = Field(..., min_length=1, max_length=255)
    sender_id: str = Field(..., min_length=1, max_length=255)
    username: str | None = Field(default=None, max_length=255)
    name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None)
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=255)
    message: str = Field(..., min_length=1, max_length=5000)
    timestamp: datetime | None = Field(default=None)

    @field_validator("event_id", "sender_id", "message", mode="before")
    @classmethod
    def clean_required_strings(cls, value: object) -> object:
        """Strip surrounding whitespace from required strings."""
        return _strip_required_text(value)

    @field_validator(
        "username", "name", "email", "phone", "company", mode="before"
    )
    @classmethod
    def clean_optional_strings(cls, value: object) -> object:
        """Strip whitespace and convert blank strings to None."""
        return _strip_optional_text(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        """Validate optional phone number format."""
        return _validate_phone_format(value)


class WebsiteWebhookRequest(BaseModel):
    """Inbound payload schema for website contact form webhooks."""

    event_id: str = Field(..., min_length=1, max_length=255)
    name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None)
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=255)
    message: str = Field(..., min_length=1, max_length=5000)
    budget: Decimal | None = Field(default=None, ge=0)
    timeline: str | None = Field(default=None, max_length=255)
    timestamp: datetime | None = Field(default=None)

    @field_validator("event_id", "message", mode="before")
    @classmethod
    def clean_required_strings(cls, value: object) -> object:
        """Strip surrounding whitespace from required strings."""
        return _strip_required_text(value)

    @field_validator(
        "name", "email", "phone", "company", "timeline", mode="before"
    )
    @classmethod
    def clean_optional_strings(cls, value: object) -> object:
        """Strip whitespace and convert blank strings to None."""
        return _strip_optional_text(value)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        """Validate optional phone number format."""
        return _validate_phone_format(value)

    @field_validator("budget")
    @classmethod
    def validate_finite_budget(cls, value: Decimal | None) -> Decimal | None:
        """Reject non-finite Decimal values such as NaN or Infinity."""
        if value is not None and not value.is_finite():
            raise ValueError("Budget must be a finite non-negative number.")
        return value


class WebhookIngestionData(BaseModel):
    """Result data returned upon webhook ingestion."""

    lead_id: int
    source: str
    status: str
    is_new_lead: bool
    is_duplicate_event: bool
    webhook_event_id: int | None = None
    external_event_id: str | None = None
    workflow_status: str = "received"
    workflow_execution_key: str | None = None


class WebhookIngestionResponse(BaseModel):
    """Standard response envelope for webhook ingestion endpoints."""

    success: bool = True
    message: str
    data: WebhookIngestionData


class WebhookWorkflowStatusResponse(BaseModel):
    """Sanitized status view for post-capture automated workflow orchestration."""

    webhook_event_id: int
    source: str
    external_event_id: str
    workflow_execution_key: str | None = None
    event_status: str
    ingestion_status: str
    lead_id: int | None = None
    lead_status: str | None = None
    qualification_id: int | None = None
    score_id: int | None = None
    numerical_score: int | None = None
    classification: str | None = None
    selected_route: str | None = None
    action_status: str | None = None
    human_review_required: bool = False
    handoff_id: int | None = None
    handoff_status: str | None = None
    attempt_count: int = 0
    error_summary: str | None = None
    received_at: datetime
    workflow_started_at: datetime | None = None
    workflow_completed_at: datetime | None = None
