"""Unit tests for ArtifactService (SHA-256 integrity, atomic writes, path traversal)."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, PathTraversalError
from app.db.models import ArtifactType
from app.services.artifact_service import ArtifactService


@pytest.mark.asyncio
async def test_store_and_read_json_with_sha256_verification(
    db_session: AsyncSession, tmp_path: Path
) -> None:
    svc = ArtifactService(db_session, storage_dir=tmp_path / "art")
    artifact = await svc.store_json(
        ArtifactType.ALERT_PAYLOAD,
        {"service": "checkout-service", "active": 50},
        metadata={"source": "prometheus"},
    )
    await db_session.flush()

    raw_bytes, content_type, loaded = await svc.read_bytes(artifact.id)
    assert content_type == "application/json"
    assert loaded.sha256_checksum == artifact.sha256_checksum
    assert b'"active": 50' in raw_bytes


@pytest.mark.asyncio
async def test_path_traversal_rejected(db_session: AsyncSession, tmp_path: Path) -> None:
    svc = ArtifactService(db_session, storage_dir=tmp_path / "art")
    artifact = await svc.store_text(ArtifactType.RAW_LOG, "hello world")
    artifact.storage_path = "../../etc/passwd"
    await db_session.flush()

    with pytest.raises(PathTraversalError):
        await svc.read_bytes(artifact.id)

    with pytest.raises(PathTraversalError):
        svc._resolve_safe_path("/abs/outside/path.txt")


@pytest.mark.asyncio
async def test_corrupted_artifact_detected(db_session: AsyncSession, tmp_path: Path) -> None:
    art_dir = tmp_path / "art"
    svc = ArtifactService(db_session, storage_dir=art_dir)
    artifact = await svc.store_text(ArtifactType.RAW_LOG, "original content")
    await db_session.flush()

    target = art_dir / artifact.storage_path
    target.write_text("tampered content", encoding="utf-8")

    with pytest.raises(AppError) as exc_info:
        await svc.read_bytes(artifact.id)
    assert exc_info.value.code == "ARTIFACT_CORRUPTED"
