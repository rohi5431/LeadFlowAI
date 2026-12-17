"""Provider interface, normalized result metadata, and provider exception types."""

from dataclasses import dataclass
from typing import Any, Protocol


class ProviderError(Exception):
    """Base error raised by LLM qualification providers."""

    def __init__(self, message: str, *, category: str = "provider_error") -> None:
        self.message = message
        self.category = category
        super().__init__(message)


class ProviderConfigError(ProviderError):
    """Raised when required provider configuration or credentials are missing."""

    def __init__(self, message: str = "LLM provider is not configured.") -> None:
        super().__init__(message, category="configuration_error")


class ProviderAuthError(ProviderError):
    """Raised on non-retryable authentication or permission failures."""

    def __init__(self, message: str = "LLM provider authentication failed.") -> None:
        super().__init__(message, category="authentication_error")


class ProviderRequestError(ProviderError):
    """Raised on non-retryable invalid request errors from the provider."""

    def __init__(self, message: str = "LLM provider rejected the request.") -> None:
        super().__init__(message, category="invalid_request")


class ProviderTimeoutError(ProviderError):
    """Raised when an upstream LLM call exceeds the configured timeout."""

    def __init__(self, message: str = "LLM provider request timed out.") -> None:
        super().__init__(message, category="timeout")


class ProviderTransientError(ProviderError):
    """Raised on retryable upstream failures such as rate limits or 5xx errors."""

    def __init__(self, message: str = "LLM provider is temporarily unavailable.") -> None:
        super().__init__(message, category="transient_error")


class ProviderResponseError(ProviderError):
    """Raised when the provider returns empty or schema-invalid output."""

    def __init__(self, message: str = "LLM provider returned an invalid response.") -> None:
        super().__init__(message, category="invalid_response")


@dataclass(frozen=True)
class ProviderResult:
    """Structured output payload and telemetry returned by a QualificationProvider."""

    raw_text: str
    model_name: str
    latency_ms: float
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    interaction_id: str | None = None
    retry_count: int = 0


class QualificationProvider(Protocol):
    """Protocol decoupling qualification orchestration from specific LLM SDKs."""

    @property
    def provider_name(self) -> str:
        """Canonical provider identifier (e.g., 'gemini')."""
        ...

    @property
    def model_name(self) -> str:
        """Configured model identifier."""
        ...

    def generate_structured_extraction(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        """Invoke the LLM to produce structured JSON matching json_schema."""
        ...

    def repair_structured_extraction(
        self,
        *,
        system_prompt: str,
        original_input: str,
        malformed_output: str,
        validation_errors: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        """Perform a single schema-repair invocation for malformed JSON output."""
        ...
