"""Local raw artifact persistence with SHA-256 checksums and path traversal protection."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AppError, NotFoundError, PathTraversalError
from app.core.metrics import ARTIFACTS_STORED_TOTAL
from app.db.models import ArtifactType, RawArtifact
from app.repositories.artifact_repo import ArtifactRepository


class ArtifactService:
    """Persist and retrieve raw payloads on local disk with SHA-256 verification."""

    def __init__(self, db: AsyncSession, storage_dir: Path | None = None) -> None:
        self.db = db
        self.repo = ArtifactRepository(db)
        self._storage_dir = storage_dir

    @property
    def storage_dir(self) -> Path:
        if self._storage_dir is not None:
            return self._storage_dir
        return Path(get_settings().ARTIFACT_STORAGE_DIR)

    def _resolve_safe_path(self, relative_path: str) -> Path:
        rel = Path(relative_path)
        if rel.is_absolute():
            raise PathTraversalError("Absolute artifact paths are not allowed")
        base_dir = self.storage_dir.resolve()
        target = (base_dir / rel).resolve()
        if not target.is_relative_to(base_dir):
            raise PathTraversalError("Artifact path escapes storage root")
        return target

    async def _store_bytes(
        self,
        artifact_type: ArtifactType,
        raw_bytes: bytes,
        content_type: str,
        extension: str,
        metadata: dict[str, Any] | None = None,
    ) -> RawArtifact:
        now = datetime.now(timezone.utc)
        artifact_id = uuid4()
        rel_path = f"{now:%Y/%m/%d}/{artifact_id}.{extension}"
        target = self._resolve_safe_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)

        tmp_path = target.with_suffix(f".{extension}.tmp")
        tmp_path.write_bytes(raw_bytes)
        tmp_path.replace(target)

        checksum = hashlib.sha256(raw_bytes).hexdigest()
        artifact = RawArtifact(
            id=artifact_id,
            artifact_type=artifact_type,
            content_type=content_type,
            storage_path=rel_path,
            sha256_checksum=checksum,
            byte_size=len(raw_bytes),
            metadata_json=metadata or {},
        )
        await self.repo.add(artifact)
        ARTIFACTS_STORED_TOTAL.labels(artifact_type=artifact_type.value).inc()
        return artifact

    async def store_json(
        self,
        artifact_type: ArtifactType,
        data: Any,
        metadata: dict[str, Any] | None = None,
    ) -> RawArtifact:
        serialized = json.dumps(data, sort_keys=True, indent=2, default=str).encode("utf-8")
        return await self._store_bytes(
            artifact_type=artifact_type,
            raw_bytes=serialized,
            content_type="application/json",
            extension="json",
            metadata=metadata,
        )

    async def store_text(
        self,
        artifact_type: ArtifactType,
        text: str,
        content_type: str = "text/plain",
        metadata: dict[str, Any] | None = None,
    ) -> RawArtifact:
        ext = "md" if "markdown" in content_type else "txt"
        return await self._store_bytes(
            artifact_type=artifact_type,
            raw_bytes=text.encode("utf-8"),
            content_type=content_type,
            extension=ext,
            metadata=metadata,
        )

    async def get_artifact(self, artifact_id: UUID) -> RawArtifact:
        artifact = await self.repo.get(artifact_id)
        if artifact is None:
            raise NotFoundError(f"Artifact {artifact_id} not found")
        return artifact

    async def read_bytes(self, artifact_id: UUID) -> tuple[bytes, str, RawArtifact]:
        artifact = await self.get_artifact(artifact_id)
        target = self._resolve_safe_path(artifact.storage_path)
        if not target.exists():
            raise NotFoundError(f"Artifact file missing on disk for {artifact_id}")

        raw_bytes = target.read_bytes()
        actual_sha256 = hashlib.sha256(raw_bytes).hexdigest()
        if actual_sha256 != artifact.sha256_checksum:
            raise AppError(
                "Artifact integrity verification failed (SHA-256 mismatch)",
                code="ARTIFACT_CORRUPTED",
                status_code=500,
                details={"artifact_id": str(artifact_id)},
            )
        return raw_bytes, artifact.content_type, artifact
