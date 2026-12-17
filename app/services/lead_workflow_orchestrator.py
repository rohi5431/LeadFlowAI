"""End-to-end automatic post-capture workflow orchestrator.

Connects Capture -> Normalize -> Deduplicate -> Store -> Qualify -> Score -> Route -> Act
using existing application services with atomic state transitions, idempotency,
clarification awaiting-information handling, and recoverable failure tracking.

Note on local execution model:
FastAPI in-process BackgroundTasks are used to execute post-capture workflows outside
the webhook HTTP request lifecycle with a dedicated new SQLAlchemy session. This is
suitable for local demonstration and evaluation, not as a durable distributed queue.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.actions.message_generator import generate_followup_message
from app.actions.simulated_delivery import SimulatedDeliveryService
from app.core.config import Settings
from app.core.exceptions import LeadFlowError, ResourceNotFoundError
from app.core.logging import get_logger
from app.database.base import utc_now
from app.database.models import (
    Activity,
    FailedEvent,
    HumanHandoff,
    Lead,
    LeadScore,
    OutboundMessage,
    Qualification,
    WebhookEvent,
)
from app.providers.base import QualificationProvider
from app.schemas.ingestion import WebhookWorkflowStatusResponse
from app.schemas.routing import HandoffReason, RouteDecisionType
from app.services.action_orchestrator import (
    _preferred_channel,
    build_action_key,
    count_automated_messages,
    process_lead_pipeline,
)
from app.services.handoff_service import HandoffService
from app.services.qualification_service import build_qualification_provider, qualify_lead
from app.services.status_manager import LeadStatus, StatusManager

logger = get_logger(__name__)

_ACTIVE_WORKFLOW_STATES = ("received", "pending", "processing")
_RETRYABLE_WORKFLOW_STATES = ("received", "pending", "failed")


def build_workflow_execution_key(source: str, external_event_id: str) -> str:
    """Return the deterministic unique workflow execution key for a webhook event."""
    return f"wf:{source.strip().lower()}:{external_event_id.strip()}"


def resolve_webhook_event(db: Session, event_ref: int | str) -> WebhookEvent:
    """Resolve a WebhookEvent by numeric ID or unique/latest external_event_id."""
    if isinstance(event_ref, int):
        event = db.get(WebhookEvent, event_ref)
        if event is None:
            raise ResourceNotFoundError(f"WebhookEvent {event_ref} was not found.")
        return event

    cleaned = event_ref.strip()
    if cleaned.isdigit():
        event = db.get(WebhookEvent, int(cleaned))
        if event is not None:
            return event

    stmt = (
        select(WebhookEvent)
        .where(WebhookEvent.external_event_id == cleaned)
        .order_by(WebhookEvent.received_at.desc(), WebhookEvent.id.desc())
        .limit(1)
    )
    event = db.execute(stmt).scalar_one_or_none()
    if event is None:
        raise ResourceNotFoundError(f"WebhookEvent '{event_ref}' was not found.")
    return event


def _get_event_qualification(db: Session, event: WebhookEvent) -> Qualification | None:
    if event.lead_id is None:
        return None
    stmt = (
        select(Qualification)
        .where(
            Qualification.lead_id == event.lead_id,
            Qualification.webhook_event_id == event.id,
        )
        .order_by(Qualification.created_at.desc(), Qualification.id.desc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def _get_score_for_qualification(
    db: Session, lead_id: int, qualification_id: int
) -> LeadScore | None:
    stmt = (
        select(LeadScore)
        .where(
            LeadScore.lead_id == lead_id,
            LeadScore.qualification_id == qualification_id,
        )
        .order_by(LeadScore.created_at.desc(), LeadScore.id.desc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def _get_relevant_handoff(
    db: Session,
    *,
    lead_id: int,
    qualification_id: int | None,
) -> HumanHandoff | None:
    rows = (
        db.execute(
            select(HumanHandoff)
            .where(HumanHandoff.lead_id == lead_id)
            .order_by(HumanHandoff.created_at.desc(), HumanHandoff.id.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    if qualification_id is not None:
        for row in rows:
            snap = row.context_snapshot or {}
            if snap.get("qualification_id") == qualification_id:
                return row
    for row in rows:
        if row.status in ("pending", "in_review"):
            return row
    return None


def get_webhook_workflow_status(
    db: Session, event_ref: int | str
) -> WebhookWorkflowStatusResponse:
    """Build a sanitized workflow status summary for a WebhookEvent."""
    event = resolve_webhook_event(db, event_ref)
    lead = db.get(Lead, event.lead_id) if event.lead_id is not None else None
    qualification = _get_event_qualification(db, event)
    score = (
        _get_score_for_qualification(db, lead.id, qualification.id)
        if lead is not None and qualification is not None
        else None
    )
    handoff = (
        _get_relevant_handoff(
            db,
            lead_id=lead.id,
            qualification_id=qualification.id if qualification is not None else None,
        )
        if lead is not None
        else None
    )

    handoff_route = event.selected_route in (
        RouteDecisionType.HUMAN_HANDOVER.value,
        RouteDecisionType.HUMAN_REVIEW.value,
        "suppress_and_handoff",
    )
    human_review_required = bool(
        handoff_route
        or (handoff is not None and handoff.status in ("pending", "in_review"))
    )

    return WebhookWorkflowStatusResponse(
        webhook_event_id=event.id,
        source=event.source,
        external_event_id=event.external_event_id,
        workflow_execution_key=event.workflow_execution_key,
        event_status=event.workflow_status,
        ingestion_status=event.processing_status,
        lead_id=event.lead_id,
        lead_status=lead.status if lead is not None else None,
        qualification_id=qualification.id if qualification is not None else None,
        score_id=score.id if score is not None else None,
        numerical_score=score.numerical_score if score is not None else None,
        classification=score.category if score is not None else None,
        selected_route=event.selected_route,
        action_status=event.action_status,
        human_review_required=human_review_required,
        handoff_id=handoff.id if handoff is not None else None,
        handoff_status=handoff.status if handoff is not None else None,
        attempt_count=event.attempt_count,
        error_summary=event.error_summary,
        received_at=event.received_at,
        workflow_started_at=event.workflow_started_at,
        workflow_completed_at=event.workflow_completed_at,
    )


def _requires_clarification_pause(
    lead: Lead,
    qualification: Qualification,
    *,
    confidence_threshold: float,
) -> tuple[bool, list[str]]:
    """Determine if a qualified enquiry must pause for clarification before scoring.

    Opt-out, sensitive risk signals, conflicting evidence, low-confidence extractions,
    and confirmed low-intent/out-of-scope enquiries bypass clarification pause so they
    flow directly through deterministic scoring and guardrail precedence.
    """
    if lead.status in (LeadStatus.OPTED_OUT.value, LeadStatus.CLOSED.value):
        return False, []

    fields: dict[str, Any] = dict(qualification.extracted_fields or {})
    risk_flags = fields.get("risk_flags") or {}
    if any(
        bool(risk_flags.get(flag))
        for flag in (
            "opt_out_requested",
            "legal_threat",
            "abusive_content",
            "complaint",
            "human_requested",
        )
    ):
        return False, []

    conflicts = fields.get("conflicts") or {}
    if isinstance(conflicts, dict) and len(conflicts) > 0:
        return False, []

    extraction_conf = (
        float(qualification.extraction_confidence)
        if qualification.extraction_confidence is not None
        else 0.0
    )
    if extraction_conf < confidence_threshold:
        return False, []

    purchase_intent = (qualification.purchase_intent or "unknown").strip().lower()
    if purchase_intent == "low" or fields.get("out_of_scope") is True:
        return False, []

    req_info = fields.get("business_requirement") or {}
    has_need = bool(
        (qualification.need and qualification.need.strip())
        or (isinstance(req_info, dict) and req_info.get("requirement_summary"))
    )
    if not has_need:
        return False, []

    budget_status = (
        (fields.get("budget") or {}).get("budget_status") or "unknown"
    ).lower()
    timeline_status = (
        (fields.get("timeline") or {}).get("timeline_status") or "unknown"
    ).lower()

    raw_questions = fields.get("clarification_questions") or []
    questions = [
        q.strip()
        for q in raw_questions
        if isinstance(q, str) and q.strip()
    ]

    if budget_status != "known" and timeline_status != "known" and questions:
        return True, questions[:2]

    return False, []


def _execute_clarification_stage(
    db: Session,
    *,
    lead: Lead,
    qualification: Qualification,
    event: WebhookEvent,
    questions: list[str],
    settings: Settings,
) -> tuple[str, str, str]:
    """Execute awaiting-information policy and simulated clarification message."""
    action_key = build_action_key(
        lead_id=lead.id,
        qualification_id=qualification.id,
        rubric_version="clarification_v1",
        action_type="clarification_request",
    )
    existing_msg = db.execute(
        select(OutboundMessage).where(OutboundMessage.action_key == action_key)
    ).scalar_one_or_none()
    if existing_msg is not None:
        if lead.status in (
            LeadStatus.NEW.value,
            LeadStatus.FOLLOW_UP_SENT.value,
            LeadStatus.HANDED_OVER.value,
            LeadStatus.PARKED.value,
        ):
            StatusManager.transition(
                db, lead, LeadStatus.QUALIFYING, reason="workflow_clarification_resume"
            )
        if lead.status != LeadStatus.AWAITING_INFORMATION.value:
            StatusManager.transition(
                db,
                lead,
                LeadStatus.AWAITING_INFORMATION,
                reason="missing_critical_information",
            )
        return "awaiting_information", "awaiting_information", "clarification_simulated"

    if lead.status == LeadStatus.OPTED_OUT.value:
        return "completed", RouteDecisionType.OPT_OUT_SUPPRESSED.value, "suppressed"

    auto_count = count_automated_messages(db, lead.id)
    if auto_count >= settings.MAX_AUTOMATED_MESSAGES_PER_LEAD:
        handoff, _ = HandoffService.create_or_get_active_handoff(
            db,
            lead_id=lead.id,
            reason=HandoffReason.MESSAGE_LIMIT_EXCEEDED,
            context_snapshot={
                "qualification_id": qualification.id,
                "webhook_event_id": event.id,
                "automated_message_count": auto_count,
                "max_automated_messages": settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
            },
        )
        db.add(
            Activity(
                lead_id=lead.id,
                event_type="action.suppressed",
                description="Clarification suppressed; per-lead automated message limit reached.",
                event_metadata={
                    "qualification_id": qualification.id,
                    "webhook_event_id": event.id,
                    "handoff_id": handoff.id,
                    "suppression_reason": "message_limit_exceeded",
                },
            )
        )
        if lead.status not in (
            LeadStatus.HANDED_OVER.value,
            LeadStatus.OPTED_OUT.value,
            LeadStatus.CLOSED.value,
        ):
            StatusManager.transition(
                db, lead, LeadStatus.HANDED_OVER, reason="message_limit_exceeded"
            )
        return "completed", RouteDecisionType.HUMAN_REVIEW.value, "handed_over"

    if lead.status in (
        LeadStatus.NEW.value,
        LeadStatus.FOLLOW_UP_SENT.value,
        LeadStatus.HANDED_OVER.value,
        LeadStatus.PARKED.value,
    ):
        StatusManager.transition(
            db, lead, LeadStatus.QUALIFYING, reason="workflow_clarification_check"
        )
    if lead.status != LeadStatus.AWAITING_INFORMATION.value:
        StatusManager.transition(
            db,
            lead,
            LeadStatus.AWAITING_INFORMATION,
            reason="missing_critical_information",
        )

    combined_question = " / ".join(questions[:2])
    message_body = generate_followup_message(
        template_name="warm",
        lead_name=lead.name,
        business_need=qualification.need,
        clarification_question=combined_question,
        template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
    )
    channel = _preferred_channel(lead)

    try:
        db.add(
            Activity(
                lead_id=lead.id,
                event_type="workflow.awaiting_information",
                description="Clarification questions prepared; awaiting customer information.",
                event_metadata={
                    "webhook_event_id": event.id,
                    "qualification_id": qualification.id,
                    "missing_fields": list(qualification.missing_fields or []),
                    "clarification_questions": questions[:2],
                    "action_key": action_key,
                },
            )
        )
        SimulatedDeliveryService.record_simulated_message(
            db,
            lead_id=lead.id,
            action_key=action_key,
            channel=channel,
            message_type="clarification_request",
            message_body=message_body,
        )
        db.flush()
    except IntegrityError:
        db.rollback()
        winner = db.execute(
            select(OutboundMessage).where(OutboundMessage.action_key == action_key)
        ).scalar_one_or_none()
        if winner is None:
            raise

    return "awaiting_information", "awaiting_information", "clarification_simulated"


def _resolve_open_failed_events(db: Session, *, lead_id: int, webhook_event_id: int) -> None:
    ref = f"lead:{lead_id}:event:{webhook_event_id}"
    rows = (
        db.execute(
            select(FailedEvent).where(
                FailedEvent.event_reference == ref,
                FailedEvent.status == "open",
            )
        )
        .scalars()
        .all()
    )
    now = utc_now()
    for row in rows:
        row.status = "resolved"
        row.resolved_at = now


def _derive_action_status(process_resp: Any) -> str:
    action = process_resp.action
    route = process_resp.routing.route
    if route == RouteDecisionType.OPT_OUT_SUPPRESSED:
        return "suppressed"
    if action.handoff is not None or process_resp.routing.requires_human:
        return "handed_over"
    if action.action_type == "park_lead":
        return "parked"
    if action.suppressed:
        return "suppressed"
    if action.outbound_message is not None:
        return "action_simulated"
    return action.action_type


def _record_workflow_failure(
    db: Session,
    *,
    webhook_event_id: int,
    lead_id: int | None,
    error_type: str,
    error_summary: str,
    create_failed_event: bool,
) -> None:
    try:
        db.rollback()
        event = db.get(WebhookEvent, webhook_event_id)
        if event is not None:
            event.workflow_status = "failed"
            event.action_status = "failed"
            event.error_summary = error_summary[:500]
            event.workflow_completed_at = utc_now()

        if create_failed_event and lead_id is not None:
            db.add(
                FailedEvent(
                    event_type="workflow_processing",
                    event_reference=f"lead:{lead_id}:event:{webhook_event_id}",
                    error_type=error_type,
                    error_message=error_summary[:500],
                    retry_count=0,
                    status="open",
                )
            )
            db.add(
                Activity(
                    lead_id=lead_id,
                    event_type="workflow.failed",
                    description="Automated post-capture workflow failed.",
                    event_metadata={
                        "webhook_event_id": webhook_event_id,
                        "error_type": error_type,
                    },
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "Unable to record workflow failure state (webhook_event_id=%s)",
            webhook_event_id,
        )


class LeadWorkflowOrchestrator:
    """Coordinates Qualify -> Clarification/Score -> Route -> Act for a WebhookEvent."""

    @staticmethod
    def run_for_webhook_event(
        db: Session,
        *,
        webhook_event_id: int,
        settings: Settings,
        provider: QualificationProvider | None = None,
        allow_retry: bool = False,
    ) -> WebhookWorkflowStatusResponse:
        """Execute post-capture orchestration idempotently for a persisted WebhookEvent."""
        event = db.get(WebhookEvent, webhook_event_id)
        if event is None:
            raise ResourceNotFoundError(f"WebhookEvent {webhook_event_id} was not found.")

        if event.processing_status != "processed" or event.lead_id is None:
            return get_webhook_workflow_status(db, event.id)

        if event.workflow_status in ("completed", "awaiting_information"):
            return get_webhook_workflow_status(db, event.id)

        eligible_states = (
            ("received", "pending", "failed")
            if allow_retry
            else ("received", "pending")
        )
        was_failed = event.workflow_status == "failed"

        update_values: dict[str, Any] = {
            "workflow_status": "processing",
            "workflow_started_at": utc_now(),
            "workflow_completed_at": None,
            "error_summary": None,
        }
        if allow_retry and was_failed:
            update_values["attempt_count"] = WebhookEvent.attempt_count + 1

        claim_stmt = (
            update(WebhookEvent)
            .where(
                WebhookEvent.id == webhook_event_id,
                WebhookEvent.processing_status == "processed",
                WebhookEvent.workflow_status.in_(eligible_states),
            )
            .values(**update_values)
        )
        claim_result = db.execute(claim_stmt)
        db.commit()

        if claim_result.rowcount == 0:
            db.expire_all()
            return get_webhook_workflow_status(db, webhook_event_id)

        event = db.get(WebhookEvent, webhook_event_id)
        if event is None or event.lead_id is None:
            raise ResourceNotFoundError(f"WebhookEvent {webhook_event_id} was not found.")
        lead_id = event.lead_id

        # Step 1: Reuse existing Qualification for this WebhookEvent on retries,
        # or run AI qualification for the first time.
        existing_qual = _get_event_qualification(db, event)
        if existing_qual is not None:
            qualification = existing_qual
        else:
            try:
                active_provider = provider or build_qualification_provider(settings)
                qual_resp = qualify_lead(
                    db,
                    lead_id=lead_id,
                    webhook_event_id=event.id,
                    provider=active_provider,
                    prompt_version=settings.QUALIFICATION_PROMPT_VERSION,
                    max_retries=settings.LLM_MAX_RETRIES,
                )
                qualification = db.get(Qualification, qual_resp.qualification_id)
                if qualification is None:
                    raise RuntimeError("Persisted Qualification snapshot could not be loaded.")
            except LeadFlowError as exc:
                _record_workflow_failure(
                    db,
                    webhook_event_id=event.id,
                    lead_id=lead_id,
                    error_type=type(exc).__name__,
                    error_summary=exc.message,
                    create_failed_event=False,
                )
                return get_webhook_workflow_status(db, event.id)
            except Exception as exc:
                _record_workflow_failure(
                    db,
                    webhook_event_id=event.id,
                    lead_id=lead_id,
                    error_type=type(exc).__name__,
                    error_summary="AI qualification failed unexpectedly.",
                    create_failed_event=False,
                )
                return get_webhook_workflow_status(db, event.id)

        # Step 2: Check clarification policy vs deterministic scoring/routing/actions.
        try:
            lead = db.get(Lead, lead_id)
            if lead is None:
                raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

            if lead.status == LeadStatus.CLOSED.value:
                db.add(
                    Activity(
                        lead_id=lead.id,
                        event_type="workflow.skipped_closed",
                        description=(
                            "Closed lead qualified for audit; automated reopening prohibited."
                        ),
                        event_metadata={
                            "webhook_event_id": event.id,
                            "qualification_id": qualification.id,
                        },
                    )
                )
                event.workflow_status = "completed"
                event.selected_route = "closed_lead_no_action"
                event.action_status = "suppressed"
                event.workflow_completed_at = utc_now()
                _resolve_open_failed_events(
                    db, lead_id=lead.id, webhook_event_id=event.id
                )
                db.commit()
                return get_webhook_workflow_status(db, event.id)

            needs_clarification, questions = _requires_clarification_pause(
                lead,
                qualification,
                confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
            )

            if needs_clarification:
                wf_status, selected_route, action_status = _execute_clarification_stage(
                    db,
                    lead=lead,
                    qualification=qualification,
                    event=event,
                    questions=questions,
                    settings=settings,
                )
                refreshed_event = db.get(WebhookEvent, event.id)
                if refreshed_event is not None:
                    refreshed_event.workflow_status = wf_status
                    refreshed_event.selected_route = selected_route
                    refreshed_event.action_status = action_status
                    refreshed_event.workflow_completed_at = utc_now()
                _resolve_open_failed_events(
                    db, lead_id=lead.id, webhook_event_id=event.id
                )
                db.commit()
                return get_webhook_workflow_status(db, event.id)

            # Parked leads re-entering on a new enquiry advance cleanly via QUALIFYING -> SCORED.
            if lead.status == LeadStatus.PARKED.value:
                StatusManager.transition(
                    db,
                    lead,
                    LeadStatus.QUALIFYING,
                    reason="new_webhook_requalification",
                )
                db.flush()

            process_resp = process_lead_pipeline(
                db,
                lead_id=lead.id,
                qualification_id=qualification.id,
                rubric_version=settings.SCORING_RUBRIC_VERSION,
                confidence_threshold=settings.SCORING_CONFIDENCE_THRESHOLD,
                max_automated_messages=settings.MAX_AUTOMATED_MESSAGES_PER_LEAD,
                booking_url=settings.CONSULTATION_BOOKING_URL,
                template_version=settings.FOLLOW_UP_TEMPLATE_VERSION,
                simulation_mode=settings.SIMULATION_MODE,
            )

            refreshed_event = db.get(WebhookEvent, event.id)
            if refreshed_event is not None:
                refreshed_event.workflow_status = "completed"
                refreshed_event.selected_route = process_resp.routing.route.value
                refreshed_event.action_status = _derive_action_status(process_resp)
                refreshed_event.workflow_completed_at = utc_now()
            _resolve_open_failed_events(
                db, lead_id=lead.id, webhook_event_id=event.id
            )
            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="workflow.completed",
                    description=(
                        "Post-capture qualification, scoring, and routing workflow completed."
                    ),
                    event_metadata={
                        "webhook_event_id": event.id,
                        "qualification_id": qualification.id,
                        "score_id": process_resp.score.id,
                        "route": process_resp.routing.route.value,
                        "action_status": _derive_action_status(process_resp),
                    },
                )
            )
            db.commit()
            return get_webhook_workflow_status(db, event.id)

        except LeadFlowError as exc:
            _record_workflow_failure(
                db,
                webhook_event_id=event.id,
                lead_id=lead_id,
                error_type=type(exc).__name__,
                error_summary=exc.message,
                create_failed_event=True,
            )
            return get_webhook_workflow_status(db, event.id)
        except Exception as exc:
            logger.exception(
                "Unexpected downstream workflow failure (webhook_event_id=%s, lead_id=%s)",
                event.id,
                lead_id,
            )
            _record_workflow_failure(
                db,
                webhook_event_id=event.id,
                lead_id=lead_id,
                error_type=type(exc).__name__,
                error_summary="Downstream scoring or routing failed unexpectedly.",
                create_failed_event=True,
            )
            return get_webhook_workflow_status(db, event.id)


def execute_webhook_workflow_background(
    session_factory: sessionmaker[Session],
    *,
    webhook_event_id: int,
    settings: Settings,
    provider_factory: Callable[[], QualificationProvider] | None = None,
) -> None:
    """Run post-capture orchestration in a dedicated background database session.

    Never reuses the HTTP request-scoped SQLAlchemy session. Intended for local
    FastAPI BackgroundTasks execution; production horizontal scaling should use
    a durable external job queue.
    """
    provider = provider_factory() if provider_factory is not None else None
    with session_factory() as bg_db:
        LeadWorkflowOrchestrator.run_for_webhook_event(
            bg_db,
            webhook_event_id=webhook_event_id,
            settings=settings,
            provider=provider,
            allow_retry=False,
        )
