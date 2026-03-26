import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database import Base


class GamePlan(Base):
    __tablename__ = "game_plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    modality: Mapped[str | None] = mapped_column(String(20))
    starting_position: Mapped[str | None] = mapped_column(String(30))
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="game_plans")  # noqa: F821
    nodes: Mapped[list["GamePlanNode"]] = relationship(
        back_populates="game_plan", cascade="all, delete-orphan"
    )
    edges: Mapped[list["GamePlanEdge"]] = relationship(
        back_populates="game_plan", cascade="all, delete-orphan"
    )


class GamePlanNode(Base):
    __tablename__ = "game_plan_nodes"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    game_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_plans.id", ondelete="CASCADE"), nullable=False
    )
    parent_node_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_plan_nodes.id")
    )
    node_type: Mapped[str] = mapped_column(String(20), nullable=False)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    position_data: Mapped[dict] = mapped_column(JSONB, default=lambda: {"x": 0, "y": 0})
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    game_plan: Mapped[GamePlan] = relationship(back_populates="nodes")
    children: Mapped[list["GamePlanNode"]] = relationship(back_populates="parent")
    parent: Mapped["GamePlanNode | None"] = relationship(
        back_populates="children", remote_side=[id]
    )


class GamePlanEdge(Base):
    __tablename__ = "game_plan_edges"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    game_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_plans.id", ondelete="CASCADE"), nullable=False
    )
    from_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_plan_nodes.id", ondelete="CASCADE"), nullable=False
    )
    to_node_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("game_plan_nodes.id", ondelete="CASCADE"), nullable=False
    )
    label: Mapped[str | None] = mapped_column(String(200))
    edge_type: Mapped[str] = mapped_column(String(20), default="option")
    style: Mapped[dict | None] = mapped_column(JSONB)

    game_plan: Mapped[GamePlan] = relationship(back_populates="edges")
