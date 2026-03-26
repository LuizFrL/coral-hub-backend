"""Background task to sync video metadata from YouTube."""

import asyncio

from app.tasks import celery_app


@celery_app.task(name="sync_video_metadata")
def sync_video_metadata(video_id: str, youtube_video_id: str):
    """Fetch metadata from YouTube and update the video record."""
    asyncio.run(_sync_video(video_id, youtube_video_id))


async def _sync_video(video_id: str, youtube_video_id: str):
    from sqlalchemy import select

    from app.database import async_session
    from app.models.video import Video
    from app.services.youtube_service import fetch_video_metadata

    metadata = await fetch_video_metadata(youtube_video_id)
    if not metadata:
        return

    async with async_session() as db:
        result = await db.execute(select(Video).where(Video.id == video_id))
        video = result.scalar_one_or_none()
        if not video:
            return

        for key, value in metadata.items():
            if value is not None:
                setattr(video, key, value)

        await db.commit()
