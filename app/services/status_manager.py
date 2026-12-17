"""Deterministic lead lifecycle status manager enforcing valid transitions."""

from enum import StrEnum

from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError
from app.core.logging import get_logger
from app.database.models import Activity, Lead

logger = get_logger(__name__)


class LeadStatus(StrEnum):
    """Canonical CRM lifecycle statuses for LeadFlow AI."""

    NEW = "new"
    QUALIFYING = "qualifying"
    AWAITING_INFORMATION = "awaiting_information"
    SCORED = "scored"
    FOLLOW_UP_SENT = "follow_up_sent"
    HANDED_OVER = "handed_over"
    PARKED = "parked"
    CLOSED = "closed"
    OPTED_OUT = "opted_out"


ALLOWED_STATUS_TRANSITIONS: dict[LeadStatus, set[LeadStatus]] = {
    LeadStatus.NEW: {
        LeadStatus.QUALIFYING,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.QUALIFYING: {
        LeadStatus.AWAITING_INFORMATION,
        LeadStatus.SCORED,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.AWAITING_INFORMATION: {
        LeadStatus.QUALIFYING,
        LeadStatus.SCORED,
        LeadStatus.HANDED_OVER,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.SCORED: {
        LeadStatus.FOLLOW_UP_SENT,
        LeadStatus.AWAITING_INFORMATION,
        LeadStatus.HANDED_OVER,
        LeadStatus.PARKED,
        LeadStatus.CLOSED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.FOLLOW_UP_SENT: {
        LeadStatus.SCORED,
        LeadStatus.QUALIFYING,
        LeadStatus.HANDED_OVER,
        LeadStatus.CLOSED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.HANDED_OVER: {
        LeadStatus.QUALIFYING,
        LeadStatus.SCORED,
        LeadStatus.CLOSED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.PARKED: {
        LeadStatus.QUALIFYING,
        LeadStatus.CLOSED,
        LeadStatus.OPTED_OUT,
    },
    LeadStatus.CLOSED: set(),
    LeadStatus.OPTED_OUT: set(),
}


class StatusManager:
    """Enforces lead status lifecycle rules and records audit activities."""

    @staticmethod
    def parse_status(raw_status: str) -> LeadStatus:
        """Convert a raw status string into a validated LeadStatus enum."""
        try:
            return LeadStatus(raw_status.strip().lower())
        except ValueError as exc:
            raise ConflictError(f"Unrecognized lead status '{raw_status}'.") from exc

    @classmethod
    def can_transition(
        cls,
        current_status: LeadStatus,
        target_status: LeadStatus,
        *,
        authorized_reopen: bool = False,
        authorized_resubscribe: bool = False,
    ) -> bool:
        """Check whether a status transition is permitted under policy."""
        if current_status == target_status:
            return True
        if current_status == LeadStatus.OPTED_OUT:
            return authorized_resubscribe and target_status == LeadStatus.QUALIFYING
        if current_status == LeadStatus.CLOSED:
            return authorized_reopen and target_status == LeadStatus.QUALIFYING
        return target_status in ALLOWED_STATUS_TRANSITIONS.get(current_status, set())

    @classmethod
    def transition(
        cls,
        db: Session,
        lead: Lead,
        target_status: LeadStatus | str,
        *,
        reason: str,
        authorized_reopen: bool = False,
        authorized_resubscribe: bool = False,
    ) -> bool:
        """Validate and apply a status transition, logging lead.status_changed."""
        current = cls.parse_status(lead.status)
        target = (
            target_status
            if isinstance(target_status, LeadStatus)
            else cls.parse_status(target_status)
        )

        if current == target:
            return False

        if current == LeadStatus.OPTED_OUT and not (
            authorized_resubscribe and target == LeadStatus.QUALIFYING
        ):
            raise ConflictError(
                "Lead is opted out; automated reactivation is prohibited."
            )

        if current == LeadStatus.CLOSED and not (
            authorized_reopen and target == LeadStatus.QUALIFYING
        ):
            raise ConflictError(
                "Closed leads cannot transition without explicit authorized reopening."
            )

        if not cls.can_transition(
            current,
            target,
            authorized_reopen=authorized_reopen,
            authorized_resubscribe=authorized_resubscribe,
        ):
            raise ConflictError(
                f"Invalid lead status transition from '{current.value}' to '{target.value}'."
            )

        lead.status = target.value
        db.add(
            Activity(
                lead_id=lead.id,
                event_type="lead.status_changed",
                description=f"Lead status changed from '{current.value}' to '{target.value}'.",
                event_metadata={
                    "from_status": current.value,
                    "to_status": target.value,
                    "reason": reason,
                },
            )
        )
        logger.info(
            "Lead status transitioned (lead_id=%s, from=%s, to=%s, reason=%s)",
            lead.id,
            current.value,
            target.value,
            reason,
        )
        return True
