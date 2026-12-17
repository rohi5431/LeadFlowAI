"""Qualification ORM model storing structured LLM extraction snapshots."""

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.database.models.lead import Lead
    from app.database.models.lead_score import LeadScore
    from app.database.models.webhook_event import WebhookEvent


class Qualification(Base):
    """Structured qualification snapshot extracted for a lead."""

    __tablename__ = "qualifications"
    __table_args__ = (
        CheckConstraint(
            "extraction_confidence IS NULL OR "
            "(extraction_confidence >= 0.0 AND extraction_confidence <= 1.0)",
            name="extraction_confidence_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    webhook_event_id: Mapped[int | None] = mapped_column(
        ForeignKey("webhook_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    need: Mapped[str | None] = mapped_column(Text, nullable=True)
    budget_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    timeline: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decision_maker: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    purchase_intent: Mapped[str | None] = mapped_column(String(100), nullable=True)
    missing_fields: Mapped[list[Any]] = mapped_column(
        JSON, nullable=False, default=list
    )
    extracted_fields: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    evidence: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )

    lead: Mapped["Lead"] = relationship(back_populates="qualifications")
    webhook_event: Mapped["WebhookEvent | None"] = relationship(
        back_populates="qualifications"
    )
    scores: Mapped[list["LeadScore"]] = relationship(
        back_populates="qualification",
        passive_deletes=True,
    )

    def __repr__(self) -> str:
        return (
            f"Qualification(id={self.id!r}, lead_id={self.lead_id!r}, "
            f"extraction_confidence={self.extraction_confidence!r})"
        )
