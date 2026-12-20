from typing import Literal
from pydantic import Field
from app.core.schemas import Name, Schema


class UserUpdate(Schema):
    role: Literal["client", "staff", "admin"] | None = None
    hotelIds: list[int] | None = Field(default=None, max_length=100)
    hotelId: int | None = Field(default=None, gt=0)
    isActive: bool | None = None


class RulesUpdate(Schema):
    # Version 1 uses fixed 2–5 hotels and deterministic rules; only supported criteria are configurable.
    criteria: list[Literal["price", "parking", "cancel", "distance"]] = Field(
        min_length=1, max_length=4
    )


class LandmarkInput(Schema):
    name: Name
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lon: float = Field(ge=-180, le=180, allow_inf_nan=False)


class CategoryInput(Schema):
    code: str = Field(pattern=r"^[a-z][a-z0-9_]{0,63}$")
    name: Name
