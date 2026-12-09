"""RawArtifact repository."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RawArtifact
from app.repositories.base import BaseRepository


class ArtifactRepository(BaseRepository[RawArtifact]):
    model = RawArtifact

    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db)

    async def get_by_sha256(self, sha256_checksum: str) -> RawArtifact | None:
        return await self.db.scalar(
            select(RawArtifact).where(RawArtifact.sha256_checksum == sha256_checksum)
        )
