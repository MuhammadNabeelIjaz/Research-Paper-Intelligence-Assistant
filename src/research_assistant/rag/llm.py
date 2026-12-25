"""Configurable LLM providers (Gemini, Groq, OpenRouter, HuggingFace, and extractive fallback)."""

from __future__ import annotations

import logging
from typing import Protocol

import httpx

from research_assistant.rag.exceptions import LLMProviderError

logger = logging.getLogger(__name__)


class LLMProvider(Protocol):
    """Protocol for text generation backends."""

    @property
    def name(self) -> str:
        """Human-readable provider identifier."""

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a response given system instructions and user context."""


class GeminiLLMProvider:
    """Google Gemini free-tier REST provider."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3.6-flash",
        timeout_seconds: float = 45.0,
    ) -> None:
        if not api_key:
            raise LLMProviderError("LLM_API_KEY is required for Gemini.")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    @property
    def name(self) -> str:
        return f"gemini:{self._model}"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self._model}:generateContent"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.1},
        }
        try:
            response = httpx.post(url, headers={"x-goog-api-key": self._api_key}, json=payload, timeout=self._timeout)
            response.raise_for_status()
            data = response.json()
            candidates = data.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except Exception as exc:
            raise LLMProviderError("Gemini generation request failed.") from exc


class OpenAICompatibleLLMProvider:
    """Provider for OpenAI-compatible free endpoints (Groq, OpenRouter)."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str,
        provider_label: str = "openai-compat",
        timeout_seconds: float = 45.0,
    ) -> None:
        if not api_key:
            raise LLMProviderError(f"LLM_API_KEY is required for {provider_label}.")
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._label = provider_label
        self._timeout = timeout_seconds

    @property
    def name(self) -> str:
        return f"{self._label}:{self._model}"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self._base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {
            "model": self._model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=self._timeout)
            response.raise_for_status()
            data = response.json()
            return str(data["choices"][0]["message"]["content"]).strip()
        except Exception as exc:
            raise LLMProviderError(f"{self._label} generation request failed.") from exc


class HuggingFaceLLMProvider:
    """Hugging Face Inference API provider."""

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-20b",
        timeout_seconds: float = 45.0,
        base_url: str = "https://router.huggingface.co/v1",
    ) -> None:
        if not api_key:
            raise LLMProviderError("LLM_API_KEY is required for Hugging Face.")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._base_url = base_url.rstrip("/")

    @property
    def name(self) -> str:
        return f"huggingface:{self._model}"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        url = f"{self._base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {
            "model": self._model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        try:
            response = httpx.post(url, headers=headers, json=payload, timeout=self._timeout)
            response.raise_for_status()
            data = response.json()
            return str(data["choices"][0]["message"]["content"]).strip()
        except Exception as exc:
            raise LLMProviderError("Hugging Face generation request failed.") from exc


class GroundedExtractiveFallbackProvider:
    """Keyless, deterministic grounded fallback when no external LLM API is configured."""

    @property
    def name(self) -> str:
        return "extractive-fallback"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        # Used when RAGService delegates raw prompt formatting; RAGService also provides
        # dedicated structured extractive synthesis for Q&A, summaries, and comparison.
        return user_prompt.strip()


def create_llm_provider(
    provider: str,
    *,
    api_key: str | None = None,
    model: str | None = None,
    base_url: str | None = None,
) -> LLMProvider:
    """Instantiate an LLMProvider from environment configuration."""
    normalized = provider.strip().lower()
    if normalized == "auto":
        normalized = "gemini" if api_key else "extractive"

    if normalized == "extractive":
        return GroundedExtractiveFallbackProvider()
    if normalized == "gemini":
        return GeminiLLMProvider(api_key=api_key or "", model=model or "gemini-3.6-flash")
    if normalized == "groq":
        return OpenAICompatibleLLMProvider(
            api_key=api_key or "",
            model=model or "openai/gpt-oss-20b",
            base_url=base_url or "https://api.groq.com/openai/v1",
            provider_label="groq",
        )
    if normalized == "openrouter":
        return OpenAICompatibleLLMProvider(
            api_key=api_key or "",
            model=model or "openrouter/free",
            base_url=base_url or "https://openrouter.ai/api/v1",
            provider_label="openrouter",
        )
    if normalized == "huggingface":
        return HuggingFaceLLMProvider(
            api_key=api_key or "",
            model=model or "openai/gpt-oss-20b",
            base_url=base_url or "https://router.huggingface.co/v1",
        )
    raise LLMProviderError(f"Unsupported LLM provider: '{provider}'.")
