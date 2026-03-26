"""Background task to compute embeddings for training sessions."""

import asyncio

from app.tasks import celery_app


@celery_app.task(name="compute_session_embedding")
def compute_session_embedding(session_id: str):
    """Compute and store embedding for a training session."""
    asyncio.run(_compute_embedding(session_id))


async def _compute_embedding(session_id: str):
    import httpx
    from sqlalchemy import select

    from app.config import settings
    from app.database import async_session
    from app.models.training import TrainingSession

    if not settings.openai_api_key:
        return

    async with async_session() as db:
        result = await db.execute(
            select(TrainingSession).where(TrainingSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            return

        # Build text representation for embedding
        techniques = ", ".join(session.techniques_practiced) if session.techniques_practiced else ""
        text = (
            f"Treino {session.session_type} em {session.session_date}. "
            f"Intensidade: {session.intensity or 'N/A'}. "
            f"Técnicas: {techniques}. "
            f"Notas: {session.notes or 'N/A'}"
        )

        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={"Authorization": f"Bearer {settings.openai_api_key}"},
                json={"model": "text-embedding-3-small", "input": text},
                timeout=15.0,
            )

        if response.status_code != 200:
            return

        embedding = response.json()["data"][0]["embedding"]
        session.embedding = embedding
        await db.commit()
