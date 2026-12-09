from __future__ import annotations

from app.core.database import get_db
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.deps import (
    get_audit_logger,
    get_investigation_trigger,
    get_llm_provider,
    get_sse_broker,
    require_roles,
)
from app.ops.evaluation.evaluator import EvaluationRunner
from app.repositories.ops_repo import OpsRepository
from app.schemas.common import PaginatedResponse
from app.schemas.evaluation import (
    EvaluationRunOut,
    EvaluationSummaryResponse,
    RunEvaluationRequest,
)
from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/evaluations", tags=["evaluations"])


@router.get("", response_model=PaginatedResponse[EvaluationRunOut])
async def list_evaluations(
    scenario_id: str | None = Query(default=None),
    mode: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[EvaluationRunOut]:
    repo = OpsRepository()
    rows, total = await repo.list_evaluation_runs(
        db, scenario_id=scenario_id, mode=mode, limit=limit, offset=offset
    )
    return PaginatedResponse(
        items=[EvaluationRunOut.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/run", response_model=list[EvaluationRunOut], status_code=201)
async def run_evaluations(
    request: Request,
    req: RunEvaluationRequest = Body(default_factory=RunEvaluationRequest),
    user: AuthenticatedUserData = Depends(
        require_roles("responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> list[EvaluationRunOut]:
    runner = EvaluationRunner(llm_provider=get_llm_provider())
    runs = await runner.run(
        db,
        req=req,
        user=user,
        sse_broker=get_sse_broker(),
        audit_logger=get_audit_logger(),
        investigation_trigger=get_investigation_trigger(),
        ip_address=request.client.host if request.client else None,
    )
    await db.commit()
    return [EvaluationRunOut.model_validate(r) for r in runs]


@router.get("/summary", response_model=EvaluationSummaryResponse)
async def get_evaluation_summary(
    _: AuthenticatedUserData = Depends(
        require_roles("viewer", "responder", "approver", "admin")
    ),
    db: AsyncSession = Depends(get_db),
) -> EvaluationSummaryResponse:
    runner = EvaluationRunner()
    return await runner.get_summary(db)
