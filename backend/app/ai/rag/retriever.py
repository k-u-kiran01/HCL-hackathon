from __future__ import annotations

import logging
from typing import Any

from app.ai.rag.chroma_client import (
    COLLECTION_EVIDENCE_SUMMARIES,
    COLLECTION_KNOWLEDGE_ARTICLES,
    COLLECTION_SERVICE_RUNBOOKS,
    ChromaClientWrapper,
    ChromaUnavailableError,
)
from app.ai.rag.reranker import HybridReranker

logger = logging.getLogger(__name__)


class KnowledgeRetriever:
    """Implements VectorSearchProtocol with metadata pre-filtering and hybrid reranking."""

    def __init__(
        self,
        chroma_client: ChromaClientWrapper | None = None,
        reranker: HybridReranker | None = None,
    ) -> None:
        self.chroma_client = chroma_client or ChromaClientWrapper()
        self.reranker = reranker or HybridReranker()

    async def search_knowledge(
        self,
        query: str,
        affected_services: list[str] | None = None,
        top_k: int = 4,
    ) -> list[dict[str, Any]]:
        results, _ = await self.search_knowledge_with_status(
            query=query,
            affected_services=affected_services,
            top_k=top_k,
        )
        return results

    async def search_knowledge_with_status(
        self,
        *,
        query: str,
        affected_services: list[str] | None = None,
        top_k: int = 4,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Search ChromaDB collections, deduplicate by article_id, and return top_k reranked articles.

        Returns (results, warning_or_error_message). Never crashes on ChromaDB outages.
        """
        services = [s.strip() for s in (affected_services or []) if s and s.strip()]
        candidates_by_article: dict[str, dict[str, Any]] = {}

        try:
            collections = (
                COLLECTION_KNOWLEDGE_ARTICLES,
                COLLECTION_SERVICE_RUNBOOKS,
                COLLECTION_EVIDENCE_SUMMARIES,
            )
            for col_name in collections:
                # (a) Metadata pre-filtered query when affected_services are known
                if services:
                    try:
                        filtered = self.chroma_client.query_collection(
                            col_name,
                            query_text=query,
                            n_results=5,
                            where={"primary_service": {"$in": services}},
                        )
                        self._merge_query_results(filtered, candidates_by_article, col_name)
                    except ChromaUnavailableError:
                        # Some Chroma metadata filters fail if field is missing on a collection; continue with unfiltered
                        pass

                # (b) Unfiltered semantic query
                unfiltered = self.chroma_client.query_collection(
                    col_name,
                    query_text=query,
                    n_results=5,
                    where=None,
                )
                self._merge_query_results(unfiltered, candidates_by_article, col_name)
        except ChromaUnavailableError as exc:
            logger.warning("ChromaDB unavailable during knowledge retrieval: %s", exc)
            return [], f"ChromaDB unavailable: {exc}"
        except Exception as exc:
            logger.warning("Unexpected RAG retrieval error: %s", exc)
            return [], f"Knowledge retrieval degraded: {exc}"

        reranked = self.reranker.rerank(
            query=query,
            query_services=services,
            candidates=list(candidates_by_article.values()),
            top_k=top_k,
        )
        return reranked, None

    @staticmethod
    def _merge_query_results(
        raw_results: dict[str, Any],
        acc: dict[str, dict[str, Any]],
        collection_name: str,
    ) -> None:
        ids_batch = raw_results.get("ids") or [[]]
        docs_batch = raw_results.get("documents") or [[]]
        metas_batch = raw_results.get("metadatas") or [[]]
        dists_batch = raw_results.get("distances") or [[]]

        ids = ids_batch[0] if ids_batch else []
        docs = docs_batch[0] if docs_batch else []
        metas = metas_batch[0] if metas_batch else []
        dists = dists_batch[0] if dists_batch else []

        for idx, doc_id in enumerate(ids):
            meta = dict(metas[idx] or {}) if idx < len(metas) else {}
            document = str(docs[idx] or "") if idx < len(docs) else ""
            distance = float(dists[idx]) if idx < len(dists) and dists[idx] is not None else 1.0
            similarity = max(0.0, min(1.0, 1.0 - distance))

            article_id = str(meta.get("article_id") or doc_id)
            raw_artifact_id = meta.get("raw_artifact_id") or None
            if raw_artifact_id == "":
                raw_artifact_id = None

            raw_services = meta.get("affected_services", "")
            if isinstance(raw_services, str):
                affected_list = [s.strip() for s in raw_services.split(",") if s.strip()]
            elif isinstance(raw_services, list):
                affected_list = [str(s).strip() for s in raw_services if str(s).strip()]
            else:
                affected_list = []

            if meta.get("primary_service") and str(meta["primary_service"]) not in affected_list:
                affected_list.insert(0, str(meta["primary_service"]))

            candidate = {
                "article_id": article_id,
                "chunk_id": doc_id,
                "collection": collection_name,
                "raw_artifact_id": raw_artifact_id,
                "title": str(meta.get("title") or f"Knowledge Article {article_id[:8]}"),
                "root_cause_summary": str(meta.get("root_cause_summary") or document[:300]),
                "resolution_summary": str(meta.get("resolution_summary") or document[:400]),
                "affected_services": affected_list,
                "primary_service": str(meta.get("primary_service") or ""),
                "severity": str(meta.get("severity") or ""),
                "tags": str(meta.get("tags") or ""),
                "section": str(meta.get("section") or ""),
                "document": document,
                "similarity_score": similarity,
                "metadata": meta,
            }

            existing = acc.get(article_id)
            if existing is None or candidate["similarity_score"] > existing["similarity_score"]:
                acc[article_id] = candidate
