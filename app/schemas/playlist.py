import uuid
from datetime import datetime

from pydantic import BaseModel, Field


# ── Request Schemas ───────────────────────────────────────────────────────────


class PlaylistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class PlaylistUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=100)


class PlaylistItemAdd(BaseModel):
    video_id: uuid.UUID


# ── Response Schemas ──────────────────────────────────────────────────────────


class PlaylistItemResponse(BaseModel):
    id: uuid.UUID
    video_id: uuid.UUID
    position: int
    added_at: datetime

    model_config = {"from_attributes": True}


class PlaylistResponse(BaseModel):
    id: uuid.UUID
    name: str
    is_favorites: bool
    video_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PlaylistDetailResponse(BaseModel):
    id: uuid.UUID
    name: str
    is_favorites: bool
    items: list[PlaylistItemResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
