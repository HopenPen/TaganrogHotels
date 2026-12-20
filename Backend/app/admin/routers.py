from fastapi import APIRouter, Depends, Query
from app.auth.schemas import Actor
from app.auth.services import admin_actor
from app.admin import repositories as repo, services
from app.admin.schemas import CategoryInput, LandmarkInput, RulesUpdate, UserUpdate
from app.catalog.schemas import ArchiveInput, FeatureInput, HotelInput
from app.core.db import run

router = APIRouter(
    prefix="/admin", tags=["Администрирование"], dependencies=[Depends(admin_actor)]
)


@router.get("/users")
def users():
    return run(repo.users)


@router.patch("/users/{user_id}")
def update_user(user_id: int, data: UserUpdate, actor: Actor = Depends(admin_actor)):
    return run(lambda c: services.update_user(c, actor, user_id, data), actor.id)


@router.post("/clients/{client_id}/archive")
def archive_client(client_id: int, actor: Actor = Depends(admin_actor)):
    return run(lambda c: services.archive_client(c, actor, client_id), actor.id)


@router.post("/hotels", status_code=201)
def create_hotel(data: HotelInput, actor: Actor = Depends(admin_actor)):
    return run(lambda c: services.create_hotel(c, actor, data), actor.id)


@router.patch("/hotels/{hotel_id}")
def archive_hotel(
    hotel_id: int, data: ArchiveInput, actor: Actor = Depends(admin_actor)
):
    return run(lambda c: services.archive_hotel(c, hotel_id, data), actor.id)


@router.get("/rules")
def rules():
    return run(repo.rules)


@router.patch("/rules")
def update_rules(data: RulesUpdate, actor: Actor = Depends(admin_actor)):
    return run(lambda c: services.update_rules(c, data), actor.id)


@router.post("/landmarks", status_code=201)
def landmark(data: LandmarkInput, actor: Actor = Depends(admin_actor)):
    return run(lambda c: repo.create_landmark(c, data), actor.id)


@router.post("/features", status_code=201)
def feature(data: FeatureInput, actor: Actor = Depends(admin_actor)):
    return run(lambda c: repo.create_feature(c, data), actor.id)


@router.post("/categories", status_code=201)
def category(data: CategoryInput, actor: Actor = Depends(admin_actor)):
    return run(lambda c: repo.create_category(c, data), actor.id)


@router.put("/landmarks/{landmark_id}")
def update_landmark(
    landmark_id: int, data: LandmarkInput, actor: Actor = Depends(admin_actor)
):
    return run(lambda c: repo.update_landmark(c, landmark_id, data), actor.id)


@router.put("/categories/{category_id}")
def update_category(
    category_id: int, data: CategoryInput, actor: Actor = Depends(admin_actor)
):
    return run(lambda c: repo.update_category(c, category_id, data), actor.id)


@router.put("/features/{feature_id}")
def update_feature(
    feature_id: int, data: FeatureInput, actor: Actor = Depends(admin_actor)
):
    return run(lambda c: repo.update_feature(c, feature_id, data), actor.id)


@router.get("/logs")
def logs(limit: int = Query(default=100, ge=1, le=1000)):
    return run(lambda c: repo.logs(c, limit))


@router.get("/backups")
def backups():
    return run(repo.backups)
