"""Import every model before configuring mappers or inspecting the complete schema."""

from app.admin.models import AuditEvent, StaffHotel
from app.auth.models import Account, AuthRateLimit, AuthSession, Client
from app.backups.models import BackupRun
from app.bookings.models import Booking, Payment, PaymentEvent, Refund, RoomOccupancy
from app.catalog.models import (
    Feature,
    Hotel,
    HotelFeature,
    Media,
    Room,
    RoomCategory,
    RoomFeature,
    Tariff,
)
from app.comparison.models import ComparisonRule, Landmark
from app.core.models import Base, SchemaMigration
from app.notifications.models import OutboxEvent
from app.reports.models import DailyRevenue
from app.staff.models import RoomClosure

__all__ = [
    "Base",
    "SchemaMigration",
    "Account",
    "AuthRateLimit",
    "AuthSession",
    "Client",
    "AuditEvent",
    "StaffHotel",
    "BackupRun",
    "Booking",
    "Payment",
    "PaymentEvent",
    "Refund",
    "RoomOccupancy",
    "Feature",
    "Hotel",
    "HotelFeature",
    "Media",
    "Room",
    "RoomCategory",
    "RoomFeature",
    "Tariff",
    "ComparisonRule",
    "Landmark",
    "OutboxEvent",
    "DailyRevenue",
    "RoomClosure",
]
