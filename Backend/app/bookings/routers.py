from fastapi import APIRouter, Depends
from app.auth.schemas import Actor
from app.auth.services import current_actor
from app.bookings import services
from app.bookings.schemas import BookingInput, QuoteInput
from app.core.db import run

router = APIRouter(prefix="/bookings", tags=["Бронирование"])


@router.post("/quote")
def quote(data: QuoteInput):
    return run(lambda conn: services.quote(conn, data))


@router.post("", status_code=201)
def create(data: BookingInput, actor: Actor = Depends(current_actor)):
    return run(lambda conn: services.create(conn, actor, data), actor.id)


@router.get("")
def my_bookings(actor: Actor = Depends(current_actor)):
    return run(lambda conn: services.list_bookings(conn, actor))


@router.post("/{booking_id}/cancel")
def cancel(booking_id: int, actor: Actor = Depends(current_actor)):
    return run(lambda conn: services.cancel(conn, actor, booking_id), actor.id)
