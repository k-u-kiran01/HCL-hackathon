from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.core.interfaces import (
    AuditLoggerProtocol,
    SSEBrokerProtocol,
    VectorSearchProtocol,
)
from app.db.models import KnowledgeArticle
from app.ops.auth.auth_provider import AuthenticatedUserData
from app.ops.exceptions import OpsDomainError
from app.ops.knowledge.indexer import KnowledgeIndexer
from app.repositories.ops_repo import OpsRepository
from app.schemas.ops import KnowledgeSearchResultItem
from app.services.artifact_service import ArtifactService
from app.services.state_machine import IncidentStateMachine
from sqlalchemy.ext.asyncio import AsyncSession


class PostmortemService:
    """Generates postmortem Markdown artifacts, KnowledgeArticles, and ChromaDB index entries."""

    def __init__(
        self,
        *,
        repo: OpsRepository | None = None,
        artifact_service: ArtifactService | None = None,
        indexer: KnowledgeIndexer | None = None,
        vector_search: VectorSearchProtocol | None = None,
    ) -> None:
        self._repo = repo or OpsRepository()
        self._artifacts = artifact_service
        self._indexer = indexer or KnowledgeIndexer()
        self._vector_search = vector_search

    async def generate_postmortem(
        self,
        db: AsyncSession,
        *,
        incident_id: UUID,
        user: AuthenticatedUserData,
        sse_broker: SSEBrokerProtocol,
        audit_logger: AuditLoggerProtocol,
        ip_address: str | None = None,
    ) -> tuple[KnowledgeArticle, UUID, str, str | None]:
        incident = await self._repo.get_incident(db, incident_id)
        if incident is None:
            raise OpsDomainError(
                status_code=404,
                code="INCIDENT_NOT_FOUND",
                message=f"Incident {incident_id} not found.",
            )

        if str(incident.status) not in ("resolved", "closed"):
            raise OpsDomainError(
                status_code=409,
                code="INVALID_STATE_TRANSITION",
                message=(
                    f"Cannot generate postmortem while incident status is '{incident.status}'. "
                    "Incident must be 'resolved' first."
                ),
                details={"current_status": str(incident.status)},
            )

        primary_service_name = "unknown-service"
        if incident.primary_service_id is not None:
            svc = await self._repo.get_service_by_id(db, incident.primary_service_id)
            if svc is not None:
                primary_service_name = svc.name

        top_hypothesis = await self._repo.get_top_hypothesis(db, incident_id)
        evidence_list = await self._repo.list_evidence_for_incident(db, incident_id)
        remediations = await self._repo.list_remediation_actions(db, incident_id)
        verifications = await self._repo.list_verifications(db, incident_id)

        root_cause_summary = (
            f"{top_hypothesis.title}: {top_hypothesis.description}"
            if top_hypothesis is not None
            else (incident.summary or incident.title)
        )

        executed_actions = [r for r in remediations if str(r.status) == "executed"]
        chosen_rem = (
            executed_actions[0]
            if executed_actions
            else (remediations[0] if remediations else None)
        )
        resolution_summary = (
            f"Executed {chosen_rem.action_type} on {primary_service_name}: {chosen_rem.title}. "
            f"{verifications[0].summary if verifications else ''}"
            if chosen_rem is not None
            else "Resolved via operational remediation."
        ).strip()

        prevention_actions = [
            f"Add automated pre-deployment canary & regression guard for {primary_service_name}.",
            f"Retain runbook and alert correlation signature for {incident.correlation_key}.",
        ]
        if chosen_rem is not None and chosen_rem.action_type == "rollback_deployment":
            prevention_actions.append(
                "Enforce connection-pool leak & integration soak test in CI/CD gate."
            )
        elif chosen_rem is not None and chosen_rem.action_type == "block_ip_range":
            prevention_actions.append(
                "Configure proactive WAF credential-stuffing rate-limit thresholds."
            )

        affected_services = [primary_service_name]
        tags = sorted(
            {
                primary_service_name,
                str(incident.severity),
                str(chosen_rem.action_type) if chosen_rem else "postmortem",
                *([incident.scenario_id.lower()] if incident.scenario_id else []),
            }
        )

        evidence_bullets = (
            "\n".join(
                f"- **{e.title}** (`{e.source_type}`, score={float(e.relevance_score):.2f}): {e.excerpt[:200]}"
                for e in evidence_list[:6]
            )
            or "- No structured evidence entries recorded."
        )

        prevention_bullets = "\n".join(f"- {item}" for item in prevention_actions)
        markdown_doc = (
            f"# Postmortem: {incident.incident_key} — {incident.title}\n\n"
            f"## Summary\n"
            f"- **Incident Key:** {incident.incident_key}\n"
            f"- **Severity:** {str(incident.severity).upper()}\n"
            f"- **Primary Service:** {primary_service_name}\n"
            f"- **MTTR:** {incident.mttr_seconds or 0} seconds\n\n"
            f"## Root Cause\n"
            f"{root_cause_summary}\n\n"
            f"## Evidence\n"
            f"{evidence_bullets}\n\n"
            f"## Resolution\n"
            f"{resolution_summary}\n\n"
            f"## Prevention\n"
            f"{prevention_bullets}\n"
        )

        artifacts = (
            self._artifacts if self._artifacts is not None else ArtifactService()
        )
        raw_artifact = await artifacts.store_text(
            db,
            artifact_type="postmortem_md",
            text=markdown_doc,
            content_type="text/markdown",
            metadata={
                "incident_id": str(incident.id),
                "incident_key": incident.incident_key,
            },
        )

        now = datetime.now(timezone.utc)
        article = KnowledgeArticle(
            id=uuid4(),
            incident_id=incident.id,
            title=f"{incident.incident_key}: {incident.title}",
            summary=f"Resolved {str(incident.severity).upper()} incident on {primary_service_name} (MTTR: {incident.mttr_seconds or 0}s).",
            root_cause_summary=root_cause_summary,
            resolution_summary=resolution_summary,
            prevention_actions_json=prevention_actions,
            affected_services_json=affected_services,
            tags_json=tags,
            chroma_doc_ids_json=[],
            raw_artifact_id=raw_artifact.id,
            is_indexed=False,
            created_at=now,
            updated_at=now,
        )
        saved_article = await self._repo.create_knowledge_article(db, article)

        indexed_ok, doc_ids, warning = self._indexer.index_article(
            saved_article,
            markdown_text=markdown_doc,
            primary_service=primary_service_name,
            severity=str(incident.severity),
        )
        if indexed_ok:
            saved_article.chroma_doc_ids_json = doc_ids
            saved_article.is_indexed = True
            saved_article.updated_at = datetime.now(timezone.utc)
            await db.flush()

        if str(incident.status) == "resolved":
            await IncidentStateMachine.transition(
                db,
                incident,
                "closed",
                actor=user.email,
                sse_broker=sse_broker,
                audit_logger=audit_logger,
            )

        await audit_logger.log(
            db,
            actor_type="user",
            actor_id=str(user.id),
            action="postmortem.created",
            resource_type="knowledge_article",
            resource_id=str(saved_article.id),
            incident_id=incident.id,
            details={
                "artifact_id": str(raw_artifact.id),
                "is_indexed": saved_article.is_indexed,
                "chroma_doc_count": len(doc_ids),
                "warning": warning,
            },
            ip_address=ip_address,
        )

        return saved_article, raw_artifact.id, str(incident.status), warning

    async def search_knowledge(
        self,
        db: AsyncSession,
        *,
        query: str,
        service: str | None = None,
        top_k: int = 5,
    ) -> list[KnowledgeSearchResultItem]:
        affected_filter = [service] if service else None
        results: list[KnowledgeSearchResultItem] = []

        if self._vector_search is not None:
            try:
                hits = await self._vector_search.search_knowledge(
                    query=query,
                    affected_services=affected_filter,
                    top_k=top_k,
                )
                for hit in hits:
                    raw_id = hit.get("article_id")
                    if not raw_id:
                        continue
                    article = await self._repo.get_knowledge_article(
                        db, UUID(str(raw_id))
                    )
                    if article is None:
                        continue
                    results.append(
                        KnowledgeSearchResultItem(
                            article_id=article.id,
                            title=article.title,
                            summary=article.summary,
                            root_cause_summary=article.root_cause_summary,
                            resolution_summary=article.resolution_summary,
                            affected_services=list(
                                article.affected_services_json or []
                            ),
                            tags=list(article.tags_json or []),
                            raw_artifact_id=article.raw_artifact_id,
                            similarity_score=float(hit.get("similarity_score", 0.0)),
                            rerank_score=float(
                                hit.get(
                                    "rerank_score", hit.get("similarity_score", 0.0)
                                )
                            ),
                            matched_section=hit.get("section"),
                        )
                    )
                if results:
                    return results[:top_k]
            except Exception:
                pass

        # Deterministic keyword overlap fallback over persisted PostgreSQL knowledge_articles
        articles, _ = await self._repo.list_knowledge_articles(db, limit=100, offset=0)
        q_tokens = {tok.lower() for tok in query.split() if tok.strip()}
        scored: list[tuple[float, KnowledgeArticle]] = []
        for art in articles:
            if service and service not in (art.affected_services_json or []):
                continue
            haystack = (
                f"{art.title} {art.summary} {art.root_cause_summary} "
                f"{art.resolution_summary} {' '.join(art.tags_json or [])}"
            ).lower()
            if not q_tokens:
                score = 0.5
            else:
                hits_count = sum(1 for tok in q_tokens if tok in haystack)
                score = hits_count / max(1, len(q_tokens))
            if score > 0 or not q_tokens:
                scored.append((score, art))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        for score, art in scored[:top_k]:
            results.append(
                KnowledgeSearchResultItem(
                    article_id=art.id,
                    title=art.title,
                    summary=art.summary,
                    root_cause_summary=art.root_cause_summary,
                    resolution_summary=art.resolution_summary,
                    affected_services=list(art.affected_services_json or []),
                    tags=list(art.tags_json or []),
                    raw_artifact_id=art.raw_artifact_id,
                    similarity_score=round(score, 3),
                    rerank_score=round(score, 3),
                    matched_section="summary",
                )
            )
        return results
