from fastapi import APIRouter, Depends

from app.auth.schemas import Actor
from app.auth.services import current_actor
from app.payments import services
from app.payments.schemas import Checkout, Webhook

router = APIRouter(prefix="/payments", tags=["Оплата"])


@router.get("/bookings/{booking_id}")
def state(booking_id: int, actor: Actor = Depends(current_actor)):
    return services.state(actor, booking_id)


@router.post("/bookings/{booking_id}/checkout")
def checkout(booking_id: int, data: Checkout, actor: Actor = Depends(current_actor)):
    return services.checkout(actor, booking_id, data.requestId)


@router.post("/bookings/{booking_id}/refresh")
def refresh(booking_id: int, actor: Actor = Depends(current_actor)):
    return services.refresh(actor, booking_id)


@router.post("/webhook")
def webhook(data: Webhook):
    services.webhook(data)
    return {"status": "ok"}
