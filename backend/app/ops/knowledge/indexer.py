from __future__ import annotations

import hashlib
import math
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from app.db.models import KnowledgeArticle
from app.ops.knowledge.chunker import KnowledgeChunk, chunk_markdown, format_chunk_id

COLLECTION_NAME = "incident_knowledge_articles"
EMBEDDING_DIM = 384


def _mock_embed_texts(texts: list[str]) -> list[list[float]]:
    """Deterministic 384-dim unit vector generator matching Agent 2 mock embedding contract."""
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * EMBEDDING_DIM
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:2], "big") % EMBEDDING_DIM
            sign = 1.0 if (digest[2] % 2 == 0) else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


class KnowledgeIndexer:
    """Indexes KnowledgeArticles into ChromaDB collection `incident_knowledge_articles`."""

    def __init__(
        self,
        *,
        collection: Any | None = None,
        embed_fn: Any | None = None,
    ) -> None:
        self._collection = collection
        self._embed_fn = embed_fn
        self._st_model: Any | None = None

    def _embed(self, texts: list[str]) -> list[list[float]]:
        if self._embed_fn is not None:
            return self._embed_fn(texts)

        provider = str(getattr(settings, "EMBEDDING_PROVIDER", "mock")).lower()
        if provider == "mock":
            return _mock_embed_texts(texts)

        from sentence_transformers import SentenceTransformer

        if self._st_model is None:
            model_name = getattr(settings, "EMBEDDING_MODEL", "all-MiniLM-L6-v2")
            self._st_model = SentenceTransformer(model_name)
        encoded = self._st_model.encode(texts, normalize_embeddings=True)
        return [list(map(float, row)) for row in encoded]

    def _get_collection(self) -> Any:
        if self._collection is not None:
            return self._collection
        import chromadb

        client = chromadb.HttpClient(
            host=getattr(settings, "CHROMA_HOST", "chromadb"),
            port=int(getattr(settings, "CHROMA_PORT", 8001)),
        )
        return client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    def index_article(
        self,
        article: KnowledgeArticle,
        *,
        markdown_text: str,
        primary_service: str,
        severity: str,
    ) -> tuple[bool, list[str], str | None]:
        """Chunk and upsert article into ChromaDB. Never raises on Chroma outage."""
        chunks: list[KnowledgeChunk] = chunk_markdown(markdown_text)
        if not chunks:
            chunks = [
                KnowledgeChunk(
                    chunk_index=0,
                    section="summary",
                    text=f"{article.title}\n\n{article.summary}\n\n{article.root_cause_summary}\n\n{article.resolution_summary}",
                )
            ]

        ids = [format_chunk_id(article.id, chunk.chunk_index) for chunk in chunks]
        documents = [chunk.text for chunk in chunks]
        created_epoch = int(
            (
                article.created_at.replace(tzinfo=timezone.utc)
                if article.created_at and article.created_at.tzinfo is None
                else (article.created_at or datetime.now(timezone.utc))
            ).timestamp()
        )
        affected = list(article.affected_services_json or [])
        tags = list(article.tags_json or [])
        metadatas = [
            {
                "article_id": str(article.id),
                "incident_id": str(article.incident_id) if article.incident_id else "",
                "raw_artifact_id": str(article.raw_artifact_id)
                if article.raw_artifact_id
                else "",
                "affected_services": ",".join(affected),
                "primary_service": primary_service,
                "severity": severity,
                "tags": ",".join(tags),
                "section": chunk.section,
                "created_at_epoch": created_epoch,
            }
            for chunk in chunks
        ]

        try:
            embeddings = self._embed(documents)
            collection = self._get_collection()
            collection.upsert(
                ids=ids,
                documents=documents,
                embeddings=embeddings,
                metadatas=metadatas,
            )
            return True, ids, None
        except Exception as exc:
            return False, [], f"ChromaDB indexing unavailable: {exc}"
