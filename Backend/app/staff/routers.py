from fastapi import APIRouter, Depends, HTTPException
from app.auth.schemas import Actor
from app.auth.services import staff_actor
from app.bookings import services as bookings
from app.bookings.schemas import PhoneBookingInput
from app.catalog import repositories as catalog_repo, services as catalog
from app.catalog.schemas import (
    ArchiveInput,
    FeatureValue,
    HotelInput,
    MediaInput,
    RoomInput,
    TariffInput,
)
from app.core.db import run
from app.staff import services
from app.staff.schemas import ClosureInput

router = APIRouter(prefix="/staff/hotels", tags=["Рабочее место сотрудника"])


@router.get("")
def hotels(actor: Actor = Depends(staff_actor)):
    return run(
        lambda c: catalog.serialize(
            c, catalog_repo.hotel_ids_for(c, actor), management=True
        )
    )


@router.patch("/{hotel_id}")
def update_hotel(hotel_id: int, data: HotelInput, actor: Actor = Depends(staff_actor)):
    return run(lambda c: catalog.save_hotel(c, actor, hotel_id, data), actor.id)


@router.post("/{hotel_id}/rooms", status_code=201)
def create_room(hotel_id: int, data: RoomInput, actor: Actor = Depends(staff_actor)):
    return run(lambda c: catalog.save_room(c, actor, hotel_id, None, data), actor.id)


@router.patch("/{hotel_id}/rooms/{room_id}")
def update_room(
    hotel_id: int,
    room_id: int,
    data: RoomInput | ArchiveInput,
    actor: Actor = Depends(staff_actor),
):
    return run(
        lambda c: (
            services.archive_room(c, actor, hotel_id, room_id, data)
            if isinstance(data, ArchiveInput)
            else catalog.save_room(c, actor, hotel_id, room_id, data)
        ),
        actor.id,
    )


@router.patch("/{hotel_id}/media/{media_id}")
def update_media(
    hotel_id: int, media_id: int, data: MediaInput, actor: Actor = Depends(staff_actor)
):
    return run(
        lambda c: services.update_media(c, actor, hotel_id, media_id, data), actor.id
    )


@router.delete("/{hotel_id}/media/{media_id}", status_code=204)
def delete_media(hotel_id: int, media_id: int, actor: Actor = Depends(staff_actor)):
    run(lambda c: services.delete_media(c, actor, hotel_id, media_id), actor.id)


@router.get("/{hotel_id}/bookings")
def list_bookings(hotel_id: int, actor: Actor = Depends(staff_actor)):
    def operation(c):
        catalog_repo.hotel_scope(c, actor, hotel_id)
        return bookings.list_bookings(c, actor, hotel_id)

    return run(operation)


@router.post("/{hotel_id}/bookings", status_code=201)
def phone_booking(
    hotel_id: int, data: PhoneBookingInput, actor: Actor = Depends(staff_actor)
):
    return run(lambda c: bookings.create(c, actor, data, hotel_id), actor.id)


@router.post("/{hotel_id}/bookings/{booking_id}/cancel")
def cancel(hotel_id: int, booking_id: int, actor: Actor = Depends(staff_actor)):
    return run(lambda c: bookings.cancel(c, actor, booking_id, hotel_id), actor.id)


@router.post("/{hotel_id}/bookings/{booking_id}/check-in")
def check_in(hotel_id: int, booking_id: int, actor: Actor = Depends(staff_actor)):
    return run(
        lambda c: services.stay(c, actor, hotel_id, booking_id, "checked_in"), actor.id
    )


@router.post("/{hotel_id}/bookings/{booking_id}/check-out")
def check_out(hotel_id: int, booking_id: int, actor: Actor = Depends(staff_actor)):
    return run(
        lambda c: services.stay(c, actor, hotel_id, booking_id, "checked_out"), actor.id
    )


@router.get("/{hotel_id}/closures")
def closures(hotel_id: int, actor: Actor = Depends(staff_actor)):
    return run(lambda c: services.closures(c, actor, hotel_id))


@router.post("/{hotel_id}/closures", status_code=201)
def create_closure(
    hotel_id: int, data: ClosureInput, actor: Actor = Depends(staff_actor)
):
    return run(lambda c: services.add_closure(c, actor, hotel_id, data), actor.id)


@router.delete("/{hotel_id}/closures/{closure_id}", status_code=204)
def cancel_closure(hotel_id: int, closure_id: int, actor: Actor = Depends(staff_actor)):
    run(lambda c: services.cancel_closure(c, actor, hotel_id, closure_id), actor.id)


@router.post("/{hotel_id}/rooms/{room_id}/tariffs", status_code=201)
def add_tariff(
    hotel_id: int, room_id: int, data: TariffInput, actor: Actor = Depends(staff_actor)
):
    return run(lambda c: services.tariff(c, actor, hotel_id, room_id, data), actor.id)


@router.put("/{hotel_id}/rooms/{room_id}/tariffs/{tariff_id}")
def update_tariff(
    hotel_id: int,
    room_id: int,
    tariff_id: int,
    data: TariffInput,
    actor: Actor = Depends(staff_actor),
):
    return run(
        lambda c: services.tariff(c, actor, hotel_id, room_id, data, tariff_id),
        actor.id,
    )


@router.put("/{hotel_id}/features/{feature_id}")
def hotel_feature(
    hotel_id: int,
    feature_id: int,
    data: FeatureValue,
    actor: Actor = Depends(staff_actor),
):
    return run(
        lambda c: services.feature(c, actor, hotel_id, None, feature_id, data), actor.id
    )


@router.put("/{hotel_id}/rooms/{room_id}/features/{feature_id}")
def room_feature(
    hotel_id: int,
    room_id: int,
    feature_id: int,
    data: FeatureValue,
    actor: Actor = Depends(staff_actor),
):
    return run(
        lambda c: services.feature(c, actor, hotel_id, room_id, feature_id, data),
        actor.id,
    )


@router.post("/{hotel_id}/media", status_code=201)
def add_hotel_media(
    hotel_id: int, data: MediaInput, actor: Actor = Depends(staff_actor)
):
    if data.kind == "floorplan":
        raise HTTPException(422, "Планировка относится к номеру")
    return media_operation(actor, hotel_id, None, data)


@router.post("/{hotel_id}/rooms/{room_id}/media", status_code=201)
def add_room_media(
    hotel_id: int, room_id: int, data: MediaInput, actor: Actor = Depends(staff_actor)
):
    return media_operation(actor, hotel_id, room_id, data)


def media_operation(actor, hotel_id, room_id, data):
    return run(lambda c: services.media(c, actor, hotel_id, room_id, data), actor.id)
