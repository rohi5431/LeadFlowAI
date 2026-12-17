"""Human handover creation, deduplication, queue listing, and resolution."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ResourceNotFoundError
from app.core.logging import get_logger
from app.database.base import utc_now
from app.database.models import Activity, HumanHandoff, Lead
from app.schemas.routing import (
    HandoffReason,
    HumanHandoffResponse,
    ReviewQueuePagination,
    ReviewQueueResponse,
)
from app.services.status_manager import LeadStatus, StatusManager

logger = get_logger(__name__)

_ACTIVE_HANDOFF_STATUSES = ("pending", "in_review")


def _to_handoff_response(
    row: HumanHandoff, lead: Lead | None = None
) -> HumanHandoffResponse:
    return HumanHandoffResponse(
        id=row.id,
        lead_id=row.lead_id,
        lead_name=lead.name if lead else None,
        lead_email=lead.email if lead else None,
        lead_company=lead.company if lead else None,
        lead_source=lead.primary_source if lead else None,
        reason=row.reason,
        status=row.status,
        assigned_to=row.assigned_to,
        resolved_by=row.resolved_by,
        resolution_note=row.resolution_note,
        context_snapshot=dict(row.context_snapshot or {}),
        created_at=row.created_at,
        resolved_at=row.resolved_at,
    )


class HandoffService:
    """Manages sensitive-case escalations, low-confidence reviews, and resolutions."""

    @staticmethod
    def create_or_get_active_handoff(
        db: Session,
        *,
        lead_id: int,
        reason: HandoffReason,
        context_snapshot: dict[str, Any],
        assigned_to: str | None = None,
    ) -> tuple[HumanHandoff, bool]:
        """Create a pending HumanHandoff unless an active one for (lead, reason) exists."""
        existing_stmt = (
            select(HumanHandoff)
            .where(
                HumanHandoff.lead_id == lead_id,
                HumanHandoff.reason == reason.value,
                HumanHandoff.status.in_(_ACTIVE_HANDOFF_STATUSES),
            )
            .order_by(HumanHandoff.created_at.desc(), HumanHandoff.id.desc())
            .limit(1)
        )
        existing = db.execute(existing_stmt).scalar_one_or_none()
        if existing is not None:
            logger.info(
                "Reusing active handoff (handoff_id=%s, lead_id=%s, reason=%s)",
                existing.id,
                lead_id,
                reason.value,
            )
            return existing, False

        handoff = HumanHandoff(
            lead_id=lead_id,
            reason=reason.value,
            status="pending",
            assigned_to=assigned_to,
            context_snapshot=context_snapshot,
        )
        db.add(handoff)
        db.flush()

        db.add(
            Activity(
                lead_id=lead_id,
                event_type="handoff.created",
                description=f"Human handover created (reason: {reason.value}).",
                event_metadata={
                    "handoff_id": handoff.id,
                    "reason": reason.value,
                    "status": handoff.status,
                },
            )
        )
        logger.info(
            "Created human handoff (handoff_id=%s, lead_id=%s, reason=%s)",
            handoff.id,
            lead_id,
            reason.value,
        )
        return handoff, True

    @staticmethod
    def list_review_queue(
        db: Session,
        *,
        status: str | None = "pending",
        reason: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> ReviewQueueResponse:
        """List human handover tickets with pagination and optional status/reason filters."""
        filters = []
        if status is not None and status.strip().lower() != "all":
            filters.append(HumanHandoff.status == status.strip().lower())
        if reason is not None:
            filters.append(HumanHandoff.reason == reason.strip().lower())

        total = int(
            db.execute(select(func.count(HumanHandoff.id)).where(*filters)).scalar_one()
        )
        rows = (
            db.execute(
                select(HumanHandoff)
                .where(*filters)
                .order_by(HumanHandoff.created_at.asc(), HumanHandoff.id.asc())
                .offset(offset)
                .limit(limit)
            )
            .scalars()
            .all()
        )
        lead_ids = sorted({row.lead_id for row in rows})
        lead_map: dict[int, Lead] = {}
        if lead_ids:
            leads = db.execute(select(Lead).where(Lead.id.in_(lead_ids))).scalars().all()
            lead_map = {item.id: item for item in leads}

        return ReviewQueueResponse(
            items=[_to_handoff_response(row, lead_map.get(row.lead_id)) for row in rows],
            pagination=ReviewQueuePagination(total=total, limit=limit, offset=offset),
        )

    @staticmethod
    def resolve_handoff(
        db: Session,
        handoff_id: int,
        *,
        reviewer_id: str,
        resolution_reason: str,
        target_status: str | None = None,
        authorized_reopen: bool = False,
    ) -> HumanHandoffResponse:
        """Resolve a pending human handover with reviewer attribution and audit history."""
        handoff = db.get(HumanHandoff, handoff_id)
        if handoff is None:
            raise ResourceNotFoundError(f"HumanHandoff {handoff_id} was not found.")

        if handoff.status == "resolved":
            raise ConflictError(f"HumanHandoff {handoff_id} is already resolved.")

        lead = db.get(Lead, handoff.lead_id)
        if lead is None:
            raise ResourceNotFoundError(f"Lead {handoff.lead_id} was not found.")

        try:
            handoff.status = "resolved"
            handoff.resolved_by = reviewer_id
            handoff.resolution_note = resolution_reason
            handoff.resolved_at = utc_now()

            if target_status is not None:
                parsed_target = StatusManager.parse_status(target_status)
                StatusManager.transition(
                    db,
                    lead,
                    parsed_target,
                    reason=f"handoff_resolved:{handoff.id}",
                    authorized_reopen=authorized_reopen,
                )
            elif lead.status == LeadStatus.HANDED_OVER.value:
                StatusManager.transition(
                    db,
                    lead,
                    LeadStatus.QUALIFYING,
                    reason=f"handoff_resolved:{handoff.id}",
                )

            db.add(
                Activity(
                    lead_id=handoff.lead_id,
                    event_type="handoff.resolved",
                    description="Human handover resolved by reviewer.",
                    event_metadata={
                        "handoff_id": handoff.id,
                        "reason": handoff.reason,
                        "resolved_by": reviewer_id,
                        "resolution_reason": resolution_reason,
                        "lead_status": lead.status,
                    },
                )
            )
            db.commit()
            db.refresh(handoff)
        except Exception:
            db.rollback()
            raise

        logger.info(
            "Resolved human handoff (handoff_id=%s, lead_id=%s, reviewer_id=%s)",
            handoff.id,
            handoff.lead_id,
            reviewer_id,
        )
        return _to_handoff_response(handoff, lead)
