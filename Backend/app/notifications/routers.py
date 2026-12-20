from fastapi import APIRouter, Depends
from app.auth.schemas import Actor
from app.auth.services import current_actor
from app.core.db import run
from app.notifications.repositories import mine
from app.notifications.schemas import Notification

router = APIRouter(tags=["Уведомления"])


@router.get("/notifications", response_model=list[Notification])
def notifications(actor: Actor = Depends(current_actor)):
    return run(lambda c: mine(c, actor))
