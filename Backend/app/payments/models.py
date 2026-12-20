"""Payment intents and full refunds. Card details are held exclusively by YooKassa."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CHAR,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, IdentityModel


class ProcessingFields:
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), unique=True, server_default=func.gen_random_uuid()
    )
    provider_reference: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    next_check_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)


class Payment(ProcessingFields, IdentityModel, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider", "provider_reference"),
        CheckConstraint("amount>=0"),
        CheckConstraint("currency='RUB'"),
        CheckConstraint("status IN ('pending','succeeded','failed')"),
        CheckConstraint("(status='succeeded')=(paid_at IS NOT NULL)"),
        CheckConstraint("attempts>=0"),
        Index("payments_booking_idx", "booking_id"),
        Index(
            "payments_one_pending_idx",
            "booking_id",
            unique=True,
            postgresql_where=text("status='pending'"),
        ),
        Index(
            "payments_due_idx",
            "next_check_at",
            postgresql_where=text("status='pending'"),
        ),
    )
    booking_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.bookings.id", ondelete="RESTRICT")
    )
    provider: Mapped[str] = mapped_column(Text)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'RUB'"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    confirmation_url: Mapped[str | None] = mapped_column(Text)
    return_url: Mapped[str] = mapped_column(Text)
    test_mode: Mapped[bool] = mapped_column(Boolean)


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


class Refund(ProcessingFields, IdentityModel, Base):
    __tablename__ = "refunds"
    __table_args__ = (
        CheckConstraint("amount>=0"),
        CheckConstraint("status IN ('pending','succeeded','failed')"),
        CheckConstraint("(status='succeeded')=(completed_at IS NOT NULL)"),
        CheckConstraint("attempts>=0"),
        UniqueConstraint("provider_reference"),
        Index(
            "refunds_due_idx",
            "next_check_at",
            postgresql_where=text("status='pending'"),
        ),
    )
    payment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.payments.id", ondelete="RESTRICT"), unique=True
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(Text, server_default=text("'pending'"))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
