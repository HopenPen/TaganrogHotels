from datetime import datetime
from app.core.schemas import Schema


class Delivery(Schema):
    id: int
    booking_id: int
    event_type: str
    dedup_key: str
    email: str | None


class Notification(Schema):
    id: int
    booking_id: int
    event_type: str
    created_at: datetime
    sent_at: datetime | None
    attempts: int
