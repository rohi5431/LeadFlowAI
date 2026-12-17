"""API routes for deterministic routing, full pipeline execution, and outbound history."""

from typing import Annotated

from fastapi import APIRouter, Body, status

from app.dependencies import AppSettings, DBSession
from app.schemas.actions import (
    OutboundMessageListResponse,
    ProcessLeadRequest,
    ProcessLeadResponse,
    RouteExecutionResponse,
)
from app.schemas.common import ErrorResponse
from app.schemas.routing import RouteLeadRequest
from app.services.action_orchestrator import (
    get_lead_outbound_messages,
    process_lead_pipeline,
    route_lead,
)

router = APIRouter(tags=["Routing & Actions"])


@router.post(
    "/leads/{lead_id}/route",
    response_model=RouteExecutionResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead or LeadScore not found.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Status transition conflict.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Lead has no existing LeadScore or invalid linkage.",
        },
    },
    summary="Route a scored lead and execute simulated business action",
)
def trigger_lead_routing(
    lead_id: int,
    db: DBSession,
    settings: AppSettings,
    payload: Annotated[RouteLeadRequest | None, Body()] = None,
) -> RouteExecutionResponse:
    """Route using an existing valid LeadScore and execute idempotent simulated actions."""
    score_id = payload.score_id if payload is not None else None
    return route_lead(
        db,
        lead_id=lead_id,
        score_id=score_id,
        confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
        max_automated_messages=settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
        booking_url=settings.CONSULTATION_BOOKING_URL,
        template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
        simulation_mode=settings.SIMULATION_MODE,
    )


@router.post(
    "/leads/{lead_id}/process",
    response_model=ProcessLeadResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead or Qualification not found.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Status transition conflict.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "No qualification snapshot exists for this lead.",
        },
    },
    summary="Run the full Phase 4 scoring, guardrail, routing, and simulated action pipeline",
)
def process_lead(
    lead_id: int,
    db: DBSession,
    settings: AppSettings,
    payload: Annotated[ProcessLeadRequest | None, Body()] = None,
) -> ProcessLeadResponse:
    """Execute scoring, guardrail checks, routing, and idempotent simulated actions."""
    qualification_id = payload.qualification_id if payload is not None else None
    include_cold_nurture = (
        payload.include_cold_nurture if payload is not None else False
    )
    return process_lead_pipeline(
        db,
        lead_id=lead_id,
        qualification_id=qualification_id,
        rubric_version=settings.SCORING_RUBRIC_VERSION,
        confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
        max_automated_messages=settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
        booking_url=settings.CONSULTATION_BOOKING_URL,
        template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
        simulation_mode=settings.SIMULATION_MODE,
        include_cold_nurture=include_cold_nurture,
    )


@router.get(
    "/leads/{lead_id}/outbound-messages",
    response_model=OutboundMessageListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get outbound message history and simulated delivery status",
)
def list_lead_outbound_messages(
    lead_id: int, db: DBSession
) -> OutboundMessageListResponse:
    """Return chronological outbound messages persisted for a lead."""
    return get_lead_outbound_messages(db, lead_id)
