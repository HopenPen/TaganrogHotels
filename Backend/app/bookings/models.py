from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID
from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import (
    DATERANGE,
    UUID as PGUUID,
    ExcludeConstraint,
    Range,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base, IdentityModel
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.auth.models import Client
    from app.catalog.models import Room, Tariff
    from app.notifications.models import OutboxEvent
    from app.staff.models import RoomClosure


class Booking(IdentityModel, Base):
    __tablename__ = "bookings"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tariff_id", "room_id"],
            ["hotel.tariffs.id", "hotel.tariffs.room_id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(request_fingerprint)=64"),
        CheckConstraint("guests>0"),
        CheckConstraint("source IN ('web','phone')"),
        CheckConstraint(
            "status IN ('pending','confirmed','checked_in','checked_out','cancelled','expired','paid_conflict')"
        ),
        CheckConstraint("total_price>=0"),
        CheckConstraint("currency='RUB'"),
        CheckConstraint(
            "NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)"
        ),
        CheckConstraint("lower_inc(period) AND NOT upper_inc(period)"),
        Index("bookings_client_idx", "client_id", text("created_at DESC")),
        Index("bookings_tariff_room_idx", "tariff_id", "room_id"),
        Index("bookings_room_idx", "room_id"),
        Index(
            "bookings_hold_idx", "hold_until", postgresql_where=text("status='pending'")
        ),
    )
    request_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), unique=True)
    request_fingerprint: Mapped[str] = mapped_column(Text)
    client_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.clients.id", ondelete="RESTRICT")
    )
    room_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="RESTRICT")
    )
    tariff_id: Mapped[int] = mapped_column(BigInteger)
    period: Mapped[Range[date]] = mapped_column(DATERANGE)
    guests: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    total_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'RUB'"))
    saved_terms: Mapped[str] = mapped_column(Text)
    saved_meal_plan: Mapped[str] = mapped_column(Text)
    free_cancel_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    hold_until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    client: Mapped["Client"] = relationship(back_populates="bookings")
    room: Mapped["Room"] = relationship(
        back_populates="bookings", foreign_keys=[room_id]
    )
    tariff: Mapped["Tariff"] = relationship(viewonly=True)
    occupancy: Mapped[RoomOccupancy | None] = relationship(
        back_populates="booking", passive_deletes="all"
    )
    notifications: Mapped[list["OutboxEvent"]] = relationship(
        back_populates="booking", passive_deletes="all"
    )


class RoomOccupancy(IdentityModel, Base):
    __tablename__ = "room_occupancies"
    __table_args__ = (
        CheckConstraint("num_nonnulls(booking_id,closure_id)=1"),
        ExcludeConstraint(
            ("room_id", "="), ("period", "&&"), using="gist", where=text("is_active")
        ),
    )
    room_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="RESTRICT")
    )
    period: Mapped[Range[date]] = mapped_column(DATERANGE)
    booking_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hotel.bookings.id", ondelete="RESTRICT"), unique=True
    )
    closure_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("hotel.room_closures.id", ondelete="RESTRICT"),
        unique=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean)
    room: Mapped["Room"] = relationship(back_populates="occupancies")
    booking: Mapped[Booking | None] = relationship(back_populates="occupancy")
    closure: Mapped["RoomClosure | None"] = relationship(back_populates="occupancy")


# Storage mappings from the supplied schema; payment processing is intentionally absent.
class Payment(IdentityModel, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider", "provider_reference"),
        CheckConstraint("amount>=0"),
        CheckConstraint("currency='RUB'"),
        CheckConstraint("status IN ('pending','succeeded','failed')"),
        CheckConstraint("(status='succeeded')=(paid_at IS NOT NULL)"),
        Index("payments_booking_idx", "booking_id"),
    )
    booking_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.bookings.id", ondelete="RESTRICT")
    )
    provider: Mapped[str] = mapped_column(Text)
    provider_reference: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'RUB'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    booking: Mapped[Booking] = relationship()


class PaymentEvent(Base):
    __tablename__ = "payment_events"
    __table_args__ = (Index("payment_events_payment_idx", "payment_id"),)
    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.payments.id", ondelete="RESTRICT")
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    payment: Mapped[Payment] = relationship()


class Refund(IdentityModel, Base):
    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint("amount>=0"),
        CheckConstraint("status IN ('pending','succeeded','failed')"),
        CheckConstraint("(status='succeeded')=(completed_at IS NOT NULL)"),
    )
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.payments.id", ondelete="RESTRICT"), unique=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payment: Mapped[Payment] = relationship()
