import uuid
from datetime import datetime

from pydantic import BaseModel


class VideoCreate(BaseModel):
    youtube_video_id: str
    title: str
    description: str | None = None
    modality: str
    category: str
    position: str | None = None
    technique_type: str | None = None
    belt_level: str = "any"
    language: str = "pt"
    tags: list[str] = []
    credit_text: str | None = None


class VideoUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    modality: str | None = None
    category: str | None = None
    position: str | None = None
    technique_type: str | None = None
    belt_level: str | None = None
    tags: list[str] | None = None
    credit_text: str | None = None


class VideoResponse(BaseModel):
    id: uuid.UUID
    youtube_video_id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    channel_name: str | None
    duration_seconds: int | None
    modality: str
    category: str
    position: str | None
    technique_type: str | None
    belt_level: str
    language: str
    tags: list[str]
    credit_text: str | None
    embed_url: str
    view_count: int
    published_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class VideoFilter(BaseModel):
    modality: str | None = None
    category: str | None = None
    position: str | None = None
    technique_type: str | None = None
    belt_level: str | None = None
    search: str | None = None
