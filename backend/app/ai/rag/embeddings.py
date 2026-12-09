from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from typing import Any

from app.ai._compat import settings as default_settings


class BaseEmbeddingProvider(ABC):
    """Abstract 384-dim embedding provider for ChromaDB knowledge retrieval."""

    dimension: int = 384

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of strings into normalized vectors."""

    def embed_query(self, text: str) -> list[float]:
        vectors = self.embed_texts([text])
        return vectors[0] if vectors else [0.0] * self.dimension


class MockEmbeddingProvider(BaseEmbeddingProvider):
    """Deterministic 384-dim normalized token-hash embedding for fast offline CI tests."""

    dimension: int = 384

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * self.dimension
            tokens = re.findall(r"[a-z0-9_.-]+", text.lower())
            if not tokens:
                vec[0] = 1.0
                vectors.append(vec)
                continue
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                for offset in range(0, 16, 4):
                    bucket = int.from_bytes(digest[offset : offset + 4], "big") % self.dimension
                    sign = 1.0 if (digest[(offset + 16) % 32] % 2 == 0) else -1.0
                    vec[bucket] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([round(v / norm, 6) for v in vec])
        return vectors


class SentenceTransformerEmbeddingProvider(BaseEmbeddingProvider):
    """Local sentence-transformers embedding provider (`all-MiniLM-L6-v2`, 384-dim)."""

    dimension: int = 384

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self._model: Any = None

    def _load_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load_model()
        embeddings = model.encode(texts, normalize_embeddings=True)
        return [emb.tolist() for emb in embeddings]


class ChromaEmbeddingFunctionAdapter:
    """Adapter exposing BaseEmbeddingProvider with ChromaDB's EmbeddingFunction interface."""

    def __init__(self, provider: BaseEmbeddingProvider) -> None:
        self.provider = provider

    def __call__(self, input: list[str]) -> list[list[float]]:
        return self.provider.embed_texts(input)

    def name(self) -> str:
        return self.provider.__class__.__name__


def get_embedding_provider(cfg: Any = None) -> BaseEmbeddingProvider:
    """Return MockEmbeddingProvider or SentenceTransformerEmbeddingProvider per settings."""
    active_cfg = cfg or default_settings
    mode = str(getattr(active_cfg, "EMBEDDING_PROVIDER", "sentence_transformers") or "sentence_transformers").strip().lower()
    model_name = str(getattr(active_cfg, "EMBEDDING_MODEL", "all-MiniLM-L6-v2") or "all-MiniLM-L6-v2").strip()
    if mode == "mock":
        return MockEmbeddingProvider()
    try:
        import sentence_transformers  # noqa: F401

        return SentenceTransformerEmbeddingProvider(model_name=model_name)
    except ImportError:
        return MockEmbeddingProvider()
