from fastapi import HTTPException
from app.admin import repositories as repo


def update_user(session, actor, user_id, data):
    if actor.id == user_id:
        raise HTTPException(
            409, "Изменение собственных полномочий через эту операцию запрещено"
        )
    row = repo.account(session, user_id)
    role = data.role or row["role"]
    hotel_ids = (
        data.hotelIds
        if data.hotelIds is not None
        else ([data.hotelId] if data.hotelId is not None else None)
    )
    if hotel_ids is not None:
        if (
            role != "staff"
            or len(hotel_ids) != len(set(hotel_ids))
            or any(i <= 0 for i in hotel_ids)
        ):
            raise HTTPException(
                422, "Назначения доступны сотрудникам и не должны повторяться"
            )
        if repo.hotel_count(session, hotel_ids) != len(hotel_ids):
            raise HTTPException(404, "Гостиница не найдена")
    repo.update_user(
        session,
        actor,
        user_id,
        role,
        data.isActive if data.isActive is not None else row["is_active"],
        hotel_ids,
    )
    return next(u for u in repo.users(session) if u["id"] == user_id)


def update_rules(session, data):
    if len(data.criteria) != len(set(data.criteria)):
        raise HTTPException(422, "Критерии не должны повторяться")
    repo.lock_rules(session)
    previous = repo.rules(session)
    rules = {**previous["rules"], "criteria": data.criteria}
    repo.new_rules(session, rules)
    return repo.rules(session)


def archive_hotel(session, hotel_id, data):
    return repo.archive_hotel(session, hotel_id, data)


def archive_client(session, actor, cid):
    account = repo.client_account(session, cid)
    if account == actor.id:
        raise HTTPException(409, "Нельзя архивировать собственную карточку")
    repo.archive_client(session, actor, cid, account)
    return {"archived": True}


def create_hotel(session, actor, data):
    from app.catalog.services import save_hotel

    return save_hotel(session, actor, repo.create_hotel(session, data), data)
