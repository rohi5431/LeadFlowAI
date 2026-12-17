"""Transactional lead ingestion, webhook idempotency, and deduplication service."""

from dataclasses import dataclass

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, LeadFlowError
from app.core.logging import get_logger
from app.database.base import utc_now
from app.database.models import Activity, Lead, WebhookEvent
from app.schemas.lead import NormalizedLead

logger = get_logger(__name__)


@dataclass(frozen=True)
class IngestionOutcome:
    """Structured result produced by the transactional lead ingestion service."""

    lead_id: int
    source: str
    status: str
    is_new_lead: bool
    is_duplicate_event: bool
    message: str
    http_status: int
    webhook_event_id: int | None = None
    external_event_id: str | None = None
    workflow_status: str = "received"
    workflow_execution_key: str | None = None


def _get_webhook_event(
    db: Session, source: str, external_event_id: str
) -> WebhookEvent | None:
    """Fetch an existing webhook event by its idempotency key."""
    stmt = select(WebhookEvent).where(
        WebhookEvent.source == source,
        WebhookEvent.external_event_id == external_event_id,
    )
    return db.execute(stmt).scalar_one_or_none()


def _build_duplicate_outcome(
    db: Session, existing_event: WebhookEvent
) -> IngestionOutcome:
    """Return the original result for a duplicate webhook event without side effects."""
    if existing_event.processing_status == "identity_conflict":
        raise ConflictError(
            "Conflicting customer identity detected for this webhook event."
        )

    if existing_event.lead_id is None:
        raise LeadFlowError(
            "Existing webhook event is not linked to a CRM lead.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="ingestion_state_error",
        )

    lead = db.get(Lead, existing_event.lead_id)
    if lead is None:
        raise LeadFlowError(
            "Linked CRM lead could not be found for existing webhook event.",
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_code="ingestion_state_error",
        )

    logger.info(
        "Duplicate webhook event ignored (source=%s, event_id=%s, lead_id=%s)",
        existing_event.source,
        existing_event.external_event_id,
        lead.id,
    )
    return IngestionOutcome(
        lead_id=lead.id,
        source=existing_event.source,
        status=lead.status,
        is_new_lead=False,
        is_duplicate_event=True,
        message="Duplicate webhook event ignored; returning existing lead result.",
        http_status=status.HTTP_200_OK,
        webhook_event_id=existing_event.id,
        external_event_id=existing_event.external_event_id,
        workflow_status=existing_event.workflow_status,
        workflow_execution_key=existing_event.workflow_execution_key,
    )


def _find_lead_by_email(db: Session, normalized_email: str | None) -> Lead | None:
    """Match an existing lead by exact normalized email."""
    if normalized_email is None:
        return None
    stmt = (
        select(Lead)
        .where(Lead.normalized_email == normalized_email)
        .order_by(Lead.id.asc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def _find_lead_by_phone(db: Session, normalized_phone: str | None) -> Lead | None:
    """Match an existing lead by exact normalized phone."""
    if normalized_phone is None:
        return None
    stmt = (
        select(Lead)
        .where(Lead.normalized_phone == normalized_phone)
        .order_by(Lead.id.asc())
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def _find_lead_by_instagram_sender(
    db: Session, source: str, external_contact_id: str | None
) -> Lead | None:
    """Match an existing lead via a prior processed Instagram sender ID."""
    if source != "instagram" or external_contact_id is None:
        return None
    stmt = (
        select(WebhookEvent.lead_id)
        .where(
            WebhookEvent.source == "instagram",
            WebhookEvent.external_contact_id == external_contact_id,
            WebhookEvent.lead_id.is_not(None),
            WebhookEvent.processing_status == "processed",
        )
        .order_by(WebhookEvent.id.asc())
        .limit(1)
    )
    matched_lead_id = db.execute(stmt).scalar_one_or_none()
    if matched_lead_id is None:
        return None
    return db.get(Lead, matched_lead_id)


def _update_missing_lead_fields(lead: Lead, normalized: NormalizedLead) -> list[str]:
    """Populate only missing fields on an existing lead without overwriting verified data."""
    updated_fields: list[str] = []

    if lead.name is None and normalized.name is not None:
        lead.name = normalized.name
        updated_fields.append("name")

    if lead.normalized_email is None and normalized.normalized_email is not None:
        lead.email = normalized.email
        lead.normalized_email = normalized.normalized_email
        updated_fields.append("email")

    if lead.normalized_phone is None and normalized.normalized_phone is not None:
        lead.phone = normalized.phone
        lead.normalized_phone = normalized.normalized_phone
        updated_fields.append("phone")

    if lead.company is None and normalized.company is not None:
        lead.company = normalized.company
        updated_fields.append("company")

    return updated_fields


def ingest_normalized_lead(
    db: Session,
    normalized: NormalizedLead,
    payload_hash: str,
    *,
    initial_workflow_status: str = "received",
) -> IngestionOutcome:
    """Persist an inbound enquiry transactionally with idempotency and deduplication."""
    existing_event = _get_webhook_event(
        db, normalized.source, normalized.external_event_id
    )
    if existing_event is not None:
        return _build_duplicate_outcome(db, existing_event)

    execution_key = (
        f"wf:{normalized.source.strip().lower()}:{normalized.external_event_id.strip()}"
    )
    webhook_event = WebhookEvent(
        source=normalized.source,
        external_event_id=normalized.external_event_id,
        external_contact_id=normalized.external_contact_id,
        payload_hash=payload_hash,
        message_text=normalized.message,
        source_metadata=normalized.source_metadata,
        processing_status="received",
        workflow_execution_key=execution_key,
        workflow_status=initial_workflow_status,
        attempt_count=1,
        received_at=normalized.received_at,
    )

    try:
        email_match = _find_lead_by_email(db, normalized.normalized_email)
        phone_match = _find_lead_by_phone(db, normalized.normalized_phone)
        sender_match = _find_lead_by_instagram_sender(
            db, normalized.source, normalized.external_contact_id
        )

        matched_by_id = {
            lead.id: lead
            for lead in (email_match, phone_match, sender_match)
            if lead is not None
        }

        if len(matched_by_id) > 1:
            conflicting_ids = sorted(matched_by_id.keys())
            webhook_event.processing_status = "identity_conflict"
            webhook_event.workflow_status = "failed"
            webhook_event.workflow_completed_at = utc_now()
            webhook_event.lead_id = None
            webhook_event.processed_at = utc_now()
            webhook_event.error_summary = (
                "Incoming enquiry matched multiple conflicting CRM leads."
            )
            db.add(webhook_event)

            for conflict_lead_id in conflicting_ids:
                db.add(
                    Activity(
                        lead_id=conflict_lead_id,
                        event_type="lead.identity_conflict",
                        description=(
                            f"Identity conflict detected on incoming {normalized.source} webhook."
                        ),
                        event_metadata={
                            "source": normalized.source,
                            "external_event_id": normalized.external_event_id,
                            "conflicting_lead_ids": conflicting_ids,
                        },
                    )
                )

            db.commit()
            logger.warning(
                "Identity conflict detected (source=%s, event_id=%s, lead_ids=%s)",
                normalized.source,
                normalized.external_event_id,
                conflicting_ids,
            )
            raise ConflictError(
                "Conflicting customer identity detected; lead records were not merged."
            )

        if len(matched_by_id) == 1:
            lead = next(iter(matched_by_id.values()))
            updated_fields = _update_missing_lead_fields(lead, normalized)
            if updated_fields:
                event_type = "lead.updated"
                description = f"Existing lead enriched from {normalized.source}."
            else:
                event_type = "lead.source_received"
                description = f"Additional enquiry received from {normalized.source}."

            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type=event_type,
                    description=description,
                    event_metadata={
                        "source": normalized.source,
                        "external_event_id": normalized.external_event_id,
                        "updated_fields": updated_fields,
                    },
                )
            )
            is_new_lead = False
            response_message = "Existing lead updated."
            http_status = status.HTTP_200_OK
        else:
            lead = Lead(
                name=normalized.name,
                email=normalized.email,
                normalized_email=normalized.normalized_email,
                phone=normalized.phone,
                normalized_phone=normalized.normalized_phone,
                company=normalized.company,
                primary_source=normalized.source,
                status="new",
            )
            db.add(lead)
            db.flush()

            db.add(
                Activity(
                    lead_id=lead.id,
                    event_type="lead.created",
                    description=f"New lead captured from {normalized.source}.",
                    event_metadata={
                        "source": normalized.source,
                        "external_event_id": normalized.external_event_id,
                        "has_email": normalized.normalized_email is not None,
                        "has_phone": normalized.normalized_phone is not None,
                    },
                )
            )
            is_new_lead = True
            response_message = "Lead successfully captured."
            http_status = status.HTTP_201_CREATED

        webhook_event.lead_id = lead.id
        webhook_event.processing_status = "processed"
        webhook_event.processed_at = utc_now()
        db.add(webhook_event)
        db.commit()

        logger.info(
            "Processed webhook event (source=%s, event_id=%s, lead_id=%s, new=%s)",
            normalized.source,
            normalized.external_event_id,
            lead.id,
            is_new_lead,
        )

        return IngestionOutcome(
            lead_id=lead.id,
            source=normalized.source,
            status=lead.status,
            is_new_lead=is_new_lead,
            is_duplicate_event=False,
            message=response_message,
            http_status=http_status,
            webhook_event_id=webhook_event.id,
            external_event_id=webhook_event.external_event_id,
            workflow_status=webhook_event.workflow_status,
            workflow_execution_key=webhook_event.workflow_execution_key,
        )
    except IntegrityError:
        db.rollback()
        existing_after_race = _get_webhook_event(
            db, normalized.source, normalized.external_event_id
        )
        if existing_after_race is not None:
            return _build_duplicate_outcome(db, existing_after_race)
        raise
    except ConflictError:
        raise
    except Exception:
        db.rollback()
        raise
