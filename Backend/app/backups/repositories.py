from sqlalchemy.orm import Session
from sqlalchemy import func, select, update
from app.admin.models import AuditEvent
from app.backups.models import BackupRun
from app.bookings.models import RoomOccupancy
from app.comparison.models import ComparisonRule
from app.core.db import model_one


def create(session: Session, path):
    backup = BackupRun(storage_key=str(path), status="started")
    session.add(backup)
    session.flush()
    return backup


def get(session: Session, backup_id):
    return model_one(session, select(BackupRun).where(BackupRun.id == backup_id))


def finish(session: Session, backup_id, success):
    session.execute(
        update(BackupRun)
        .where(BackupRun.id == backup_id)
        .values(
            status="succeeded" if success else "failed",
            finished_at=func.clock_timestamp(),
        )
    )


def verified(session: Session, backup_id, seconds):
    session.execute(
        update(BackupRun)
        .where(BackupRun.id == backup_id)
        .values(restored_at=func.clock_timestamp(), restore_seconds=seconds)
    )


def reset_check(session: Session, backup_id):
    session.execute(
        update(BackupRun)
        .where(BackupRun.id == backup_id)
        .values(restored_at=None, restore_seconds=None)
    )


def audit(session: Session, actor, backup_id, action):
    session.add(
        AuditEvent(
            actor_id=actor.id,
            entity="backup_runs",
            record_id=str(backup_id),
            action=action,
        )
    )
    session.flush()


def validate_restored(connection):
    if (
        connection.scalar(
            select(func.count())
            .select_from(ComparisonRule)
            .where(ComparisonRule.is_current)
        )
        != 1
    ):
        raise RuntimeError("Invalid restored rules")
    a, b = RoomOccupancy.__table__.alias("a"), RoomOccupancy.__table__.alias("b")
    conflicts = select(func.count()).select_from(
        a.join(
            b,
            (a.c.id < b.c.id)
            & (a.c.room_id == b.c.room_id)
            & a.c.period.overlaps(b.c.period),
        )
    )
    if connection.scalar(conflicts.where(a.c.is_active, b.c.is_active)):
        raise RuntimeError("Restored occupancy conflict")
