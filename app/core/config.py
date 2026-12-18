"""Centralized application configuration powered by Pydantic Settings."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

SUPPORTED_DB_SCHEMES = {
    "sqlite",
    "postgresql",
    "postgresql+psycopg2",
    "postgresql+psycopg",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    APP_NAME: str = Field(default="LeadFlow AI", min_length=1)
    APP_DESCRIPTION: str = Field(
        default="Agentic AI Lead Qualification and Automation Platform."
    )
    APP_VERSION: str = Field(default="0.1.0", min_length=1)
    API_VERSION: str = Field(default="v1", min_length=1)
    APP_ENV: Literal["development", "staging", "production", "test"] = Field(
        default="development"
    )
    DEBUG: bool = Field(default=True)
    API_V1_PREFIX: str = Field(default="/api/v1")

    DATABASE_URL: str = Field(default="sqlite:///./data/leadflow.db", min_length=1)
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(
        default="INFO"
    )

    LLM_PROVIDER: str = Field(default="gemini", min_length=1)
    LLM_MODEL: str = Field(default="gemini-3.5-flash-lite", min_length=1)
    LLM_API_KEY: SecretStr | None = Field(default=None)
    LLM_TIMEOUT_SECONDS: float = Field(default=30.0, gt=0.0, le=120.0)
    LLM_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    QUALIFICATION_PROMPT_VERSION: str = Field(default="v2", min_length=1)
    LLM_INPUT_COST_PER_1M_TOKENS: float | None = Field(default=None, ge=0.0)
    LLM_OUTPUT_COST_PER_1M_TOKENS: float | None = Field(default=None, ge=0.0)

    @field_validator(
        "LLM_INPUT_COST_PER_1M_TOKENS",
        "LLM_OUTPUT_COST_PER_1M_TOKENS",
        mode="before",
    )
    @classmethod
    def normalize_empty_cost(cls, value: object) -> object:
        """Treat blank cost strings as unset (None)."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    SCORING_RUBRIC_VERSION: str = Field(default="lead_scoring_v1", min_length=1)
    SCORING_CONFIDENCE_THRESHOLD: float = Field(default=0.70, ge=0.0, le=1.0)
    MAX_AUTOMATED_MESSAGES_PER_LEAD: int = Field(default=3, ge=1, le=50)
    CONSULTATION_BOOKING_URL: str | None = Field(default=None)
    SIMULATION_MODE: bool = Field(default=True)
    AUTO_PROCESS_WEBHOOKS: bool = Field(default=True)
    FOLLOW_UP_TEMPLATE_VERSION: str = Field(default="v1", min_length=1)
    CORS_ORIGINS: Annotated[list[str], NoDecode] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> object:
        """Accept comma-separated CORS origins or JSON list."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("["):
                return json.loads(stripped)
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @field_validator(
        "LLM_PROVIDER",
        "QUALIFICATION_PROMPT_VERSION",
        "SCORING_RUBRIC_VERSION",
        "FOLLOW_UP_TEMPLATE_VERSION",
        mode="before",
    )
    @classmethod
    def normalize_lowercase_identifier(cls, value: object) -> object:
        """Normalize provider, rubric, and template identifiers to lowercase."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("CONSULTATION_BOOKING_URL", mode="before")
    @classmethod
    def normalize_empty_booking_url(cls, value: object) -> object:
        """Treat blank booking URLs as unset."""
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("LLM_MODEL", mode="before")
    @classmethod
    def clean_model_name(cls, value: object) -> object:
        """Trim whitespace around configured model names."""
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("APP_ENV", mode="before")
    @classmethod
    def normalize_app_env(cls, value: object) -> object:
        """Normalize environment name to lowercase."""
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("LOG_LEVEL", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Normalize log level to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("API_V1_PREFIX")
    @classmethod
    def validate_api_prefix(cls, value: str) -> str:
        """Ensure the API prefix starts with `/` and has no trailing `/`."""
        cleaned = value.strip()
        if not cleaned.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        if len(cleaned) > 1 and cleaned.endswith("/"):
            cleaned = cleaned.rstrip("/")
        return cleaned

    @field_validator("DATABASE_URL")
    @classmethod
    def validate_database_url(cls, value: str) -> str:
        """Ensure DATABASE_URL parses cleanly and uses a supported backend."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("DATABASE_URL cannot be empty.")
        try:
            parsed = make_url(cleaned)
        except ArgumentError as exc:
            raise ValueError("DATABASE_URL is not a valid SQLAlchemy URL.") from exc

        if parsed.drivername not in SUPPORTED_DB_SCHEMES:
            raise ValueError(
                f"Unsupported database driver '{parsed.drivername}'. "
                f"Supported drivers: {', '.join(sorted(SUPPORTED_DB_SCHEMES))}."
            )
        return cleaned

    @field_validator("LLM_API_KEY", mode="before")
    @classmethod
    def normalize_empty_secret(cls, value: object) -> object:
        """Treat blank LLM_API_KEY values as unset (acceptable in Phase 1)."""
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def is_sqlite(self) -> bool:
        """Return True when configured with a SQLite backend."""
        return make_url(self.DATABASE_URL).get_backend_name() == "sqlite"

    @property
    def database_backend(self) -> str:
        """Return the safe backend name (e.g., 'sqlite' or 'postgresql') without credentials."""
        return make_url(self.DATABASE_URL).get_backend_name()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def validate_settings(settings: Settings | None = None) -> Settings:
    """Validate configuration values explicitly during application startup."""
    active_settings = settings or get_settings()
    # Re-run Pydantic validation to ensure programmatic mutations or overrides stay valid.
    Settings.model_validate(active_settings.model_dump())
    return active_settings
