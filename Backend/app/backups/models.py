from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column
from app.core.models import Base, IdentityModel


class BackupRun(IdentityModel, Base):
    __tablename__ = "backup_runs"
    __table_args__ = (
        CheckConstraint("status IN ('started','succeeded','failed')"),
        CheckConstraint("restore_seconds>=0"),
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    storage_key: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restore_seconds: Mapped[int | None] = mapped_column(Integer)
