from __future__ import annotations
from datetime import datetime
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base, IdentityModel
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.bookings.models import Booking


class OutboxEvent(IdentityModel, Base):
    __tablename__ = "outbox"
    __table_args__ = (
        CheckConstraint("attempts>=0"),
        Index("outbox_pending_idx", "id", postgresql_where=text("sent_at IS NULL")),
        Index("outbox_booking_idx", "booking_id"),
        Index(
            "outbox_due_idx",
            "next_attempt_at",
            postgresql_where=text("sent_at IS NULL"),
        ),
    )
    booking_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.bookings.id", ondelete="RESTRICT")
    )
    event_type: Mapped[str] = mapped_column(Text)
    dedup_key: Mapped[str] = mapped_column(Text, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    booking: Mapped["Booking"] = relationship(back_populates="notifications")
