"""Synthetic incident scenarios router."""

from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.core.registry import RESPONDER_ROLES, VIEWER_ROLES, registry, require_roles
from app.fixtures.sandbox_state import get_sandbox_store
from app.fixtures.scenarios import SCENARIOS, build_scenario_events
from app.schemas.event import (
    IngestEventRequest,
    ScenarioSummary,
    ScenarioTriggerRequest,
    ScenarioTriggerResponse,
)
from app.services.ingestion_service import IngestionService

router = APIRouter(prefix="/api/v1/scenarios", tags=["scenarios"])


@router.get("", response_model=list[ScenarioSummary])
async def list_scenarios(
    _=Depends(require_roles(*VIEWER_ROLES)),
) -> list[ScenarioSummary]:
    return [
        ScenarioSummary(
            scenario_id=s.scenario_id,
            name=s.name,
            description=s.description,
            primary_service=s.primary_service,
            expected_severity=s.expected_severity,
            ground_truth_rca=s.ground_truth_rca,
            expected_remediation=s.expected_remediation,
            expected_recovery=s.expected_recovery,
            event_count=len(s.events),
        )
        for s in SCENARIOS.values()
    ]


@router.post("/{scenario_id}/trigger", response_model=ScenarioTriggerResponse, status_code=201)
async def trigger_scenario(
    scenario_id: str,
    body: ScenarioTriggerRequest | None = None,
    db: AsyncSession = Depends(get_db),
    _=Depends(require_roles(*RESPONDER_ROLES)),
) -> ScenarioTriggerResponse:
    if scenario_id not in SCENARIOS:
        raise NotFoundError(f"Scenario '{scenario_id}' not found")

    req = body or ScenarioTriggerRequest()
    sandbox = get_sandbox_store()
    if req.reset_sandbox:
        sandbox.reset()
    sandbox.apply_scenario_degradation(scenario_id)

    # Check if this scenario already produced an incident in the same 60s bucket;
    # if so or if reset requested, allow clean replay without colliding dedup_hash if needed.
    raw_events = build_scenario_events(scenario_id)
    ingestion = IngestionService(
        db,
        sse_broker=registry.sse_broker,
        audit_logger=registry.audit_logger,
    )

    results = []
    for ev_dict in raw_events:
        res = await ingestion.ingest_event(IngestEventRequest(**ev_dict), auto_commit=False)
        results.append(res)

    # If all events were deduplicated (e.g., scenario re-triggered within 60s),
    # replay with a fresh nonce when reset_sandbox is requested.
    if req.reset_sandbox and all(r.deduplicated for r in results):
        nonce = uuid4().hex[:6]
        raw_events = build_scenario_events(scenario_id, run_nonce=nonce)
        results = []
        for ev_dict in raw_events:
            res = await ingestion.ingest_event(IngestEventRequest(**ev_dict), auto_commit=False)
            results.append(res)

    await db.commit()

    ingested_count = sum(1 for r in results if not r.deduplicated)
    dedup_count = sum(1 for r in results if r.deduplicated)

    incident_id: UUID | None = None
    incident_key: str | None = None
    for r in results:
        if r.incident_id is not None:
            incident_id = r.incident_id
            incident_key = r.incident_key
            if r.incident_created:
                break

    investigation_run_id: UUID | None = None
    if req.auto_investigate and incident_id is not None:
        investigation_run_id = await registry.investigation_trigger.start_investigation(
            db,
            incident_id,
            trigger_reason="initial",
        )
        await db.commit()

    return ScenarioTriggerResponse(
        scenario_id=scenario_id,
        events_ingested=ingested_count,
        events_deduplicated=dedup_count,
        incident_id=incident_id,
        incident_key=incident_key,
        investigation_run_id=investigation_run_id,
        results=results,
    )
