import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.dependencies import require_pro
from app.models.gameplan import GamePlan, GamePlanEdge, GamePlanNode
from app.models.user import User
from app.schemas.gameplan import (
    GamePlanCreate,
    GamePlanListResponse,
    GamePlanResponse,
    GamePlanUpdate,
)
from app.utils.pagination import PaginationParams

router = APIRouter(prefix="/gameplans", tags=["gameplans"])


@router.post("", response_model=GamePlanResponse, status_code=201)
async def create_gameplan(
    data: GamePlanCreate,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = GamePlan(
        user_id=user.id,
        title=data.title,
        description=data.description,
        modality=data.modality,
        starting_position=data.starting_position,
        is_public=data.is_public,
    )
    db.add(plan)
    await db.flush()

    # Map temporary IDs to real IDs for edge resolution
    node_id_map: dict[uuid.UUID, uuid.UUID] = {}

    for node_data in data.nodes:
        node = GamePlanNode(
            game_plan_id=plan.id,
            node_type=node_data.node_type,
            label=node_data.label,
            description=node_data.description,
            position_data=node_data.position_data,
            metadata_=node_data.metadata,
            sort_order=node_data.sort_order,
        )
        db.add(node)
        await db.flush()
        if node_data.id:
            node_id_map[node_data.id] = node.id

    # Resolve parent_node_id references
    for node_data in data.nodes:
        if node_data.parent_node_id and node_data.id:
            real_id = node_id_map.get(node_data.id)
            real_parent = node_id_map.get(node_data.parent_node_id)
            if real_id and real_parent:
                result = await db.execute(
                    select(GamePlanNode).where(GamePlanNode.id == real_id)
                )
                node = result.scalar_one()
                node.parent_node_id = real_parent

    for edge_data in data.edges:
        from_id = node_id_map.get(edge_data.from_node_id, edge_data.from_node_id)
        to_id = node_id_map.get(edge_data.to_node_id, edge_data.to_node_id)
        edge = GamePlanEdge(
            game_plan_id=plan.id,
            from_node_id=from_id,
            to_node_id=to_id,
            label=edge_data.label,
            edge_type=edge_data.edge_type,
            style=edge_data.style,
        )
        db.add(edge)

    await db.flush()

    result = await db.execute(
        select(GamePlan)
        .options(selectinload(GamePlan.nodes), selectinload(GamePlan.edges))
        .where(GamePlan.id == plan.id)
    )
    return result.scalar_one()


@router.get("", response_model=list[GamePlanListResponse])
async def list_gameplans(
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
    pagination: Annotated[PaginationParams, Depends()],
):
    query = (
        select(
            GamePlan,
            func.count(GamePlanNode.id).label("node_count"),
        )
        .outerjoin(GamePlanNode)
        .where(GamePlan.user_id == user.id)
        .group_by(GamePlan.id)
        .order_by(GamePlan.updated_at.desc())
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    result = await db.execute(query)
    rows = result.all()

    return [
        GamePlanListResponse(
            id=plan.id,
            title=plan.title,
            modality=plan.modality,
            starting_position=plan.starting_position,
            is_public=plan.is_public,
            version=plan.version,
            node_count=node_count,
            created_at=plan.created_at,
            updated_at=plan.updated_at,
        )
        for plan, node_count in rows
    ]


@router.get("/{plan_id}", response_model=GamePlanResponse)
async def get_gameplan(
    plan_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(GamePlan)
        .options(selectinload(GamePlan.nodes), selectinload(GamePlan.edges))
        .where(GamePlan.id == plan_id, GamePlan.user_id == user.id)
    )
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Game plan not found")
    return plan


@router.put("/{plan_id}", response_model=GamePlanResponse)
async def update_gameplan(
    plan_id: uuid.UUID,
    data: GamePlanUpdate,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(GamePlan)
        .options(selectinload(GamePlan.nodes), selectinload(GamePlan.edges))
        .where(GamePlan.id == plan_id, GamePlan.user_id == user.id)
    )
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Game plan not found")

    # Optimistic locking
    if plan.version != data.version:
        raise HTTPException(status_code=409, detail="Version conflict — reload and try again")

    # Update metadata fields
    for field in ("title", "description", "modality", "starting_position", "is_public"):
        value = getattr(data, field, None)
        if value is not None:
            setattr(plan, field, value)

    # Replace nodes and edges if provided
    if data.nodes is not None:
        # Delete old nodes (cascades to edges via FK)
        for node in plan.nodes:
            await db.delete(node)
        await db.flush()

        # Delete old edges explicitly
        for edge in plan.edges:
            await db.delete(edge)
        await db.flush()

        node_id_map: dict[uuid.UUID, uuid.UUID] = {}
        for node_data in data.nodes:
            node = GamePlanNode(
                game_plan_id=plan.id,
                node_type=node_data.node_type,
                label=node_data.label,
                description=node_data.description,
                position_data=node_data.position_data,
                metadata_=node_data.metadata,
                sort_order=node_data.sort_order,
            )
            db.add(node)
            await db.flush()
            if node_data.id:
                node_id_map[node_data.id] = node.id

        if data.edges is not None:
            for edge_data in data.edges:
                from_id = node_id_map.get(edge_data.from_node_id, edge_data.from_node_id)
                to_id = node_id_map.get(edge_data.to_node_id, edge_data.to_node_id)
                edge = GamePlanEdge(
                    game_plan_id=plan.id,
                    from_node_id=from_id,
                    to_node_id=to_id,
                    label=edge_data.label,
                    edge_type=edge_data.edge_type,
                    style=edge_data.style,
                )
                db.add(edge)

    plan.version += 1
    await db.flush()

    result = await db.execute(
        select(GamePlan)
        .options(selectinload(GamePlan.nodes), selectinload(GamePlan.edges))
        .where(GamePlan.id == plan.id)
    )
    return result.scalar_one()


@router.delete("/{plan_id}", status_code=204)
async def delete_gameplan(
    plan_id: uuid.UUID,
    user: Annotated[User, Depends(require_pro)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(GamePlan).where(GamePlan.id == plan_id, GamePlan.user_id == user.id)
    )
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="Game plan not found")
    await db.delete(plan)
