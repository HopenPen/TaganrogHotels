from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base, IdentityModel
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.admin.models import StaffHotel
    from app.bookings.models import Booking, RoomOccupancy
    from app.staff.models import RoomClosure


class Hotel(IdentityModel, Base):
    __tablename__ = "hotels"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90"),
        CheckConstraint("longitude BETWEEN -180 AND 180"),
        CheckConstraint("(latitude IS NULL)=(longitude IS NULL)"),
    )
    name: Mapped[str] = mapped_column(Text)
    address: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    phone: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rooms: Mapped[list[Room]] = relationship(
        back_populates="hotel", passive_deletes="all"
    )
    feature_values: Mapped[list[HotelFeature]] = relationship(
        back_populates="hotel", passive_deletes="all"
    )
    media: Mapped[list[Media]] = relationship(
        back_populates="hotel", passive_deletes="all"
    )
    staff_assignments: Mapped[list["StaffHotel"]] = relationship(
        back_populates="hotel", passive_deletes="all"
    )


class RoomCategory(IdentityModel, Base):
    __tablename__ = "room_categories"
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    rooms: Mapped[list[Room]] = relationship(
        back_populates="category", passive_deletes="all"
    )


class Room(IdentityModel, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        UniqueConstraint("hotel_id", "number"),
        CheckConstraint("capacity>0"),
        CheckConstraint("available_to IS NULL OR available_to>available_from"),
        Index("rooms_category_idx", "category_id"),
    )
    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.hotels.id", ondelete="RESTRICT")
    )
    category_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.room_categories.id", ondelete="RESTRICT")
    )
    number: Mapped[str] = mapped_column(Text)
    capacity: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    available_from: Mapped[date] = mapped_column(
        Date,
        server_default=text("(CURRENT_TIMESTAMP AT TIME ZONE 'Europe/Moscow')::date"),
    )
    available_to: Mapped[date | None] = mapped_column(Date)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    hotel: Mapped[Hotel] = relationship(back_populates="rooms")
    category: Mapped[RoomCategory] = relationship(back_populates="rooms")
    tariffs: Mapped[list[Tariff]] = relationship(
        back_populates="room", passive_deletes="all"
    )
    bookings: Mapped[list["Booking"]] = relationship(
        back_populates="room", foreign_keys="Booking.room_id", passive_deletes="all"
    )
    closures: Mapped[list["RoomClosure"]] = relationship(
        back_populates="room", passive_deletes="all"
    )
    occupancies: Mapped[list["RoomOccupancy"]] = relationship(
        back_populates="room", passive_deletes="all"
    )
    feature_values: Mapped[list[RoomFeature]] = relationship(
        back_populates="room", passive_deletes="all"
    )
    media: Mapped[list[Media]] = relationship(
        back_populates="room", passive_deletes="all"
    )


class Tariff(IdentityModel, Base):
    __tablename__ = "tariffs"
    __table_args__ = (
        UniqueConstraint("id", "room_id"),
        CheckConstraint("nightly_price>=0"),
        CheckConstraint("currency='RUB'"),
        CheckConstraint("cancel_hours>=0"),
        Index("tariffs_room_idx", "room_id", postgresql_where=text("is_active")),
    )
    room_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(Text)
    nightly_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(CHAR(3), server_default=text("'RUB'"))
    meal_plan: Mapped[str] = mapped_column(Text, server_default=text("'Без питания'"))
    terms: Mapped[str] = mapped_column(Text)
    cancel_hours: Mapped[int] = mapped_column(Integer, server_default=text("24"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    room: Mapped[Room] = relationship(back_populates="tariffs")


class Feature(IdentityModel, Base):
    __tablename__ = "features"
    __table_args__ = (
        CheckConstraint("scope IN ('hotel','room')"),
        CheckConstraint("value_type IN ('boolean','number','text')"),
        CheckConstraint("value_type='number' OR unit IS NULL"),
    )
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)
    value_type: Mapped[str] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(Text)


class HotelFeature(Base):
    __tablename__ = "hotel_features"
    __table_args__ = (
        CheckConstraint("num_nonnulls(bool_value,number_value,text_value)<=1"),
        Index("hotel_features_feature_idx", "feature_id"),
    )
    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.hotels.id", ondelete="CASCADE"), primary_key=True
    )
    feature_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("hotel.features.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    bool_value: Mapped[bool | None] = mapped_column(Boolean)
    number_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    text_value: Mapped[str | None] = mapped_column(Text)
    hotel: Mapped[Hotel] = relationship(back_populates="feature_values")
    feature: Mapped[Feature] = relationship()


class RoomFeature(Base):
    __tablename__ = "room_features"
    __table_args__ = (
        CheckConstraint("num_nonnulls(bool_value,number_value,text_value)<=1"),
        Index("room_features_feature_idx", "feature_id"),
    )
    room_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="CASCADE"), primary_key=True
    )
    feature_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("hotel.features.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    bool_value: Mapped[bool | None] = mapped_column(Boolean)
    number_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 3))
    text_value: Mapped[str | None] = mapped_column(Text)
    room: Mapped[Room] = relationship(back_populates="feature_values")
    feature: Mapped[Feature] = relationship()


class Media(IdentityModel, Base):
    __tablename__ = "media"
    __table_args__ = (
        CheckConstraint("kind IN ('photo','floorplan')"),
        CheckConstraint("num_nonnulls(hotel_id,room_id)=1"),
        CheckConstraint("kind<>'floorplan' OR room_id IS NOT NULL"),
        Index(
            "media_hotel_idx", "hotel_id", postgresql_where=text("hotel_id IS NOT NULL")
        ),
        Index(
            "media_room_idx", "room_id", postgresql_where=text("room_id IS NOT NULL")
        ),
    )
    hotel_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hotel.hotels.id", ondelete="CASCADE")
    )
    room_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("hotel.rooms.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    caption: Mapped[str] = mapped_column(Text, server_default=text("''"))
    sort_order: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    hotel: Mapped[Hotel | None] = relationship(back_populates="media")
    room: Mapped[Room | None] = relationship(back_populates="media")
