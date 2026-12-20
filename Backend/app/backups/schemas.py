from datetime import datetime
from pydantic import ConfigDict
from app.core.schemas import Schema


class BackupView(Schema):
    model_config = ConfigDict(extra="forbid", from_attributes=True)
    id: int
    started_at: datetime
    finished_at: datetime | None
    storage_key: str
    status: str
    restored_at: datetime | None
    restore_seconds: int | None
