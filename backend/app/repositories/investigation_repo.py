from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.ai._compat import HAS_CORE_DB_MODELS, db_models


@dataclass
class InMemoryRecord:
    """Lightweight attribute container mimicking SQLAlchemy ORM instances in standalone mode."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)


@dataclass
class InMemoryInvestigationStore:
    """Contract-compliant in-memory store used when PostgreSQL / Agent 1 ORM is absent."""

    incidents: dict[UUID, Any] = field(default_factory=dict)
    services: dict[UUID, Any] = field(default_factory=dict)
    service_dependencies: list[Any] = field(default_factory=list)
    normalized_events: dict[UUID, Any] = field(default_factory=dict)
    incident_events: list[Any] = field(default_factory=list)
    knowledge_articles: dict[UUID, Any] = field(default_factory=dict)
    investigation_runs: dict[UUID, Any] = field(default_factory=dict)
    agent_findings: dict[UUID, Any] = field(default_factory=dict)
    evidence: dict[UUID, Any] = field(default_factory=dict)
    root_cause_hypotheses: dict[UUID, Any] = field(default_factory=dict)


class InvestigationRepository:
    """Repository for investigation runs, agent findings, evidence, and RCA hypotheses.

    Supports both real SQLAlchemy AsyncSession (when Agent 1's `app.db.models` is merged)
    and `InMemoryInvestigationStore` (for standalone execution/tests prior to merge).
    """

    @staticmethod
    def _is_in_memory(db: Any) -> bool:
        return isinstance(db, InMemoryInvestigationStore) or not HAS_CORE_DB_MODELS

    async def get_incident(self, db: Any, incident_id: UUID) -> Any | None:
        if self._is_in_memory(db):
            return db.incidents.get(incident_id)

        from sqlalchemy import select

        stmt = select(db_models.Incident).where(db_models.Incident.id == incident_id)
        res = await db.execute(stmt)
        return res.scalar_one_or_none()

    async def get_next_run_number(self, db: Any, incident_id: UUID) -> int:
        if self._is_in_memory(db):
            existing = [
                int(r.run_number)
                for r in db.investigation_runs.values()
                if r.incident_id == incident_id
            ]
            return (max(existing) + 1) if existing else 1

        from sqlalchemy import func, select

        stmt = select(func.max(db_models.InvestigationRun.run_number)).where(
            db_models.InvestigationRun.incident_id == incident_id
        )
        res = await db.execute(stmt)
        max_num = res.scalar_one_or_none()
        return (int(max_num) + 1) if max_num is not None else 1

    async def create_investigation_run(
        self,
        db: Any,
        *,
        incident_id: UUID,
        run_number: int,
        trigger_reason: str,
        feedback_text: str | None,
        target_agents: list[str] | None,
        langgraph_thread_id: str,
    ) -> Any:
        now = datetime.now(timezone.utc)
        run_id = uuid4()
        targets = list(target_agents or [])

        if self._is_in_memory(db):
            run = InMemoryRecord(
                id=run_id,
                incident_id=incident_id,
                run_number=run_number,
                status="queued",
                trigger_reason=trigger_reason,
                feedback_text=feedback_text,
                target_agents_json=targets,
                langgraph_thread_id=langgraph_thread_id,
                started_at=None,
                completed_at=None,
                error_message=None,
                created_at=now,
            )
            db.investigation_runs[run_id] = run
            return run

        run = db_models.InvestigationRun(
            id=run_id,
            incident_id=incident_id,
            run_number=run_number,
            status="queued",
            trigger_reason=trigger_reason,
            feedback_text=feedback_text,
            target_agents_json=targets,
            langgraph_thread_id=langgraph_thread_id,
            created_at=now,
        )
        db.add(run)
        await db.flush()
        return run

    async def update_run_status(
        self,
        db: Any,
        run_id: UUID,
        *,
        status: str,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        error_message: str | None = None,
    ) -> Any | None:
        if self._is_in_memory(db):
            run = db.investigation_runs.get(run_id)
            if run is None:
                return None
            run.status = status
            if started_at is not None:
                run.started_at = started_at
            if completed_at is not None:
                run.completed_at = completed_at
            if error_message is not None:
                run.error_message = error_message
            return run

        from sqlalchemy import select

        stmt = select(db_models.InvestigationRun).where(db_models.InvestigationRun.id == run_id)
        res = await db.execute(stmt)
        run = res.scalar_one_or_none()
        if run is None:
            return None
        run.status = status
        if started_at is not None:
            run.started_at = started_at
        if completed_at is not None:
            run.completed_at = completed_at
        if error_message is not None:
            run.error_message = error_message
        await db.flush()
        return run

    async def load_incident_investigation_context(self, db: Any, incident_id: UUID) -> dict[str, Any]:
        """Load incident metadata, correlated events, service topology, valid IDs, and prior hypotheses."""
        incident = await self.get_incident(db, incident_id)
        if incident is None:
            raise ValueError(f"Incident {incident_id} not found")

        if self._is_in_memory(db):
            return self._load_context_in_memory(db, incident)

        return await self._load_context_sql(db, incident)

    def _load_context_in_memory(self, db: InMemoryInvestigationStore, incident: Any) -> dict[str, Any]:
        services_list = list(db.services.values())
        svc_by_id = {s.id: s for s in services_list}
        primary_svc = (
            svc_by_id[incident.primary_service_id].name
            if getattr(incident, "primary_service_id", None) in svc_by_id
            else getattr(incident, "primary_service_name", "unknown")
        )

        linked_event_ids = [
            ie.event_id for ie in db.incident_events if ie.incident_id == incident.id
        ]
        events_raw = [
            db.normalized_events[eid]
            for eid in linked_event_ids
            if eid in db.normalized_events
        ]
        events_raw.sort(key=lambda e: str(getattr(e, "occurred_at", "")))

        correlated_events = [self._serialize_event(ev) for ev in events_raw]
        valid_ids: set[str] = {str(ev["id"]) for ev in correlated_events}
        for svc in services_list:
            valid_ids.add(str(svc.id))
        for ka in db.knowledge_articles.values():
            valid_ids.add(str(ka.id))

        edges = [
            {
                "source": svc_by_id[dep.source_service_id].name
                if dep.source_service_id in svc_by_id
                else str(dep.source_service_id),
                "target": svc_by_id[dep.target_service_id].name
                if dep.target_service_id in svc_by_id
                else str(dep.target_service_id),
                "dependency_type": dep.dependency_type,
                "is_critical": bool(getattr(dep, "is_critical", True)),
            }
            for dep in db.service_dependencies
        ]
        upstream = [e["source"] for e in edges if e["target"] == primary_svc]
        downstream = [e["target"] for e in edges if e["source"] == primary_svc]
        neighbors = sorted(set(upstream + downstream + [primary_svc]))

        service_topology = {
            "primary_service": primary_svc,
            "upstream": upstream,
            "downstream": downstream,
            "neighbors": neighbors,
            "services": [{"id": str(s.id), "name": s.name, "tier": getattr(s, "tier", "tier1")} for s in services_list],
            "edges": edges,
        }

        prior_hyps = [
            self._serialize_hypothesis(h)
            for h in db.root_cause_hypotheses.values()
            if h.incident_id == incident.id
        ]
        prior_hyps.sort(key=lambda h: (str(h.get("created_at", "")), int(h.get("rank", 99))))

        return {
            "incident_context": {
                "id": str(incident.id),
                "incident_key": getattr(incident, "incident_key", str(incident.id)),
                "title": incident.title,
                "summary": getattr(incident, "summary", ""),
                "severity": incident.severity,
                "status": incident.status,
                "primary_service": primary_svc,
                "scenario_id": getattr(incident, "scenario_id", None),
            },
            "correlated_events": correlated_events,
            "valid_source_ref_ids": valid_ids,
            "service_topology": service_topology,
            "prior_hypotheses": prior_hyps,
        }

    async def _load_context_sql(self, db: Any, incident: Any) -> dict[str, Any]:
        from sqlalchemy import select

        svc_res = await db.execute(select(db_models.Service))
        services_list = list(svc_res.scalars().all())
        svc_by_id = {s.id: s for s in services_list}
        primary_svc = (
            svc_by_id[incident.primary_service_id].name
            if incident.primary_service_id and incident.primary_service_id in svc_by_id
            else "unknown"
        )

        ev_stmt = (
            select(db_models.NormalizedEvent)
            .join(
                db_models.IncidentEvent,
                db_models.IncidentEvent.event_id == db_models.NormalizedEvent.id,
            )
            .where(db_models.IncidentEvent.incident_id == incident.id)
            .order_by(db_models.NormalizedEvent.occurred_at.asc())
        )
        ev_res = await db.execute(ev_stmt)
        events_raw = list(ev_res.scalars().all())
        correlated_events = [self._serialize_event(ev) for ev in events_raw]

        ka_res = await db.execute(select(db_models.KnowledgeArticle.id))
        ka_ids = [str(row[0]) for row in ka_res.all()]

        valid_ids: set[str] = {str(ev["id"]) for ev in correlated_events}
        valid_ids.update(str(s.id) for s in services_list)
        valid_ids.update(ka_ids)

        dep_res = await db.execute(select(db_models.ServiceDependency))
        deps = list(dep_res.scalars().all())
        edges = [
            {
                "source": svc_by_id[d.source_service_id].name
                if d.source_service_id in svc_by_id
                else str(d.source_service_id),
                "target": svc_by_id[d.target_service_id].name
                if d.target_service_id in svc_by_id
                else str(d.target_service_id),
                "dependency_type": d.dependency_type,
                "is_critical": bool(d.is_critical),
            }
            for d in deps
        ]
        upstream = [e["source"] for e in edges if e["target"] == primary_svc]
        downstream = [e["target"] for e in edges if e["source"] == primary_svc]
        neighbors = sorted(set(upstream + downstream + [primary_svc]))

        service_topology = {
            "primary_service": primary_svc,
            "upstream": upstream,
            "downstream": downstream,
            "neighbors": neighbors,
            "services": [{"id": str(s.id), "name": s.name, "tier": s.tier} for s in services_list],
            "edges": edges,
        }

        hyp_stmt = (
            select(db_models.RootCauseHypothesis)
            .where(db_models.RootCauseHypothesis.incident_id == incident.id)
            .order_by(db_models.RootCauseHypothesis.created_at.desc(), db_models.RootCauseHypothesis.rank.asc())
        )
        hyp_res = await db.execute(hyp_stmt)
        prior_hyps = [self._serialize_hypothesis(h) for h in hyp_res.scalars().all()]

        return {
            "incident_context": {
                "id": str(incident.id),
                "incident_key": incident.incident_key,
                "title": incident.title,
                "summary": incident.summary,
                "severity": incident.severity,
                "status": incident.status,
                "primary_service": primary_svc,
                "scenario_id": incident.scenario_id,
            },
            "correlated_events": correlated_events,
            "valid_source_ref_ids": valid_ids,
            "service_topology": service_topology,
            "prior_hypotheses": prior_hyps,
        }

    async def load_latest_findings_for_agents(
        self,
        db: Any,
        incident_id: UUID,
        agent_names: list[str],
    ) -> list[dict[str, Any]]:
        """Load the latest completed findings for unchanged specialists during targeted reinvestigation."""
        if not agent_names:
            return []
        target_set = set(agent_names)

        if self._is_in_memory(db):
            runs = [
                r for r in db.investigation_runs.values() if r.incident_id == incident_id
            ]
            runs.sort(key=lambda r: int(r.run_number), reverse=True)
            latest_by_agent: dict[str, dict[str, Any]] = {}
            for run in runs:
                for af in db.agent_findings.values():
                    if (
                        af.investigation_run_id == run.id
                        and af.agent_name in target_set
                        and af.status == "completed"
                        and af.agent_name not in latest_by_agent
                    ):
                        ev_refs = [
                            {
                                "source_type": ev.source_type,
                                "source_ref_id": ev.source_ref_id,
                                "raw_artifact_id": str(ev.raw_artifact_id) if ev.raw_artifact_id else None,
                                "title": ev.title,
                                "excerpt": ev.excerpt,
                                "relevance_score": float(ev.relevance_score),
                                "is_contradictory": bool(ev.is_contradictory),
                                "metadata": dict(ev.metadata_json or {}),
                            }
                            for ev in db.evidence.values()
                            if ev.investigation_run_id == run.id and ev.discovered_by_agent == af.agent_name
                        ]
                        latest_by_agent[af.agent_name] = {
                            "agent_name": af.agent_name,
                            "status": af.status,
                            "summary": af.summary,
                            "evidence_refs": ev_refs,
                            "confidence": float(af.confidence),
                            "relevant_services": list(af.relevant_services_json or []),
                            "limitations": list(af.limitations_json or []),
                            "recommended_follow_up_checks": list(af.follow_up_checks_json or []),
                            "structured_details": dict(af.findings_json or {}),
                            "latency_ms": af.latency_ms,
                            "token_usage_json": dict(af.token_usage_json or {}),
                        }
            return list(latest_by_agent.values())

        from sqlalchemy import select

        stmt = (
            select(db_models.AgentFinding, db_models.InvestigationRun.run_number)
            .join(
                db_models.InvestigationRun,
                db_models.InvestigationRun.id == db_models.AgentFinding.investigation_run_id,
            )
            .where(
                db_models.InvestigationRun.incident_id == incident_id,
                db_models.AgentFinding.agent_name.in_(list(target_set)),
                db_models.AgentFinding.status == "completed",
            )
            .order_by(db_models.InvestigationRun.run_number.desc())
        )
        res = await db.execute(stmt)
        latest_by_agent = {}
        for af, _ in res.all():
            if af.agent_name in latest_by_agent:
                continue
            ev_stmt = select(db_models.Evidence).where(
                db_models.Evidence.investigation_run_id == af.investigation_run_id,
                db_models.Evidence.discovered_by_agent == af.agent_name,
            )
            ev_res = await db.execute(ev_stmt)
            ev_refs = [
                {
                    "source_type": ev.source_type,
                    "source_ref_id": ev.source_ref_id,
                    "raw_artifact_id": str(ev.raw_artifact_id) if ev.raw_artifact_id else None,
                    "title": ev.title,
                    "excerpt": ev.excerpt,
                    "relevance_score": float(ev.relevance_score),
                    "is_contradictory": bool(ev.is_contradictory),
                    "metadata": dict(ev.metadata_json or {}),
                }
                for ev in ev_res.scalars().all()
            ]
            latest_by_agent[af.agent_name] = {
                "agent_name": af.agent_name,
                "status": af.status,
                "summary": af.summary,
                "evidence_refs": ev_refs,
                "confidence": float(af.confidence),
                "relevant_services": list(af.relevant_services_json or []),
                "limitations": list(af.limitations_json or []),
                "recommended_follow_up_checks": list(af.follow_up_checks_json or []),
                "structured_details": dict(af.findings_json or {}),
                "latency_ms": af.latency_ms,
                "token_usage_json": dict(af.token_usage_json or {}),
            }
        return list(latest_by_agent.values())

    async def supersede_prior_hypotheses(
        self,
        db: Any,
        incident_id: UUID,
        exclude_run_id: UUID,
    ) -> int:
        if self._is_in_memory(db):
            count = 0
            for hyp in db.root_cause_hypotheses.values():
                if (
                    hyp.incident_id == incident_id
                    and hyp.investigation_run_id != exclude_run_id
                    and hyp.status in ("proposed", "accepted")
                ):
                    hyp.status = "superseded"
                    count += 1
            return count

        from sqlalchemy import update

        stmt = (
            update(db_models.RootCauseHypothesis)
            .where(
                db_models.RootCauseHypothesis.incident_id == incident_id,
                db_models.RootCauseHypothesis.investigation_run_id != exclude_run_id,
                db_models.RootCauseHypothesis.status.in_(["proposed", "accepted"]),
            )
            .values(status="superseded")
        )
        res = await db.execute(stmt)
        return int(res.rowcount or 0)

    async def persist_investigation_results(
        self,
        db: Any,
        *,
        run_id: UUID,
        incident_id: UUID,
        final_status: str,
        agent_outputs: list[dict[str, Any]],
        validated_evidence: list[dict[str, Any]],
        ranked_hypotheses: list[dict[str, Any]],
        error_message: str | None = None,
    ) -> None:
        now = datetime.now(timezone.utc)

        if self._is_in_memory(db):
            for out in agent_outputs:
                af_id = uuid4()
                db.agent_findings[af_id] = InMemoryRecord(
                    id=af_id,
                    investigation_run_id=run_id,
                    agent_name=out["agent_name"],
                    status=out.get("status", "completed"),
                    summary=out.get("summary", ""),
                    confidence=float(out.get("confidence", 0.0)),
                    findings_json=dict(out.get("structured_details") or {}),
                    relevant_services_json=list(out.get("relevant_services") or []),
                    limitations_json=list(out.get("limitations") or []),
                    follow_up_checks_json=list(out.get("recommended_follow_up_checks") or []),
                    latency_ms=out.get("latency_ms"),
                    token_usage_json=dict(out.get("token_usage_json") or {}),
                    created_at=now,
                )

            for ev in validated_evidence:
                ev_id = UUID(str(ev["id"]))
                raw_art = UUID(str(ev["raw_artifact_id"])) if ev.get("raw_artifact_id") else None
                db.evidence[ev_id] = InMemoryRecord(
                    id=ev_id,
                    incident_id=incident_id,
                    investigation_run_id=run_id,
                    discovered_by_agent=ev["discovered_by_agent"],
                    source_type=ev["source_type"],
                    source_ref_id=str(ev["source_ref_id"]),
                    raw_artifact_id=raw_art,
                    title=str(ev["title"])[:300],
                    excerpt=str(ev["excerpt"]),
                    metadata_json=dict(ev.get("metadata_json") or {}),
                    relevance_score=float(ev.get("relevance_score", 0.5)),
                    is_contradictory=bool(ev.get("is_contradictory", False)),
                    created_at=now,
                )

            if ranked_hypotheses:
                await self.supersede_prior_hypotheses(db, incident_id, exclude_run_id=run_id)
                for hyp in ranked_hypotheses:
                    h_id = UUID(str(hyp["id"]))
                    db.root_cause_hypotheses[h_id] = InMemoryRecord(
                        id=h_id,
                        incident_id=incident_id,
                        investigation_run_id=run_id,
                        rank=int(hyp["rank"]),
                        title=str(hyp["title"])[:300],
                        description=str(hyp["description"]),
                        confidence=float(hyp["confidence"]),
                        confidence_basis=str(hyp["confidence_basis"]),
                        supporting_evidence_ids_json=list(hyp.get("supporting_evidence_ids_json") or []),
                        contradicting_evidence_ids_json=list(hyp.get("contradicting_evidence_ids_json") or []),
                        affected_service_ids_json=list(hyp.get("affected_service_ids_json") or []),
                        status=str(hyp.get("status", "proposed")),
                        created_at=now,
                    )

            await self.update_run_status(
                db,
                run_id,
                status=final_status,
                completed_at=now,
                error_message=error_message,
            )
            return

        # SQLAlchemy AsyncSession persistence
        for out in agent_outputs:
            finding = db_models.AgentFinding(
                id=uuid4(),
                investigation_run_id=run_id,
                agent_name=out["agent_name"],
                status=out.get("status", "completed"),
                summary=out.get("summary", ""),
                confidence=float(out.get("confidence", 0.0)),
                findings_json=dict(out.get("structured_details") or {}),
                relevant_services_json=list(out.get("relevant_services") or []),
                limitations_json=list(out.get("limitations") or []),
                follow_up_checks_json=list(out.get("recommended_follow_up_checks") or []),
                latency_ms=out.get("latency_ms"),
                token_usage_json=dict(out.get("token_usage_json") or {}),
                created_at=now,
            )
            db.add(finding)

        for ev in validated_evidence:
            raw_art = UUID(str(ev["raw_artifact_id"])) if ev.get("raw_artifact_id") else None
            ev_row = db_models.Evidence(
                id=UUID(str(ev["id"])),
                incident_id=incident_id,
                investigation_run_id=run_id,
                discovered_by_agent=ev["discovered_by_agent"],
                source_type=ev["source_type"],
                source_ref_id=str(ev["source_ref_id"]),
                raw_artifact_id=raw_art,
                title=str(ev["title"])[:300],
                excerpt=str(ev["excerpt"]),
                metadata_json=dict(ev.get("metadata_json") or {}),
                relevance_score=float(ev.get("relevance_score", 0.5)),
                is_contradictory=bool(ev.get("is_contradictory", False)),
                created_at=now,
            )
            db.add(ev_row)

        if ranked_hypotheses:
            await self.supersede_prior_hypotheses(db, incident_id, exclude_run_id=run_id)
            for hyp in ranked_hypotheses:
                hyp_row = db_models.RootCauseHypothesis(
                    id=UUID(str(hyp["id"])),
                    incident_id=incident_id,
                    investigation_run_id=run_id,
                    rank=int(hyp["rank"]),
                    title=str(hyp["title"])[:300],
                    description=str(hyp["description"]),
                    confidence=float(hyp["confidence"]),
                    confidence_basis=str(hyp["confidence_basis"]),
                    supporting_evidence_ids_json=list(hyp.get("supporting_evidence_ids_json") or []),
                    contradicting_evidence_ids_json=list(hyp.get("contradicting_evidence_ids_json") or []),
                    affected_service_ids_json=list(hyp.get("affected_service_ids_json") or []),
                    status=str(hyp.get("status", "proposed")),
                    created_at=now,
                )
                db.add(hyp_row)

        await self.update_run_status(
            db,
            run_id,
            status=final_status,
            completed_at=now,
            error_message=error_message,
        )
        await db.flush()

    async def list_runs_by_incident(
        self,
        db: Any,
        incident_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Any], int]:
        if self._is_in_memory(db):
            runs = [
                r for r in db.investigation_runs.values() if r.incident_id == incident_id
            ]
            runs.sort(key=lambda r: int(r.run_number), reverse=True)
            total = len(runs)
            sliced = runs[offset : offset + limit]
            for r in sliced:
                findings = [
                    af for af in db.agent_findings.values() if af.investigation_run_id == r.id
                ]
                r.agent_findings = findings
            return sliced, total

        from sqlalchemy import func, select
        from sqlalchemy.orm import selectinload

        total_stmt = select(func.count()).select_from(db_models.InvestigationRun).where(
            db_models.InvestigationRun.incident_id == incident_id
        )
        total = int((await db.execute(total_stmt)).scalar_one() or 0)

        stmt = (
            select(db_models.InvestigationRun)
            .options(selectinload(db_models.InvestigationRun.agent_findings))
            .where(db_models.InvestigationRun.incident_id == incident_id)
            .order_by(db_models.InvestigationRun.run_number.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await db.execute(stmt)
        return list(res.scalars().all()), total

    async def get_run_with_findings(self, db: Any, run_id: UUID) -> Any | None:
        if self._is_in_memory(db):
            run = db.investigation_runs.get(run_id)
            if run is None:
                return None
            run.agent_findings = [
                af for af in db.agent_findings.values() if af.investigation_run_id == run.id
            ]
            return run

        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        stmt = (
            select(db_models.InvestigationRun)
            .options(selectinload(db_models.InvestigationRun.agent_findings))
            .where(db_models.InvestigationRun.id == run_id)
        )
        res = await db.execute(stmt)
        return res.scalar_one_or_none()

    async def list_evidence_by_incident(
        self,
        db: Any,
        incident_id: UUID,
        *,
        run_id: UUID | None = None,
        source_type: str | None = None,
        is_contradictory: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[Any], int]:
        if self._is_in_memory(db):
            items = [ev for ev in db.evidence.values() if ev.incident_id == incident_id]
            if run_id is not None:
                items = [ev for ev in items if ev.investigation_run_id == run_id]
            if source_type is not None:
                items = [ev for ev in items if ev.source_type == source_type]
            if is_contradictory is not None:
                items = [ev for ev in items if bool(ev.is_contradictory) is is_contradictory]
            items.sort(key=lambda e: float(e.relevance_score), reverse=True)
            total = len(items)
            return items[offset : offset + limit], total

        from sqlalchemy import func, select

        filters = [db_models.Evidence.incident_id == incident_id]
        if run_id is not None:
            filters.append(db_models.Evidence.investigation_run_id == run_id)
        if source_type is not None:
            filters.append(db_models.Evidence.source_type == source_type)
        if is_contradictory is not None:
            filters.append(db_models.Evidence.is_contradictory == is_contradictory)

        total_stmt = select(func.count()).select_from(db_models.Evidence).where(*filters)
        total = int((await db.execute(total_stmt)).scalar_one() or 0)

        stmt = (
            select(db_models.Evidence)
            .where(*filters)
            .order_by(db_models.Evidence.relevance_score.desc(), db_models.Evidence.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        res = await db.execute(stmt)
        return list(res.scalars().all()), total

    async def list_hypotheses_by_incident(
        self,
        db: Any,
        incident_id: UUID,
        *,
        run_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Any], int]:
        if self._is_in_memory(db):
            items = [
                h for h in db.root_cause_hypotheses.values() if h.incident_id == incident_id
            ]
            if run_id is not None:
                items = [h for h in items if h.investigation_run_id == run_id]
            items.sort(key=lambda h: (h.status == "superseded", int(h.rank)))
            total = len(items)
            return items[offset : offset + limit], total

        from sqlalchemy import func, select

        filters = [db_models.RootCauseHypothesis.incident_id == incident_id]
        if run_id is not None:
            filters.append(db_models.RootCauseHypothesis.investigation_run_id == run_id)

        total_stmt = select(func.count()).select_from(db_models.RootCauseHypothesis).where(*filters)
        total = int((await db.execute(total_stmt)).scalar_one() or 0)

        stmt = (
            select(db_models.RootCauseHypothesis)
            .where(*filters)
            .order_by(db_models.RootCauseHypothesis.created_at.desc(), db_models.RootCauseHypothesis.rank.asc())
            .limit(limit)
            .offset(offset)
        )
        res = await db.execute(stmt)
        return list(res.scalars().all()), total

    @staticmethod
    def _serialize_event(ev: Any) -> dict[str, Any]:
        return {
            "id": str(ev.id),
            "source_type": ev.source_type,
            "source_system": ev.source_system,
            "event_type": ev.event_type,
            "service_id": str(ev.service_id) if getattr(ev, "service_id", None) else None,
            "service_name": ev.service_name,
            "severity": ev.severity,
            "occurred_at": ev.occurred_at.isoformat() if hasattr(ev.occurred_at, "isoformat") else str(ev.occurred_at),
            "trace_id": getattr(ev, "trace_id", None),
            "deployment_id": getattr(ev, "deployment_id", None),
            "error_signature": getattr(ev, "error_signature", None),
            "message": ev.message,
            "payload_json": dict(getattr(ev, "payload_json", None) or {}),
            "raw_artifact_id": str(ev.raw_artifact_id) if getattr(ev, "raw_artifact_id", None) else None,
        }

    @staticmethod
    def _serialize_hypothesis(hyp: Any) -> dict[str, Any]:
        return {
            "id": str(hyp.id),
            "rank": int(hyp.rank),
            "title": hyp.title,
            "description": hyp.description,
            "confidence": float(hyp.confidence),
            "confidence_basis": hyp.confidence_basis,
            "status": hyp.status,
            "created_at": hyp.created_at.isoformat() if hasattr(hyp.created_at, "isoformat") else str(hyp.created_at),
        }
