"""Pydantic v2 schemas for normalized leads and CRM read endpoints."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class NormalizedLead(BaseModel):
    """Canonical normalized lead payload shared across all ingestion sources."""

    source: str
    external_event_id: str
    external_contact_id: str | None = None
    name: str | None = None
    email: str | None = None
    normalized_email: str | None = None
    phone: str | None = None
    normalized_phone: str | None = None
    company: str | None = None
    message: str
    received_at: datetime
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class LeadSummary(BaseModel):
    """CRM lead summary representation with latest qualification and score snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str | None
    email: str | None
    normalized_email: str | None
    phone: str | None
    normalized_phone: str | None
    company: str | None
    primary_source: str
    status: str
    owner: str | None
    created_at: datetime
    updated_at: datetime
    requirement: str | None = None
    budget_amount: str | None = None
    currency: str | None = None
    timeline: str | None = None
    classification: str | None = None
    numerical_score: int | None = None


class PaginationMeta(BaseModel):
    """Pagination metadata for list endpoints."""

    total: int
    limit: int
    offset: int


class LeadListResponse(BaseModel):
    """Paginated list of CRM leads."""

    items: list[LeadSummary]
    pagination: PaginationMeta


class ActivityResponse(BaseModel):
    """Chronological lead activity record."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    lead_id: int
    event_type: str
    description: str
    metadata: dict[str, Any] = Field(validation_alias="event_metadata")
    created_at: datetime


class LeadActivityListResponse(BaseModel):
    """Activity history response for a single lead."""

    lead_id: int
    items: list[ActivityResponse]


class IncomingMessageResponse(BaseModel):
    """Inbound enquiry message stored from a webhook event."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source: str
    external_event_id: str
    external_contact_id: str | None
    message_text: str | None
    source_metadata: dict[str, Any]
    processing_status: str
    received_at: datetime
    processed_at: datetime | None


class LeadMessageListResponse(BaseModel):
    """Incoming messages response for a single lead."""

    lead_id: int
    items: list[IncomingMessageResponse]
