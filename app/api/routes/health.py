"""Liveness and readiness endpoints for service health monitoring."""

from datetime import UTC, datetime

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.database.session import check_database_connection
from app.dependencies import AppSettings, DBSession
from app.schemas.common import HealthResponse, ReadinessResponse

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Application liveness check",
)
def health_check(settings: AppSettings) -> HealthResponse:
    """Return service liveness status and version metadata."""
    return HealthResponse(
        status="healthy",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        api_version=settings.API_VERSION,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "Database is unreachable or application is not ready.",
        }
    },
    summary="Application readiness and database connectivity check",
)
def readiness_check(settings: AppSettings, db: DBSession) -> ReadinessResponse | JSONResponse:
    """Verify that the application can connect to its configured database."""
    is_connected = check_database_connection(db.get_bind())
    now = datetime.now(UTC)

    if not is_connected:
        payload = ReadinessResponse(
            status="not_ready",
            database="unavailable",
            app_name=settings.APP_NAME,
            version=settings.APP_VERSION,
            timestamp=now,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(mode="json"),
        )

    return ReadinessResponse(
        status="ready",
        database="connected",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        timestamp=now,
    )
