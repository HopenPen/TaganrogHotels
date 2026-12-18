from datetime import datetime
from decimal import Decimal
from typing import Any
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Numeric,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from app.core.models import Base, IdentityModel


class Landmark(IdentityModel, Base):
    __tablename__ = "landmarks"
    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90"),
        CheckConstraint("longitude BETWEEN -180 AND 180"),
    )
    name: Mapped[str] = mapped_column(Text, unique=True)
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))


class ComparisonRule(Base):
    __tablename__ = "comparison_rules"
    __table_args__ = (
        CheckConstraint("version>0"),
        CheckConstraint("jsonb_typeof(rules)='object'"),
        Index(
            "one_current_rules",
            "is_current",
            unique=True,
            postgresql_where=text("is_current"),
        ),
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    rules: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    is_current: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
