"""API routes for triggering AI qualification and inspecting qualification snapshots."""

from typing import Annotated

from fastapi import APIRouter, Body, status

from app.dependencies import AppSettings, DBSession, QualificationProviderDep
from app.schemas.common import ErrorResponse
from app.schemas.qualification import (
    QualificationDetailResponse,
    QualificationHistoryResponse,
    QualificationRunResponse,
    QualifyLeadRequest,
)
from app.services.qualification_service import (
    get_lead_qualifications,
    get_qualification_detail,
    qualify_lead,
)

router = APIRouter(tags=["Qualifications"])


@router.post(
    "/leads/{lead_id}/qualify",
    response_model=QualificationRunResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead or webhook event not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Webhook event is ineligible or does not belong to this lead.",
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "Upstream AI provider failed or returned invalid output.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "AI provider is unavailable or credentials are missing.",
        },
    },
    summary="Run AI qualification on a lead",
)
def trigger_lead_qualification(
    lead_id: int,
    db: DBSession,
    settings: AppSettings,
    provider: QualificationProviderDep,
    payload: Annotated[QualifyLeadRequest | None, Body()] = None,
) -> QualificationRunResponse:
    """Execute structured AI qualification for a lead and persist a versioned snapshot."""
    webhook_event_id = payload.webhook_event_id if payload is not None else None
    return qualify_lead(
        db,
        lead_id=lead_id,
        webhook_event_id=webhook_event_id,
        provider=provider,
        prompt_version=settings.QUALIFICATION_PROMPT_VERSION,
        max_retries=settings.LLM_MAX_RETRIES,
    )


@router.get(
    "/leads/{lead_id}/qualifications",
    response_model=QualificationHistoryResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get chronological qualification history for a lead",
)
def list_lead_qualifications(
    lead_id: int, db: DBSession
) -> QualificationHistoryResponse:
    """Return all qualification snapshots recorded for a lead ordered chronologically."""
    return get_lead_qualifications(db, lead_id)


@router.get(
    "/qualifications/{qualification_id}",
    response_model=QualificationDetailResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Qualification snapshot not found.",
        }
    },
    summary="Get detailed qualification snapshot and evidence",
)
def read_qualification_detail(
    qualification_id: int, db: DBSession
) -> QualificationDetailResponse:
    """Return detailed qualification extraction data, confidence, and supporting evidence."""
    return get_qualification_detail(db, qualification_id)
