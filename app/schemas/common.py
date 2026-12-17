"""Common Pydantic schemas for system metadata, health checks, and errors."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Response payload for the root application info endpoint."""

    name: str
    description: str
    version: str
    api_version: str
    environment: str
    docs_url: str
    redoc_url: str


class HealthResponse(BaseModel):
    """Response payload for the liveness health check endpoint."""

    status: Literal["healthy"]
    app_name: str
    version: str
    api_version: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Response payload for the readiness check endpoint."""

    status: Literal["ready", "not_ready"]
    database: Literal["connected", "unavailable"]
    app_name: str
    version: str
    timestamp: datetime


class ErrorDetail(BaseModel):
    """Structured validation issue item."""

    loc: list[str | int]
    msg: str
    type: str


class ErrorBody(BaseModel):
    """Inner error structure returned across all error responses."""

    code: str
    message: str
    details: list[ErrorDetail] | None = Field(default=None)


class ErrorResponse(BaseModel):
    """Top-level error response envelope."""

    error: ErrorBody
