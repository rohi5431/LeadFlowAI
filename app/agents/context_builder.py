"""Context builder retrieving CRM lead, webhook event, and qualification history."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError, UnprocessableEntityError
from app.database.models import Lead, Qualification, WebhookEvent


@dataclass(frozen=True)
class QualificationContext:
    """Authoritative CRM and source context passed to the QualificationAgent."""

    lead_id: int
    lead_name: str | None
    lead_email: str | None
    lead_phone: str | None
    lead_company: str | None
    lead_primary_source: str
    lead_status: str

    webhook_event_id: int
    event_source: str
    external_event_id: str
    external_contact_id: str | None
    original_message: str
    source_metadata: dict[str, Any]
    received_at: datetime

    authoritative_budget: Decimal | None = None
    authoritative_timeline: str | None = None
    instagram_username: str | None = None
    budget_conflict: dict[str, Any] | None = None
    timeline_conflict: dict[str, Any] | None = None
    prior_qualifications: list[dict[str, Any]] = field(default_factory=list)


def _parse_decimal(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        dec = Decimal(str(value))
        return dec if dec.is_finite() and dec >= 0 else None
    except (InvalidOperation, ValueError):
        return None


def _select_target_webhook_event(
    db: Session, lead_id: int, webhook_event_id: int | None
) -> WebhookEvent:
    """Select either the requested webhook event or the latest unqualified eligible event."""
    if webhook_event_id is not None:
        event = db.get(WebhookEvent, webhook_event_id)
        if event is None:
            raise ResourceNotFoundError(
                f"WebhookEvent {webhook_event_id} was not found."
            )
        if event.lead_id != lead_id:
            raise UnprocessableEntityError(
                f"WebhookEvent {webhook_event_id} does not belong to Lead {lead_id}."
            )
        if event.processing_status != "processed" or not (event.message_text or "").strip():
            raise UnprocessableEntityError(
                f"WebhookEvent {webhook_event_id} is not eligible for qualification."
            )
        return event

    already_qualified = exists().where(
        Qualification.webhook_event_id == WebhookEvent.id
    )
    stmt = (
        select(WebhookEvent)
        .where(
            WebhookEvent.lead_id == lead_id,
            WebhookEvent.processing_status == "processed",
            WebhookEvent.message_text.is_not(None),
            ~already_qualified,
        )
        .order_by(WebhookEvent.received_at.desc(), WebhookEvent.id.desc())
        .limit(1)
    )
    event = db.execute(stmt).scalar_one_or_none()
    if event is None or not (event.message_text or "").strip():
        raise UnprocessableEntityError(
            f"No eligible unqualified webhook event found for Lead {lead_id}."
        )
    return event


class QualificationContextBuilder:
    """Assembles verified CRM fields, structured source metadata, and message text."""

    def build(
        self,
        db: Session,
        *,
        lead_id: int,
        webhook_event_id: int | None = None,
    ) -> QualificationContext:
        """Build a QualificationContext for the target lead and webhook event."""
        lead = db.get(Lead, lead_id)
        if lead is None:
            raise ResourceNotFoundError(f"Lead {lead_id} was not found.")

        target_event = _select_target_webhook_event(db, lead_id, webhook_event_id)

        # Inspect all processed events on the lead to detect conflicting trusted structured fields.
        events_stmt = (
            select(WebhookEvent)
            .where(
                WebhookEvent.lead_id == lead_id,
                WebhookEvent.processing_status == "processed",
            )
            .order_by(WebhookEvent.received_at.asc(), WebhookEvent.id.asc())
        )
        lead_events = db.execute(events_stmt).scalars().all()

        observed_budgets: list[dict[str, Any]] = []
        observed_timelines: list[dict[str, Any]] = []
        for ev in lead_events:
            meta = ev.source_metadata or {}
            if ev.source == "website":
                parsed_budget = _parse_decimal(meta.get("budget"))
                if parsed_budget is not None:
                    observed_budgets.append(
                        {
                            "webhook_event_id": ev.id,
                            "source": ev.source,
                            "value": str(parsed_budget),
                        }
                    )
                raw_tl = meta.get("timeline")
                if isinstance(raw_tl, str) and raw_tl.strip():
                    observed_timelines.append(
                        {
                            "webhook_event_id": ev.id,
                            "source": ev.source,
                            "value": raw_tl.strip(),
                        }
                    )

        target_meta = target_event.source_metadata or {}
        authoritative_budget = (
            _parse_decimal(target_meta.get("budget"))
            if target_event.source == "website"
            else None
        )
        raw_target_tl = (
            target_meta.get("timeline")
            if target_event.source == "website"
            else None
        )
        authoritative_timeline = (
            raw_target_tl.strip()
            if isinstance(raw_target_tl, str) and raw_target_tl.strip()
            else None
        )

        # Fall back to single consistent structured observation if current event lacks it.
        distinct_budgets = {item["value"] for item in observed_budgets}
        budget_conflict: dict[str, Any] | None = None
        if len(distinct_budgets) > 1:
            budget_conflict = {"observations": observed_budgets}
            authoritative_budget = None
        elif authoritative_budget is None and len(distinct_budgets) == 1:
            authoritative_budget = Decimal(next(iter(distinct_budgets)))

        distinct_timelines = {item["value"].lower(): item["value"] for item in observed_timelines}
        timeline_conflict: dict[str, Any] | None = None
        if len(distinct_timelines) > 1:
            timeline_conflict = {"observations": observed_timelines}
            authoritative_timeline = None
        elif authoritative_timeline is None and len(distinct_timelines) == 1:
            authoritative_timeline = next(iter(distinct_timelines.values()))

        ig_username_raw = (
            target_meta.get("username")
            if target_event.source == "instagram"
            else None
        )
        instagram_username = (
            ig_username_raw.strip()
            if isinstance(ig_username_raw, str) and ig_username_raw.strip()
            else None
        )

        prior_stmt = (
            select(Qualification)
            .where(Qualification.lead_id == lead_id)
            .order_by(Qualification.created_at.desc(), Qualification.id.desc())
            .limit(3)
        )
        prior_rows = db.execute(prior_stmt).scalars().all()
        prior_qualifications = [
            {
                "qualification_id": row.id,
                "webhook_event_id": row.webhook_event_id,
                "need": row.need,
                "budget_amount": str(row.budget_amount) if row.budget_amount is not None else None,
                "currency": row.currency,
                "timeline": row.timeline,
                "prompt_version": row.prompt_version,
                "created_at": row.created_at.isoformat(),
            }
            for row in prior_rows
        ]

        return QualificationContext(
            lead_id=lead.id,
            lead_name=lead.name,
            lead_email=lead.normalized_email or lead.email,
            lead_phone=lead.normalized_phone or lead.phone,
            lead_company=lead.company,
            lead_primary_source=lead.primary_source,
            lead_status=lead.status,
            webhook_event_id=target_event.id,
            event_source=target_event.source,
            external_event_id=target_event.external_event_id,
            external_contact_id=target_event.external_contact_id,
            original_message=(target_event.message_text or "").strip(),
            source_metadata=dict(target_meta),
            received_at=target_event.received_at,
            authoritative_budget=authoritative_budget,
            authoritative_timeline=authoritative_timeline,
            instagram_username=instagram_username,
            budget_conflict=budget_conflict,
            timeline_conflict=timeline_conflict,
            prior_qualifications=prior_qualifications,
        )
