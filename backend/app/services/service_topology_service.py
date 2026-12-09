"""Service registry & directed dependency graph topology service."""

from collections import deque
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestError, ConflictError, NotFoundError
from app.db.models import Incident, IncidentStatus, Service, ServiceDependency
from app.fixtures.sandbox_state import get_sandbox_store
from app.repositories.service_repo import ServiceRepository
from app.schemas.service import (
    ServiceCreate,
    ServiceDependencyCreate,
    ServiceGraphEdge,
    ServiceGraphNode,
    ServiceGraphResponse,
)


def compute_bfs_distances(
    edges: list[tuple[UUID, UUID]],
    start_service_id: UUID,
    *,
    max_hops: int = 2,
) -> dict[UUID, int]:
    """Compute undirected BFS hop distances (1..max_hops) from start_service_id."""
    adj: dict[UUID, set[UUID]] = {}
    for src, dst in edges:
        adj.setdefault(src, set()).add(dst)
        adj.setdefault(dst, set()).add(src)

    distances: dict[UUID, int] = {}
    visited: set[UUID] = {start_service_id}
    queue: deque[tuple[UUID, int]] = deque([(start_service_id, 0)])

    while queue:
        node, dist = queue.popleft()
        if dist >= max_hops:
            continue
        for neighbor in adj.get(node, set()):
            if neighbor not in visited:
                visited.add(neighbor)
                next_dist = dist + 1
                distances[neighbor] = next_dist
                queue.append((neighbor, next_dist))
    return distances


class ServiceTopologyService:
    """Manage services, dependency edges, and graph queries."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ServiceRepository(db)

    async def register_service(self, payload: ServiceCreate) -> Service:
        normalized_name = payload.name.strip().lower()
        existing = await self.repo.get_by_name(normalized_name)
        if existing is not None:
            raise ConflictError(
                f"Service '{normalized_name}' already exists",
                code="SERVICE_ALREADY_EXISTS",
            )
        svc = Service(
            name=normalized_name,
            display_name=payload.display_name.strip(),
            tier=payload.tier,
            owner_team=payload.owner_team.strip(),
            repository_url=payload.repository_url,
            current_version=payload.current_version.strip(),
            replicas=payload.replicas,
            metadata_json=payload.metadata_json,
        )
        return await self.repo.add(svc)

    async def register_dependency(
        self, payload: ServiceDependencyCreate
    ) -> ServiceDependency:
        if payload.source_service_id == payload.target_service_id:
            raise BadRequestError("A service cannot depend on itself")

        src = await self.repo.get(payload.source_service_id)
        dst = await self.repo.get(payload.target_service_id)
        if src is None or dst is None:
            raise NotFoundError("Source or target service not found")

        existing = await self.repo.get_dependency(
            payload.source_service_id,
            payload.target_service_id,
            payload.dependency_type,
        )
        if existing is not None:
            raise ConflictError(
                "Dependency edge already exists",
                code="DEPENDENCY_ALREADY_EXISTS",
            )

        dep = ServiceDependency(
            source_service_id=payload.source_service_id,
            target_service_id=payload.target_service_id,
            dependency_type=payload.dependency_type,
            is_critical=payload.is_critical,
        )
        return await self.repo.create_dependency(dep)

    async def get_graph(self) -> ServiceGraphResponse:
        services = await self.repo.list_all_services()
        deps = await self.repo.list_dependencies()
        svc_by_id = {svc.id: svc for svc in services}

        # Active incidents count per primary service
        stmt = (
            select(Incident.primary_service_id, func.count())
            .where(
                Incident.primary_service_id.is_not(None),
                Incident.status.notin_([IncidentStatus.RESOLVED, IncidentStatus.CLOSED]),
            )
            .group_by(Incident.primary_service_id)
        )
        active_counts: dict[UUID, int] = {
            row[0]: int(row[1]) for row in (await self.db.execute(stmt)).all() if row[0] is not None
        }

        sandbox_services = get_sandbox_store().get_state().get("services", {})
        nodes: list[ServiceGraphNode] = []
        for svc in services:
            inc_count = active_counts.get(svc.id, 0)
            sb_svc = sandbox_services.get(svc.name, {})
            sb_status = sb_svc.get("status", "healthy")
            health_status = "degraded" if (inc_count > 0 or sb_status != "healthy") else "healthy"
            nodes.append(
                ServiceGraphNode(
                    id=svc.id,
                    name=svc.name,
                    display_name=svc.display_name,
                    tier=svc.tier,
                    owner_team=svc.owner_team,
                    current_version=svc.current_version,
                    replicas=svc.replicas,
                    health_status=health_status,
                    active_incident_count=inc_count,
                    metadata_json=svc.metadata_json,
                )
            )

        edges: list[ServiceGraphEdge] = []
        for dep in deps:
            src = svc_by_id.get(dep.source_service_id)
            dst = svc_by_id.get(dep.target_service_id)
            if src is None or dst is None:
                continue
            edges.append(
                ServiceGraphEdge(
                    id=dep.id,
                    source_service_id=dep.source_service_id,
                    target_service_id=dep.target_service_id,
                    source_name=src.name,
                    target_name=dst.name,
                    dependency_type=dep.dependency_type,
                    is_critical=dep.is_critical,
                )
            )

        return ServiceGraphResponse(nodes=nodes, edges=edges)
