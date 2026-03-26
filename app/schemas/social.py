import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.user import UserPublicResponse


class FriendshipRequest(BaseModel):
    addressee_id: uuid.UUID
    relationship_type: str = "friend"


class FriendshipResponse(BaseModel):
    id: uuid.UUID
    requester_id: uuid.UUID
    addressee_id: uuid.UUID
    status: str
    relationship_type: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FriendWithProfile(BaseModel):
    friendship: FriendshipResponse
    user: UserPublicResponse


class RivalryStats(BaseModel):
    opponent: UserPublicResponse
    total_rolls: int
    wins: int
    losses: int
    draws: int
    most_common_submission_win: str | None
    most_common_submission_loss: str | None
