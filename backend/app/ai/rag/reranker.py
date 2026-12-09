from __future__ import annotations

import re
from typing import Any

from rank_bm25 import BM25Okapi


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_.-]+", text.lower())


def compute_service_overlap_jaccard(
    query_services: list[str] | set[str],
    doc_services: list[str] | set[str],
) -> float:
    """Compute Jaccard similarity between query affected services and document services."""
    q_set = {s.strip().lower() for s in query_services if s and s.strip()}
    d_set = {s.strip().lower() for s in doc_services if s and s.strip()}
    if not q_set or not d_set:
        return 0.0
    union = q_set | d_set
    if not union:
        return 0.0
    return len(q_set & d_set) / len(union)


class HybridReranker:
    """Deterministic hybrid reranker combining cosine similarity, service Jaccard, and BM25 overlap."""

    VECTOR_WEIGHT = 0.60
    SERVICE_WEIGHT = 0.25
    KEYWORD_WEIGHT = 0.15

    def rerank(
        self,
        *,
        query: str,
        query_services: list[str],
        candidates: list[dict[str, Any]],
        top_k: int = 4,
    ) -> list[dict[str, Any]]:
        """Score and sort candidates using:
        rerank_score = 0.60 * vector_cosine_similarity + 0.25 * service_overlap_jaccard + 0.15 * keyword_bm25_overlap
        """
        if not candidates:
            return []

        query_tokens = _tokenize(query)
        corpus_tokens = [
            _tokenize(f"{c.get('title', '')} {c.get('document', '')} {c.get('tags', '')}")
            for c in candidates
        ]

        bm25_scores = self._compute_normalized_bm25(query_tokens, corpus_tokens)

        scored: list[dict[str, Any]] = []
        for idx, cand in enumerate(candidates):
            vec_sim = float(max(0.0, min(1.0, cand.get("similarity_score", 0.0))))
            doc_services = cand.get("affected_services") or []
            if isinstance(doc_services, str):
                doc_services = [s.strip() for s in doc_services.split(",") if s.strip()]

            svc_jaccard = compute_service_overlap_jaccard(query_services, doc_services)
            kw_score = bm25_scores[idx]

            rerank_score = (
                self.VECTOR_WEIGHT * vec_sim
                + self.SERVICE_WEIGHT * svc_jaccard
                + self.KEYWORD_WEIGHT * kw_score
            )
            enriched = dict(cand)
            enriched["similarity_score"] = round(vec_sim, 4)
            enriched["service_overlap_jaccard"] = round(svc_jaccard, 4)
            enriched["keyword_bm25_overlap"] = round(kw_score, 4)
            enriched["rerank_score"] = round(rerank_score, 4)
            scored.append(enriched)

        scored.sort(key=lambda item: (item["rerank_score"], item["similarity_score"]), reverse=True)
        return scored[:top_k]

    @staticmethod
    def _compute_normalized_bm25(
        query_tokens: list[str],
        corpus_tokens: list[list[str]],
    ) -> list[float]:
        if not corpus_tokens or not query_tokens:
            return [0.0] * len(corpus_tokens)

        non_empty_corpus = [doc if doc else ["_empty_"] for doc in corpus_tokens]
        bm25 = BM25Okapi(non_empty_corpus)
        raw_scores = [float(s) for s in bm25.get_scores(query_tokens)]
        max_raw = max(raw_scores) if raw_scores else 0.0
        min_raw = min(raw_scores) if raw_scores else 0.0

        # BM25Okapi IDF can be <= 0 on tiny 1-2 doc corpora; fall back to token-recall overlap in that case.
        if max_raw <= 0.0:
            q_set = set(query_tokens)
            overlaps: list[float] = []
            for doc in corpus_tokens:
                d_set = set(doc)
                overlaps.append(len(q_set & d_set) / len(q_set) if q_set else 0.0)
            return overlaps

        span = max_raw - min_raw
        if span <= 1e-9:
            return [1.0 if s > 0 else 0.0 for s in raw_scores]
        return [max(0.0, min(1.0, (s - min_raw) / span)) for s in raw_scores]
