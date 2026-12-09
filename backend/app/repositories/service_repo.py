"""Service and ServiceDependency repository."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DependencyType, Service, ServiceDependency
from app.repositories.base import BaseRepository


class ServiceRepository(BaseRepository[Service]):
    model = Service

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db)

    async def get_by_name(self, name: str) -> Service | None:
        return await self.db.scalar(select(Service).where(Service.name == name))

    async def list_services(
        self, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Service], int]:
        total = int(await self.db.scalar(select(func.count()).select_from(Service)) or 0)
        stmt = select(Service).order_by(Service.tier, Service.name).limit(limit).offset(offset)
        items = list((await self.db.scalars(stmt)).all())
        return items, total

    async def list_all_services(self) -> list[Service]:
        stmt = select(Service).order_by(Service.tier, Service.name)
        return list((await self.db.scalars(stmt)).all())

    async def list_dependencies(self) -> list[ServiceDependency]:
        stmt = select(ServiceDependency).order_by(ServiceDependency.created_at)
        return list((await self.db.scalars(stmt)).all())

    async def get_dependency(
        self,
        source_service_id: UUID,
        target_service_id: UUID,
        dependency_type: DependencyType,
    ) -> ServiceDependency | None:
        stmt = select(ServiceDependency).where(
            ServiceDependency.source_service_id == source_service_id,
            ServiceDependency.target_service_id == target_service_id,
            ServiceDependency.dependency_type == dependency_type,
        )
        return await self.db.scalar(stmt)

    async def create_dependency(self, dep: ServiceDependency) -> ServiceDependency:
        self.db.add(dep)
        await self.db.flush()
        return dep
