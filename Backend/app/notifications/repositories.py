from sqlalchemy.orm import Session
from datetime import timedelta
from sqlalchemy import func, or_, select, update
from app.auth.models import Client
from app.bookings.models import Booking
from app.notifications.models import OutboxEvent
from app.notifications.schemas import Delivery
from app.core.db import rows


def claim(session: Session):
    due = select(OutboxEvent.id).where(
        OutboxEvent.sent_at.is_(None),
        OutboxEvent.next_attempt_at <= func.clock_timestamp(),
        or_(
            OutboxEvent.locked_until.is_(None),
            OutboxEvent.locked_until < func.clock_timestamp(),
        ),
    )
    due = (
        due.order_by(OutboxEvent.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .cte("due")
    )
    statement = (
        update(OutboxEvent)
        .where(OutboxEvent.id == due.c.id)
        .values(
            attempts=OutboxEvent.attempts + 1,
            locked_until=func.clock_timestamp() + timedelta(minutes=2),
        )
        .returning(
            OutboxEvent.id,
            OutboxEvent.booking_id,
            OutboxEvent.event_type,
            OutboxEvent.dedup_key,
        )
    )
    row = (
        session.execute(statement.execution_options(synchronize_session=False))
        .mappings()
        .first()
    )
    if row is None:
        return None
    email = session.scalar(
        select(Client.email)
        .join(Booking, Booking.client_id == Client.id)
        .where(Booking.id == row["booking_id"])
    )
    return Delivery(**row, email=email)


def finish(session: Session, delivery, success):
    if success:
        values = dict(sent_at=func.clock_timestamp(), locked_until=None)
    else:
        delay = func.least(
            3600, 30 * func.power(2, func.least(OutboxEvent.attempts, 7))
        ) * timedelta(seconds=1)
        values = dict(locked_until=None, next_attempt_at=func.clock_timestamp() + delay)
    session.execute(
        update(OutboxEvent).where(OutboxEvent.id == delivery.id).values(**values)
    )


def mine(session: Session, actor):
    return rows(
        session,
        select(
            OutboxEvent.id,
            OutboxEvent.booking_id,
            OutboxEvent.event_type,
            OutboxEvent.created_at,
            OutboxEvent.sent_at,
            OutboxEvent.attempts,
        )
        .join(Booking)
        .join(Client)
        .where(Client.account_id == actor.id)
        .order_by(OutboxEvent.id.desc())
        .limit(500),
    )
