from app.catalog import repositories as catalog
from app.staff import repositories as repo


def stay(session, actor, hotel_id, booking_id, status):
    rid = repo.booking_room(session, booking_id)
    catalog.room_scope(session, actor, hotel_id, rid)
    repo.stay(session, actor, booking_id, status)
    return {"status": status}


def archive_room(session, actor, hotel_id, room_id, data):
    catalog.room_scope(session, actor, hotel_id, room_id)
    repo.archive_room(session, room_id, data)
    return {"id": str(room_id), "archived": data.archived}


def closures(session, actor, hid):
    catalog.hotel_scope(session, actor, hid)
    return repo.closures(session, hid)


def add_closure(session, actor, hid, data):
    catalog.room_scope(session, actor, hid, data.roomId)
    return repo.add_closure(session, actor, data)


def cancel_closure(session, actor, hid, cid):
    catalog.room_scope(session, actor, hid, repo.closure_room(session, cid))
    repo.cancel_closure(session, actor, cid)


def tariff(session, actor, hid, rid, data, tid=None):
    catalog.room_scope(session, actor, hid, rid)
    return (
        repo.update_tariff(session, rid, tid, data)
        if tid
        else repo.add_tariff(session, rid, data)
    )


def feature(session, actor, hid, rid, fid, data):
    catalog.hotel_scope(session, actor, hid)
    if rid:
        catalog.room_scope(session, actor, hid, rid)
    catalog.set_feature(
        session, "room" if rid else "hotel", rid or hid, fid, data.model_dump()
    )
    return {"updated": True}


def media(session, actor, hid, rid, data):
    from app.catalog.services import validate_media

    catalog.hotel_scope(session, actor, hid)
    if rid:
        catalog.room_scope(session, actor, hid, rid)
    validate_media(data.storage_key)
    return repo.add_media(session, hid, rid, data)


def update_media(session, actor, hid, mid, data):
    from fastapi import HTTPException
    from app.catalog.services import validate_media

    catalog.hotel_scope(session, actor, hid)
    owner = repo.media_owner(session, mid, hid)
    if data.kind == "floorplan" and owner["room_id"] is None:
        raise HTTPException(422, "Планировка относится к номеру")
    validate_media(data.storage_key)
    return repo.update_media(session, mid, data)


def delete_media(session, actor, hid, mid):
    catalog.hotel_scope(session, actor, hid)
    repo.media_owner(session, mid, hid)
    repo.delete_media(session, mid, actor)
