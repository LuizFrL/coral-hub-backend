import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_current_user
from app.models.user import User
from app.models.video import Video, VideoInteraction
from app.schemas.video import VideoCreate, VideoResponse, VideoUpdate
from app.utils.pagination import PaginationParams

router = APIRouter(prefix="/videos", tags=["videos"])


def _apply_filters(query: Select, **filters) -> Select:
    if filters.get("modality"):
        query = query.where(Video.modality.in_([filters["modality"], "any"]))
    if filters.get("category"):
        query = query.where(Video.category == filters["category"])
    if filters.get("position"):
        query = query.where(Video.position == filters["position"])
    if filters.get("technique_type"):
        query = query.where(Video.technique_type == filters["technique_type"])
    if filters.get("belt_level"):
        query = query.where(Video.belt_level.in_([filters["belt_level"], "any"]))
    if filters.get("attack_defense"):
        # "attack" → attack OR both; "defense" → defense OR both
        query = query.where(Video.attack_defense.in_([filters["attack_defense"], "both"]))
    if filters.get("search"):
        search = f"%{filters['search']}%"
        query = query.where(Video.title.ilike(search) | Video.description.ilike(search))
    return query


@router.get("", response_model=list[VideoResponse])
async def list_videos(
    db: Annotated[AsyncSession, Depends(get_db)],
    pagination: Annotated[PaginationParams, Depends()],
    modality: str | None = None,
    category: str | None = None,
    position: str | None = None,
    technique_type: str | None = None,
    belt_level: str | None = None,
    attack_defense: str | None = None,
    search: str | None = None,
):
    query = select(Video).where(Video.is_active.is_(True))
    query = _apply_filters(
        query,
        modality=modality,
        category=category,
        position=position,
        technique_type=technique_type,
        belt_level=belt_level,
        attack_defense=attack_defense,
        search=search,
    )
    # "any" sempre por último — específicos (gi/nogi) primeiro
    any_last = case((Video.modality == "any", 1), else_=0)
    query = query.order_by(any_last, Video.view_count.desc(), Video.id).offset(pagination.offset).limit(pagination.limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/count")
async def count_videos(
    db: Annotated[AsyncSession, Depends(get_db)],
    modality: str | None = None,
    category: str | None = None,
    position: str | None = None,
    attack_defense: str | None = None,
):
    query = select(func.count(Video.id)).where(Video.is_active.is_(True))
    query = _apply_filters(query, modality=modality, category=category, position=position, attack_defense=attack_defense)
    result = await db.execute(query)
    return {"count": result.scalar()}


@router.get("/stats")
async def video_stats(
    db: Annotated[AsyncSession, Depends(get_db)],
    modality: str | None = None,
):
    """Return counts and a representative thumbnail per position. Single call for Explorer."""
    base = select(Video).where(Video.is_active.is_(True))
    if modality:
        base = base.where(Video.modality.in_([modality, "any"]))

    # Counts grouped by position
    count_q = (
        select(
            Video.position,
            func.count(Video.id).label("cnt"),
            func.min(Video.youtube_video_id).label("thumb_id"),
        )
        .where(Video.is_active.is_(True))
    )
    if modality:
        count_q = count_q.where(Video.modality.in_([modality, "any"]))
    count_q = count_q.where(Video.position.is_not(None)).group_by(Video.position)

    result = await db.execute(count_q)
    rows = result.all()

    # Total count
    total_q = select(func.count(Video.id)).where(Video.is_active.is_(True))
    if modality:
        total_q = total_q.where(Video.modality.in_([modality, "any"]))
    total = (await db.execute(total_q)).scalar()

    by_position = {}
    for row in rows:
        pos, cnt, thumb_id = row
        by_position[pos] = {
            "count": cnt,
            "thumbnail": f"https://img.youtube.com/vi/{thumb_id}/mqdefault.jpg" if thumb_id else None,
        }

    return {"by_position": by_position, "total": total}


@router.get("/recommendations")
async def get_recommendations(
    db: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    techniques: str = Query(..., description="Comma-separated technique names"),
    position: str | None = None,
    limit: int = Query(5, ge=1, le=20),
):
    """Data→Video correlation: recommend videos based on training data."""
    technique_list = [t.strip().lower() for t in techniques.split(",")]

    query = (
        select(Video)
        .where(Video.is_active.is_(True))
        .where(
            Video.technique_type.in_(technique_list)
            | Video.tags.op("?|")(technique_list)
        )
    )
    if position:
        query = query.where(Video.position == position)

    query = query.order_by(Video.view_count.desc()).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/{video_id}", response_model=VideoResponse)
async def get_video(video_id: uuid.UUID, db: Annotated[AsyncSession, Depends(get_db)]):
    result = await db.execute(select(Video).where(Video.id == video_id, Video.is_active.is_(True)))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    return video


@router.post("", response_model=VideoResponse, status_code=201)
async def create_video(
    data: VideoCreate,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    video = Video(**data.model_dump())
    video.thumbnail_url = f"https://img.youtube.com/vi/{data.youtube_video_id}/mqdefault.jpg"
    db.add(video)
    await db.flush()
    await db.refresh(video)
    return video


@router.patch("/{video_id}", response_model=VideoResponse)
async def update_video(
    video_id: uuid.UUID,
    data: VideoUpdate,
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Video).where(Video.id == video_id))
    video = result.scalar_one_or_none()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(video, field, value)
    await db.flush()
    await db.refresh(video)
    return video


@router.post("/{video_id}/interact")
async def interact_with_video(
    video_id: uuid.UUID,
    interaction_type: str = Query(..., regex="^(view|like|save|complete)$"),
    user: Annotated[User, Depends(get_current_user)] = None,
    db: Annotated[AsyncSession, Depends(get_db)] = None,
):
    interaction = VideoInteraction(
        user_id=user.id,
        video_id=video_id,
        interaction_type=interaction_type,
    )
    db.add(interaction)

    if interaction_type == "view":
        result = await db.execute(select(Video).where(Video.id == video_id))
        video = result.scalar_one_or_none()
        if video:
            video.view_count += 1

    return {"status": "ok"}
