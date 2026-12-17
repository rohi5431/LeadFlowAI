"""LeadScore ORM model recording Hot/Warm/Cold evaluations."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.database.models.lead import Lead
    from app.database.models.qualification import Qualification


class LeadScore(Base):
    """Lead scoring record storing numeric score, category, and signals."""

    __tablename__ = "lead_scores"
    __table_args__ = (
        CheckConstraint(
            "numerical_score >= 0",
            name="numerical_score_non_negative",
        ),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0.0 AND confidence <= 1.0)",
            name="confidence_range",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    qualification_id: Mapped[int | None] = mapped_column(
        ForeignKey("qualifications.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    numerical_score: Mapped[int] = mapped_column(Integer, nullable=False)
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    signals: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    rubric_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )

    lead: Mapped["Lead"] = relationship(back_populates="scores")
    qualification: Mapped["Qualification | None"] = relationship(
        back_populates="scores"
    )

    def __repr__(self) -> str:
        return (
            f"LeadScore(id={self.id!r}, lead_id={self.lead_id!r}, "
            f"numerical_score={self.numerical_score!r}, category={self.category!r})"
        )
