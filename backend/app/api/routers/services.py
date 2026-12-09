"""Services and service dependency graph router."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.registry import ADMIN_ROLES, VIEWER_ROLES, require_roles
from app.repositories.service_repo import ServiceRepository
from app.schemas.common import PaginatedResponse
from app.schemas.service import (
    ServiceCreate,
    ServiceDependencyCreate,
    ServiceDependencyRead,
    ServiceGraphResponse,
    ServiceRead,
)
from app.services.service_topology_service import ServiceTopologyService

router = APIRouter(prefix="/api/v1/services", tags=["services"])


@router.get("", response_model=PaginatedResponse[ServiceRead])
async def list_services(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> PaginatedResponse[ServiceRead]:
    repo = ServiceRepository(db)
    items, total = await repo.list_services(limit=limit, offset=offset)
    return PaginatedResponse[ServiceRead](
        items=[ServiceRead.model_validate(s) for s in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/graph", response_model=ServiceGraphResponse)
async def get_service_graph(
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> ServiceGraphResponse:
    svc = ServiceTopologyService(db)
    return await svc.get_graph()


@router.post("", response_model=ServiceRead, status_code=201)
async def register_service(
    payload: ServiceCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*ADMIN_ROLES)),
) -> ServiceRead:
    svc = ServiceTopologyService(db)
    created = await svc.register_service(payload)
    await db.commit()
    await db.refresh(created)
    return ServiceRead.model_validate(created)


@router.post("/dependencies", response_model=ServiceDependencyRead, status_code=201)
async def register_dependency(
    payload: ServiceDependencyCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*ADMIN_ROLES)),
) -> ServiceDependencyRead:
    svc = ServiceTopologyService(db)
    created = await svc.register_dependency(payload)
    await db.commit()
    await db.refresh(created)
    return ServiceDependencyRead.model_validate(created)
