from __future__ import annotations

import logging
from typing import Any

import chromadb

from app.ai._compat import settings as default_settings
from app.ai.rag.embeddings import BaseEmbeddingProvider, ChromaEmbeddingFunctionAdapter, get_embedding_provider

logger = logging.getLogger(__name__)

COLLECTION_KNOWLEDGE_ARTICLES = "incident_knowledge_articles"
COLLECTION_SERVICE_RUNBOOKS = "service_runbooks"
COLLECTION_EVIDENCE_SUMMARIES = "incident_evidence_summaries"

CANONICAL_COLLECTIONS = (
    COLLECTION_KNOWLEDGE_ARTICLES,
    COLLECTION_SERVICE_RUNBOOKS,
    COLLECTION_EVIDENCE_SUMMARIES,
)


class ChromaUnavailableError(RuntimeError):
    """Raised when ChromaDB cannot be reached or queried."""


class ChromaClientWrapper:
    """ChromaDB client wrapper managing canonical cosine-similarity collections."""

    def __init__(
        self,
        *,
        host: str | None = None,
        port: int | None = None,
        persist_dir: str | None = None,
        client: Any | None = None,
        embedding_provider: BaseEmbeddingProvider | None = None,
    ) -> None:
        self.host = host or str(getattr(default_settings, "CHROMA_HOST", "chromadb"))
        self.port = int(port if port is not None else getattr(default_settings, "CHROMA_PORT", 8001))
        self.persist_dir = persist_dir or getattr(default_settings, "CHROMA_PERSIST_DIR", None)
        self._client = client
        self.embedding_provider = embedding_provider or get_embedding_provider()
        self._embed_fn = ChromaEmbeddingFunctionAdapter(self.embedding_provider)

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            if self.persist_dir:
                self._client = chromadb.PersistentClient(path=self.persist_dir)
            else:
                self._client = chromadb.HttpClient(host=self.host, port=self.port)
            return self._client
        except Exception as exc:
            raise ChromaUnavailableError(f"ChromaDB connection failed ({self.host}:{self.port}): {exc}") from exc

    def get_collection(self, name: str) -> Any:
        client = self._get_client()
        try:
            return client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as exc:
            raise ChromaUnavailableError(f"Failed to access ChromaDB collection '{name}': {exc}") from exc

    def upsert_chunks(
        self,
        collection_name: str,
        *,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> int:
        if not ids:
            return 0
        collection = self.get_collection(collection_name)
        embeddings = self.embedding_provider.embed_texts(documents)
        try:
            collection.upsert(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings,
            )
            return len(ids)
        except Exception as exc:
            raise ChromaUnavailableError(f"Failed to upsert into '{collection_name}': {exc}") from exc

    def query_collection(
        self,
        collection_name: str,
        *,
        query_text: str,
        n_results: int = 5,
        where: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        collection = self.get_collection(collection_name)
        query_embedding = self.embedding_provider.embed_query(query_text)
        try:
            count = collection.count()
            if count == 0:
                return {"ids": [[]], "documents": [[]], "metadatas": [[]], "distances": [[]]}
            effective_n = min(max(1, n_results), count)
            kwargs: dict[str, Any] = {
                "query_embeddings": [query_embedding],
                "n_results": effective_n,
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                kwargs["where"] = where
            return collection.query(**kwargs)
        except Exception as exc:
            raise ChromaUnavailableError(f"ChromaDB query failed on '{collection_name}': {exc}") from exc
