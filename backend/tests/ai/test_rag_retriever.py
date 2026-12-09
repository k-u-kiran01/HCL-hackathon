from __future__ import annotations

import pytest

from app.ai.rag.chroma_client import COLLECTION_KNOWLEDGE_ARTICLES, ChromaClientWrapper, ChromaUnavailableError
from app.ai.rag.reranker import HybridReranker, compute_service_overlap_jaccard
from app.ai.rag.retriever import KnowledgeRetriever
from app.repositories.investigation_repo import InMemoryInvestigationStore
from tests.ai.conftest import seed_scn01_knowledge_article


def test_hybrid_reranker_weights() -> None:
    reranker = HybridReranker()
    candidates = [
        {
            "article_id": "art-unrelated",
            "title": "Analytics Worker Disk Full",
            "document": "analytics-worker disk cleanup",
            "affected_services": ["analytics-worker"],
            "tags": "disk",
            "similarity_score": 0.80,
        },
        {
            "article_id": "art-checkout",
            "title": "Checkout DB Pool Exhaustion",
            "document": "checkout-service orders-db connection pool QueuePoolLimitReached rollback",
            "affected_services": ["checkout-service", "orders-db"],
            "tags": "db_pool,rollback",
            "similarity_score": 0.78,
        },
    ]
    ranked = reranker.rerank(
        query="checkout-service orders-db QueuePoolLimitReached",
        query_services=["checkout-service", "orders-db"],
        candidates=candidates,
        top_k=4,
    )
    assert ranked[0]["article_id"] == "art-checkout"
    assert ranked[0]["service_overlap_jaccard"] == 1.0
    assert compute_service_overlap_jaccard(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)


@pytest.mark.asyncio
async def test_rag_retriever_retrieves_scn01_article(ephemeral_retriever: KnowledgeRetriever) -> None:
    store = InMemoryInvestigationStore()
    article_id = seed_scn01_knowledge_article(store, ephemeral_retriever)

    # Also insert an unrelated article
    ephemeral_retriever.chroma_client.upsert_chunks(
        COLLECTION_KNOWLEDGE_ARTICLES,
        ids=["ka:unrelated:chunk:0"],
        documents=["## Root Cause\nDNS TTL expiration on marketing static blog."],
        metadatas=[
            {
                "article_id": "unrelated-art-id",
                "title": "Marketing Blog DNS Outage",
                "affected_services": "marketing-site",
                "primary_service": "marketing-site",
                "severity": "sev3",
                "tags": "dns",
                "section": "root_cause",
            }
        ],
    )

    results, err = await ephemeral_retriever.search_knowledge_with_status(
        query="checkout-service orders-db SQLAlchemyTimeoutError QueuePoolLimitReached",
        affected_services=["checkout-service", "orders-db"],
        top_k=4,
    )
    assert err is None
    assert len(results) >= 1
    assert results[0]["article_id"] == str(article_id)
    assert results[0]["rerank_score"] > 0


@pytest.mark.asyncio
async def test_rag_retriever_graceful_fallback_when_chroma_offline() -> None:
    class _BrokenChromaClient:
        def query_collection(self, *args, **kwargs):
            raise ChromaUnavailableError("Connection refused to chromadb:8001")

    retriever = KnowledgeRetriever(chroma_client=_BrokenChromaClient())  # type: ignore[arg-type]
    results, err = await retriever.search_knowledge_with_status(
        query="checkout db pool",
        affected_services=["checkout-service"],
    )
    assert results == []
    assert err is not None
    assert "ChromaDB unavailable" in err
