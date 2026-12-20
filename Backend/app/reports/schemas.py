from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from pydantic import Field, field_serializer, model_validator
from app.core.schemas import Schema


class Occupancy(Schema):
    hotel_id: int
    hotel_name: str
    archived: bool
    available_nights: int = Field(ge=0)
    booked_nights: int = Field(ge=0)
    occupancy_pct: Decimal | None
    note: str | None = None

    @field_serializer("occupancy_pct")
    def serialize_percent(self, value):
        return float(value) if value is not None else None


class ReportPeriod(Schema):
    checkIn: date
    checkOut: date
    hotelId: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def interval(self):
        if not 0 < (self.checkOut - self.checkIn).days <= 3660:
            raise ValueError("Укажите период от 1 дня до 10 лет")
        return self


class OccupancyReport(Schema):
    checkIn: date
    checkOut: date
    nights: int
    scope: Literal["hotel", "network"]
    calculatedAt: datetime
    timezone: Literal["Europe/Moscow"] = "Europe/Moscow"
    available: int = Field(ge=0)
    occupied: int = Field(ge=0)
    percent: Decimal | None
    note: str | None
    hotels: list[Occupancy]

    @field_serializer("percent")
    def serialize_percent(self, value):
        return float(value) if value is not None else None
