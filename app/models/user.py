import uuid
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, Numeric
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class Academy(Base):
    __tablename__ = "academies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(50))
    logo_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    users: Mapped[list["User"]] = relationship(back_populates="academy")


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(500))
    belt_rank: Mapped[str] = mapped_column(String(20), default="white")
    stripes: Mapped[int] = mapped_column(Integer, default=0)
    modality: Mapped[str] = mapped_column(String(20), default="mixed")
    academy_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("academies.id")
    )
    auth_provider: Mapped[str] = mapped_column(String(20), default="local")
    auth_provider_id: Mapped[str | None] = mapped_column(String(255))
    subscription_tier: Mapped[str] = mapped_column(String(10), default="free")
    subscription_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    weight_kg: Mapped[float | None] = mapped_column(Numeric(5, 2))
    bio: Mapped[str | None] = mapped_column(Text)
    preferences: Mapped[dict] = mapped_column(JSONB, default=dict)
    embedding = mapped_column(Vector(1536), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    academy: Mapped[Academy | None] = relationship(back_populates="users")
    training_sessions: Mapped[list["TrainingSession"]] = relationship(back_populates="user")  # noqa: F821
    rolls: Mapped[list["Roll"]] = relationship(back_populates="user", foreign_keys="Roll.user_id")  # noqa: F821
    game_plans: Mapped[list["GamePlan"]] = relationship(back_populates="user")  # noqa: F821
    subscriptions: Mapped[list["Subscription"]] = relationship(back_populates="user")  # noqa: F821
    ai_conversations: Mapped[list["AIConversation"]] = relationship(back_populates="user")  # noqa: F821
    playlists: Mapped[list["Playlist"]] = relationship(back_populates="user")  # noqa: F821
