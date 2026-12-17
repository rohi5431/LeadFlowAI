"""Read-only dashboard, global activity logs, settings, and evaluation report routes."""

from fastapi import APIRouter, Query, status

from app.dependencies import AppSettings, DBSession
from app.schemas.dashboard import (
    DashboardOverviewResponse,
    EvaluationReportsResponse,
    GlobalActivityListResponse,
    SanitizedSettingsResponse,
)
from app.services.dashboard_service import (
    get_dashboard_overview,
    get_evaluation_reports,
    get_sanitized_settings,
    list_global_activities,
)

router = APIRouter(tags=["Dashboard & Evaluation"])


@router.get(
    "/dashboard/overview",
    response_model=DashboardOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Get real-time CRM overview metrics, distributions, and recent activities",
)
def read_dashboard_overview(db: DBSession) -> DashboardOverviewResponse:
    """Return DB-backed overview KPIs, distributions, and activity items."""
    return get_dashboard_overview(db)


@router.get(
    "/dashboard/settings",
    response_model=SanitizedSettingsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get sanitized operational settings snapshot",
)
def read_dashboard_settings(settings: AppSettings) -> SanitizedSettingsResponse:
    """Return read-only sanitized settings metadata with zero secrets exposed."""
    return get_sanitized_settings(settings)


@router.get(
    "/activities",
    response_model=GlobalActivityListResponse,
    status_code=status.HTTP_200_OK,
    summary="List chronological audit activities across all leads",
)
def read_global_activities(
    db: DBSession,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    event_type: str | None = Query(default=None, min_length=1, max_length=100),
    lead_id: int | None = Query(default=None, ge=1),
    search: str | None = Query(default=None, min_length=1, max_length=120),
) -> GlobalActivityListResponse:
    """Return paginated audit activities across all leads."""
    return list_global_activities(
        db,
        limit=limit,
        offset=offset,
        event_type=event_type,
        lead_id=lead_id,
        search=search,
    )


@router.get(
    "/evaluation/reports",
    response_model=EvaluationReportsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get verified Phase 5/6 evaluation reports and prompt comparison metrics",
)
def read_evaluation_reports(settings: AppSettings) -> EvaluationReportsResponse:
    """Return verified evaluation comparison JSON, failures, and run mode labels."""
    return get_evaluation_reports(settings)
