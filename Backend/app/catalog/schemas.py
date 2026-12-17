from datetime import date
from typing import Literal
from pydantic import Field, model_validator
from app.core.schemas import Money, Name, Schema


class HotelInput(Schema):
    name: Name
    address: Name
    description: str = Field(default="", max_length=10000)
    feature: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    parking: bool | None = None
    wifi: bool | None = None
    image: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Необходимо указать обе координаты")
        return self


class ArchiveInput(Schema):
    archived: bool


class RoomInput(Schema):
    name: Name  # Concrete room number, unique within the hotel.
    category: Name
    capacity: int = Field(ge=1, le=100)
    area: float | None = Field(default=None, gt=0, le=10000, allow_inf_nan=False)
    bed: str | None = Field(default=None, max_length=1000)
    equipment: str | None = Field(default=None, max_length=4000)
    price: Money
    tariff: Name
    breakfast: bool = False
    cancel: bool = True
    cancelHours: int = Field(default=24, ge=0, le=8760)
    terms: str = Field(
        default="Полная предоплата; бесплатная отмена согласно сроку тарифа",
        min_length=1,
        max_length=4000,
    )
    image: str | None = Field(default=None, max_length=2000)
    plan: str | None = Field(default=None, max_length=2000)
    availableFrom: date | None = None
    availableTo: date | None = None


class TariffInput(Schema):
    name: Name
    nightly_price: Money
    meal_plan: Name = "Без питания"
    terms: str = Field(min_length=1, max_length=4000)
    cancel_hours: int = Field(default=24, ge=0, le=8760)
    is_active: bool = True


class FeatureInput(Schema):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    name: Name
    scope: Literal["hotel", "room"]
    value_type: Literal["boolean", "number", "text"]
    unit: str | None = Field(default=None, max_length=40)


class FeatureValue(Schema):
    bool_value: bool | None = None
    number_value: float | None = Field(default=None, allow_inf_nan=False)
    text_value: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def one_type(self):
        if (
            sum(
                x is not None
                for x in (self.bool_value, self.number_value, self.text_value)
            )
            > 1
        ):
            raise ValueError("Заполните не более одного типа значения")
        return self


class MediaInput(Schema):
    kind: Literal["photo", "floorplan"]
    storage_key: str = Field(min_length=1, max_length=2000)
    caption: str = Field(default="", max_length=2000)
    sort_order: int = 0
