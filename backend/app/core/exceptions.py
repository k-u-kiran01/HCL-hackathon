"""Canonical exceptions and FastAPI error handlers."""

from typing import Any
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.logging import get_logger, request_id_ctx

logger = get_logger(__name__)


class AppError(Exception):
    """Base application exception rendered into canonical ErrorResponse."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class BadRequestError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="BAD_REQUEST", status_code=400, details=details)


class UnauthorizedError(AppError):
    def __init__(
        self, message: str = "Authentication required", details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, code="UNAUTHORIZED", status_code=401, details=details)


class ForbiddenError(AppError):
    def __init__(
        self, message: str = "Insufficient permissions", details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, code="FORBIDDEN", status_code=403, details=details)


class NotFoundError(AppError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="NOT_FOUND", status_code=404, details=details)


class ConflictError(AppError):
    def __init__(
        self,
        message: str,
        *,
        code: str = "CONFLICT",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, status_code=409, details=details)


class InvalidStateTransitionError(ConflictError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="INVALID_STATE_TRANSITION", details=details)


class OptimisticLockError(ConflictError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code="OPTIMISTIC_LOCK_CONFLICT", details=details)


class PathTraversalError(BadRequestError):
    def __init__(self, message: str = "Invalid artifact path") -> None:
        super().__init__(message, details={"reason": "path_traversal_rejected"})
        self.code = "PATH_TRAVERSAL_REJECTED"


def _error_payload(
    code: str,
    message: str,
    details: dict[str, Any] | None,
    request: Request,
) -> dict[str, Any]:
    req_id = getattr(request.state, "request_id", None) or request_id_ctx.get() or "req_unknown"
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": req_id,
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register global exception handlers producing canonical ErrorResponse."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(exc.code, exc.message, exc.details, request),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(request: Request, exc: HTTPException) -> JSONResponse:
        code = f"HTTP_{exc.status_code}"
        detail = exc.detail
        message = detail if isinstance(detail, str) else "Request error"
        details = detail if isinstance(detail, dict) else {}
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(code, message, details, request),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                "VALIDATION_ERROR",
                "Request validation failed",
                {"errors": exc.errors()},
                request,
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled exception while processing request")
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                "INTERNAL_SERVER_ERROR",
                "An unexpected internal error occurred",
                {},
                request,
            ),
        )
