from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from fastapi import HTTPException
from app.catalog.services import serialize
from app.comparison import repositories as repo
from app.core.schemas import MOSCOW


def distance(lat, lon, point):
    if lat is None or lon is None or point is None:
        return None
    a, b, c, d = map(
        radians,
        [float(lat), float(lon), float(point["latitude"]), float(point["longitude"])],
    )
    x = sin((c - a) / 2) ** 2 + cos(a) * cos(c) * sin((d - b) / 2) ** 2
    return round(6371 * 2 * asin(sqrt(min(1, x))), 3)


def format_value(value, unit=None):
    if value is None:
        return "Нет данных"
    if isinstance(value, bool):
        return "Есть" if value else "Нет"
    return f"{value} {unit}" if unit else str(value)


def compare(session, data):
    rules = repo.current_rules(session)
    hotels = serialize(session, data.hotelIds)
    if len(hotels) != len(data.hotelIds):
        raise HTTPException(404, "Одна из гостиниц недоступна")
    by_id = {h["id"]: h for h in hotels}
    hotels = [by_id[i] for i in data.hotelIds]
    available = serialize(session, data.hotelIds, data.trip)
    offers_by_id = {h["id"]: h["rooms"] for h in available}
    point = repo.landmark(session, data.landmark)
    offers = []
    selected = {}
    values = {key: {} for key in ("price", "parking", "cancel", "distance")}
    explanations = {h["id"]: [] for h in hotels}
    now = datetime.now(MOSCOW)
    for h in hotels:
        hid = h["id"]
        rooms = offers_by_id.get(hid, [])
        choice = data.choices.get(str(hid))
        chosen = (
            next((r for r in rooms if r["id"] == choice), None)
            if choice
            else (rooms[0] if rooms else None)
        )
        # A stale explicit choice is never silently replaced by another offer.
        selected[hid] = chosen
        total = (
            Decimal(chosen["price"]) * (data.trip.checkOut - data.trip.checkIn).days
            if chosen
            else None
        )
        deadline = (
            (
                datetime.combine(data.trip.checkIn, time.min, MOSCOW)
                - timedelta(hours=chosen["cancelHours"])
            )
            if chosen
            else None
        )
        km = distance(h["lat"], h["lon"], point)
        values["price"][hid] = total
        values["parking"][hid] = h["parking"]
        values["cancel"][hid] = (now <= deadline) if deadline else None
        values["distance"][hid] = km
        offers.append(
            dict(
                hotelId=hid,
                available=chosen is not None,
                offerId=chosen["id"] if chosen else None,
                roomId=chosen["roomId"] if chosen else None,
                tariffId=chosen["tariffId"] if chosen else None,
                total=str(total) if total is not None else None,
                currency="RUB",
                distanceKm=km,
                freeCancelUntil=deadline.isoformat() if deadline else None,
                reason=None
                if chosen
                else "Выбранное предложение недоступно на общие даты",
            )
        )
        if chosen is None:
            explanations[hid].append(
                "Нет доступного предложения; цена не участвует в сравнении."
            )
    rows = []

    def row(title, mapping, unit=None):
        rows.append(
            dict(
                title=title,
                values={
                    hid: format_value(value, unit) for hid, value in mapping.items()
                },
            )
        )

    row("Цена за весь срок", values["price"], "₽")
    row(
        "Цена за ночь",
        {hid: r["price"] if r else None for hid, r in selected.items()},
        "₽",
    )
    row(
        "Номер / категория",
        {
            hid: f"{r['name']} / {r['category']}" if r else None
            for hid, r in selected.items()
        },
    )
    row("Питание", {hid: r["mealPlan"] if r else None for hid, r in selected.items()})
    row(
        "Условия тарифа",
        {hid: r["terms"] if r else None for hid, r in selected.items()},
    )
    row(
        "Срок бесплатной отмены (Москва)",
        {
            o["hotelId"]: datetime.fromisoformat(o["freeCancelUntil"]).strftime(
                "%d.%m.%Y %H:%M"
            )
            if o["freeCancelUntil"]
            else None
            for o in offers
        },
    )
    row("Расстояние по прямой до ориентира", values["distance"], "км")
    for f in repo.feature_definitions(session):
        mapping = {
            h["id"]: (
                h["features"].get(f["code"])
                if f["scope"] == "hotel"
                else selected[h["id"]]["features"].get(f["code"])
                if selected[h["id"]]
                else None
            )
            for h in hotels
        }
        row(f["name"], mapping, f["unit"])
        # A distinctive text is only asserted with complete knowledge of the compared set.
        if f["value_type"] == "text" and all(v is not None for v in mapping.values()):
            for hid, v in mapping.items():
                if list(mapping.values()).count(v) == 1:
                    explanations[hid].append(
                        f"Особенность в выбранном наборе: {f['name']} — {v}."
                    )
    labels = {
        "price": "Цена за весь срок",
        "parking": "Парковка",
        "cancel": "Бесплатная отмена сейчас",
        "distance": "Расстояние по прямой",
    }
    enabled = rules.rules.get("criteria", ["price", "parking", "cancel", "distance"])
    for key in data.priorities:
        if key not in enabled:
            continue
        mapping = values[key]
        known = [v for v in mapping.values() if v is not None]
        complete = len(known) == len(mapping)
        for hid, v in mapping.items():
            if v is None:
                text = "нет данных для вывода"
            elif len(known) < 2:
                text = "недостаточно сопоставимых данных"
            elif min(known) == max(known):
                text = (
                    "одинаково у всех вариантов"
                    if complete
                    else "одинаково среди вариантов с известными данными"
                )
            elif key in ("price", "distance"):
                text = (
                    "наименьшее значение"
                    if v == min(known)
                    else "выше минимального значения"
                )
                if not complete:
                    text += " среди вариантов с известными данными"
            else:
                text = "преимущество: есть" if v else "недостаток: нет"
                if not complete:
                    text += "; у части вариантов нет данных"
            explanations[hid].append(f"{labels[key]}: {text}.")
    return dict(
        offers=offers,
        rows=rows,
        explanations=explanations,
        ruleVersion=rules.version,
        calculatedAt=datetime.now(timezone.utc),
        landmark=point["name"] if point else None,
    )
