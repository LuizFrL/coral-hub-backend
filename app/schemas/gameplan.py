import uuid
from datetime import datetime

from pydantic import BaseModel


class GamePlanNodeCreate(BaseModel):
    id: uuid.UUID | None = None
    parent_node_id: uuid.UUID | None = None
    node_type: str
    label: str
    description: str | None = None
    position_data: dict = {"x": 0, "y": 0}
    metadata: dict = {}
    sort_order: int = 0


class GamePlanNodeResponse(BaseModel):
    id: uuid.UUID
    game_plan_id: uuid.UUID
    parent_node_id: uuid.UUID | None
    node_type: str
    label: str
    description: str | None
    position_data: dict
    metadata: dict
    sort_order: int
    created_at: datetime

    model_config = {"from_attributes": True}


class GamePlanEdgeCreate(BaseModel):
    id: uuid.UUID | None = None
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID
    label: str | None = None
    edge_type: str = "option"
    style: dict | None = None


class GamePlanEdgeResponse(BaseModel):
    id: uuid.UUID
    game_plan_id: uuid.UUID
    from_node_id: uuid.UUID
    to_node_id: uuid.UUID
    label: str | None
    edge_type: str
    style: dict | None

    model_config = {"from_attributes": True}


class GamePlanCreate(BaseModel):
    title: str
    description: str | None = None
    modality: str | None = None
    starting_position: str | None = None
    is_public: bool = False
    nodes: list[GamePlanNodeCreate] = []
    edges: list[GamePlanEdgeCreate] = []


class GamePlanUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    modality: str | None = None
    starting_position: str | None = None
    is_public: bool | None = None
    version: int  # optimistic locking — must match current
    nodes: list[GamePlanNodeCreate] | None = None
    edges: list[GamePlanEdgeCreate] | None = None


class GamePlanResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    description: str | None
    modality: str | None
    starting_position: str | None
    is_public: bool
    version: int
    nodes: list[GamePlanNodeResponse]
    edges: list[GamePlanEdgeResponse]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class GamePlanListResponse(BaseModel):
    id: uuid.UUID
    title: str
    modality: str | None
    starting_position: str | None
    is_public: bool
    version: int
    node_count: int
    created_at: datetime
    updated_at: datetime
