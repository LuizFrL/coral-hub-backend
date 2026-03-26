import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    youtube_video_id: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    thumbnail_url: Mapped[str | None] = mapped_column(String(500))
    channel_name: Mapped[str | None] = mapped_column(String(200))
    channel_id: Mapped[str | None] = mapped_column(String(50))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    modality: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(30), nullable=False)
    position: Mapped[str | None] = mapped_column(String(30), index=True)
    technique_type: Mapped[str | None] = mapped_column(String(30))
    belt_level: Mapped[str] = mapped_column(String(20), default="any")
    language: Mapped[str] = mapped_column(String(5), default="pt")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    tags: Mapped[dict] = mapped_column(JSONB, default=list)
    credit_text: Mapped[str | None] = mapped_column(String(300))
    source: Mapped[str | None] = mapped_column(String(30), index=True)  # submission_searcher | white_belt_club | manual
    source_url: Mapped[str | None] = mapped_column(String(500), unique=True)
    attack_defense: Mapped[str | None] = mapped_column(String(10))  # attack | defense | both
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    interactions: Mapped[list["VideoInteraction"]] = relationship(back_populates="video")

    @property
    def embed_url(self) -> str:
        return f"https://www.youtube.com/embed/{self.youtube_video_id}"

    @property
    def default_thumbnail(self) -> str:
        return f"https://img.youtube.com/vi/{self.youtube_video_id}/mqdefault.jpg"


class VideoInteraction(Base):
    __tablename__ = "video_interactions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    video_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("videos.id"), nullable=False, index=True
    )
    interaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    video: Mapped[Video] = relationship(back_populates="interactions")
