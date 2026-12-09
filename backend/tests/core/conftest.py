"""Core test suite fixtures (supports PostgreSQL or isolated async SQLite fallback)."""

from collections.abc import AsyncIterator
import os
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.registry import registry
from app.db import models as _models  # noqa: F401
from app.db.seed import seed_all
from app.fixtures.sandbox_state import get_sandbox_store
from app.main import create_app
from app.services.sse_broker import SSEBroker


@pytest_asyncio.fixture
async def db_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[AsyncSession]:
    """Provide a clean seeded async database session per test."""
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("ARTIFACT_STORAGE_DIR", str(artifact_dir))
    get_settings.cache_clear()

    # Reset sandbox singleton path to temp artifact dir
    store = get_sandbox_store()
    store._state_path = artifact_dir / "sandbox_state.json"
    store.reset()

    db_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    engine = create_async_engine(db_url, echo=False)

    if db_url.startswith("sqlite"):
        @event.listens_for(engine.sync_engine, "connect")
        def _enable_sqlite_fks(dbapi_conn: Any, _rec: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with factory() as session:
        await seed_all(session)
        yield session

    await engine.dispose()
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """Provide an HTTPX AsyncClient wired to the FastAPI app and test DB session."""
    registry.reset_defaults()
    sse_broker = SSEBroker(heartbeat_seconds=1.0)
    registry.register_sse_broker(sse_broker)

    app = create_app()

    async def _override_get_db() -> AsyncIterator[AsyncSession]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

    app.dependency_overrides.clear()
    registry.reset_defaults()
