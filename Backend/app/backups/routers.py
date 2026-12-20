from fastapi import APIRouter, BackgroundTasks, Depends
from app.auth.schemas import Actor
from app.auth.services import admin_actor
from app.backups import services
from app.backups.schemas import BackupView

router = APIRouter(prefix="/admin/backups", tags=["Резервные копии"])


@router.post("", response_model=BackupView, status_code=202)
def backup(tasks: BackgroundTasks, actor: Actor = Depends(admin_actor)):
    record = services.start(actor)
    tasks.add_task(services.execute, record.id)
    return record


@router.post("/{backup_id}/verify", status_code=202)
def verify(backup_id: int, tasks: BackgroundTasks, actor: Actor = Depends(admin_actor)):
    services.check_request(actor, backup_id)
    tasks.add_task(services.verify, backup_id, actor)
    return {"status": "started"}
