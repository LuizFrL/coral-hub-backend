import uuid
from datetime import date, datetime

from pydantic import BaseModel


class RollCreate(BaseModel):
    opponent_id: uuid.UUID | None = None
    opponent_name: str | None = None
    opponent_belt: str | None = None
    duration_seconds: int | None = None
    result: str
    submission_type: str | None = None
    notes: str | None = None
    positions_played: list[str] = []


class RollResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    opponent_id: uuid.UUID | None
    opponent_name: str | None
    opponent_belt: str | None
    duration_seconds: int | None
    result: str
    submission_type: str | None
    notes: str | None
    positions_played: list[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class TrainingSessionCreate(BaseModel):
    session_date: date
    session_type: str
    duration_minutes: int | None = None
    intensity: str | None = None
    notes: str | None = None
    techniques_practiced: list[str] = []
    energy_level: float | None = None
    weight_kg: float | None = None
    academy_id: uuid.UUID | None = None
    rolls: list[RollCreate] = []


class TrainingSessionUpdate(BaseModel):
    session_date: date | None = None
    session_type: str | None = None
    duration_minutes: int | None = None
    intensity: str | None = None
    notes: str | None = None
    techniques_practiced: list[str] | None = None
    energy_level: float | None = None
    weight_kg: float | None = None


class TrainingSessionResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    academy_id: uuid.UUID | None
    session_date: date
    session_type: str
    duration_minutes: int | None
    intensity: str | None
    notes: str | None
    techniques_practiced: list[str]
    energy_level: float | None
    weight_kg: float | None
    rolls: list[RollResponse]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TrainingStats(BaseModel):
    total_sessions: int
    total_rolls: int
    submission_wins: int
    submission_losses: int
    most_used_submissions: list[dict]
    most_lost_to_submissions: list[dict]
    sessions_by_type: dict[str, int]
    sessions_by_month: list[dict]
