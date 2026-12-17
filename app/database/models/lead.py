"""Lead ORM model representing the core CRM lead record."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.database.models.activity import Activity
    from app.database.models.human_handoff import HumanHandoff
    from app.database.models.lead_score import LeadScore
    from app.database.models.outbound_message import OutboundMessage
    from app.database.models.qualification import Qualification
    from app.database.models.webhook_event import WebhookEvent


class Lead(Base):
    """Canonical CRM lead entity aggregated across ingestion channels."""

    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    normalized_email: Mapped[str | None] = mapped_column(
        String(320), nullable=True, index=True
    )
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    normalized_phone: Mapped[str | None] = mapped_column(
        String(50), nullable=True, index=True
    )
    company: Mapped[str | None] = mapped_column(String(255), nullable=True)
    primary_source: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="new", server_default="new", index=True
    )
    owner: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
    )

    qualifications: Mapped[list["Qualification"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    scores: Mapped[list["LeadScore"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    activities: Mapped[list["Activity"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    webhook_events: Mapped[list["WebhookEvent"]] = relationship(
        back_populates="lead",
        passive_deletes=True,
    )
    outbound_messages: Mapped[list["OutboundMessage"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    human_handoffs: Mapped[list["HumanHandoff"]] = relationship(
        back_populates="lead",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"Lead(id={self.id!r}, primary_source={self.primary_source!r}, "
            f"status={self.status!r})"
        )
