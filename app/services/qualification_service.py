"""Application service orchestrating AI lead qualification, persistence, and history."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.context_builder import QualificationContext, QualificationContextBuilder
from app.agents.qualification_agent import QualificationAgent, QualificationRunOutput
from app.core.config import Settings
from app.core.exceptions import (
    BadGatewayError,
    ResourceNotFoundError,
    ServiceUnavailableError,
)
from app.core.guardrails import mask_email, mask_phone
from app.core.logging import get_logger
from app.database.models import Activity, FailedEvent, Lead, Qualification
from app.providers.base import (
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    QualificationProvider,
)
from app.providers.gemini_provider import GeminiQualificationProvider
from app.schemas.qualification import (
    DecisionMakerStatus,
    NormalizedTimeline,
    QualificationDetailResponse,
    QualificationHistoryResponse,
    QualificationRunResponse,
    QualificationSnapshotSummary,
    RiskSignals,
)

logger = get_logger(__name__)


def build_qualification_provider(settings: Settings) -> QualificationProvider:
    """Instantiate the configured QualificationProvider from centralized settings."""
    if settings.LLM_PROVIDER != "gemini":
        raise ServiceUnavailableError(
            f"Unsupported LLM provider '{settings.LLM_PROVIDER}'."
        )
    api_key = (
        settings.LLM_API_KEY.get_secret_value()
        if settings.LLM_API_KEY is not None
        else None
    )
    return GeminiQualificationProvider(
        api_key=api_key,
        model_name=settings.LLM_MODEL,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
        max_retries=settings.LLM_MAX_RETRIES,
    )


def _serialize_extracted_fields(output: QualificationRunOutput) -> dict[str, Any]:
    """Build a JSON-serializable extracted_fields snapshot from QualificationRunOutput."""
    ext = output.extraction
    return {
        "business_requirement": {
            "business_need": ext.business_need,
            "service_category": ext.service_category,
            "requirement_summary": ext.requirement_summary,
        },
        "budget": {
            "budget_amount": str(ext.budget_amount) if ext.budget_amount is not None else None,
            "currency": ext.currency,
            "budget_period": ext.budget_period,
            "budget_status": ext.budget_status.value,
        },
        "timeline": {
            "raw_timeline": ext.raw_timeline,
            "normalized_timeline": ext.normalized_timeline.value,
            "timeline_status": ext.timeline_status.value,
        },
        "decision_maker": ext.decision_maker.value,
        "business_info": {
            "company_name": ext.company_name,
            "company_location": ext.company_location,
            "country": ext.country,
            "industry": ext.industry,
        },
        "contact_info": {
            "name": ext.name,
            "email": ext.email,
            "phone": ext.phone,
        },
        "purchase_intent": ext.purchase_intent.value,
        "clarification_questions": list(output.clarification_questions),
        "risk_flags": ext.risk_signals.model_dump(mode="json"),
        "deterministic_risk_signals": output.deterministic_risk_signals.model_dump(
            mode="json"
        ),
        "llm_risk_signals": output.llm_risk_signals.model_dump(mode="json"),
        "review_reasons": list(ext.review_reasons),
        "confidence_explanation": output.confidence.explanation,
        "confidence_factors": output.confidence.factors,
        "conflicts": output.verification.conflicts,
        "telemetry": {
            "latency_ms": output.latency_ms,
            "input_tokens": output.input_tokens,
            "output_tokens": output.output_tokens,
            "total_tokens": output.total_tokens,
            "retry_count": output.retry_count,
            "repair_attempted": output.repair_attempted,
        },
    }


def _record_qualification_failure(
    db: Session,
    *,
    context: QualificationContext,
    error_type: str,
    error_message: str,
    error_category: str,
    model_name: str,
    prompt_version: str,
    retry_count: int = 0,
) -> None:
    """Persist FailedEvent and qualification.failed Activity after transaction rollback."""
    try:
        db.add(
            FailedEvent(
                event_type="qualification",
                event_reference=f"lead:{context.lead_id}:event:{context.webhook_event_id}",
                error_type=error_type,
                error_message=error_message,
                retry_count=retry_count,
                status="open",
            )
        )
        db.add(
            Activity(
                lead_id=context.lead_id,
                event_type="qualification.failed",
                description="AI qualification failed during processing.",
                event_metadata={
                    "webhook_event_id": context.webhook_event_id,
                    "error_category": error_category,
                    "model_name": model_name,
                    "prompt_version": prompt_version,
                },
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.error(
            "Failed to persist qualification failure audit record for lead_id=%s",
            context.lead_id,
        )


def qualify_lead(
    db: Session,
    *,
    lead_id: int,
    webhook_event_id: int | None,
    provider: QualificationProvider,
    prompt_version: str,
    max_retries: int = 0,
) -> QualificationRunResponse:
    """Run AI qualification on a lead, persist snapshot and activities, and return result."""
    context = QualificationContextBuilder().build(
        db, lead_id=lead_id, webhook_event_id=webhook_event_id
    )

    logger.info(
        "Qualification started (lead_id=%s, webhook_event_id=%s, model=%s, "
        "prompt_version=%s, email=%s, phone=%s)",
        context.lead_id,
        context.webhook_event_id,
        provider.model_name,
        prompt_version,
        mask_email(context.lead_email),
        mask_phone(context.lead_phone),
    )

    agent = QualificationAgent(provider=provider, prompt_version=prompt_version)

    try:
        output = agent.qualify(context)
    except (ProviderConfigError, ProviderAuthError) as exc:
        db.rollback()
        _record_qualification_failure(
            db,
            context=context,
            error_type=type(exc).__name__,
            error_message=exc.message,
            error_category=exc.category,
            model_name=provider.model_name,
            prompt_version=prompt_version,
            retry_count=0,
        )
        logger.error(
            "Qualification provider unavailable (lead_id=%s, model=%s, "
            "prompt_version=%s, failure_category=%s)",
            context.lead_id,
            provider.model_name,
            prompt_version,
            exc.category,
        )
        raise ServiceUnavailableError(exc.message) from exc
    except ProviderError as exc:
        db.rollback()
        _record_qualification_failure(
            db,
            context=context,
            error_type=type(exc).__name__,
            error_message=exc.message,
            error_category=exc.category,
            model_name=provider.model_name,
            prompt_version=prompt_version,
            retry_count=max_retries if exc.category in ("timeout", "transient_error") else 0,
        )
        logger.error(
            "Qualification provider failed (lead_id=%s, model=%s, "
            "prompt_version=%s, failure_category=%s)",
            context.lead_id,
            provider.model_name,
            prompt_version,
            exc.category,
        )
        raise BadGatewayError(exc.message) from exc
    except Exception as exc:
        db.rollback()
        _record_qualification_failure(
            db,
            context=context,
            error_type=type(exc).__name__,
            error_message="Unexpected error during qualification execution.",
            error_category="internal_error",
            model_name=provider.model_name,
            prompt_version=prompt_version,
        )
        logger.exception(
            "Unexpected qualification failure (lead_id=%s, model=%s, prompt_version=%s)",
            context.lead_id,
            provider.model_name,
            prompt_version,
        )
        raise

    ext = output.extraction
    decision_maker_bool: bool | None
    if ext.decision_maker == DecisionMakerStatus.YES:
        decision_maker_bool = True
    elif ext.decision_maker == DecisionMakerStatus.NO:
        decision_maker_bool = False
    else:
        decision_maker_bool = None

    timeline_str = ext.raw_timeline or (
        ext.normalized_timeline.value
        if ext.normalized_timeline != NormalizedTimeline.UNKNOWN
        else None
    )
    location_str = ext.company_location or ext.country

    extracted_fields_payload = _serialize_extracted_fields(output)
    evidence_payload = {
        "items": [e.model_dump(mode="json") for e in output.verification.verified_evidence],
        "rejected": output.verification.rejected_evidence,
        "unsupported_fields": output.verification.unsupported_fields,
    }

    try:
        qualification = Qualification(
            lead_id=context.lead_id,
            webhook_event_id=context.webhook_event_id,
            need=ext.business_need,
            budget_amount=ext.budget_amount,
            currency=ext.currency,
            timeline=timeline_str,
            decision_maker=decision_maker_bool,
            location=location_str,
            purchase_intent=ext.purchase_intent.value,
            missing_fields=list(ext.missing_fields),
            extracted_fields=extracted_fields_payload,
            evidence=evidence_payload,
            extraction_confidence=output.confidence.score,
            model_name=output.model_name,
            prompt_version=output.prompt_version,
        )
        db.add(qualification)
        db.flush()

        db.add(
            Activity(
                lead_id=context.lead_id,
                event_type="qualification.started",
                description="AI qualification initiated for lead enquiry.",
                event_metadata={
                    "webhook_event_id": context.webhook_event_id,
                    "model_name": output.model_name,
                    "prompt_version": output.prompt_version,
                },
            )
        )
        db.add(
            Activity(
                lead_id=context.lead_id,
                event_type="qualification.completed",
                description="AI qualification snapshot persisted.",
                event_metadata={
                    "qualification_id": qualification.id,
                    "webhook_event_id": context.webhook_event_id,
                    "extraction_confidence": output.confidence.score,
                    "model_name": output.model_name,
                    "prompt_version": output.prompt_version,
                    "repair_attempted": output.repair_attempted,
                },
            )
        )
        if output.clarification_questions:
            db.add(
                Activity(
                    lead_id=context.lead_id,
                    event_type="qualification.clarification_needed",
                    description=(
                        "Clarification questions generated for missing qualification fields."
                    ),
                    event_metadata={
                        "qualification_id": qualification.id,
                        "question_count": len(output.clarification_questions),
                        "missing_fields": list(ext.missing_fields),
                    },
                )
            )

        db.commit()
        db.refresh(qualification)
    except Exception:
        db.rollback()
        raise

    logger.info(
        "Qualification completed (qualification_id=%s, lead_id=%s, model=%s, prompt_version=%s, "
        "latency_ms=%s, input_tokens=%s, output_tokens=%s, total_tokens=%s, retry_count=%s, "
        "validation_result=%s, verified_evidence=%s, rejected_evidence=%s, confidence=%s)",
        qualification.id,
        context.lead_id,
        output.model_name,
        output.prompt_version,
        output.latency_ms,
        output.input_tokens,
        output.output_tokens,
        output.total_tokens,
        output.retry_count,
        "repaired" if output.repair_attempted else "valid",
        len(output.verification.verified_evidence),
        len(output.verification.rejected_evidence),
        output.confidence.score,
    )

    return QualificationRunResponse(
        lead_id=context.lead_id,
        qualification_id=qualification.id,
        webhook_event_id=context.webhook_event_id,
        extracted_information=extracted_fields_payload,
        missing_fields=list(ext.missing_fields),
        clarification_questions=list(output.clarification_questions),
        extraction_confidence=output.confidence.score,
        confidence_explanation=output.confidence.explanation,
        confidence_factors=output.confidence.factors,
        model_name=output.model_name,
        prompt_version=output.prompt_version,
        risk_flags=ext.risk_signals,
        review_reasons=list(ext.review_reasons),
        created_at=qualification.created_at,
    )


def _extract_risk_flags(extracted_fields: dict[str, Any]) -> RiskSignals:
    raw_flags = extracted_fields.get("risk_flags")
    if isinstance(raw_flags, dict):
        return RiskSignals.model_validate(raw_flags)
    return RiskSignals()


def get_lead_qualifications(
    db: Session, lead_id: int
) -> QualificationHistoryResponse:
    """Return chronological qualification snapshots for a given lead."""
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

    stmt = (
        select(Qualification)
        .where(Qualification.lead_id == lead_id)
        .order_by(Qualification.created_at.asc(), Qualification.id.asc())
    )
    rows = db.execute(stmt).scalars().all()

    items = [
        QualificationSnapshotSummary(
            id=row.id,
            lead_id=row.lead_id,
            webhook_event_id=row.webhook_event_id,
            need=row.need,
            budget_amount=row.budget_amount,
            currency=row.currency,
            timeline=row.timeline,
            decision_maker=row.decision_maker,
            location=row.location,
            purchase_intent=row.purchase_intent,
            missing_fields=list(row.missing_fields or []),
            clarification_questions=list(
                (row.extracted_fields or {}).get("clarification_questions", [])
            ),
            extraction_confidence=row.extraction_confidence,
            model_name=row.model_name,
            prompt_version=row.prompt_version,
            risk_flags=_extract_risk_flags(row.extracted_fields or {}),
            created_at=row.created_at,
        )
        for row in rows
    ]

    return QualificationHistoryResponse(lead_id=lead_id, items=items)


def get_qualification_detail(
    db: Session, qualification_id: int
) -> QualificationDetailResponse:
    """Return full qualification snapshot details and supporting evidence."""
    row = db.get(Qualification, qualification_id)
    if row is None:
        raise ResourceNotFoundError(
            f"Qualification {qualification_id} was not found."
        )

    fields = row.extracted_fields or {}
    return QualificationDetailResponse(
        id=row.id,
        lead_id=row.lead_id,
        webhook_event_id=row.webhook_event_id,
        need=row.need,
        budget_amount=row.budget_amount,
        currency=row.currency,
        timeline=row.timeline,
        decision_maker=row.decision_maker,
        location=row.location,
        purchase_intent=row.purchase_intent,
        missing_fields=list(row.missing_fields or []),
        extracted_fields=fields,
        evidence=row.evidence or {},
        clarification_questions=list(fields.get("clarification_questions", [])),
        extraction_confidence=row.extraction_confidence,
        confidence_explanation=fields.get("confidence_explanation"),
        confidence_factors=dict(fields.get("confidence_factors", {})),
        model_name=row.model_name,
        prompt_version=row.prompt_version,
        risk_flags=_extract_risk_flags(fields),
        review_reasons=list(fields.get("review_reasons", [])),
        created_at=row.created_at,
    )
