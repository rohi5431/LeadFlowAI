"""Tests for root metadata, health, readiness, OpenAPI docs, and configuration."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.main import create_app


def test_root_endpoint(client: TestClient) -> None:
    """GET / returns application metadata and documentation URLs."""
    assert isinstance(client, httpx.Client)
    response = client.get("/")

    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "LeadFlow AI"
    assert payload["description"] == "Agentic AI Lead Qualification and Automation Platform."
    assert payload["api_version"] == "v1"
    assert payload["docs_url"] == "/docs"
    assert payload["redoc_url"] == "/redoc"
    assert "DATABASE_URL" not in str(payload)


def test_health_endpoint(client: TestClient) -> None:
    """GET /api/v1/health returns liveness status and version info."""
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["app_name"] == "LeadFlow AI"
    assert payload["api_version"] == "v1"
    assert "version" in payload
    assert "timestamp" in payload


def test_readiness_endpoint_success(client: TestClient) -> None:
    """GET /api/v1/ready returns 200 when database connectivity succeeds."""
    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload == {
        "status": "ready",
        "database": "connected",
        "app_name": "LeadFlow AI",
        "version": payload["version"],
        "timestamp": payload["timestamp"],
    }


def test_readiness_endpoint_unavailable(
    monkeypatch: pytest.MonkeyPatch, db_session: Session
) -> None:
    """GET /api/v1/ready returns 503 without leaking secrets when DB fails."""
    application = create_app()

    def _override_get_db():
        yield db_session

    application.dependency_overrides[
        __import__("app.database.session", fromlist=["get_db"]).get_db
    ] = _override_get_db

    monkeypatch.setattr(
        "app.api.routes.health.check_database_connection",
        lambda _engine=None: False,
    )

    with TestClient(application) as test_client:
        response = test_client.get("/api/v1/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["database"] == "unavailable"
    serialized = str(payload).lower()
    assert "sqlite" not in serialized
    assert "postgres" not in serialized
    assert "traceback" not in serialized


def test_openapi_and_docs_available(client: TestClient) -> None:
    """Swagger UI, ReDoc, and OpenAPI schema endpoints are accessible."""
    openapi_resp = client.get("/openapi.json")
    assert openapi_resp.status_code == 200
    schema = openapi_resp.json()
    assert schema["info"]["title"] == "LeadFlow AI"
    assert "/api/v1/health" in schema["paths"]
    assert "/api/v1/ready" in schema["paths"]

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200

    redoc_resp = client.get("/redoc")
    assert redoc_resp.status_code == 200


def test_environment_configuration_defaults_and_validation(tmp_path: Path) -> None:
    """Configuration validates defaults, PostgreSQL URLs, and missing LLM keys."""
    default_settings = Settings(_env_file=None)
    assert default_settings.APP_NAME == "LeadFlow AI"
    assert default_settings.API_V1_PREFIX == "/api/v1"
    assert default_settings.QUALIFICATION_PROMPT_VERSION == "v2"
    assert default_settings.LLM_API_KEY is None
    assert default_settings.is_sqlite is True

    blank_key_settings = Settings(_env_file=None, LLM_API_KEY="   ")
    assert blank_key_settings.LLM_API_KEY is None

    pg_settings = Settings(
        _env_file=None,
        APP_ENV="PRODUCTION",
        LOG_LEVEL="warning",
        API_V1_PREFIX="/api/v1/",
        DATABASE_URL="postgresql+psycopg2://user:secret@db.example.com:5432/leadflow",
        LLM_API_KEY="test-secret-value",
    )
    assert pg_settings.APP_ENV == "production"
    assert pg_settings.LOG_LEVEL == "WARNING"
    assert pg_settings.API_V1_PREFIX == "/api/v1"
    assert pg_settings.is_sqlite is False
    assert pg_settings.database_backend == "postgresql"
    assert "test-secret-value" not in str(pg_settings.LLM_API_KEY)
    assert pg_settings.LLM_API_KEY.get_secret_value() == "test-secret-value"

    with pytest.raises(ValidationError):
        Settings(_env_file=None, DATABASE_URL="mysql://user:pass@localhost/db")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, API_V1_PREFIX="api/v1")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, LOG_LEVEL="VERBOSE")

    assert not (tmp_path / "should_not_exist.db").exists()
