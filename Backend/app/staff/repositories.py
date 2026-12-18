from sqlalchemy.orm import Session
from sqlalchemy import func, select, update
from app.admin.models import AuditEvent
from app.bookings.models import Booking
from app.catalog.models import Media, Room, Tariff
from app.core.db import as_dict, model_one, one
from app.staff.models import RoomClosure


def closures(session: Session, hotel_id):
    records = session.execute(
        select(RoomClosure, Room.number)
        .join(Room)
        .where(Room.hotel_id == hotel_id, RoomClosure.is_cancelled.is_(False))
        .order_by(func.lower(RoomClosure.period), RoomClosure.id)
    )
    return [
        dict(
            id=c.id,
            roomId=str(c.room_id),
            roomName=number,
            checkIn=c.period.lower,
            checkOut=c.period.upper,
            reason=c.reason,
        )
        for c, number in records
    ]


def add_closure(session: Session, actor, data):
    return dict(
        id=session.scalar(
            select(
                func.hotel.add_closure(
                    actor.id, data.roomId, data.checkIn, data.checkOut, data.reason
                )
            )
        )
    )


def booking_room(session: Session, booking_id):
    return one(session, select(Booking.room_id).where(Booking.id == booking_id))[
        "room_id"
    ]


def stay(session: Session, actor, booking_id, status):
    session.execute(select(func.hotel.set_stay_status(actor.id, booking_id, status)))


def archive_room(session: Session, room_id, data):
    session.execute(
        update(Room)
        .where(Room.id == room_id)
        .values(
            archived_at=func.coalesce(Room.archived_at, func.clock_timestamp())
            if data.archived
            else None
        )
    )


def closure_room(session: Session, closure_id):
    return one(
        session, select(RoomClosure.room_id).where(RoomClosure.id == closure_id)
    )["room_id"]


def cancel_closure(session: Session, actor, closure_id):
    session.execute(select(func.hotel.cancel_closure(actor.id, closure_id)))


def add_tariff(session: Session, room_id, data):
    tariff = Tariff(room_id=room_id, **data.model_dump())
    session.add(tariff)
    session.flush()
    return as_dict(tariff)


def update_tariff(session: Session, room_id, tariff_id, data):
    tariff = model_one(
        session, select(Tariff).where(Tariff.id == tariff_id, Tariff.room_id == room_id)
    )
    for key, value in data.model_dump().items():
        setattr(tariff, key, value)
    session.flush()
    return as_dict(tariff)


def add_media(session: Session, hotel_id, room_id, data):
    media = Media(
        hotel_id=None if room_id else hotel_id, room_id=room_id, **data.model_dump()
    )
    session.add(media)
    session.flush()
    return as_dict(media)


def media_owner(session: Session, media_id, hid):
    return one(
        session,
        select(Media.id, Media.room_id)
        .outerjoin(Room)
        .where(
            Media.id == media_id, func.coalesce(Media.hotel_id, Room.hotel_id) == hid
        ),
    )


def update_media(session: Session, media_id, data):
    media = model_one(session, select(Media).where(Media.id == media_id))
    for key, value in data.model_dump().items():
        setattr(media, key, value)
    session.flush()
    return as_dict(media)


def delete_media(session: Session, media_id, actor):
    media = model_one(session, select(Media).where(Media.id == media_id))
    session.delete(media)
    session.add(
        AuditEvent(
            actor_id=actor.id, entity="media", record_id=str(media_id), action="DELETE"
        )
    )
    session.flush()
