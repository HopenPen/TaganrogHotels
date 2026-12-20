from datetime import date, datetime
from decimal import Decimal
from sqlalchemy import (
    BigInteger,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.models import Base
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.catalog.models import Hotel


class DailyRevenue(Base):
    __tablename__ = "daily_revenue"
    __table_args__ = (Index("revenue_date_idx", "report_date"),)
    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotel.hotels.id", ondelete="RESTRICT"), primary_key=True
    )
    report_date: Mapped[date] = mapped_column(Date, primary_key=True)
    receipts: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    refunds: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    net: Mapped[Decimal | None] = mapped_column(
        Numeric(16, 2), Computed("receipts-refunds", persisted=True)
    )
    refreshed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    hotel: Mapped["Hotel"] = relationship()
