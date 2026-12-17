"""OutboundMessage ORM model tracking follow-up communications and idempotency."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.database.models.lead import Lead


class OutboundMessage(Base):
    """Outbound follow-up message with action_key uniqueness for action idempotency."""

    __tablename__ = "outbound_messages"
    __table_args__ = (
        UniqueConstraint("action_key", name="uq_outbound_messages_action_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    action_key: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    message_type: Mapped[str] = mapped_column(String(100), nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    delivery_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
        server_default="pending",
        index=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )

    lead: Mapped["Lead"] = relationship(back_populates="outbound_messages")

    def __repr__(self) -> str:
        return (
            f"OutboundMessage(id={self.id!r}, lead_id={self.lead_id!r}, "
            f"channel={self.channel!r}, delivery_status={self.delivery_status!r})"
        )
