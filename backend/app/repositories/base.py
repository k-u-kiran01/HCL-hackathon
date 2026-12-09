"""Generic base repository providing common async CRUD helpers."""

from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Base repository for SQLAlchemy 2.x mapped models."""

    model: type[ModelT]

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get(self, entity_id: UUID) -> ModelT | None:
        return await self.db.get(self.model, entity_id)

    async def list(self, *, limit: int = 20, offset: int = 0) -> tuple[list[ModelT], int]:
        total = int(
            await self.db.scalar(select(func.count()).select_from(self.model)) or 0
        )
        stmt = select(self.model).limit(limit).offset(offset)
        result = await self.db.scalars(stmt)
        return list(result.all()), total

    async def add(self, instance: ModelT) -> ModelT:
        self.db.add(instance)
        await self.db.flush()
        return instance
