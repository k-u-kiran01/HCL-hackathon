"""Health check and Prometheus metrics router."""

from fastapi import APIRouter, Depends, Response
import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.metrics import render_metrics
from app.schemas.common import DependencyHealth, HealthCheckResponse

router = APIRouter(tags=["observability"])


async def _check_chroma_health() -> DependencyHealth:
    settings = get_settings()
    url = f"http://{settings.CHROMA_HOST}:{settings.CHROMA_PORT}/api/v1/heartbeat"
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(url)
            if resp.status_code < 500:
                return DependencyHealth(status="ok")
            return DependencyHealth(status="degraded", detail=f"HTTP {resp.status_code}")
    except Exception as exc:
        return DependencyHealth(status="unavailable", detail=str(exc))


@router.get("/health", response_model=HealthCheckResponse)
async def health_check(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> HealthCheckResponse:
    settings = get_settings()
    try:
        await db.execute(text("SELECT 1"))
        db_ok, db_err = True, None
    except Exception as exc:
        db_ok, db_err = False, str(exc)

    db_health = DependencyHealth(status="ok" if db_ok else "unavailable", detail=db_err)
    chroma_health = await _check_chroma_health()

    if not db_ok:
        response.status_code = 503
        overall = "unhealthy"
    else:
        overall = "ok"

    return HealthCheckResponse(
        status=overall,
        db=db_health,
        chromadb=chroma_health,
        app_env=settings.APP_ENV,
    )


@router.get("/metrics")
async def prometheus_metrics() -> Response:
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)
