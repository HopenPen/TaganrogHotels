from __future__ import annotations
from datetime import datetime
from sqlalchemy import (
    BigInteger,
    Boolean,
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
    from app.admin.models import StaffHotel
    from app.bookings.models import Booking


class Account(IdentityModel, Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("email=lower(email)"),
        CheckConstraint("length(password_hash)>=20"),
        CheckConstraint("role IN ('client','staff','admin')"),
    )
    email: Mapped[str] = mapped_column(Text, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    client: Mapped[Client | None] = relationship(
        back_populates="account", passive_deletes="all"
    )
    sessions: Mapped[list[AuthSession]] = relationship(
        back_populates="account", passive_deletes="all"
    )
    staff_assignments: Mapped[list["StaffHotel"]] = relationship(
        back_populates="account", passive_deletes="all"
    )


class Client(IdentityModel, Base):
    __tablename__ = "clients"
    __table_args__ = (
        CheckConstraint("length(trim(full_name))>0"),
        CheckConstraint(
            "NULLIF(trim(email),'') IS NOT NULL OR NULLIF(trim(phone),'') IS NOT NULL"
        ),
        Index(
            "clients_name_idx",
            func.lower(text("full_name")).label("full_name_lower"),
            postgresql_ops={"full_name_lower": "text_pattern_ops"},
        ),
    )
    account_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hotel.accounts.id", ondelete="RESTRICT"), unique=True
    )
    full_name: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    account: Mapped[Account | None] = relationship(back_populates="client")
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="client", passive_deletes="all"
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("sessions_expiry_idx", "expires_at"),
        Index("sessions_account_idx", "account_id"),
    )
    token_hash: Mapped[str] = mapped_column(Text, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.accounts.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    account: Mapped[Account] = relationship(back_populates="sessions")


class AuthRateLimit(Base):
    __tablename__ = "auth_rate_limits"
    __table_args__ = (
        CheckConstraint("attempts>0"),
        Index("login_limits_window_idx", "window_start"),
    )
    bucket: Mapped[str] = mapped_column(Text, primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer)
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
