from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMProviderError(RuntimeError):
    """Non-retryable LLM provider configuration or response validation error."""


class LLMTransientError(LLMProviderError):
    """Retryable transient LLM error (rate limit, timeout, 5xx upstream)."""


class BaseLLMProvider(ABC):
    """Abstract base class for structured-output LLM providers."""

    provider_name: str = "base"

    def __init__(self, model: str, api_key: str = "", timeout_seconds: float = 45.0) -> None:
        self.model = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.last_token_usage: dict[str, int] = {}

    @abstractmethod
    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.1,
    ) -> SchemaT:
        """Generate a response strictly validated against `response_schema`."""

    @staticmethod
    def extract_json_payload(raw_text: str) -> dict[str, Any]:
        """Extract a JSON object from raw model text, handling markdown fences."""
        cleaned = raw_text.strip()
        fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
        if fence_match:
            cleaned = fence_match.group(1).strip()
        else:
            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start != -1 and end != -1 and end > start:
                cleaned = cleaned[start : end + 1]
        return json.loads(cleaned)

    @staticmethod
    def build_strict_schema(response_schema: type[BaseModel]) -> dict[str, Any]:
        """Return JSON schema dictionary for structured-output APIs."""
        return response_schema.model_json_schema()
