from __future__ import annotations

from typing import Any

from app.ai._compat import settings as default_settings
from app.ai.llm.anthropic_provider import AnthropicLLMProvider
from app.ai.llm.base import BaseLLMProvider, LLMProviderError
from app.ai.llm.gemini_provider import GeminiLLMProvider
from app.ai.llm.mock_provider import MockLLMProvider
from app.ai.llm.openai_provider import OpenAILLMProvider


def _resolve_api_key(provider_name: str, cfg: Any) -> str:
    primary = str(getattr(cfg, "LLM_API_KEY", "") or "").strip()
    if primary:
        return primary
    fallback_attrs = {
        "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "openai": ("OPENAI_API_KEY",),
        "anthropic": ("ANTHROPIC_API_KEY",),
    }
    for attr in fallback_attrs.get(provider_name, ()):
        val = str(getattr(cfg, attr, "") or "").strip()
        if val:
            return val
    return ""


def get_llm_provider(cfg: Any = None) -> BaseLLMProvider:
    """Factory returning the configured structured-output LLM provider."""
    active_cfg = cfg or default_settings
    provider_name = str(getattr(active_cfg, "LLM_PROVIDER", "mock") or "mock").strip().lower()
    model = str(getattr(active_cfg, "LLM_MODEL", "gemini-2.5-flash") or "gemini-2.5-flash").strip()
    api_key = _resolve_api_key(provider_name, active_cfg)

    if provider_name == "mock":
        return MockLLMProvider(model=model)
    if provider_name == "gemini":
        return GeminiLLMProvider(model=model, api_key=api_key)
    if provider_name == "openai":
        return OpenAILLMProvider(model=model, api_key=api_key)
    if provider_name == "anthropic":
        return AnthropicLLMProvider(model=model, api_key=api_key)

    raise LLMProviderError(f"Unsupported LLM_PROVIDER '{provider_name}'. Expected one of: mock, gemini, openai, anthropic.")
