"""WebhookEvent ORM model tracking inbound webhook deliveries and idempotency."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    ForeignKey,
    Index,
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
    from app.database.models.qualification import Qualification


class WebhookEvent(Base):
    """Inbound webhook receipt with source + external_event_id idempotency."""

    __tablename__ = "webhook_events"
    __table_args__ = (
        UniqueConstraint(
            "source",
            "external_event_id",
            name="uq_webhook_events_source_external_event_id",
        ),
        Index(
            "ix_webhook_events_source_external_contact_id",
            "source",
            "external_contact_id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    external_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    external_contact_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True
    )
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    message_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict, server_default="{}"
    )
    processing_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="received",
        server_default="received",
        index=True,
    )
    workflow_execution_key: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True,
        index=True,
    )
    workflow_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="received",
        server_default="received",
        index=True,
    )
    workflow_started_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    workflow_completed_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )
    selected_route: Mapped[str | None] = mapped_column(String(100), nullable=True)
    action_status: Mapped[str | None] = mapped_column(String(100), nullable=True)
    lead_id: Mapped[int | None] = mapped_column(
        ForeignKey("leads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    received_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )

    lead: Mapped["Lead | None"] = relationship(back_populates="webhook_events")
    qualifications: Mapped[list["Qualification"]] = relationship(
        back_populates="webhook_event",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"WebhookEvent(id={self.id!r}, source={self.source!r}, "
            f"external_event_id={self.external_event_id!r}, "
            f"processing_status={self.processing_status!r})"
        )
