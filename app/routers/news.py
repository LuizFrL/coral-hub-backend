from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.news import NewsItem
from app.schemas.news import NewsItemResponse
from app.utils.pagination import PaginationParams

router = APIRouter(prefix="/news", tags=["news"])


@router.get("", response_model=list[NewsItemResponse])
async def list_news(
    db: Annotated[AsyncSession, Depends(get_db)],
    pagination: Annotated[PaginationParams, Depends()],
    category: str | None = None,
    modality: str | None = None,
):
    query = select(NewsItem).where(NewsItem.is_published.is_(True))

    if category:
        query = query.where(NewsItem.category == category)
    if modality:
        query = query.where(NewsItem.modality.in_([modality, "general"]))

    query = (
        query.order_by(NewsItem.published_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    result = await db.execute(query)
    return result.scalars().all()
