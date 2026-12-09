"""FastAPI composition root, middleware, optional Agent 2/3 registration, and router wiring."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import importlib
import time
from uuid import uuid4

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import (
    artifacts,
    events,
    health,
    incidents,
    scenarios,
    services,
    stream,
)
from app.core.config import get_settings
from app.core.database import close_engine, get_engine
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger, request_id_ctx
from app.core.metrics import HTTP_REQUEST_DURATION_SECONDS, HTTP_REQUESTS_TOTAL
from app.core.registry import registry
from app.services.sse_broker import SSEBroker

logger = get_logger(__name__)


def _register_optional_subsystems(app: FastAPI) -> None:
    """Attempt lazy registration of Agent 2 (app.ai) and Agent 3 (app.ops)."""
    for module_path in ("app.ai", "app.ops"):
        try:
            mod = importlib.import_module(module_path)
        except ImportError:
            logger.info("Optional subsystem '%s' not present; running with registry defaults", module_path)
            continue

        register_fn = getattr(mod, "register", None)
        if callable(register_fn):
            register_fn(app, registry)
            logger.info("Registered subsystem '%s'", module_path)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    get_engine()

    sse_broker = SSEBroker()
    registry.register_sse_broker(sse_broker)
    _register_optional_subsystems(app)

    logger.info("War Room backend started (env=%s)", settings.APP_ENV)
    try:
        yield
    finally:
        await close_engine()
        logger.info("War Room backend shutdown complete")


def create_app() -> FastAPI:
    """Create and configure the FastAPI modular monolith application."""
    settings = get_settings()

    app = FastAPI(
        title="Autonomous Incident War Room Agent",
        version="0.1.0",
        description="Core Backend, Ingestion, Event Correlation, and Real-Time War Room API",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context_and_metrics_middleware(
        request: Request, call_next
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid4().hex[:16]}"
        request.state.request_id = req_id
        token = request_id_ctx.set(req_id)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            duration = time.perf_counter() - start
            route = request.scope.get("route")
            path_template = getattr(route, "path", request.url.path)
            HTTP_REQUESTS_TOTAL.labels(
                method=request.method,
                path=path_template,
                status_code=str(status_code),
            ).inc()
            HTTP_REQUEST_DURATION_SECONDS.labels(
                method=request.method,
                path=path_template,
            ).observe(duration)
            request_id_ctx.reset(token)

    register_exception_handlers(app)

    app.include_router(health.router)
    app.include_router(services.router)
    app.include_router(events.router)
    app.include_router(scenarios.router)
    app.include_router(incidents.router)
    app.include_router(artifacts.router)
    app.include_router(stream.router)

    return app


app = create_app()
