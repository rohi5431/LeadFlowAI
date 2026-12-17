"""API routes for listing and resolving the human handover review queue."""

from fastapi import APIRouter, Query, status

from app.dependencies import DBSession
from app.schemas.common import ErrorResponse
from app.schemas.routing import (
    HumanHandoffResponse,
    ResolveHandoffRequest,
    ReviewQueueResponse,
)
from app.services.handoff_service import HandoffService

router = APIRouter(prefix="/review-queue", tags=["Human Review"])


@router.get(
    "",
    response_model=ReviewQueueResponse,
    status_code=status.HTTP_200_OK,
    summary="List human handover review queue",
)
def get_review_queue(
    db: DBSession,
    handoff_status: str | None = Query(
        default="pending", alias="status", min_length=1, max_length=50
    ),
    reason: str | None = Query(default=None, min_length=1, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> ReviewQueueResponse:
    """Return paginated human handovers filtered by status and/or reason."""
    return HandoffService.list_review_queue(
        db,
        status=handoff_status,
        reason=reason,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{handoff_id}/resolve",
    response_model=HumanHandoffResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "HumanHandoff not found.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Handoff already resolved or invalid lead status transition.",
        },
    },
    summary="Resolve a pending human handover",
)
def resolve_review_handoff(
    handoff_id: int,
    payload: ResolveHandoffRequest,
    db: DBSession,
) -> HumanHandoffResponse:
    """Resolve a human handover ticket with reviewer attribution and audit logging."""
    return HandoffService.resolve_handoff(
        db,
        handoff_id,
        reviewer_id=payload.reviewer_id,
        resolution_reason=payload.resolution_reason,
        target_status=payload.target_status,
        authorized_reopen=payload.authorized_reopen,
    )
