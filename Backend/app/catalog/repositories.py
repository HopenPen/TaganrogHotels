from sqlalchemy.orm import Session
from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from app.admin.models import StaffHotel
from app.auth.models import Account
from app.bookings.repositories import offers_table
from app.catalog.models import (
    Feature,
    Hotel,
    HotelFeature,
    Media,
    Room,
    RoomCategory,
    RoomFeature,
    Tariff,
)
from app.comparison.models import Landmark
from app.core.db import as_dict, model_one, one, rows


def landmarks(session: Session):
    return rows(
        session,
        select(
            cast(Landmark.id, String).label("id"),
            Landmark.name,
            Landmark.latitude.label("lat"),
            Landmark.longitude.label("lon"),
        ).order_by(Landmark.id),
    )


def hotel_scope(session: Session, actor, hotel_id):
    one(session, select(Hotel.id).where(Hotel.id == hotel_id))
    assigned = (
        select(StaffHotel.account_id)
        .where(StaffHotel.account_id == Account.id, StaffHotel.hotel_id == hotel_id)
        .exists()
    )
    allowed = session.scalar(
        select(Account.role == "admin").where(Account.id == actor.id, Account.is_active)
    )
    if not allowed:
        allowed = session.scalar(
            select(assigned).where(
                Account.id == actor.id, Account.is_active, Account.role == "staff"
            )
        )
    if not allowed:
        from fastapi import HTTPException

        raise HTTPException(403, "Гостиница не назначена этому сотруднику")


def room_scope(session: Session, actor, hotel_id, room_id):
    hotel_scope(session, actor, hotel_id)
    return model_one(
        session,
        select(Room)
        .where(Room.id == room_id, Room.hotel_id == hotel_id)
        .with_for_update(),
    )


def hotel_ids_for(session: Session, actor):
    assigned = (
        select(StaffHotel.account_id)
        .where(StaffHotel.account_id == Account.id, StaffHotel.hotel_id == Hotel.id)
        .correlate(Account, Hotel)
        .exists()
    )
    permission = (
        select(Account.id)
        .where(
            Account.id == actor.id,
            Account.is_active,
            or_(Account.role == "admin", and_(Account.role == "staff", assigned)),
        )
        .correlate(Hotel)
        .exists()
    )
    return list(session.scalars(select(Hotel.id).where(permission).order_by(Hotel.id)))


def feature_projection(model):
    return func.coalesce(
        func.to_jsonb(model.bool_value, type_=JSONB),
        func.to_jsonb(model.number_value, type_=JSONB),
        func.to_jsonb(model.text_value, type_=JSONB),
    ).label("value")


def load(session: Session, ids=None, trip=None, management=False):
    statement = select(
        Hotel.id,
        Hotel.name,
        Hotel.address,
        Hotel.description,
        Hotel.phone,
        Hotel.email,
        Hotel.latitude.label("lat"),
        Hotel.longitude.label("lon"),
        Hotel.archived_at.is_not(None).label("archived"),
    ).order_by(Hotel.id)
    if not management:
        statement = statement.where(Hotel.archived_at.is_(None))
    if ids is not None:
        statement = statement.where(Hotel.id.in_(ids))
    hotels = rows(session, statement)
    hotel_ids = [h["id"] for h in hotels]
    if not hotel_ids:
        return []
    features = rows(
        session,
        select(
            HotelFeature.hotel_id,
            Feature.code,
            Feature.name,
            Feature.unit,
            Feature.value_type,
            feature_projection(HotelFeature),
        )
        .join(Feature)
        .where(HotelFeature.hotel_id.in_(hotel_ids))
        .order_by(Feature.id),
    )
    room_features = rows(
        session,
        select(
            RoomFeature.room_id,
            Feature.code,
            Feature.name,
            Feature.unit,
            Feature.value_type,
            feature_projection(RoomFeature),
        )
        .join(Feature)
        .join(Room)
        .where(Room.hotel_id.in_(hotel_ids))
        .order_by(Feature.id),
    )
    room_statement = (
        select(*Room.__table__.c, RoomCategory.name.label("category"))
        .join(RoomCategory)
        .where(Room.hotel_id.in_(hotel_ids))
        .order_by(Room.id)
    )
    if not management:
        room_statement = room_statement.where(Room.archived_at.is_(None))
    rooms = rows(session, room_statement)
    tariffs = [
        as_dict(t)
        for t in session.scalars(
            select(Tariff)
            .join(Room)
            .where(Room.hotel_id.in_(hotel_ids))
            .order_by(Tariff.nightly_price, Tariff.id)
        )
    ]
    media = [
        as_dict(m)
        for m in session.scalars(
            select(Media)
            .outerjoin(Room)
            .where(or_(Media.hotel_id.in_(hotel_ids), Room.hotel_id.in_(hotel_ids)))
            .order_by(Media.sort_order, Media.id)
        )
    ]
    available = None
    if trip:
        offers = offers_table(trip.checkIn, trip.checkOut, trip.guests)
        available = set(session.execute(select(offers.c.room_id, offers.c.tariff_id)))
    return hotels, features, rooms, room_features, tariffs, media, available


def set_feature(session: Session, scope, owner_id, feature_id, data):
    model, owner = (
        (HotelFeature, "hotel_id") if scope == "hotel" else (RoomFeature, "room_id")
    )
    values = {
        key: data.get(key) for key in ("bool_value", "number_value", "text_value")
    }
    statement = insert(model).values(
        **{owner: owner_id, "feature_id": feature_id, **values}
    )
    session.execute(
        statement.on_conflict_do_update(
            index_elements=[getattr(model, owner), model.feature_id], set_=values
        )
    )


def feature_by_code(session: Session, scope, owner_id, code, value):
    feature = model_one(
        session, select(Feature).where(Feature.code == code, Feature.scope == scope)
    )
    key = {"boolean": "bool_value", "number": "number_value", "text": "text_value"}[
        feature.value_type
    ]
    set_feature(session, scope, owner_id, feature.id, {key: value})


def features(session: Session):
    return [as_dict(f) for f in session.scalars(select(Feature).order_by(Feature.id))]


def categories(session: Session):
    return [
        as_dict(c)
        for c in session.scalars(select(RoomCategory).order_by(RoomCategory.id))
    ]


def room_hotel(session: Session, rid):
    return one(
        session, select(Room.hotel_id).where(Room.id == rid, Room.archived_at.is_(None))
    )["hotel_id"]


def put_media(session: Session, scope, owner_id, kind, key):
    owner = Media.hotel_id if scope == "hotel" else Media.room_id
    media = session.scalar(
        select(Media)
        .where(owner == owner_id, Media.kind == kind)
        .order_by(Media.sort_order, Media.id)
        .limit(1)
    )
    if media:
        media.storage_key = key
    else:
        session.add(Media(**{owner.key: owner_id}, kind=kind, storage_key=key))
    session.flush()


def update_hotel(session: Session, hid, data):
    hotel = model_one(session, select(Hotel).where(Hotel.id == hid).with_for_update())
    for key in ("name", "address", "description", "phone", "email"):
        setattr(hotel, key, getattr(data, key))
    hotel.latitude, hotel.longitude = data.lat, data.lon
    session.flush()


def room_category(session: Session, name):
    return one(session, select(RoomCategory.id).where(RoomCategory.name == name))["id"]


def save_room(session: Session, hid, rid, category_id, start, data):
    if rid:
        room = model_one(session, select(Room).where(Room.id == rid))
    else:
        room = Room(hotel_id=hid)
        session.add(room)
    room.category_id, room.number, room.capacity = category_id, data.name, data.capacity
    room.available_from, room.available_to = start, data.availableTo
    session.flush()
    return room.id


def save_default_tariff(session: Session, rid, data):
    tariff = session.scalar(
        select(Tariff)
        .where(Tariff.room_id == rid)
        .order_by(Tariff.is_active.desc(), Tariff.nightly_price, Tariff.id)
        .limit(1)
    )
    if tariff is None:
        tariff = Tariff(room_id=rid)
        session.add(tariff)
    tariff.name, tariff.nightly_price = data.tariff, data.price
    tariff.meal_plan, tariff.terms = (
        "С завтраком" if data.breakfast else "Без питания",
        data.terms,
    )
    tariff.cancel_hours = data.cancelHours
    session.flush()
