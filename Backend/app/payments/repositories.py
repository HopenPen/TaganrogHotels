from fastapi import HTTPException
from sqlalchemy import column, func, select

from app.bookings.models import Booking
from app.core.db import as_dict
from app.payments.models import Payment, Refund


def authorized_booking(session, actor, booking_id):
    if not session.scalar(select(func.hotel.can_read_booking(actor.id, booking_id))):
        raise HTTPException(403, "Недостаточно прав")
    return as_dict(session.get(Booking, booking_id))


def get(session, model, identity):
    item = session.get(model, identity)
    if item is None:
        raise HTTPException(404, "Операция не найдена")
    return as_dict(item)


def start(session, actor, booking_id, request_id, test_mode, return_url):
    return session.scalar(
        select(
            func.hotel.start_payment(
                actor.id, booking_id, request_id, test_mode, return_url
            )
        )
    )


def claim(session, model, identity=None):
    function = (
        func.hotel.claim_payment(identity)
        if model is Payment
        else func.hotel.claim_refund(identity)
    )
    source = function.table_valued(
        *(column(c.name, c.type) for c in model.__table__.columns)
    )
    row = session.execute(select(source)).mappings().first()
    return dict(row) if row else None


def finish_payment(session, payment, data, url, paid_at):
    status = {"succeeded": "succeeded", "canceled": "failed"}.get(
        data["status"], "pending"
    )
    session.execute(
        select(
            func.hotel.apply_payment(payment["id"], data["id"], status, url, paid_at)
        )
    )


def finish_refund(session, refund, data, completed_at):
    status = {"succeeded": "succeeded", "canceled": "failed"}.get(
        data["status"], "pending"
    )
    session.execute(
        select(func.hotel.apply_refund(refund["id"], data["id"], status, completed_at))
    )


def error(session, model, identity, code, terminal=False):
    session.execute(
        select(
            func.hotel.processing_error(model.__tablename__, identity, code, terminal)
        )
    )


def pause(session, model, identity):
    session.execute(select(func.hotel.pause_processing(model.__tablename__, identity)))


def payments(session, booking_id):
    return [
        as_dict(p)
        for p in session.scalars(
            select(Payment)
            .where(Payment.booking_id == booking_id)
            .order_by(Payment.id.desc())
        )
    ]


def refunds(session, booking_id):
    return [
        as_dict(r)
        for r in session.scalars(
            select(Refund)
            .join(Payment, Payment.id == Refund.payment_id)
            .where(Payment.booking_id == booking_id)
            .order_by(Refund.id.desc())
        )
    ]


def provider_id(session, model, reference):
    return session.scalar(select(model.id).where(model.provider_reference == reference))
