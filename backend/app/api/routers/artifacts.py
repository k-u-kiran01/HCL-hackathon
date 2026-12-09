"""Raw artifacts retrieval router."""

from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.registry import VIEWER_ROLES, require_roles
from app.schemas.event import RawArtifactRead
from app.services.artifact_service import ArtifactService

router = APIRouter(prefix="/api/v1/artifacts", tags=["artifacts"])


@router.get("/{artifact_id}", response_model=RawArtifactRead)
async def get_artifact(
    artifact_id: UUID,
    download: bool = Query(default=False),
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> RawArtifactRead | Response:
    service = ArtifactService(db)
    if download:
        raw_bytes, content_type, artifact = await service.read_bytes(artifact_id)
        filename = Path(artifact.storage_path).name
        return Response(
            content=raw_bytes,
            media_type=content_type,
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )
    artifact = await service.get_artifact(artifact_id)
    return RawArtifactRead.model_validate(artifact)
