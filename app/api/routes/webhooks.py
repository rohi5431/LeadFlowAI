"""Webhook ingestion, workflow trigger, status polling, and recovery endpoints."""

import inspect
from collections.abc import Callable

from fastapi import APIRouter, BackgroundTasks, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.dependencies import AppSettings, DBSession, get_qualification_provider
from app.providers.base import QualificationProvider
from app.schemas.common import ErrorResponse
from app.schemas.ingestion import (
    InstagramWebhookRequest,
    WebhookIngestionData,
    WebhookIngestionResponse,
    WebhookWorkflowStatusResponse,
    WebsiteWebhookRequest,
)
from app.services.lead_ingestion import IngestionOutcome, ingest_normalized_lead
from app.services.lead_workflow_orchestrator import (
    LeadWorkflowOrchestrator,
    execute_webhook_workflow_background,
    get_webhook_workflow_status,
    resolve_webhook_event,
)
from app.services.normalization import (
    compute_payload_hash,
    normalize_instagram_payload,
    normalize_website_payload,
)

router = APIRouter(prefix="/webhooks", tags=["Webhooks"])


def _should_auto_process(request: Request, settings: Settings) -> bool:
    """Determine whether accepted webhooks should enqueue automated orchestration."""
    has_override = get_qualification_provider in request.app.dependency_overrides
    return bool(
        settings.AUTO_PROCESS_WEBHOOKS
        and (settings.LLM_API_KEY is not None or has_override)
    )


def _resolve_provider_factory(
    request: Request, settings: Settings
) -> Callable[[], QualificationProvider] | None:
    """Preserve FastAPI provider overrides for background execution during tests."""
    override_fn = request.app.dependency_overrides.get(get_qualification_provider)
    if override_fn is None:
        return None
    sig = inspect.signature(override_fn)
    if len(sig.parameters) == 0:
        return override_fn
    return lambda: override_fn(settings)


def _build_background_session_factory(db: Session) -> sessionmaker[Session]:
    """Create a session factory bound to the active engine without reusing request session."""
    return sessionmaker(
        bind=db.get_bind(),
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )


def _schedule_post_capture_workflow(
    *,
    outcome: IngestionOutcome,
    auto_process: bool,
    background_tasks: BackgroundTasks,
    db: Session,
    request: Request,
    settings: Settings,
) -> None:
    """Enqueue automated qualification/scoring/routing strictly after commit."""
    if (
        auto_process
        and not outcome.is_duplicate_event
        and outcome.webhook_event_id is not None
    ):
        background_tasks.add_task(
            execute_webhook_workflow_background,
            _build_background_session_factory(db),
            webhook_event_id=outcome.webhook_event_id,
            settings=settings,
            provider_factory=_resolve_provider_factory(request, settings),
        )


def _to_http_response(outcome: IngestionOutcome) -> JSONResponse:
    """Serialize an ingestion outcome into a structured HTTP 200/201 JSON response."""
    body = WebhookIngestionResponse(
        success=True,
        message=outcome.message,
        data=WebhookIngestionData(
            lead_id=outcome.lead_id,
            source=outcome.source,
            status=outcome.status,
            is_new_lead=outcome.is_new_lead,
            is_duplicate_event=outcome.is_duplicate_event,
            webhook_event_id=outcome.webhook_event_id,
            external_event_id=outcome.external_event_id,
            workflow_status=outcome.workflow_status,
            workflow_execution_key=outcome.workflow_execution_key,
        ),
    )
    return JSONResponse(
        status_code=outcome.http_status,
        content=body.model_dump(mode="json"),
    )


@router.post(
    "/instagram",
    response_model=WebhookIngestionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {
            "model": WebhookIngestionResponse,
            "description": "Existing lead updated or duplicate webhook event returned.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Conflicting customer identity detected across CRM records.",
        },
    },
    summary="Ingest an Instagram-style lead webhook",
)
def ingest_instagram_webhook(
    payload: InstagramWebhookRequest,
    db: DBSession,
    settings: AppSettings,
    background_tasks: BackgroundTasks,
    request: Request,
) -> JSONResponse:
    """Validate, normalize, deduplicate, persist, and queue automated workflow."""
    auto_process = _should_auto_process(request, settings)
    normalized = normalize_instagram_payload(payload)
    payload_hash = compute_payload_hash(
        normalized, explicit_timestamp=payload.timestamp
    )
    outcome = ingest_normalized_lead(
        db,
        normalized,
        payload_hash,
        initial_workflow_status="pending" if auto_process else "received",
    )
    _schedule_post_capture_workflow(
        outcome=outcome,
        auto_process=auto_process,
        background_tasks=background_tasks,
        db=db,
        request=request,
        settings=settings,
    )
    return _to_http_response(outcome)


@router.post(
    "/website",
    response_model=WebhookIngestionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        status.HTTP_200_OK: {
            "model": WebhookIngestionResponse,
            "description": "Existing lead updated or duplicate webhook event returned.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": "Conflicting customer identity detected across CRM records.",
        },
    },
    summary="Ingest a website contact form webhook",
)
def ingest_website_webhook(
    payload: WebsiteWebhookRequest,
    db: DBSession,
    settings: AppSettings,
    background_tasks: BackgroundTasks,
    request: Request,
) -> JSONResponse:
    """Validate, normalize, deduplicate, persist, and queue automated workflow."""
    auto_process = _should_auto_process(request, settings)
    normalized = normalize_website_payload(payload)
    payload_hash = compute_payload_hash(
        normalized, explicit_timestamp=payload.timestamp
    )
    outcome = ingest_normalized_lead(
        db,
        normalized,
        payload_hash,
        initial_workflow_status="pending" if auto_process else "received",
    )
    _schedule_post_capture_workflow(
        outcome=outcome,
        auto_process=auto_process,
        background_tasks=background_tasks,
        db=db,
        request=request,
        settings=settings,
    )
    return _to_http_response(outcome)


@router.get(
    "/events/{event_id}/status",
    response_model=WebhookWorkflowStatusResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Webhook event not found.",
        }
    },
    summary="Get automated post-capture workflow status for a webhook event",
)
def read_webhook_event_status(
    event_id: str, db: DBSession
) -> WebhookWorkflowStatusResponse:
    """Expose sanitized workflow execution state, IDs, route, and action outcome."""
    return get_webhook_workflow_status(db, event_id)


@router.post(
    "/events/{event_id}/retry",
    response_model=WebhookWorkflowStatusResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Webhook event not found.",
        }
    },
    summary="Retry failed automated post-capture workflow safely",
)
def retry_webhook_event_workflow(
    event_id: str,
    db: DBSession,
    settings: AppSettings,
    request: Request,
) -> WebhookWorkflowStatusResponse:
    """Recover a failed workflow event idempotently without duplicating existing snapshots."""
    event = resolve_webhook_event(db, event_id)
    provider_factory = _resolve_provider_factory(request, settings)
    provider = provider_factory() if provider_factory is not None else None
    return LeadWorkflowOrchestrator.run_for_webhook_event(
        db,
        webhook_event_id=event.id,
        settings=settings,
        provider=provider,
        allow_retry=True,
    )
