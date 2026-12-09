from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from app.ai._compat import (
    AsyncSessionLocal,
    AuditLoggerProtocol,
    IncidentStateMachine,
    LLMProviderProtocol,
    NotFoundError,
    SSEBrokerProtocol,
    VectorSearchProtocol,
)
from app.ai.graph import (
    InvestigationGraphNodes,
    build_investigation_graph,
    build_thread_id,
    get_checkpointer,
)
from app.repositories.investigation_repo import InMemoryInvestigationStore, InvestigationRepository

logger = logging.getLogger(__name__)


class InvestigationService:
    """Orchestrates investigation lifecycle and implements InvestigationTriggerProtocol."""

    def __init__(
        self,
        *,
        llm_provider: LLMProviderProtocol,
        retriever: VectorSearchProtocol,
        sse_broker: SSEBrokerProtocol | None = None,
        audit_logger: AuditLoggerProtocol | None = None,
        repo: InvestigationRepository | None = None,
        checkpointer: Any | None = None,
        max_retries: int = 2,
        backoff_seconds: tuple[float, ...] = (0.5, 1.5),
        sync_mode: bool = False,
    ) -> None:
        self.llm_provider = llm_provider
        self.retriever = retriever
        self.sse_broker = sse_broker
        self.audit_logger = audit_logger
        self.repo = repo or InvestigationRepository()
        self.checkpointer = checkpointer if checkpointer is not None else get_checkpointer()
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.sync_mode = sync_mode
        self._background_tasks: set[asyncio.Task[Any]] = set()

    async def start_investigation(
        self,
        db: Any,
        incident_id: UUID,
        trigger_reason: str = "initial",
        feedback_text: str | None = None,
        target_agents: list[str] | None = None,
    ) -> UUID:
        """Protocol method: creates InvestigationRun, transitions state, schedules LangGraph run."""
        run = await self.start_investigation_run(
            db=db,
            incident_id=incident_id,
            trigger_reason=trigger_reason,
            feedback_text=feedback_text,
            target_agents=target_agents,
        )
        return run.id

    async def start_investigation_run(
        self,
        db: Any,
        incident_id: UUID,
        trigger_reason: str = "initial",
        feedback_text: str | None = None,
        target_agents: list[str] | None = None,
        *,
        await_completion: bool | None = None,
    ) -> Any:
        incident = await self.repo.get_incident(db, incident_id)
        if incident is None:
            raise NotFoundError(f"Incident '{incident_id}' not found.")

        # Transition incident into 'investigating' via Agent 1's state machine
        if getattr(incident, "status", None) == "detected":
            await IncidentStateMachine.transition(
                db,
                incident,
                "correlating",
                actor="investigation_orchestrator",
                sse_broker=self.sse_broker,
                audit_logger=self.audit_logger,
            )

        if getattr(incident, "status", None) != "investigating" or trigger_reason in (
            "initial",
            "manual",
            "rejection_feedback",
            "failed_recovery",
        ):
            await IncidentStateMachine.transition(
                db,
                incident,
                "investigating",
                actor="investigation_orchestrator",
                sse_broker=self.sse_broker,
                audit_logger=self.audit_logger,
            )

        run_number = await self.repo.get_next_run_number(db, incident_id)
        thread_id = build_thread_id(incident_id, run_number)

        run = await self.repo.create_investigation_run(
            db,
            incident_id=incident_id,
            run_number=run_number,
            trigger_reason=trigger_reason,
            feedback_text=feedback_text,
            target_agents=target_agents,
            langgraph_thread_id=thread_id,
        )

        if self.audit_logger is not None:
            await self.audit_logger.log(
                db,
                actor_type="agent",
                actor_id="investigation_orchestrator",
                action="investigation.started",
                resource_type="investigation_run",
                resource_id=str(run.id),
                incident_id=incident_id,
                details={
                    "run_number": run_number,
                    "trigger_reason": trigger_reason,
                    "target_agents": list(target_agents or []),
                },
            )

        if hasattr(db, "commit"):
            await db.commit()

        run_sync = self.sync_mode if await_completion is None else await_completion
        if run_sync:
            await self._execute_investigation_with_db(
                db=db,
                incident_id=incident_id,
                run_id=run.id,
                run_number=run_number,
                trigger_reason=trigger_reason,
                feedback_text=feedback_text,
                target_agents=list(target_agents or []),
                thread_id=thread_id,
            )
        else:
            in_mem_db = db if isinstance(db, InMemoryInvestigationStore) else None
            task = asyncio.create_task(
                self._execute_background(
                    in_memory_db=in_mem_db,
                    incident_id=incident_id,
                    run_id=run.id,
                    run_number=run_number,
                    trigger_reason=trigger_reason,
                    feedback_text=feedback_text,
                    target_agents=list(target_agents or []),
                    thread_id=thread_id,
                )
            )
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)

        return run

    async def _execute_background(
        self,
        *,
        in_memory_db: InMemoryInvestigationStore | None,
        incident_id: UUID,
        run_id: UUID,
        run_number: int,
        trigger_reason: str,
        feedback_text: str | None,
        target_agents: list[str],
        thread_id: str,
    ) -> None:
        if in_memory_db is not None:
            await self._execute_investigation_with_db(
                db=in_memory_db,
                incident_id=incident_id,
                run_id=run_id,
                run_number=run_number,
                trigger_reason=trigger_reason,
                feedback_text=feedback_text,
                target_agents=target_agents,
                thread_id=thread_id,
            )
            return

        if AsyncSessionLocal is None:
            logger.error("AsyncSessionLocal is not configured; cannot execute background investigation.")
            return

        async with AsyncSessionLocal() as session:
            await self._execute_investigation_with_db(
                db=session,
                incident_id=incident_id,
                run_id=run_id,
                run_number=run_number,
                trigger_reason=trigger_reason,
                feedback_text=feedback_text,
                target_agents=target_agents,
                thread_id=thread_id,
            )

    async def _execute_investigation_with_db(
        self,
        *,
        db: Any,
        incident_id: UUID,
        run_id: UUID,
        run_number: int,
        trigger_reason: str,
        feedback_text: str | None,
        target_agents: list[str],
        thread_id: str,
    ) -> None:
        try:
            await self.repo.update_run_status(
                db,
                run_id,
                status="running",
                started_at=datetime.now(timezone.utc),
            )
            if hasattr(db, "commit"):
                await db.commit()

            ctx_bundle = await self.repo.load_incident_investigation_context(db, incident_id)

            async def _load_prior_findings(inc_id_str: str, agent_names: list[str]) -> list[dict[str, Any]]:
                return await self.repo.load_latest_findings_for_agents(
                    db, UUID(str(inc_id_str)), agent_names
                )

            async def _persist_callback(*, state: dict[str, Any], final_status: str) -> None:
                error_msg = None
                if final_status == "failed":
                    errors = state.get("agent_errors") or []
                    error_msg = "; ".join(f"{e.get('agent_name')}: {e.get('error_message')}" for e in errors) or (
                        "All specialist investigation agents failed."
                    )

                await self.repo.persist_investigation_results(
                    db,
                    run_id=run_id,
                    incident_id=incident_id,
                    final_status=final_status,
                    agent_outputs=list(state.get("agent_outputs") or []),
                    validated_evidence=list(state.get("validated_evidence") or []),
                    ranked_hypotheses=list(state.get("ranked_hypotheses") or []),
                    error_message=error_msg,
                )

                if final_status == "completed":
                    incident = await self.repo.get_incident(db, incident_id)
                    if incident is not None and getattr(incident, "status", None) == "investigating":
                        await IncidentStateMachine.transition(
                            db,
                            incident,
                            "rca_ready",
                            actor="root_cause_agent",
                            sse_broker=self.sse_broker,
                            audit_logger=self.audit_logger,
                        )

                if self.audit_logger is not None:
                    await self.audit_logger.log(
                        db,
                        actor_type="agent",
                        actor_id="root_cause_agent",
                        action=f"investigation.{final_status}",
                        resource_type="investigation_run",
                        resource_id=str(run_id),
                        incident_id=incident_id,
                        details={
                            "run_number": run_number,
                            "evidence_count": len(state.get("validated_evidence") or []),
                            "rejected_evidence_count": int(state.get("rejected_evidence_count", 0)),
                            "hypothesis_count": len(state.get("ranked_hypotheses") or []),
                        },
                    )

                if hasattr(db, "commit"):
                    await db.commit()

            nodes = InvestigationGraphNodes(
                llm_provider=self.llm_provider,
                retriever=self.retriever,
                sse_broker=self.sse_broker,
                audit_logger=self.audit_logger,
                persistence_callback=_persist_callback,
                prior_findings_loader=_load_prior_findings,
                max_retries=self.max_retries,
                backoff_seconds=self.backoff_seconds,
            )
            graph = build_investigation_graph(nodes, checkpointer=self.checkpointer)

            initial_state = {
                "incident_id": str(incident_id),
                "investigation_run_id": str(run_id),
                "run_number": run_number,
                "trigger_reason": trigger_reason,
                "feedback_text": feedback_text,
                "target_agents": list(target_agents),
                "incident_context": ctx_bundle["incident_context"],
                "correlated_events": ctx_bundle["correlated_events"],
                "valid_source_ref_ids": ctx_bundle["valid_source_ref_ids"],
                "service_topology": ctx_bundle["service_topology"],
                "prior_hypotheses": ctx_bundle["prior_hypotheses"],
                "agent_outputs": [],
                "agent_errors": [],
                "validated_evidence": [],
                "rejected_evidence_count": 0,
                "contradictions": [],
                "ranked_hypotheses": [],
                "insufficient_evidence": False,
                "retry_counts": {},
                "status": "running",
            }
            await graph.ainvoke(
                initial_state,
                config={"configurable": {"thread_id": thread_id}},
            )
        except Exception as exc:
            logger.exception("Investigation run %s failed unexpectedly: %s", run_id, exc)
            await self.repo.update_run_status(
                db,
                run_id,
                status="failed",
                completed_at=datetime.now(timezone.utc),
                error_message=f"{type(exc).__name__}: {exc}",
            )
            if self.audit_logger is not None:
                try:
                    await self.audit_logger.log(
                        db,
                        actor_type="agent",
                        actor_id="investigation_orchestrator",
                        action="investigation.failed",
                        resource_type="investigation_run",
                        resource_id=str(run_id),
                        incident_id=incident_id,
                        details={"error": str(exc)},
                    )
                except Exception:
                    pass
            if hasattr(db, "commit"):
                await db.commit()
