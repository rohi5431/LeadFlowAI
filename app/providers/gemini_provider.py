"""Gemini qualification provider using the official Google Gen AI Interactions API."""

import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai._interactions import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
    UnprocessableEntityError,
)
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.core.logging import get_logger
from app.providers.base import (
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    ProviderRequestError,
    ProviderResponseError,
    ProviderResult,
    ProviderTimeoutError,
    ProviderTransientError,
)

logger = get_logger(__name__)

_TRANSIENT_HTTP_STATUSES = {408, 429, 500, 502, 503, 504}
_AUTH_HTTP_STATUSES = {401, 403}
_CLIENT_HTTP_STATUSES = {400, 404, 422}


class GeminiQualificationProvider:
    """QualificationProvider backed by Google Gen AI `client.interactions.create()`."""

    def __init__(
        self,
        *,
        api_key: str | None,
        model_name: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else None
        self._model_name = model_name
        self._timeout_seconds = timeout_seconds
        self._max_retries = max(0, max_retries)
        self._client = client

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self._api_key:
            raise ProviderConfigError("Gemini API key is not configured.")
        self._client = genai.Client(api_key=self._api_key)
        return self._client

    @staticmethod
    def _classify_exception(exc: Exception) -> ProviderError:
        """Map Google Gen AI SDK and transport errors into retryable vs permanent categories."""
        if isinstance(exc, ProviderError):
            return exc

        if isinstance(exc, (APITimeoutError, TimeoutError)):
            return ProviderTimeoutError("Gemini request timed out.")

        if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
            return ProviderAuthError("Gemini authentication or permission failed.")

        if isinstance(exc, (BadRequestError, NotFoundError, UnprocessableEntityError)):
            return ProviderRequestError("Gemini rejected the interaction request.")

        if isinstance(exc, (RateLimitError, InternalServerError, APIConnectionError)):
            return ProviderTransientError("Gemini service encountered a transient error.")

        status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        if isinstance(status_code, int):
            if status_code in _AUTH_HTTP_STATUSES:
                return ProviderAuthError("Gemini authentication failed.")
            if status_code in _CLIENT_HTTP_STATUSES:
                return ProviderRequestError("Gemini rejected the interaction request.")
            if status_code in _TRANSIENT_HTTP_STATUSES or status_code >= 500:
                return ProviderTransientError("Gemini service temporarily unavailable.")

        if isinstance(exc, APIStatusError) or isinstance(exc, genai_errors.APIError):
            return ProviderTransientError("Gemini API returned an upstream error.")

        return ProviderTransientError(
            f"Unexpected Gemini communication error ({type(exc).__name__})."
        )

    def _call_interactions_once(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> Any:
        client = self._get_client()
        try:
            return client.interactions.create(
                model=self._model_name,
                system_instruction=system_prompt,
                input=user_prompt,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": json_schema,
                },
                generation_config={"temperature": 0.0},
                timeout=self._timeout_seconds,
                store=False,
            )
        except Exception as exc:
            raise self._classify_exception(exc) from exc

    def _execute_with_retry(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        start = time.perf_counter()
        attempts_used = 0

        retrying = Retrying(
            stop=stop_after_attempt(self._max_retries + 1),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=4.0),
            retry=retry_if_exception_type((ProviderTimeoutError, ProviderTransientError)),
            reraise=True,
        )

        interaction: Any = None
        for attempt in retrying:
            with attempt:
                attempts_used = attempt.retry_state.attempt_number
                interaction = self._call_interactions_once(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                )

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        retry_count = max(0, attempts_used - 1)

        raw_text = getattr(interaction, "output_text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise ProviderResponseError("Gemini returned an empty output_text payload.")

        usage = getattr(interaction, "usage", None)
        input_tokens = getattr(usage, "total_input_tokens", None) if usage else None
        output_tokens = getattr(usage, "total_output_tokens", None) if usage else None
        total_tokens = getattr(usage, "total_tokens", None) if usage else None
        resolved_model = getattr(interaction, "model", None) or self._model_name
        interaction_id = getattr(interaction, "id", None) or None

        return ProviderResult(
            raw_text=raw_text.strip(),
            model_name=str(resolved_model),
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            interaction_id=interaction_id,
            retry_count=retry_count,
        )

    def generate_structured_extraction(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        """Call Gemini Interactions API for structured JSON extraction."""
        return self._execute_with_retry(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=json_schema,
        )

    def repair_structured_extraction(
        self,
        *,
        system_prompt: str,
        original_input: str,
        malformed_output: str,
        validation_errors: str,
        json_schema: dict[str, Any],
    ) -> ProviderResult:
        """Request one schema repair pass when initial JSON validation fails."""
        repair_prompt = (
            "The previous JSON extraction failed schema validation.\n\n"
            f"Validation errors:\n{validation_errors}\n\n"
            "Fix the JSON structure so it strictly satisfies the schema without inventing facts "
            "and return valid JSON only.\n\n"
            f"Original context:\n{original_input}\n\n"
            f"Previous malformed output:\n{malformed_output}"
        )
        return self._execute_with_retry(
            system_prompt=system_prompt,
            user_prompt=repair_prompt,
            json_schema=json_schema,
        )
