"""QualificationAgent orchestrating prompt loading, extraction, validation, and guardrails."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.agents.clarification import finalize_clarification_questions
from app.agents.confidence import ConfidenceAssessment, assess_extraction_confidence
from app.agents.context_builder import QualificationContext
from app.agents.extraction_parser import (
    VerificationResult,
    parse_qualification_json,
    verify_and_reconcile_extraction,
)
from app.core.guardrails import detect_deterministic_risk_signals, merge_risk_signals
from app.core.logging import get_logger
from app.providers.base import ProviderResponseError, ProviderResult, QualificationProvider
from app.schemas.qualification import QualificationExtraction, RiskSignals

logger = get_logger(__name__)

_PROMPTS_ROOT = Path(__file__).resolve().parents[2] / "prompts" / "qualification"
_DESIGN_COMMENT_RE = re.compile(r"<!--.*?-->\s*", re.DOTALL)


@dataclass(frozen=True)
class QualificationRunOutput:
    """Complete verified output produced by QualificationAgent."""

    extraction: QualificationExtraction
    verification: VerificationResult
    confidence: ConfidenceAssessment
    clarification_questions: list[str]
    deterministic_risk_signals: RiskSignals
    llm_risk_signals: RiskSignals
    model_name: str
    prompt_version: str
    latency_ms: float
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    retry_count: int
    repair_attempted: bool


def load_prompt_pair(prompt_version: str) -> tuple[str, str]:
    """Load versioned system and extraction prompt templates, stripping design notes."""
    version_dir = _PROMPTS_ROOT / prompt_version
    system_path = version_dir / "system.md"
    extraction_path = version_dir / "extraction.md"

    if not system_path.exists() or not extraction_path.exists():
        raise FileNotFoundError(
            f"Prompt version '{prompt_version}' files were not found under {version_dir}."
        )

    system_text = _DESIGN_COMMENT_RE.sub("", system_path.read_text(encoding="utf-8")).strip()
    extraction_text = _DESIGN_COMMENT_RE.sub(
        "", extraction_path.read_text(encoding="utf-8")
    ).strip()
    return system_text, extraction_text


def _render_user_prompt(template: str, context: QualificationContext) -> str:
    """Render structured CRM/source context and delimited untrusted message."""
    lead_context = {
        "lead_id": context.lead_id,
        "name": context.lead_name,
        "email": context.lead_email,
        "phone": context.lead_phone,
        "company": context.lead_company,
        "primary_source": context.lead_primary_source,
        "status": context.lead_status,
    }
    authoritative_source = {
        "event_source": context.event_source,
        "external_event_id": context.external_event_id,
        "external_contact_id": context.external_contact_id,
        "instagram_username": context.instagram_username,
        "website_form_budget": (
            str(context.authoritative_budget)
            if context.authoritative_budget is not None
            else None
        ),
        "website_form_timeline": context.authoritative_timeline,
    }
    conflict_notes = {
        "budget_conflict": context.budget_conflict,
        "timeline_conflict": context.timeline_conflict,
    }

    return template.format(
        lead_context_json=json.dumps(lead_context, indent=2),
        authoritative_source_json=json.dumps(authoritative_source, indent=2),
        conflict_notes_json=json.dumps(conflict_notes, indent=2),
        prior_qualification_json=json.dumps(context.prior_qualifications, indent=2),
        untrusted_message=context.original_message,
    )


class QualificationAgent:
    """Coordinates LLM extraction, one schema repair pass, evidence verification, and guardrails."""

    def __init__(
        self,
        *,
        provider: QualificationProvider,
        prompt_version: str = "v1",
    ) -> None:
        self._provider = provider
        self._prompt_version = prompt_version

    def qualify(self, context: QualificationContext) -> QualificationRunOutput:
        """Execute AI qualification on the supplied QualificationContext."""
        system_prompt, extraction_template = load_prompt_pair(self._prompt_version)
        user_prompt = _render_user_prompt(extraction_template, context)
        json_schema: dict[str, Any] = QualificationExtraction.model_json_schema()

        deterministic_signals = detect_deterministic_risk_signals(context.original_message)

        initial_result: ProviderResult = self._provider.generate_structured_extraction(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=json_schema,
        )

        repair_attempted = False
        active_result = initial_result
        total_latency_ms = initial_result.latency_ms
        total_retries = initial_result.retry_count

        try:
            parsed = parse_qualification_json(initial_result.raw_text)
        except (ValidationError, ValueError) as first_exc:
            repair_attempted = True
            logger.warning(
                "Initial qualification JSON failed validation for lead_id=%s (%s); "
                "attempting one repair",
                context.lead_id,
                type(first_exc).__name__,
            )
            repair_result = self._provider.repair_structured_extraction(
                system_prompt=system_prompt,
                original_input=user_prompt,
                malformed_output=initial_result.raw_text,
                validation_errors=str(first_exc),
                json_schema=json_schema,
            )
            total_latency_ms = round(total_latency_ms + repair_result.latency_ms, 2)
            total_retries += repair_result.retry_count
            active_result = repair_result

            try:
                parsed = parse_qualification_json(repair_result.raw_text)
            except (ValidationError, ValueError) as second_exc:
                raise ProviderResponseError(
                    "LLM output remained schema-invalid after repair attempt."
                ) from second_exc

        llm_signals = parsed.risk_signals.model_copy(deep=True)
        parsed.risk_signals = merge_risk_signals(deterministic_signals, llm_signals)

        if (
            deterministic_signals.prompt_injection_attempt
            and "Prompt injection attempt detected in customer message."
            not in parsed.review_reasons
        ):
            parsed.review_reasons.append(
                "Prompt injection attempt detected in customer message."
            )
        if (
            deterministic_signals.opt_out_requested
            and "Customer opt-out request detected." not in parsed.review_reasons
        ):
            parsed.review_reasons.append("Customer opt-out request detected.")
        if (
            deterministic_signals.legal_threat
            and "Legal threat detected in customer message." not in parsed.review_reasons
        ):
            parsed.review_reasons.append("Legal threat detected in customer message.")

        verification = verify_and_reconcile_extraction(parsed, context)
        clarification_questions = finalize_clarification_questions(
            verification.extraction, context
        )
        verification.extraction.clarification_questions = clarification_questions

        confidence = assess_extraction_confidence(
            verification, repair_attempted=repair_attempted
        )
        verification.extraction.extraction_confidence = confidence.score
        verification.extraction.confidence_explanation = confidence.explanation

        return QualificationRunOutput(
            extraction=verification.extraction,
            verification=verification,
            confidence=confidence,
            clarification_questions=clarification_questions,
            deterministic_risk_signals=deterministic_signals,
            llm_risk_signals=llm_signals,
            model_name=active_result.model_name,
            prompt_version=self._prompt_version,
            latency_ms=total_latency_ms,
            input_tokens=active_result.input_tokens,
            output_tokens=active_result.output_tokens,
            total_tokens=active_result.total_tokens,
            retry_count=total_retries,
            repair_attempted=repair_attempted,
        )
