"""CRM read endpoints for leads, activity timelines, and incoming messages."""

from fastapi import APIRouter, Query, status

from app.dependencies import DBSession
from app.schemas.common import ErrorResponse
from app.schemas.lead import (
    LeadActivityListResponse,
    LeadListResponse,
    LeadMessageListResponse,
    LeadSummary,
)
from app.services.lead_query import (
    get_lead_activities,
    get_lead_detail,
    get_lead_messages,
    list_leads,
)

router = APIRouter(prefix="/leads", tags=["Leads"])


@router.get(
    "",
    response_model=LeadListResponse,
    status_code=status.HTTP_200_OK,
    summary="List CRM leads with pagination and optional filters",
)
def get_leads(
    db: DBSession,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    source: str | None = Query(default=None, min_length=1, max_length=100),
    lead_status: str | None = Query(
        default=None, alias="status", min_length=1, max_length=50
    ),
    search: str | None = Query(default=None, min_length=1, max_length=120),
    classification: str | None = Query(default=None, min_length=1, max_length=20),
    sort_by: str = Query(default="created_at", pattern="^(created_at|name|status|score)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
) -> LeadListResponse:
    """Return a paginated, deterministically ordered list of CRM leads."""
    return list_leads(
        db,
        limit=limit,
        offset=offset,
        source=source,
        status=lead_status,
        search=search,
        classification=classification,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/{lead_id}",
    response_model=LeadSummary,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get CRM lead details",
)
def get_lead(lead_id: int, db: DBSession) -> LeadSummary:
    """Return CRM details for a specific lead."""
    return get_lead_detail(db, lead_id)


@router.get(
    "/{lead_id}/activities",
    response_model=LeadActivityListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get chronological activity history for a lead",
)
def list_lead_activities(lead_id: int, db: DBSession) -> LeadActivityListResponse:
    """Return chronological lifecycle activities recorded for a lead."""
    return get_lead_activities(db, lead_id)


@router.get(
    "/{lead_id}/messages",
    response_model=LeadMessageListResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Lead not found.",
        }
    },
    summary="Get incoming enquiry messages for a lead",
)
def list_lead_messages(lead_id: int, db: DBSession) -> LeadMessageListResponse:
    """Return incoming messages stored across webhook events for a lead."""
    return get_lead_messages(db, lead_id)
