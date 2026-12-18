from sqlalchemy.orm import Session
from sqlalchemy import BigInteger, CHAR, Numeric, Text, column, func, select, update
from app.auth.models import Client
from app.bookings.models import Booking
from app.catalog.models import Hotel, Room, Tariff
from app.core.db import as_dict, model_one, one, rows
from app.notifications.models import OutboxEvent


def offers_table(check_in, check_out, guests):
    return func.hotel.find_offers(check_in, check_out, guests).table_valued(
        column("hotel_id", BigInteger),
        column("hotel_name", Text),
        column("room_id", BigInteger),
        column("tariff_id", BigInteger),
        column("total_price", Numeric),
        column("currency", CHAR(3)),
        column("meal_plan", Text),
        column("terms", Text),
    )


def tariff(session: Session, room_id, tariff_id):
    return model_one(
        session,
        select(Tariff)
        .where(Tariff.id == tariff_id, Tariff.room_id == room_id, Tariff.is_active)
        .with_for_update(read=True),
    )


def existing(session: Session, request_id):
    session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(str(request_id), 0)))
    )
    booking = session.scalar(select(Booking).where(Booking.request_id == request_id))
    return as_dict(booking) if booking else None


def client_id(session: Session, actor):
    return one(
        session,
        select(Client.id)
        .where(Client.account_id == actor.id, Client.archived_at.is_(None))
        .with_for_update(read=True),
    )["id"]


def create(session: Session, actor, client, data, source, fingerprint):
    # Stored function preserves the database's atomic contract/occupancy/audit/outbox protocol.
    return session.scalar(
        select(
            func.hotel.create_booking(
                actor.id,
                client,
                data.roomId,
                data.tariffId,
                data.trip.checkIn,
                data.trip.checkOut,
                data.trip.guests,
                source,
                data.requestId,
                data.acceptedPrice,
                fingerprint,
            )
        )
    )


def list_bookings(session: Session, actor, hotel_id=None, booking_id=None):
    function = (
        func.hotel.my_bookings(actor.id)
        if hotel_id is None
        else func.hotel.hotel_bookings(actor.id, hotel_id)
    )
    bookings = function.table_valued(
        *(column(c.name, c.type) for c in Booking.__table__.columns)
    )
    statement = (
        select(
            *bookings.c,
            Hotel.name.label("hotel_name"),
            Room.number.label("room_name"),
            Tariff.name.label("tariff_name"),
            Client.full_name,
            Client.email,
            Client.phone,
        )
        .select_from(bookings)
        .join(Room, Room.id == bookings.c.room_id)
        .join(Hotel, Hotel.id == Room.hotel_id)
        .join(Tariff, Tariff.id == bookings.c.tariff_id)
        .join(Client, Client.id == bookings.c.client_id)
        .order_by(bookings.c.created_at.desc(), bookings.c.id.desc())
        .limit(1000)
    )
    if booking_id is not None:
        statement = statement.where(bookings.c.id == booking_id)
    result = rows(session, statement)
    ids = [b["id"] for b in result]
    events = (
        rows(
            session,
            select(
                OutboxEvent.booking_id, OutboxEvent.event_type, OutboxEvent.created_at
            )
            .where(OutboxEvent.booking_id.in_(ids))
            .order_by(OutboxEvent.id),
        )
        if ids
        else []
    )
    return result, events


def available_offer(session: Session, data, rid, tid):
    offers = offers_table(data.trip.checkIn, data.trip.checkOut, data.trip.guests)
    row = (
        session.execute(
            select(offers).where(offers.c.room_id == rid, offers.c.tariff_id == tid)
        )
        .mappings()
        .first()
    )
    return dict(row) if row else None


def room_in_hotel(session: Session, rid, hid):
    return one(session, select(Room.id).where(Room.id == rid, Room.hotel_id == hid))


def client_owner(session: Session, client):
    return one(session, select(Client.account_id).where(Client.id == client))[
        "account_id"
    ]


def lock_room(session: Session, rid):
    return model_one(session, select(Room).where(Room.id == rid).with_for_update())


def update_contact(session: Session, client, data):
    session.execute(
        update(Client)
        .where(Client.id == client)
        .values(full_name=data.name, email=str(data.email).lower(), phone=data.phone)
    )


def add_phone_client(session: Session, data):
    client = Client(
        full_name=data.name,
        email=str(data.email).lower() if data.email else None,
        phone=data.phone,
    )
    session.add(client)
    session.flush()
    return client.id


def booking_room(session: Session, booking_id):
    return one(session, select(Booking.room_id).where(Booking.id == booking_id))[
        "room_id"
    ]


def cancel(session: Session, actor, booking_id):
    return dict(
        status=session.scalar(select(func.hotel.cancel_booking(actor.id, booking_id)))
    )


def expire_holds(session: Session):
    return session.scalar(select(func.hotel.expire_holds()))
