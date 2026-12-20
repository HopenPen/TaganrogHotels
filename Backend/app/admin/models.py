from __future__ import annotations
from datetime import datetime
from typing import Any
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base, IdentityModel
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.auth.models import Account
    from app.catalog.models import Hotel


class StaffHotel(Base):
    __tablename__ = "staff_hotels"
    __table_args__ = (Index("staff_hotels_hotel_idx", "hotel_id"),)
    account_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("hotel.accounts.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.hotels.id", ondelete="RESTRICT"), primary_key=True
    )
    account: Mapped["Account"] = relationship(back_populates="staff_assignments")
    hotel: Mapped["Hotel"] = relationship(back_populates="staff_assignments")


class AuditEvent(IdentityModel, Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("audit_actor_idx", "actor_id", "at"),)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    actor_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hotel.accounts.id", ondelete="RESTRICT")
    )
    db_user: Mapped[str] = mapped_column(Text, server_default=text("session_user"))
    entity: Mapped[str] = mapped_column(Text)
    record_id: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, server_default=text("'{}'::jsonb")
    )
    actor: Mapped["Account | None"] = relationship()
