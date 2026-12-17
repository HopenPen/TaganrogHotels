from datetime import datetime, time, timedelta
from fastapi import HTTPException
from app.catalog import repositories as repo
from app.core.schemas import MOSCOW


def media_url(key):
    if not key:
        return None
    # Local storage keys and HTTP(S) URLs are presented without fetching remote content.
    if key.startswith(("http://", "https://")):
        return key
    return "/" + key.lstrip("/")


def validate_media(key):
    if key and (
        key.startswith(("//", "data:", "javascript:"))
        or "\\" in key
        or ".." in key.split("/")
    ):
        raise HTTPException(422, "Некорректный путь к медиа")
    if key and ":" in key and not key.startswith(("http://", "https://")):
        raise HTTPException(422, "Разрешены http(s) и локальные пути")


def serialize(session, ids=None, trip=None, management=False):
    bundle = repo.load(session, ids, trip, management)
    if not bundle:
        return []
    hotels, features, rooms, room_features, tariffs, media, available = bundle
    for h in hotels:
        hf = {f["code"]: f["value"] for f in features if f["hotel_id"] == h["id"]}
        h.update(
            parking=hf.get("parking"),
            wifi=hf.get("wifi"),
            feature=hf.get("highlight"),
            features=hf,
            image=next(
                (
                    media_url(m["storage_key"])
                    for m in media
                    if m["hotel_id"] == h["id"]
                ),
                "/hotel.svg",
            ),
            rooms=[],
        )
        for r in rooms:
            if r["hotel_id"] != h["id"]:
                continue
            rf = {
                f["code"]: f["value"] for f in room_features if f["room_id"] == r["id"]
            }
            ts = [
                t
                for t in tariffs
                if t["room_id"] == r["id"] and (management or t["is_active"])
            ]
            ts.sort(key=lambda t: (not t["is_active"], t["nightly_price"], t["id"]))
            display_tariffs = ts[:1] if management else ts
            for t in display_tariffs:
                if available is not None and (r["id"], t["id"]) not in available:
                    continue
                if trip and r["capacity"] < trip.guests:
                    continue
                image = next(
                    (
                        media_url(m["storage_key"])
                        for m in media
                        if m["room_id"] == r["id"] and m["kind"] == "photo"
                    ),
                    "/hotel.svg",
                )
                plan = next(
                    (
                        media_url(m["storage_key"])
                        for m in media
                        if m["room_id"] == r["id"] and m["kind"] == "floorplan"
                    ),
                    None,
                )
                cancel_until = (
                    (
                        datetime.combine(trip.checkIn, time.min, MOSCOW)
                        - timedelta(hours=t["cancel_hours"])
                    )
                    if trip
                    else None
                )
                h["rooms"].append(
                    dict(
                        id=str(r["id"]) if management else f"{r['id']}:{t['id']}",
                        roomId=r["id"],
                        tariffId=t["id"],
                        name=r["number"],
                        category=r["category"],
                        capacity=r["capacity"],
                        area=rf.get("area"),
                        bed=rf.get("bed"),
                        equipment=rf.get("equipment"),
                        features=rf,
                        price=t["nightly_price"],
                        breakfast=t["meal_plan"] != "Без питания",
                        mealPlan=t["meal_plan"],
                        cancel=(datetime.now(MOSCOW) <= cancel_until)
                        if cancel_until
                        else True,
                        cancelHours=t["cancel_hours"],
                        freeCancelUntil=cancel_until,
                        tariff=t["name"],
                        terms=t["terms"],
                        total=str(
                            t["nightly_price"] * (trip.checkOut - trip.checkIn).days
                        )
                        if trip
                        else None,
                        image=image,
                        plan=plan,
                        archived=r["archived_at"] is not None,
                        availableFrom=r["available_from"],
                        availableTo=r["available_to"],
                        tariffs=ts if management else None,
                    )
                )
        h["rooms"].sort(key=lambda r: (r["price"], r["roomId"], r["tariffId"]))
    return hotels


def parse_offer(offer_id):
    try:
        room_id, tariff_id = map(int, offer_id.split(":"))
        if room_id < 1 or tariff_id < 1:
            raise ValueError
        return room_id, tariff_id
    except ValueError:
        raise HTTPException(422, "Ожидается идентификатор предложения номер:тариф")


def room_offer(session, offer_id):
    rid, tid = parse_offer(offer_id)
    hotels = serialize(session, [repo.room_hotel(session, rid)])
    if not hotels or not any(
        r["roomId"] == rid and r["tariffId"] == tid for r in hotels[0]["rooms"]
    ):
        raise HTTPException(404, "Предложение недоступно")
    return {"hotel": hotels[0]}


def put_media(session, scope, owner_id, kind, key):
    if not key:
        return
    validate_media(key)
    if key in ("/hotel.svg", "/plan.svg"):
        return
    repo.put_media(session, scope, owner_id, kind, key)


def save_hotel(session, actor, hotel_id, data):
    repo.hotel_scope(session, actor, hotel_id)
    repo.update_hotel(session, hotel_id, data)
    for code, value in [
        ("parking", data.parking),
        ("wifi", data.wifi),
        ("highlight", data.feature),
    ]:
        repo.feature_by_code(session, "hotel", hotel_id, code, value)
    put_media(session, "hotel", hotel_id, "photo", data.image)
    return serialize(session, [hotel_id], management=True)[0]


def save_room(session, actor, hotel_id, room_id, data):
    repo.hotel_scope(session, actor, hotel_id)
    if room_id:
        repo.room_scope(session, actor, hotel_id, room_id)
    category_id = repo.room_category(session, data.category)
    start = data.availableFrom or datetime.now(MOSCOW).date()
    if data.availableTo and data.availableTo <= start:
        raise HTTPException(422, "Окончание эксплуатации должно быть позже начала")
    room_id = repo.save_room(session, hotel_id, room_id, category_id, start, data)
    for code, value in [
        ("area", data.area),
        ("bed", data.bed),
        ("equipment", data.equipment),
    ]:
        repo.feature_by_code(session, "room", room_id, code, value)
    if not data.cancel:
        raise HTTPException(
            422,
            "Схема БД задаёт отмену через cancel_hours. Укажите срок бесплатной отмены",
        )
    repo.save_default_tariff(session, room_id, data)
    put_media(session, "room", room_id, "photo", data.image)
    put_media(session, "room", room_id, "floorplan", data.plan)
    return {"id": str(room_id)}
