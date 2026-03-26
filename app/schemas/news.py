import uuid
from datetime import datetime

from pydantic import BaseModel


class NewsItemCreate(BaseModel):
    title: str
    summary: str | None = None
    source_url: str | None = None
    source_name: str | None = None
    image_url: str | None = None
    category: str | None = None
    modality: str = "general"


class NewsItemResponse(BaseModel):
    id: uuid.UUID
    title: str
    summary: str | None
    source_url: str | None
    source_name: str | None
    image_url: str | None
    category: str | None
    modality: str
    published_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}
