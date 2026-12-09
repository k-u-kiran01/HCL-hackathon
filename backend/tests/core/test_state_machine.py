"""Unit & DB tests for IncidentStateMachine transitions and optimistic locking."""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidStateTransitionError, OptimisticLockError
from app.db.models import Incident, IncidentStatus, SeverityLevel
from app.services.state_machine import IncidentStateMachine


async def _create_incident(
    db: AsyncSession, status: IncidentStatus = IncidentStatus.DETECTED
) -> Incident:
    inc = Incident(
        id=uuid4(),
        incident_key=f"INC-2026-{uuid4().hex[:4]}",
        title="Test state machine incident",
        summary="test",
        status=status,
        severity=SeverityLevel.SEV2,
        correlation_key="test:sig",
        detected_at=datetime.now(timezone.utc),
    )
    db.add(inc)
    await db.flush()
    return inc


@pytest.mark.asyncio
async def test_valid_full_lifecycle_transitions(db_session: AsyncSession) -> None:
    inc = await _create_incident(db_session, IncidentStatus.DETECTED)

    path = [
        IncidentStatus.CORRELATING,
        IncidentStatus.INVESTIGATING,
        IncidentStatus.RCA_READY,
        IncidentStatus.REMEDIATION_PROPOSED,
        IncidentStatus.PENDING_APPROVAL,
        IncidentStatus.APPROVED,
        IncidentStatus.EXECUTING,
        IncidentStatus.VERIFYING_RECOVERY,
        IncidentStatus.RESOLVED,
        IncidentStatus.CLOSED,
    ]
    for target in path:
        await IncidentStateMachine.transition(db_session, inc, target)
        assert inc.status == target

    assert inc.resolved_at is not None
    assert inc.mttr_seconds is not None
    assert inc.mttr_seconds >= 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("start_status", "forbidden_target"),
    [
        (IncidentStatus.PENDING_APPROVAL, IncidentStatus.EXECUTING),
        (IncidentStatus.RCA_READY, IncidentStatus.EXECUTING),
        (IncidentStatus.REMEDIATION_PROPOSED, IncidentStatus.EXECUTING),
        (IncidentStatus.VERIFYING_RECOVERY, IncidentStatus.EXECUTING),
        (IncidentStatus.CLOSED, IncidentStatus.INVESTIGATING),
        (IncidentStatus.CLOSED, IncidentStatus.RESOLVED),
        (IncidentStatus.CLOSED, IncidentStatus.DETECTED),
    ],
)
async def test_forbidden_transitions_raise_invalid_state_transition(
    db_session: AsyncSession,
    start_status: IncidentStatus,
    forbidden_target: IncidentStatus,
) -> None:
    inc = await _create_incident(db_session, start_status)
    with pytest.raises(InvalidStateTransitionError) as exc_info:
        await IncidentStateMachine.transition(db_session, inc, forbidden_target)
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "INVALID_STATE_TRANSITION"


@pytest.mark.asyncio
async def test_optimistic_locking_conflict(db_session: AsyncSession) -> None:
    inc = await _create_incident(db_session, IncidentStatus.DETECTED)
    await IncidentStateMachine.transition(db_session, inc, IncidentStatus.CORRELATING)
    assert inc.version == 2

    with pytest.raises(OptimisticLockError) as exc_info:
        await IncidentStateMachine.transition(
            db_session,
            inc,
            IncidentStatus.INVESTIGATING,
            expected_version=1,  # stale version
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.code == "OPTIMISTIC_LOCK_CONFLICT"
