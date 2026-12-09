from __future__ import annotations

from typing import Any
from uuid import UUID

from langgraph.checkpoint.memory import MemorySaver


def build_thread_id(incident_id: str | UUID, run_number: int) -> str:
    """Canonical LangGraph thread ID per incident & investigation run."""
    return f"inc-{incident_id}-run-{run_number}"


def get_checkpointer() -> Any:
    """Return MemorySaver (default for local hackathon) for LangGraph checkpointing."""
    return MemorySaver()
