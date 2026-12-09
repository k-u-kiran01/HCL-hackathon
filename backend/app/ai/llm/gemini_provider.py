from __future__ import annotations

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.ai.llm.base import BaseLLMProvider, LLMProviderError, LLMTransientError

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class GeminiLLMProvider(BaseLLMProvider):
    """Google Gemini structured-output provider using google-genai with httpx fallback."""

    provider_name = "gemini"

    def __init__(
        self,
        model: str = "gemini-2.5-flash",
        api_key: str = "",
        timeout_seconds: float = 45.0,
    ) -> None:
        super().__init__(model=model, api_key=api_key, timeout_seconds=timeout_seconds)

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float = 0.1,
    ) -> SchemaT:
        if not self.api_key:
            raise LLMProviderError(
                "LLM_API_KEY (or GEMINI_API_KEY / GOOGLE_API_KEY) is required for Gemini provider."
            )

        try:
            from google import genai
            from google.genai import types

            return await self._generate_with_sdk(
                genai=genai,
                types=types,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                temperature=temperature,
            )
        except ImportError:
            return await self._generate_with_httpx(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                response_schema=response_schema,
                temperature=temperature,
            )

    async def _generate_with_sdk(
        self,
        *,
        genai: object,
        types: object,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float,
    ) -> SchemaT:
        client = genai.Client(api_key=self.api_key)  # type: ignore[attr-defined]
        schema_json = json.dumps(self.build_strict_schema(response_schema), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            f"Return ONLY valid JSON conforming strictly to this JSON Schema:\n{schema_json}"
        )
        config = types.GenerateContentConfig(  # type: ignore[attr-defined]
            system_instruction=augmented_system,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )
        try:
            response = await client.aio.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=config,
            )
        except Exception as exc:
            msg = str(exc)
            if any(code in msg for code in ("429", "500", "502", "503", "504", "RESOURCE_EXHAUSTED", "UNAVAILABLE")):
                raise LLMTransientError(f"Gemini transient SDK error: {msg}") from exc
            raise LLMProviderError(f"Gemini SDK error: {msg}") from exc

        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            in_tok = int(getattr(usage, "prompt_token_count", 0) or 0)
            out_tok = int(getattr(usage, "candidates_token_count", 0) or 0)
            total_tok = int(getattr(usage, "total_token_count", in_tok + out_tok) or (in_tok + out_tok))
            self.last_token_usage = {
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "total_tokens": total_tok,
            }
        else:
            self.last_token_usage = {}

        parsed_obj = getattr(response, "parsed", None)
        if parsed_obj is not None:
            try:
                return response_schema.model_validate(parsed_obj)
            except ValidationError:
                pass

        raw_text = getattr(response, "text", None) or ""
        try:
            payload = self.extract_json_payload(raw_text)
            return response_schema.model_validate(payload)
        except (json.JSONDecodeError, ValidationError, ValueError) as exc:
            raise LLMProviderError(f"Failed to validate Gemini structured output: {exc}") from exc

    async def _generate_with_httpx(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        temperature: float,
    ) -> SchemaT:
        schema_json = json.dumps(self.build_strict_schema(response_schema), indent=2)
        augmented_system = (
            f"{system_prompt}\n\n"
            f"Return ONLY valid JSON conforming strictly to this JSON Schema:\n{schema_json}"
        )
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": augmented_system}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "responseMimeType": "application/json",
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    url,
                    params={"key": self.api_key},
                    json=payload,
                )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            raise LLMTransientError(f"Gemini network/timeout error: {exc}") from exc

        if response.status_code in {429, 500, 502, 503, 504}:
            raise LLMTransientError(f"Gemini transient HTTP {response.status_code}: {response.text[:300]}")
        if response.status_code >= 400:
            raise LLMProviderError(f"Gemini HTTP {response.status_code}: {response.text[:300]}")

        body = response.json()
        usage = body.get("usageMetadata", {}) or {}
        in_tok = int(usage.get("promptTokenCount", 0))
        out_tok = int(usage.get("candidatesTokenCount", 0))
        self.last_token_usage = {
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "total_tokens": int(usage.get("totalTokenCount", in_tok + out_tok)),
        }
        try:
            parts = body["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts)
            parsed = self.extract_json_payload(text)
            return response_schema.model_validate(parsed)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise LLMProviderError(f"Failed to validate Gemini REST output: {exc}") from exc
