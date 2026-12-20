from sqlalchemy.orm import Session
from sqlalchemy import BigInteger, Numeric, column, func, select
from app.catalog.models import Hotel
from app.reports.schemas import Occupancy
from app.core.db import rows


def occupancy(session: Session, actor, data):
    report = func.hotel.occupancy_report(
        actor.id, data.hotelId, data.checkIn, data.checkOut
    ).table_valued(
        column("hotel_id", BigInteger),
        column("available_nights", BigInteger),
        column("booked_nights", BigInteger),
        column("occupancy_pct", Numeric),
    )
    statement = (
        select(
            report,
            Hotel.name.label("hotel_name"),
            Hotel.archived_at.is_not(None).label("archived"),
        )
        .join(Hotel, Hotel.id == report.c.hotel_id)
        .order_by(Hotel.name, Hotel.id)
    )
    return [Occupancy(**row) for row in rows(session, statement)]
