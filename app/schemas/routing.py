"""Pydantic v2 schemas for deterministic routing decisions and human review queue."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class RouteDecisionType(StrEnum):
    """Deterministic business routing outcomes."""

    HOT_CONSULTATION = "hot_consultation"
    WARM_FOLLOWUP = "warm_followup"
    COLD_PARK = "cold_park"
    HUMAN_HANDOVER = "human_handover"
    HUMAN_REVIEW = "human_review"
    OPT_OUT_SUPPRESSED = "opt_out_suppressed"


class HandoffReason(StrEnum):
    """Enumerated reasons triggering human handover or review."""

    LOW_CONFIDENCE = "low_confidence"
    COMPLAINT = "complaint"
    LEGAL_THREAT = "legal_threat"
    ABUSIVE_CONTENT = "abusive_content"
    HUMAN_REQUESTED = "human_requested"
    CONFLICTING_IDENTITY_OR_EVIDENCE = "conflicting_identity_or_evidence"
    MESSAGE_LIMIT_EXCEEDED = "message_limit_exceeded"
    REPEATED_PROCESSING_FAILURE = "repeated_processing_failure"


class RoutingDecision(BaseModel):
    """Output of RoutingEngine combining score, confidence, guardrails, and policy."""

    route: RouteDecisionType
    action_type: str
    reason: str
    requires_human: bool = False
    handoff_reason: HandoffReason | None = None
    suppress_communication: bool = False
    suppression_reason: str | None = None
    clarification_question: str | None = None
    booking_url: str | None = None


class RouteLeadRequest(BaseModel):
    """Optional request body for POST /api/v1/leads/{lead_id}/route."""

    score_id: int | None = Field(default=None, ge=1)


class HumanHandoffResponse(BaseModel):
    """Human handover ticket representation."""

    id: int
    lead_id: int
    lead_name: str | None = None
    lead_email: str | None = None
    lead_company: str | None = None
    lead_source: str | None = None
    reason: str
    status: str
    assigned_to: str | None
    resolved_by: str | None
    resolution_note: str | None
    context_snapshot: dict[str, Any]
    created_at: datetime
    resolved_at: datetime | None


class ReviewQueuePagination(BaseModel):
    """Pagination metadata for review queue responses."""

    total: int
    limit: int
    offset: int


class ReviewQueueResponse(BaseModel):
    """Paginated list of human handover tickets."""

    items: list[HumanHandoffResponse]
    pagination: ReviewQueuePagination


class ResolveHandoffRequest(BaseModel):
    """Authorized resolution payload for a pending human handover."""

    reviewer_id: str = Field(..., min_length=1, max_length=255)
    resolution_reason: str = Field(..., min_length=1, max_length=1000)
    target_status: str | None = Field(default=None, min_length=1, max_length=50)
    authorized_reopen: bool = False

    @field_validator("reviewer_id", "resolution_reason", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("target_status", mode="before")
    @classmethod
    def normalize_target_status(cls, value: object) -> object:
        if isinstance(value, str):
            cleaned = value.strip().lower()
            return cleaned or None
        return value
