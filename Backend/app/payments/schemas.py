from uuid import UUID

from pydantic import BaseModel, Field


class Checkout(BaseModel):
    requestId: UUID


class WebhookObject(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9-]+$")


class Webhook(BaseModel):
    type: str
    event: str = Field(max_length=64)
    object: WebhookObject
