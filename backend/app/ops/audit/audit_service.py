from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from app.db.models import AuditLog
from app.repositories.ops_repo import OpsRepository
from sqlalchemy.ext.asyncio import AsyncSession

GENESIS_PREV_HASH = "0" * 64


def _normalize_utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat()


def compute_entry_hash(
    *,
    prev_hash: str,
    actor_type: str,
    actor_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    details_json: dict[str, Any] | None,
    created_at_iso: str,
) -> str:
    canonical_details = json.dumps(
        details_json or {}, sort_keys=True, separators=(",", ":")
    )
    payload = (
        f"{prev_hash}|{actor_type}|{actor_id}|{action}|"
        f"{resource_type}|{resource_id}|{canonical_details}|{created_at_iso}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditService:
    """Append-only, hash-chained audit logging service implementing AuditLoggerProtocol."""

    def __init__(self, repo: OpsRepository | None = None) -> None:
        self._repo = repo or OpsRepository()

    async def log(
        self,
        db: AsyncSession,
        *,
        actor_type: str,
        actor_id: str,
        action: str,
        resource_type: str,
        resource_id: str,
        incident_id: UUID | None = None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> UUID:
        latest = await self._repo.get_latest_audit_log_for_update(db)
        prev_hash = latest.entry_hash if latest is not None else GENESIS_PREV_HASH

        now = datetime.now(timezone.utc)
        if latest is not None and latest.created_at is not None:
            latest_dt = (
                latest.created_at.replace(tzinfo=timezone.utc)
                if latest.created_at.tzinfo is None
                else latest.created_at.astimezone(timezone.utc)
            )
            if now <= latest_dt:
                now = latest_dt + timedelta(microseconds=1)

        created_at_iso = _normalize_utc_iso(now)
        details_payload = details or {}
        entry_hash = compute_entry_hash(
            prev_hash=prev_hash,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details_json=details_payload,
            created_at_iso=created_at_iso,
        )

        entry = AuditLog(
            id=uuid4(),
            incident_id=incident_id,
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details_json=details_payload,
            ip_address=ip_address,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            created_at=now,
        )
        created = await self._repo.create_audit_log(db, entry)
        return created.id

    async def verify_chain(
        self, db: AsyncSession, incident_id: UUID | None = None
    ) -> bool:
        rows = await self._repo.get_all_audit_logs_ordered(db)
        expected_prev = GENESIS_PREV_HASH

        for row in rows:
            if row.prev_hash != expected_prev:
                return False
            created_at_iso = _normalize_utc_iso(row.created_at)
            recomputed = compute_entry_hash(
                prev_hash=row.prev_hash,
                actor_type=str(row.actor_type),
                actor_id=row.actor_id,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                details_json=row.details_json,
                created_at_iso=created_at_iso,
            )
            if row.entry_hash != recomputed:
                return False
            expected_prev = row.entry_hash

        return True
