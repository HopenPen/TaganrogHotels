from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from app.reports.repositories import occupancy
from app.reports.schemas import OccupancyReport

NO_INVENTORY = "В выбранном периоде нет доступных номеро-ночей; процент загрузки не рассчитывается."


def report(session, actor, data):
    if actor.role != "admin" and data.hotelId is None:
        raise HTTPException(403, "Для сотрудника требуется назначенная гостиница")
    rows = occupancy(session, actor, data)
    available = sum(r.available_nights for r in rows)
    booked = sum(r.booked_nights for r in rows)
    for row in rows:
        if not row.available_nights:
            row.note = NO_INVENTORY
    return OccupancyReport(
        checkIn=data.checkIn,
        checkOut=data.checkOut,
        nights=(data.checkOut - data.checkIn).days,
        scope="network" if data.hotelId is None else "hotel",
        calculatedAt=datetime.now(timezone.utc),
        available=available,
        occupied=booked,
        percent=(Decimal(100) * booked / available).quantize(
            Decimal(".01"), rounding=ROUND_HALF_UP
        )
        if available
        else None,
        note=None if available else NO_INVENTORY,
        hotels=rows,
    )
