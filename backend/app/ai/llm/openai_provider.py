from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.llm.base import BaseLLMProvider, LLMProviderError, LLMTransientError

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class OpenAILLMProvider(BaseLLMProvider):
    """OpenAI Chat Completions structured-output provider over httpx."""

    provider_name = "openai"

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
        timeout_seconds: float = 45.0,
    ) -> None:
        super().__init__(model=model, api_key=api_key, timeout_seconds=timeout_seconds)
        self.base_url = base_url.rstrip("/")

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.1,
    ) -> SchemaT:
        if not self.api_key:
            raise LLMProviderError("LLM_API_KEY (or OPENAI_API_KEY) is required for OpenAI provider.")

        schema_json = json.dumps(self.build_strict_schema(response_schema), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            f"Return ONLY valid JSON conforming strictly to this JSON Schema:\n{schema_json}"
        )

        payload = {
            "model": self.model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": augmented_system},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMTransientError(f"OpenAI network/timeout error: {exc}") from exc

        if response.status_code in {429, 500, 502, 503, 504}:
            raise LLMTransientError(f"OpenAI transient HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code >= 400:
            raise LLMProviderError(f"OpenAI HTTP {response.status_code}: {response.text[:300]}")

        body = response.json()
        usage = body.get("usage", {}) or {}
        self.last_token_usage = {
            "input_tokens": int(usage.get("prompt_tokens", 0)),
            "output_tokens": int(usage.get("completion_tokens", 0)),
            "total_tokens": int(usage.get("total_tokens", 0)),
        }

        try:
            content = body["choices"][0]["message"]["content"]
            parsed = self.extract_json_payload(content)
            return response_schema.model_validate(parsed)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise LLMProviderError(f"Failed to validate OpenAI structured output: {exc}") from exc
