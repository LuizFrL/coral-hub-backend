import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    display_name: str
    belt_rank: str = "white"
    modality: str = "mixed"


class UserUpdate(BaseModel):
    display_name: str | None = None
    avatar_url: str | None = None
    belt_rank: str | None = None
    stripes: int | None = None
    modality: str | None = None
    academy_id: uuid.UUID | None = None
    weight_kg: float | None = None
    bio: str | None = None


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    avatar_url: str | None
    belt_rank: str
    stripes: int
    modality: str
    academy_id: uuid.UUID | None
    subscription_tier: str
    bio: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class UserPublicResponse(BaseModel):
    id: uuid.UUID
    display_name: str
    avatar_url: str | None
    belt_rank: str
    stripes: int
    modality: str
    bio: str | None

    model_config = {"from_attributes": True}


class AcademyCreate(BaseModel):
    name: str
    city: str | None = None
    state: str | None = None


class AcademyResponse(BaseModel):
    id: uuid.UUID
    name: str
    city: str | None
    state: str | None
    logo_url: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
