"""Application exception classes and centralized FastAPI error handlers."""

from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger

logger = get_logger(__name__)


class LeadFlowError(Exception):
    """Base application exception with HTTP status and machine-readable error code."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        error_code: str = "leadflow_error",
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        super().__init__(message)


class ConfigurationError(LeadFlowError):
    """Raised when required application configuration is invalid."""

    def __init__(self, message: str = "Invalid application configuration.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="configuration_error",
        )


class DatabaseConnectionError(LeadFlowError):
    """Raised when the database cannot be reached or fails readiness checks."""

    def __init__(self, message: str = "Database is currently unavailable.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="database_unavailable",
        )


class ResourceNotFoundError(LeadFlowError):
    """Raised when a requested domain record does not exist."""

    def __init__(self, message: str = "Requested resource was not found.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_404_NOT_FOUND,
            error_code="not_found",
        )


class ConflictError(LeadFlowError):
    """Raised when an operation violates a uniqueness or state constraint."""

    def __init__(self, message: str = "Resource conflict detected.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_409_CONFLICT,
            error_code="conflict",
        )


class UnprocessableEntityError(LeadFlowError):
    """Raised when a semantically valid request cannot be processed."""

    def __init__(self, message: str = "Request could not be processed.") -> None:
        super().__init__(
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            error_code="unprocessable_entity",
        )


class BadGatewayError(LeadFlowError):
    """Raised when an upstream AI provider returns an invalid or failed response."""

    def __init__(
        self, message: str = "Upstream AI provider request failed."
    ) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_502_BAD_GATEWAY,
            error_code="provider_bad_gateway",
        )


class ServiceUnavailableError(LeadFlowError):
    """Raised when a required upstream integration or credential is unavailable."""

    def __init__(
        self, message: str = "Required AI service is currently unavailable."
    ) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            error_code="service_unavailable",
        )


def _error_payload(
    code: str,
    message: str,
    details: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a consistent JSON error envelope."""
    error_body: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error_body["details"] = details
    return {"error": error_body}


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application."""

    @app.exception_handler(LeadFlowError)
    async def handle_leadflow_error(
        request: Request, exc: LeadFlowError
    ) -> JSONResponse:
        logger.warning(
            "Application error on %s %s: [%s] %s",
            request.method,
            request.url.path,
            exc.error_code,
            exc.message,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.error_code, exc.message),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        logger.warning(
            "HTTP %s on %s %s",
            exc.status_code,
            request.method,
            request.url.path,
        )
        detail_message = (
            exc.detail if isinstance(exc.detail, str) else "HTTP request failed."
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload("http_error", detail_message),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_details = [
            {
                "loc": list(err.get("loc", ())),
                "msg": err.get("msg", "Invalid value."),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        logger.warning(
            "Validation error on %s %s (%d issue(s))",
            request.method,
            request.url.path,
            len(sanitized_details),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_payload(
                "validation_error",
                "Request validation failed.",
                details=sanitized_details,
            ),
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_sqlalchemy_error(
        request: Request, exc: SQLAlchemyError
    ) -> JSONResponse:
        logger.error(
            "Database error on %s %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=_error_payload(
                "database_error",
                "A database error occurred while processing the request.",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled error on %s %s: %s",
            request.method,
            request.url.path,
            type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_payload(
                "internal_server_error",
                "An unexpected internal error occurred.",
            ),
        )
