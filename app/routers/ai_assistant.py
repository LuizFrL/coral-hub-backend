from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import require_elite
from app.models.ai import AIConversation
from app.models.user import User
from app.services.ai_service import chat

router = APIRouter(prefix="/ai", tags=["ai-assistant"])


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None


class ChatResponse(BaseModel):
    conversation_id: str
    message: str


@router.post("/chat", response_model=ChatResponse)
async def ai_chat(
    data: ChatRequest,
    user: Annotated[User, Depends(require_elite)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        result = await chat(db, user, data.conversation_id, data.message)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return ChatResponse(
        conversation_id=result["conversation_id"],
        message=result["message"],
    )


@router.get("/conversations")
async def list_conversations(
    user: Annotated[User, Depends(require_elite)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(AIConversation)
        .where(AIConversation.user_id == user.id)
        .order_by(AIConversation.created_at.desc())
        .limit(50)
    )
    conversations = result.scalars().all()
    return [
        {"id": str(c.id), "title": c.title, "created_at": c.created_at.isoformat()}
        for c in conversations
    ]
