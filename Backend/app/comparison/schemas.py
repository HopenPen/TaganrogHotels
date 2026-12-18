from typing import Literal
from pydantic import Field, model_validator
from app.core.schemas import Schema, Trip


class ComparisonInput(Schema):
    hotelIds: list[int] = Field(min_length=2, max_length=5)
    trip: Trip
    choices: dict[str, str] = Field(default_factory=dict)
    priorities: list[Literal["price", "parking", "cancel", "distance"]] = Field(
        default_factory=list, max_length=4
    )
    landmark: str | None = None

    @model_validator(mode="after")
    def distinct(self):
        if len(set(self.hotelIds)) != len(self.hotelIds) or any(
            i <= 0 for i in self.hotelIds
        ):
            raise ValueError("Выберите 2–5 различных гостиниц")
        if len(set(self.priorities)) != len(self.priorities):
            raise ValueError("Приоритеты не должны повторяться")
        return self
