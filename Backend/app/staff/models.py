from __future__ import annotations
from datetime import date
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Text,
    text,
)
from sqlalchemy.dialects.postgresql import DATERANGE, Range
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base, IdentityModel
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.bookings.models import RoomOccupancy
    from app.catalog.models import Room


class RoomClosure(IdentityModel, Base):
    __tablename__ = "room_closures"
    __table_args__ = (
        CheckConstraint(
            "NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)"
        ),
        CheckConstraint("lower_inc(period) AND NOT upper_inc(period)"),
        Index("closures_room_idx", "room_id"),
    )
    room_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="RESTRICT")
    )
    period: Mapped[Range[date]] = mapped_column(DATERANGE)
    reason: Mapped[str] = mapped_column(Text)
    is_cancelled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    room: Mapped["Room"] = relationship(back_populates="closures")
    occupancy: Mapped["RoomOccupancy | None"] = relationship(
        back_populates="closure", passive_deletes="all"
    )
