"""API routes for deterministic lead scoring and score history inspection."""

from typing import Annotated

from fastapi import APIRouter, Body, status

from app.dependencies import AppSettings, DBSession
from app.schemas.common import ErrorResponse
from app.schemas.scoring import (
    LeadScoreDetailResponse,
    LeadScoreHistoryResponse,
    LeadScoreResponse,
    ScoreLeadRequest,
)
from app.services.lead_scoring import (
    get_lead_scores,
    get_score_detail,
    score_lead,
)

router = APIRouter(tags=["Scoring"])


@router.post(
    "/leads/{lead_id}/score",
    response_model=LeadScoreResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead or qualification snapshot not found.",
        },
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": (
                "No qualification snapshot exists or qualification belongs to another lead."
            ),
        },
    },
    summary="Calculate and persist deterministic lead score",
)
def trigger_lead_scoring(
    lead_id: int,
    db: DBSession,
    settings: AppSettings,
    payload: Annotated[ScoreLeadRequest | None, Body()] = None,
) -> LeadScoreResponse:
    """Compute and store a deterministic LeadScore from the latest qualification."""
    qualification_id = payload.qualification_id if payload is not None else None
    return score_lead(
        db,
        lead_id=lead_id,
        qualification_id=qualification_id,
        rubric_version=settings.SCORING_RUBRIC_VERSION,
    )


@router.get(
    "/leads/{lead_id}/scores",
    response_model=LeadScoreHistoryResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get chronological lead score history",
)
def list_lead_scores(lead_id: int, db: DBSession) -> LeadScoreHistoryResponse:
    """Return complete historical score snapshots for a lead."""
    return get_lead_scores(db, lead_id)


@router.get(
    "/scores/{score_id}",
    response_model=LeadScoreDetailResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "LeadScore not found.",
        }
    },
    summary="Get detailed lead score signals and explanation",
)
def read_score_detail(score_id: int, db: DBSession) -> LeadScoreDetailResponse:
    """Return detailed scoring explanation and signal breakdown for a score snapshot."""
    return get_score_detail(db, score_id)
