from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from app.schemas.agent import EvidenceReference

logger = logging.getLogger(__name__)


class EvidenceValidator:
    """Anti-hallucination validator ensuring every EvidenceReference cites a real DB ID."""

    @staticmethod
    def validate(
        raw_refs: list[EvidenceReference | dict[str, Any]],
        valid_source_ref_ids: set[str],
    ) -> tuple[list[EvidenceReference], int]:
        """Filter raw references to only those with `source_ref_id` in `valid_source_ref_ids`."""
        validated, rejected_count, _ = EvidenceValidator.validate_with_warnings(
            raw_refs=raw_refs,
            valid_source_ref_ids=valid_source_ref_ids,
        )
        return validated, rejected_count

    @staticmethod
    def validate_with_warnings(
        raw_refs: list[EvidenceReference | dict[str, Any]],
        valid_source_ref_ids: set[str],
        event_artifact_map: dict[str, str | UUID | None] | None = None,
    ) -> tuple[list[EvidenceReference], int, list[str]]:
        """Validate evidence references, enrich missing raw_artifact_id, and log dropped IDs."""
        validated: list[EvidenceReference] = []
        rejected_count = 0
        warnings: list[str] = []
        artifact_lookup = event_artifact_map or {}

        for raw in raw_refs:
            ref = raw if isinstance(raw, EvidenceReference) else EvidenceReference.model_validate(raw)
            ref_id = str(ref.source_ref_id).strip()
            if not ref_id or ref_id not in valid_source_ref_ids:
                rejected_count += 1
                warn_msg = (
                    f"Stripped ungrounded EvidenceReference source_ref_id='{ref_id}' "
                    f"(title='{ref.title[:80]}'): not in incident valid_source_ref_ids."
                )
                logger.warning(warn_msg)
                warnings.append(warn_msg)
                continue

            if ref.raw_artifact_id is None and ref_id in artifact_lookup and artifact_lookup[ref_id]:
                try:
                    raw_art = artifact_lookup[ref_id]
                    ref = ref.model_copy(
                        update={"raw_artifact_id": raw_art if isinstance(raw_art, UUID) else UUID(str(raw_art))}
                    )
                except (ValueError, TypeError):
                    pass

            validated.append(ref)

        return validated, rejected_count, warnings
