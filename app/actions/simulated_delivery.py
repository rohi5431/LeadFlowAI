"""Simulated outbound message persistence (no external SMTP/DM/WhatsApp delivery)."""

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.database.models import Activity, OutboundMessage
from app.schemas.actions import OutboundMessageResponse

logger = get_logger(__name__)


def to_outbound_message_response(row: OutboundMessage) -> OutboundMessageResponse:
    """Convert an OutboundMessage ORM entity into an API response schema."""
    return OutboundMessageResponse(
        id=row.id,
        lead_id=row.lead_id,
        action_key=row.action_key,
        channel=row.channel,
        message_type=row.message_type,
        message_body=row.message_body,
        delivery_status=row.delivery_status,
        attempt_count=row.attempt_count,
        is_simulated=(row.delivery_status == "simulated"),
        external_delivery_executed=False,
        created_at=row.created_at,
        delivered_at=row.delivered_at,
    )


class SimulatedDeliveryService:
    """Persists simulated outbound messages without executing external deliveries."""

    @staticmethod
    def record_simulated_message(
        db: Session,
        *,
        lead_id: int,
        action_key: str,
        channel: str,
        message_type: str,
        message_body: str,
    ) -> OutboundMessage:
        """Create a simulated OutboundMessage and log action.simulated Activity."""
        message = OutboundMessage(
            lead_id=lead_id,
            action_key=action_key,
            channel=channel,
            message_type=message_type,
            message_body=message_body,
            delivery_status="simulated",
            attempt_count=1,
            delivered_at=None,
        )
        db.add(message)
        db.flush()

        db.add(
            Activity(
                lead_id=lead_id,
                event_type="action.simulated",
                description=(
                    f"Simulated {message_type} prepared for {channel} "
                    "(not externally sent)."
                ),
                event_metadata={
                    "outbound_message_id": message.id,
                    "action_key": action_key,
                    "channel": channel,
                    "message_type": message_type,
                    "delivery_status": "simulated",
                    "external_delivery_executed": False,
                },
            )
        )
        logger.info(
            "Simulated outbound message persisted (lead_id=%s, message_id=%s, "
            "channel=%s, message_type=%s, action_key=%s)",
            lead_id,
            message.id,
            channel,
            message_type,
            action_key,
        )
        return message
