from __future__ import annotations

import re
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class KnowledgeChunk:
    chunk_index: int
    section: str
    text: str


_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)


def format_chunk_id(article_id: UUID | str, chunk_index: int) -> str:
    return f"ka:{article_id}:chunk:{chunk_index}"


def _normalize_section_name(heading: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", heading.strip().lower()).strip("_")
    return slug or "overview"


def chunk_markdown(
    markdown_text: str,
    *,
    max_tokens: int = 512,
    overlap_tokens: int = 64,
) -> list[KnowledgeChunk]:
    """Split Markdown by headings first, then apply 512/64 sliding-window token chunks."""
    if not markdown_text or not markdown_text.strip():
        return []

    if overlap_tokens >= max_tokens:
        overlap_tokens = max(0, max_tokens // 4)

    sections: list[tuple[str, str]] = []
    matches = list(_HEADING_RE.finditer(markdown_text))
    if not matches:
        sections.append(("overview", markdown_text.strip()))
    else:
        if matches[0].start() > 0:
            preamble = markdown_text[: matches[0].start()].strip()
            if preamble:
                sections.append(("overview", preamble))
        for idx, match in enumerate(matches):
            sec_name = _normalize_section_name(match.group(1))
            start = match.start()
            end = (
                matches[idx + 1].start()
                if idx + 1 < len(matches)
                else len(markdown_text)
            )
            body = markdown_text[start:end].strip()
            if body:
                sections.append((sec_name, body))

    chunks: list[KnowledgeChunk] = []
    chunk_idx = 0
    step = max(1, max_tokens - overlap_tokens)

    for section_name, section_text in sections:
        tokens = section_text.split()
        if len(tokens) <= max_tokens:
            chunks.append(
                KnowledgeChunk(
                    chunk_index=chunk_idx,
                    section=section_name,
                    text=section_text,
                )
            )
            chunk_idx += 1
            continue

        start = 0
        while start < len(tokens):
            window = tokens[start : start + max_tokens]
            chunks.append(
                KnowledgeChunk(
                    chunk_index=chunk_idx,
                    section=section_name,
                    text=" ".join(window),
                )
            )
            chunk_idx += 1
            if start + max_tokens >= len(tokens):
                break
            start += step

    return chunks
