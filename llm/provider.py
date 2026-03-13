"""LLM provider interface and implementations.

All LLM providers implement the same LLMProvider protocol,
so agents are model-agnostic.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LLMResponse:
    """Unified response from any LLM provider."""

    text: str
    model: str
    provider: str
    usage: dict[str, int] = field(default_factory=dict)


class LLMProvider(ABC):
    """Abstract LLM provider interface."""

    name: str = "base"
    model_id: str = ""

    @abstractmethod
    async def generate(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        """Generate a completion."""
        ...

    @property
    def is_available(self) -> bool:
        """Check if this provider is configured and ready."""
        return True


class ClaudeProvider(LLMProvider):
    """Anthropic Claude API provider."""

    name = "claude"

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514"):
        self.api_key = api_key
        self.model_id = model
        self._client = None

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def _get_client(self):
        if self._client is None:
            try:
                from anthropic import AsyncAnthropic

                self._client = AsyncAnthropic(api_key=self.api_key)
            except ImportError:
                return None
        return self._client

    async def generate(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        client = self._get_client()
        if not client:
            raise RuntimeError("anthropic package not installed")

        started = time.monotonic()
        try:
            response = await client.messages.create(
                model=self.model_id,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user_message}],
            )
        except Exception as exc:
            exc_name = type(exc).__name__
            if "AuthenticationError" in exc_name or "401" in str(exc):
                raise RuntimeError(
                    "Anthropic API key is invalid or expired. "
                    "Please check your ANTHROPIC_API_KEY in .env and restart."
                ) from exc
            raise

        text = response.content[0].text
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }
        latency_ms = int((time.monotonic() - started) * 1000)

        # Track LLM call in active SourceTracker
        total_tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        try:
            from chat.source_tracker import get_tracker

            tracker = get_tracker()
            if tracker:
                tracker.record_call(
                    "llm_claude",
                    "llm",
                    freshness="AI-generated",
                    tokens=total_tokens,
                )
        except Exception:
            pass

        try:
            from chat.persistence_v2 import persist_llm_transaction
            from runtime.session.adapter import session

            request_state = session.get("request_state") or {}
            request_id = request_state.get("requestId") if isinstance(request_state, dict) else ""
            if request_id:
                total_tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
                await persist_llm_transaction(
                    request_id=request_id,
                    tokens_in=int(usage.get("input_tokens", 0)),
                    tokens_out=int(usage.get("output_tokens", 0)),
                    latency_ms=max(1, latency_ms),
                    cost_usd=round(total_tokens * 0.0000015, 6),
                    model=self.model_id,
                    provider="claude",
                )
        except Exception:
            pass

        return LLMResponse(
            text=text,
            model=self.model_id,
            provider="claude",
            usage=usage,
        )


class QwenProvider(LLMProvider):
    """Qwen via OpenAI-compatible API (vLLM, Ollama, Together, etc.)."""

    name = "qwen"

    def __init__(
        self,
        api_key: str = "not-needed",
        base_url: str = "http://localhost:11434/v1",
        model: str = "qwen3:8b",
    ):
        self.api_key = api_key
        self.base_url = base_url
        self.model_id = model
        self._client = None

    @property
    def is_available(self) -> bool:
        return bool(self.base_url)

    def _get_client(self):
        if self._client is None:
            try:
                import httpx

                self._client = httpx.AsyncClient(
                    base_url=self.base_url,
                    timeout=120.0,
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
            except ImportError:
                return None
        return self._client

    async def close(self) -> None:
        """Close the underlying httpx client to release connections."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        await self.close()

    async def generate(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        client = self._get_client()
        if not client:
            raise RuntimeError("httpx not installed")

        payload = {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_message},
            ],
            "max_tokens": max_tokens,
            "temperature": 0.7,
        }

        started = time.monotonic()
        response = await client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        llm_usage = {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }
        latency_ms = int((time.monotonic() - started) * 1000)

        # Track LLM call in active SourceTracker
        total_tokens = llm_usage["input_tokens"] + llm_usage["output_tokens"]
        try:
            from chat.source_tracker import get_tracker

            tracker = get_tracker()
            if tracker:
                tracker.record_call(
                    "llm_qwen",
                    "llm",
                    freshness="AI-generated",
                    tokens=total_tokens,
                )
        except Exception:
            pass

        try:
            from chat.persistence_v2 import persist_llm_transaction
            from runtime.session.adapter import session

            request_state = session.get("request_state") or {}
            request_id = request_state.get("requestId") if isinstance(request_state, dict) else ""
            if request_id:
                total_tokens = llm_usage["input_tokens"] + llm_usage["output_tokens"]
                await persist_llm_transaction(
                    request_id=request_id,
                    tokens_in=int(llm_usage["input_tokens"]),
                    tokens_out=int(llm_usage["output_tokens"]),
                    latency_ms=max(1, latency_ms),
                    cost_usd=round(total_tokens * 0.0000015, 6),
                    model=self.model_id,
                    provider="qwen",
                )
        except Exception:
            pass

        return LLMResponse(
            text=text,
            model=self.model_id,
            provider="qwen",
            usage=llm_usage,
        )


class DemoProvider(LLMProvider):
    """No-op provider — agents use rule-based fallback plans."""

    name = "demo"
    model_id = "demo-local"

    @property
    def is_available(self) -> bool:
        return True

    async def generate(
        self,
        system: str,
        user_message: str,
        max_tokens: int = 2000,
    ) -> LLMResponse:
        return LLMResponse(
            text="",
            model="demo-local",
            provider="demo",
        )
