from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from zoneinfo import ZoneInfo
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

MOSCOW = ZoneInfo("Europe/Moscow")
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Money = Annotated[
    Decimal, Field(ge=0, max_digits=14, decimal_places=2, allow_inf_nan=False)
]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Trip(Schema):
    checkIn: date
    checkOut: date
    guests: int = Field(ge=1, le=100)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.checkIn < datetime.now(MOSCOW).date():
            raise ValueError("Дата заезда не может быть в прошлом")
        if not 0 < (self.checkOut - self.checkIn).days <= 366:
            raise ValueError("Период проживания должен составлять от 1 до 366 ночей")
        return self


class Contact(Schema):
    name: Name
    email: EmailStr
    phone: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=5, max_length=40, pattern=r"^[+\d()\s-]+$"
        ),
    ]
