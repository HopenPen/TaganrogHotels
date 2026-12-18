from datetime import date
from pydantic import Field, model_validator
from app.core.schemas import Name, Schema


class ClosureInput(Schema):
    roomId: int = Field(gt=0)
    checkIn: date
    checkOut: date
    reason: Name

    @model_validator(mode="after")
    def interval(self):
        if not 0 < (self.checkOut - self.checkIn).days <= 3660:
            raise ValueError("Укажите непустой период не длиннее 10 лет")
        return self
