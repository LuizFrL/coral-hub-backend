import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.dependencies import get_current_user
from app.models.playlist import Playlist, PlaylistItem
from app.models.user import User
from app.schemas.playlist import (
    PlaylistCreate,
    PlaylistDetailResponse,
    PlaylistItemAdd,
    PlaylistItemResponse,
    PlaylistResponse,
    PlaylistUpdate,
)

router = APIRouter(prefix="/playlists", tags=["playlists"])


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _ensure_favorites(db: AsyncSession, user_id: uuid.UUID) -> Playlist:
    """Return the user's Favoritos playlist, creating it if absent."""
    result = await db.execute(
        select(Playlist).where(Playlist.user_id == user_id, Playlist.is_favorites.is_(True))
    )
    fav = result.scalar_one_or_none()
    if fav:
        return fav

    fav = Playlist(user_id=user_id, name="Favoritos", is_favorites=True)
    db.add(fav)
    await db.flush()
    await db.refresh(fav)
    return fav


async def _get_playlist_or_404(
    db: AsyncSession, playlist_id: uuid.UUID, user_id: uuid.UUID
) -> Playlist:
    result = await db.execute(
        select(Playlist)
        .options(selectinload(Playlist.items))
        .where(Playlist.id == playlist_id, Playlist.user_id == user_id)
    )
    playlist = result.scalar_one_or_none()
    if not playlist:
        raise HTTPException(status_code=404, detail="Playlist not found")
    return playlist


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.get("", response_model=list[PlaylistResponse])
async def list_playlists(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List all playlists for the authenticated user (Favoritos first)."""
    await _ensure_favorites(db, user.id)

    # Subquery for video count
    count_sq = (
        select(PlaylistItem.playlist_id, func.count().label("cnt"))
        .group_by(PlaylistItem.playlist_id)
        .subquery()
    )

    result = await db.execute(
        select(
            Playlist,
            func.coalesce(count_sq.c.cnt, 0).label("video_count"),
        )
        .outerjoin(count_sq, Playlist.id == count_sq.c.playlist_id)
        .where(Playlist.user_id == user.id)
        .order_by(Playlist.is_favorites.desc(), Playlist.created_at.asc())
    )

    rows = result.all()
    return [
        PlaylistResponse(
            id=playlist.id,
            name=playlist.name,
            is_favorites=playlist.is_favorites,
            video_count=video_count,
            created_at=playlist.created_at,
            updated_at=playlist.updated_at,
        )
        for playlist, video_count in rows
    ]


@router.post("", response_model=PlaylistResponse, status_code=status.HTTP_201_CREATED)
async def create_playlist(
    data: PlaylistCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    playlist = Playlist(user_id=user.id, name=data.name, is_favorites=False)
    db.add(playlist)
    await db.flush()
    await db.refresh(playlist)
    return PlaylistResponse(
        id=playlist.id,
        name=playlist.name,
        is_favorites=playlist.is_favorites,
        video_count=0,
        created_at=playlist.created_at,
        updated_at=playlist.updated_at,
    )


@router.get("/{playlist_id}", response_model=PlaylistDetailResponse)
async def get_playlist(
    playlist_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    playlist = await _get_playlist_or_404(db, playlist_id, user.id)
    return playlist


@router.patch("/{playlist_id}", response_model=PlaylistResponse)
async def update_playlist(
    playlist_id: uuid.UUID,
    data: PlaylistUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    playlist = await _get_playlist_or_404(db, playlist_id, user.id)
    if playlist.is_favorites:
        raise HTTPException(status_code=400, detail="Cannot rename Favoritos playlist")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(playlist, key, value)

    await db.flush()
    await db.refresh(playlist)

    count_result = await db.execute(
        select(func.count()).where(PlaylistItem.playlist_id == playlist.id)
    )
    video_count = count_result.scalar() or 0

    return PlaylistResponse(
        id=playlist.id,
        name=playlist.name,
        is_favorites=playlist.is_favorites,
        video_count=video_count,
        created_at=playlist.created_at,
        updated_at=playlist.updated_at,
    )


@router.delete("/{playlist_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_playlist(
    playlist_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    playlist = await _get_playlist_or_404(db, playlist_id, user.id)
    if playlist.is_favorites:
        raise HTTPException(status_code=400, detail="Cannot delete Favoritos playlist")
    await db.delete(playlist)


# ── Playlist Items ────────────────────────────────────────────────────────────


@router.post(
    "/{playlist_id}/videos",
    response_model=PlaylistItemResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_video_to_playlist(
    playlist_id: uuid.UUID,
    data: PlaylistItemAdd,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    playlist = await _get_playlist_or_404(db, playlist_id, user.id)

    # Check if already in playlist
    existing = await db.execute(
        select(PlaylistItem).where(
            PlaylistItem.playlist_id == playlist.id,
            PlaylistItem.video_id == data.video_id,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Video already in playlist")

    # Get next position
    max_pos_result = await db.execute(
        select(func.coalesce(func.max(PlaylistItem.position), -1)).where(
            PlaylistItem.playlist_id == playlist.id
        )
    )
    next_pos = (max_pos_result.scalar() or 0) + 1

    item = PlaylistItem(
        playlist_id=playlist.id, video_id=data.video_id, position=next_pos
    )
    db.add(item)
    await db.flush()
    await db.refresh(item)
    return item


@router.delete(
    "/{playlist_id}/videos/{video_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_video_from_playlist(
    playlist_id: uuid.UUID,
    video_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_playlist_or_404(db, playlist_id, user.id)
    result = await db.execute(
        delete(PlaylistItem).where(
            PlaylistItem.playlist_id == playlist_id,
            PlaylistItem.video_id == video_id,
        )
    )
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Video not in playlist")
