"""Pydantic v2 schemas for action orchestration, simulated outbound messages, and processing."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.routing import HumanHandoffResponse, RoutingDecision
from app.schemas.scoring import LeadScoreResponse


class OutboundMessageResponse(BaseModel):
    """Persisted outbound message and simulated delivery state."""

    id: int
    lead_id: int
    action_key: str
    channel: str
    message_type: str
    message_body: str
    delivery_status: str
    attempt_count: int
    is_simulated: bool = True
    external_delivery_executed: bool = False
    created_at: datetime
    delivered_at: datetime | None


class OutboundMessageListResponse(BaseModel):
    """Chronological outbound message history for a lead."""

    lead_id: int
    items: list[OutboundMessageResponse]


class ActionExecutionResult(BaseModel):
    """Outcome produced by ActionOrchestrator."""

    action_type: str
    executed: bool
    is_simulated: bool = True
    external_delivery_executed: bool = False
    is_duplicate_action: bool = False
    suppressed: bool = False
    suppression_reason: str | None = None
    lead_status: str
    outbound_message: OutboundMessageResponse | None = None
    handoff: HumanHandoffResponse | None = None


class RouteExecutionResponse(BaseModel):
    """API response returned by POST /api/v1/leads/{lead_id}/route."""

    lead_id: int
    score_id: int
    qualification_id: int | None
    routing: RoutingDecision
    action: ActionExecutionResult


class ProcessLeadRequest(BaseModel):
    """Optional request body for POST /api/v1/leads/{lead_id}/process."""

    qualification_id: int | None = Field(default=None, ge=1)
    include_cold_nurture: bool = False


class ProcessLeadResponse(BaseModel):
    """Complete Phase 4 decision pipeline response."""

    lead_id: int
    qualification_id: int
    score: LeadScoreResponse
    routing: RoutingDecision
    action: ActionExecutionResult
    audit_summary: dict[str, Any]
