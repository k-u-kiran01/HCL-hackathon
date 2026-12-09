"""Common API envelopes (ErrorResponse, PaginatedResponse, HealthCheckResponse)."""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class DependencyHealth(BaseModel):
    status: str  # 'ok' | 'degraded' | 'unavailable'
    detail: str | None = None


class HealthCheckResponse(BaseModel):
    status: str
    db: DependencyHealth
    chromadb: DependencyHealth
    app_env: str
    version: str = "0.1.0"
