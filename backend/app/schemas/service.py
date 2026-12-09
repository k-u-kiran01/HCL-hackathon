"""Service and dependency topology Pydantic schemas."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import DependencyType, ServiceTier


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    display_name: str = Field(min_length=1, max_length=200)
    tier: ServiceTier = ServiceTier.TIER1
    owner_team: str = Field(min_length=1, max_length=120)
    repository_url: str | None = Field(default=None, max_length=500)
    current_version: str = Field(default="1.0.0", max_length=64)
    replicas: int = Field(default=2, ge=0)
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    display_name: str
    tier: ServiceTier
    owner_team: str
    repository_url: str | None
    current_version: str
    replicas: int
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ServiceDependencyCreate(BaseModel):
    source_service_id: UUID
    target_service_id: UUID
    dependency_type: DependencyType = DependencyType.SYNC_HTTP
    is_critical: bool = True


class ServiceDependencyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source_service_id: UUID
    target_service_id: UUID
    dependency_type: DependencyType
    is_critical: bool
    created_at: datetime


class ServiceGraphNode(BaseModel):
    id: UUID
    name: str
    display_name: str
    tier: ServiceTier
    owner_team: str
    current_version: str
    replicas: int
    health_status: str = "healthy"
    active_incident_count: int = 0
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class ServiceGraphEdge(BaseModel):
    id: UUID
    source_service_id: UUID
    target_service_id: UUID
    source_name: str
    target_name: str
    dependency_type: DependencyType
    is_critical: bool


class ServiceGraphResponse(BaseModel):
    nodes: list[ServiceGraphNode]
    edges: list[ServiceGraphEdge]
