"""Activity ORM model storing lead audit trail and lifecycle events."""

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, UTCDateTime, utc_now

if TYPE_CHECKING:
    from app.database.models.lead import Lead


class Activity(Base):
    """Immutable audit log entry associated with a lead lifecycle event."""

    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Column name is `metadata` in SQL; Python attribute avoids colliding with Base.metadata.
    event_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(),
        nullable=False,
        default=utc_now,
        server_default=func.now(),
        index=True,
    )

    lead: Mapped["Lead"] = relationship(back_populates="activities")

    def __repr__(self) -> str:
        return (
            f"Activity(id={self.id!r}, lead_id={self.lead_id!r}, "
            f"event_type={self.event_type!r})"
        )
