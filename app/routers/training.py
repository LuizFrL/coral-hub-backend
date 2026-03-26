import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.dependencies import get_current_user, require_pro
from app.models.training import Roll, TrainingSession
from app.models.user import User
from app.schemas.training import (
    RollCreate,
    RollResponse,
    TrainingSessionCreate,
    TrainingSessionResponse,
    TrainingSessionUpdate,
    TrainingStats,
)
from app.utils.pagination import PaginationParams

router = APIRouter(prefix="/training", tags=["training"])


@router.post("/sessions", response_model=TrainingSessionResponse, status_code=201)
async def create_session(
    data: TrainingSessionCreate,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    rolls_data = data.rolls
    session = TrainingSession(
        user_id=user.id,
        **data.model_dump(exclude={"rolls"}),
    )
    db.add(session)
    await db.flush()

    for roll_data in rolls_data:
        roll = Roll(
            session_id=session.id,
            user_id=user.id,
            **roll_data.model_dump(),
        )
        db.add(roll)

    await db.flush()
    await db.refresh(session)

    # Reload with rolls
    result = await db.execute(
        select(TrainingSession)
        .options(selectinload(TrainingSession.rolls))
        .where(TrainingSession.id == session.id)
    )
    return result.scalar_one()


@router.get("/sessions", response_model=list[TrainingSessionResponse])
async def list_sessions(
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
    pagination: Annotated[PaginationParams, Depends()],
    session_type: str | None = None,
):
    query = (
        select(TrainingSession)
        .options(selectinload(TrainingSession.rolls))
        .where(TrainingSession.user_id == user.id)
    )
    if session_type:
        query = query.where(TrainingSession.session_type == session_type)

    query = (
        query.order_by(TrainingSession.session_date.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/sessions/{session_id}", response_model=TrainingSessionResponse)
async def get_session(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(TrainingSession)
        .options(selectinload(TrainingSession.rolls))
        .where(TrainingSession.id == session_id, TrainingSession.user_id == user.id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.patch("/sessions/{session_id}", response_model=TrainingSessionResponse)
async def update_session(
    session_id: uuid.UUID,
    data: TrainingSessionUpdate,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(TrainingSession)
        .options(selectinload(TrainingSession.rolls))
        .where(TrainingSession.id == session_id, TrainingSession.user_id == user.id)
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(session, field, value)
    await db.flush()
    await db.refresh(session)
    return session


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.user_id == user.id
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(session)


# Rolls within a session
@router.post("/sessions/{session_id}/rolls", response_model=RollResponse, status_code=201)
async def add_roll(
    session_id: uuid.UUID,
    data: RollCreate,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Verify session ownership
    result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id, TrainingSession.user_id == user.id
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Session not found")

    roll = Roll(session_id=session_id, user_id=user.id, **data.model_dump())
    db.add(roll)
    await db.flush()
    await db.refresh(roll)
    return roll


# Stats
@router.get("/stats", response_model=TrainingStats)
async def get_stats(
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
    months: int = Query(6, ge=1, le=24),
):
    from datetime import date, timedelta

    since = date.today() - timedelta(days=months * 30)

    # Total sessions
    total_sessions = await db.execute(
        select(func.count(TrainingSession.id)).where(
            TrainingSession.user_id == user.id, TrainingSession.session_date >= since
        )
    )

    # Total rolls and submission stats
    rolls_query = (
        select(Roll)
        .join(TrainingSession)
        .where(TrainingSession.user_id == user.id, TrainingSession.session_date >= since)
    )
    rolls_result = await db.execute(rolls_query)
    rolls = rolls_result.scalars().all()

    submission_wins = [r for r in rolls if r.result == "submission_win"]
    submission_losses = [r for r in rolls if r.result == "submission_loss"]

    # Count submission types
    win_subs: dict[str, int] = {}
    for r in submission_wins:
        if r.submission_type:
            win_subs[r.submission_type] = win_subs.get(r.submission_type, 0) + 1

    loss_subs: dict[str, int] = {}
    for r in submission_losses:
        if r.submission_type:
            loss_subs[r.submission_type] = loss_subs.get(r.submission_type, 0) + 1

    # Sessions by type
    type_result = await db.execute(
        select(TrainingSession.session_type, func.count(TrainingSession.id))
        .where(TrainingSession.user_id == user.id, TrainingSession.session_date >= since)
        .group_by(TrainingSession.session_type)
    )

    # Sessions by month
    month_result = await db.execute(
        select(
            func.date_trunc("month", TrainingSession.session_date).label("month"),
            func.count(TrainingSession.id),
        )
        .where(TrainingSession.user_id == user.id, TrainingSession.session_date >= since)
        .group_by("month")
        .order_by("month")
    )

    return TrainingStats(
        total_sessions=total_sessions.scalar() or 0,
        total_rolls=len(rolls),
        submission_wins=len(submission_wins),
        submission_losses=len(submission_losses),
        most_used_submissions=sorted(
            [{"name": k, "count": v} for k, v in win_subs.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:5],
        most_lost_to_submissions=sorted(
            [{"name": k, "count": v} for k, v in loss_subs.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:5],
        sessions_by_type=dict(type_result.all()),
        sessions_by_month=[
            {"month": str(row[0]), "count": row[1]} for row in month_result.all()
        ],
    )
