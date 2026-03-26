"""AI assistant service using RAG with pgvector + OpenAI."""

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.ai import AIConversation, AIMessage
from app.models.training import TrainingSession
from app.models.user import User

SYSTEM_PROMPT = """Você é um assistente de BJJ e Luta Livre especializado. Você tem acesso ao
histórico real de treino do atleta e usa esse contexto para dar conselhos personalizados.

Seja direto e técnico. Use termos em português e inglês (como são usados no tatame).
Quando recomendar técnicas, explique o contexto posicional e as transições.
Se o histórico do atleta indicar padrões (e.g., muitas derrotas por kimura), aborde
proativamente e sugira melhorias."""


async def get_training_context(db: AsyncSession, user_id: str, query: str, limit: int = 5) -> str:
    """Retrieve relevant training sessions via text search (embedding search when available)."""
    # For now, retrieve most recent sessions as context
    # TODO: Replace with pgvector cosine similarity when embeddings are populated
    result = await db.execute(
        select(TrainingSession)
        .where(TrainingSession.user_id == user_id)
        .order_by(TrainingSession.session_date.desc())
        .limit(limit)
    )
    sessions = result.scalars().all()

    if not sessions:
        return "Nenhum treino registrado ainda."

    context_parts = []
    for s in sessions:
        rolls_info = ""
        if s.rolls:
            rolls_info = f" | Rolls: {len(s.rolls)}"
        techniques = ", ".join(s.techniques_practiced) if s.techniques_practiced else "N/A"
        context_parts.append(
            f"- {s.session_date} | {s.session_type} | {s.intensity or 'N/A'} | "
            f"Técnicas: {techniques} | Notas: {s.notes or 'N/A'}{rolls_info}"
        )

    return "Histórico de treino recente:\n" + "\n".join(context_parts)


async def chat(
    db: AsyncSession,
    user: User,
    conversation_id: str | None,
    message: str,
) -> dict:
    """Process a chat message with RAG context."""
    import httpx

    # Get or create conversation
    if conversation_id:
        result = await db.execute(
            select(AIConversation).where(
                AIConversation.id == conversation_id, AIConversation.user_id == user.id
            )
        )
        conversation = result.scalar_one_or_none()
        if not conversation:
            raise ValueError("Conversation not found")
    else:
        conversation = AIConversation(user_id=user.id, title=message[:100])
        db.add(conversation)
        await db.flush()

    # Retrieve training context
    context = await get_training_context(db, str(user.id), message)

    # Build message history
    result = await db.execute(
        select(AIMessage)
        .where(AIMessage.conversation_id == conversation.id)
        .order_by(AIMessage.created_at)
        .limit(20)
    )
    history = result.scalars().all()

    messages = [{"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{context}"}]
    for msg in history:
        messages.append({"role": msg.role, "content": msg.content})
    messages.append({"role": "user", "content": message})

    # Save user message
    user_msg = AIMessage(
        conversation_id=conversation.id,
        role="user",
        content=message,
    )
    db.add(user_msg)

    # Call OpenAI
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "messages": messages,
                "max_tokens": 1000,
                "temperature": 0.7,
            },
            timeout=30.0,
        )

    if response.status_code != 200:
        raise ValueError(f"OpenAI API error: {response.status_code}")

    data = response.json()
    assistant_content = data["choices"][0]["message"]["content"]
    usage = data.get("usage", {})

    # Save assistant message
    assistant_msg = AIMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=assistant_content,
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
    )
    db.add(assistant_msg)

    return {
        "conversation_id": str(conversation.id),
        "message": assistant_content,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
    }
