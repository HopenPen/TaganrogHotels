from fastapi import APIRouter, HTTPException, Query
from pydantic import ValidationError
from app.catalog import repositories as repo, services
from app.core.db import run
from app.core.schemas import Trip

router = APIRouter(tags=["Каталог"])


@router.get("/hotels")
def hotels(
    checkIn: str = "",
    checkOut: str = "",
    guests: int = Query(default=2, ge=1, le=100),
    name: str = "",
    maxPrice: float | None = Query(default=None, ge=0),
    category: str = "",
    parking: bool = False,
    breakfast: bool = False,
):
    trip = None
    if checkIn or checkOut:
        try:
            trip = Trip(checkIn=checkIn, checkOut=checkOut, guests=guests)
        except ValidationError:
            raise HTTPException(422, "Укажите корректные даты поездки")

    def operation(conn):
        result = services.serialize(conn, trip=trip)
        for h in result:
            h["rooms"] = [
                r
                for r in h["rooms"]
                if r["capacity"] >= guests
                and (maxPrice is None or r["price"] <= maxPrice)
                and (not category or r["category"] == category)
                and (not breakfast or r["breakfast"])
            ]
        return [
            h
            for h in result
            if h["rooms"]
            and name.casefold() in h["name"].casefold()
            and (not parking or h["parking"] is True)
        ]

    return run(operation)


@router.get("/rooms/{offer_id}")
def room(offer_id: str):
    return run(lambda conn: services.room_offer(conn, offer_id))


@router.get("/landmarks")
def landmarks():
    return run(repo.landmarks)


@router.get("/features")
def features():
    return run(repo.features)


@router.get("/categories")
def categories():
    return run(repo.categories)
