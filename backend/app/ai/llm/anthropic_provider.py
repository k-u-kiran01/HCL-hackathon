from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.llm.base import BaseLLMProvider, LLMProviderError, LLMTransientError

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AnthropicLLMProvider(BaseLLMProvider):
    """Anthropic Messages API structured-output provider using tool_use enforcement."""

    provider_name = "anthropic"

    def __init__(
        self,
        model: str = "claude-3-5-sonnet-latest",
        api_key: str = "",
        base_url: str = "https://api.anthropic.com/v1",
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
            raise LLMProviderError("LLM_API_KEY (or ANTHROPIC_API_KEY) is required for Anthropic provider.")

        schema = self.build_strict_schema(response_schema)
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "temperature": temperature,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "tools": [
                {
                    "name": "emit_structured_output",
                    "description": "Emit the final structured output matching the required schema.",
                    "input_schema": schema,
                }
            ],
            "tool_choice": {"type": "tool", "name": "emit_structured_output"},
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    f"{self.base_url}/messages",
                    headers=headers,
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMTransientError(f"Anthropic network/timeout error: {exc}") from exc

        if response.status_code in {429, 500, 502, 503, 504, 529}:
            raise LLMTransientError(f"Anthropic transient HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code >= 400:
            raise LLMProviderError(f"Anthropic HTTP {response.status_code}: {response.text[:300]}")

        body = response.json()
        usage = body.get("usage", {}) or {}
        in_tok = int(usage.get("input_tokens", 0))
        out_tok = int(usage.get("output_tokens", 0))
        self.last_token_usage = {
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
        }

        try:
            tool_input = None
            for block in body.get("content", []):
                if block.get("type") == "tool_use" and block.get("name") == "emit_structured_output":
                    tool_input = block.get("input")
                    break
            if tool_input is None:
                text_blocks = [b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"]
                tool_input = self.extract_json_payload("\n".join(text_blocks))
            return response_schema.model_validate(tool_input)
        except (KeyError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise LLMProviderError(f"Failed to validate Anthropic structured output: {exc}") from exc
