from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import Academy, User
from app.schemas.user import (
    AcademyCreate,
    AcademyResponse,
    UserPublicResponse,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserResponse)
async def get_me(user: Annotated[User, Depends(get_current_user)]):
    return user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    data: UserUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    await db.flush()
    await db.refresh(user)
    return user


@router.get("/{user_id}", response_model=UserPublicResponse)
async def get_user(user_id: str, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


# Academy endpoints
@router.post("/academies", response_model=AcademyResponse, status_code=201)
async def create_academy(
    data: AcademyCreate,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    academy = Academy(**data.model_dump())
    db.add(academy)
    await db.flush()
    await db.refresh(academy)
    return academy


@router.get("/academies/search", response_model=list[AcademyResponse])
async def search_academies(q: str, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(
        select(Academy).where(Academy.name.ilike(f"%{q}%")).limit(20)
    )
    return result.scalars().all()
