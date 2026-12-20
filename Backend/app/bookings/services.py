from datetime import datetime, time, timedelta
from decimal import Decimal
import hashlib
import json
from fastapi import HTTPException
from app.bookings import repositories as repo
from app.catalog import repositories as catalog_repo, services as catalog
from app.core.schemas import MOSCOW

EVENTS = {
    "pending": "Бронь создана. Номер удерживается 15 минут.",
    "expired": "Срок удержания истёк. Номер освобождён.",
    "cancelled": "Бронь отменена.",
    "confirmed": "Бронь подтверждена.",
    "checked_in": "Заселение зарегистрировано.",
    "checked_out": "Выезд зарегистрирован.",
    "paid_conflict": "Оплата получена после освобождения номера. Оформляется возврат.",
    "payment.succeeded": "Оплата подтверждена ЮKassa.",
    "refund.pending": "Запрошен полный возврат оплаты.",
    "refund.succeeded": "ЮKassa подтвердила возврат оплаты.",
}


def quote(session, data):
    rid, tid = catalog.parse_offer(data.roomId)
    t = repo.tariff(session, rid, tid)
    offer = repo.available_offer(session, data, rid, tid)
    if offer is None:
        raise HTTPException(
            409, "Номер недоступен на выбранные даты или не подходит по вместимости"
        )
    deadline = datetime.combine(data.trip.checkIn, time.min, MOSCOW) - timedelta(
        hours=t.cancel_hours
    )
    return dict(
        roomId=rid,
        tariffId=tid,
        total=str(offer["total_price"]),
        currency="RUB",
        nights=(data.trip.checkOut - data.trip.checkIn).days,
        terms=t.terms,
        mealPlan=t.meal_plan,
        cancelHours=t.cancel_hours,
        freeCancelUntil=deadline.isoformat(),
        conditions=f"{t.terms}. Питание: {t.meal_plan}. Бесплатная отмена до {deadline:%d.%m.%Y %H:%M} (Москва).",
        trip=data.trip.model_dump(mode="json"),
    )


def list_bookings(session, actor, hotel_id=None, booking_id=None):
    rows, events = repo.list_bookings(session, actor, hotel_id, booking_id)
    result = []
    for b in rows:
        result.append(
            dict(
                id=b["id"],
                roomId=b["room_id"],
                tariffId=b["tariff_id"],
                hotelName=b["hotel_name"],
                roomName=b["room_name"],
                checkIn=b["period"].lower,
                checkOut=b["period"].upper,
                guests=b["guests"],
                status=b["status"],
                total=str(b["total_price"]),
                currency=b["currency"],
                tariff=b["tariff_name"],
                terms=b["saved_terms"],
                mealPlan=b["saved_meal_plan"],
                freeCancelUntil=b["free_cancel_until"],
                expiresAt=b["hold_until"],
                source=b["source"],
                contact=dict(name=b["full_name"], email=b["email"], phone=b["phone"]),
                events=[
                    dict(
                        text=EVENTS.get(
                            e["event_type"].removeprefix("booking."), e["event_type"]
                        ),
                        at=e["created_at"],
                    )
                    for e in events
                    if e["booking_id"] == b["id"]
                ],
            )
        )
    return result


def create(session, actor, data, hotel_id=None):
    source = "web" if hotel_id is None else "phone"
    if source == "web" and actor.role != "client":
        raise HTTPException(403, "Интернет-бронирование доступно клиенту")
    if hotel_id is not None:
        catalog_repo.hotel_scope(session, actor, hotel_id)
        repo.room_in_hotel(session, data.roomId, hotel_id)
    canonical = data.model_dump(mode="json", exclude={"requestId"})
    canonical["acceptedPrice"] = format(
        data.acceptedPrice.quantize(Decimal(".01")), "f"
    )
    if canonical["contact"]["email"]:
        canonical["contact"]["email"] = canonical["contact"]["email"].lower()
    fingerprint = hashlib.sha256(
        json.dumps(
            [actor.id, source, canonical], sort_keys=True, ensure_ascii=False
        ).encode()
    ).hexdigest()
    old = repo.existing(session, data.requestId)
    if old:
        if old["request_fingerprint"] != fingerprint:
            raise HTTPException(409, "requestId повторён с другими параметрами")
        owner = repo.client_owner(session, old["client_id"])
        if (source == "web" and owner != actor.id) or old["source"] != source:
            raise HTTPException(409, "requestId уже используется")
        expected = (
            data.roomId,
            data.tariffId,
            data.trip.checkIn,
            data.trip.checkOut,
            data.trip.guests,
            data.acceptedPrice,
            data.acceptedTerms,
            data.acceptedMealPlan,
        )
        actual = (
            old["room_id"],
            old["tariff_id"],
            old["period"].lower,
            old["period"].upper,
            old["guests"],
            old["total_price"],
            old["saved_terms"],
            old["saved_meal_plan"],
        )
        deadline = datetime.combine(data.trip.checkIn, time.min, MOSCOW) - timedelta(
            hours=data.acceptedCancelHours
        )
        if actual != expected or deadline != old["free_cancel_until"]:
            raise HTTPException(409, "requestId повторён с другими параметрами")
        if hotel_id is not None:
            catalog_repo.room_scope(session, actor, hotel_id, old["room_id"])
        return list_bookings(session, actor, hotel_id, old["id"])[0]
    repo.lock_room(session, data.roomId)
    t = repo.tariff(session, data.roomId, data.tariffId)
    if (
        t.nightly_price * (data.trip.checkOut - data.trip.checkIn).days,
        t.terms,
        t.meal_plan,
        t.cancel_hours,
    ) != (
        data.acceptedPrice,
        data.acceptedTerms,
        data.acceptedMealPlan,
        data.acceptedCancelHours,
    ):
        raise HTTPException(
            409,
            "Цена или условия изменились. Получите предложение и подтвердите его заново",
        )
    if source == "web":
        client = repo.client_id(session, actor)
        repo.update_contact(session, client, data.contact)
    else:
        client = repo.add_phone_client(session, data.contact)
    booking = repo.create(session, actor, client, data, source, fingerprint)
    return list_bookings(session, actor, hotel_id, booking)[0]


def cancel(session, actor, booking_id, hotel_id=None):
    if hotel_id is not None:
        rid = repo.booking_room(session, booking_id)
        catalog_repo.room_scope(session, actor, hotel_id, rid)
    return repo.cancel(session, actor, booking_id)
