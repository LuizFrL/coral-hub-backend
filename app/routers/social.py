import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user, require_pro
from app.models.social import Friendship
from app.models.training import Roll, TrainingSession
from app.models.user import User
from app.schemas.social import FriendshipRequest, FriendshipResponse, RivalryStats
from app.schemas.user import UserPublicResponse

router = APIRouter(prefix="/social", tags=["social"])


@router.post("/friends", response_model=FriendshipResponse, status_code=201)
async def send_friend_request(
    data: FriendshipRequest,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if data.addressee_id == user.id:
        raise HTTPException(status_code=400, detail="Cannot friend yourself")

    # Check if friendship already exists
    result = await db.execute(
        select(Friendship).where(
            or_(
                (Friendship.requester_id == user.id) & (Friendship.addressee_id == data.addressee_id),
                (Friendship.requester_id == data.addressee_id) & (Friendship.addressee_id == user.id),
            )
        )
    )
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Friendship already exists")

    friendship = Friendship(
        requester_id=user.id,
        addressee_id=data.addressee_id,
        relationship_type=data.relationship_type,
    )
    db.add(friendship)
    await db.flush()
    await db.refresh(friendship)
    return friendship


@router.patch("/friends/{friendship_id}/accept", response_model=FriendshipResponse)
async def accept_friend_request(
    friendship_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Friendship).where(
            Friendship.id == friendship_id, Friendship.addressee_id == user.id
        )
    )
    friendship = result.scalar_one_or_none()
    if not friendship:
        raise HTTPException(status_code=404, detail="Friend request not found")

    friendship.status = "accepted"
    await db.flush()
    await db.refresh(friendship)
    return friendship


@router.get("/friends", response_model=list[FriendshipResponse])
async def list_friends(
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status: str = "accepted",
):
    result = await db.execute(
        select(Friendship).where(
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id),
            Friendship.status == status,
        )
    )
    return result.scalars().all()


@router.delete("/friends/{friendship_id}", status_code=204)
async def remove_friend(
    friendship_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(Friendship).where(
            Friendship.id == friendship_id,
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id),
        )
    )
    friendship = result.scalar_one_or_none()
    if not friendship:
        raise HTTPException(status_code=404, detail="Friendship not found")
    await db.delete(friendship)


@router.get("/rivalry/{opponent_id}", response_model=RivalryStats)
async def get_rivalry(
    opponent_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Get opponent profile
    result = await db.execute(select(User).where(User.id == opponent_id))
    opponent = result.scalar_one_or_none()
    if not opponent:
        raise HTTPException(status_code=404, detail="User not found")

    # Get all rolls against this opponent
    rolls_result = await db.execute(
        select(Roll).where(Roll.user_id == user.id, Roll.opponent_id == opponent_id)
    )
    rolls = rolls_result.scalars().all()

    wins = [r for r in rolls if r.result in ("submission_win", "points_win")]
    losses = [r for r in rolls if r.result in ("submission_loss", "points_loss")]
    draws = [r for r in rolls if r.result == "draw"]

    # Most common submissions
    win_subs = [r.submission_type for r in rolls if r.result == "submission_win" and r.submission_type]
    loss_subs = [r.submission_type for r in rolls if r.result == "submission_loss" and r.submission_type]

    return RivalryStats(
        opponent=UserPublicResponse.model_validate(opponent),
        total_rolls=len(rolls),
        wins=len(wins),
        losses=len(losses),
        draws=len(draws),
        most_common_submission_win=max(set(win_subs), key=win_subs.count) if win_subs else None,
        most_common_submission_loss=max(set(loss_subs), key=loss_subs.count) if loss_subs else None,
    )
