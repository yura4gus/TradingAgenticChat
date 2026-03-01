"""LLM provider factory — creates the right provider from config."""

from __future__ import annotations

import logging

from llm.provider import ClaudeProvider, DemoProvider, LLMProvider, QwenProvider

logger = logging.getLogger(__name__)


def create_llm_provider(
    provider_name: str = "auto",
    anthropic_api_key: str = "",
    qwen_api_key: str = "not-needed",
    qwen_base_url: str = "",
    qwen_model: str = "qwen3:8b",
    claude_model: str = "claude-sonnet-4-20250514",
) -> LLMProvider:
    """Create an LLM provider by name.

    Args:
        provider_name: One of "auto", "claude", "qwen", "demo".
            "auto" tries Claude first, then Qwen, then Demo.
        anthropic_api_key: API key for Claude.
        qwen_api_key: API key for Qwen endpoint (often "not-needed" for local).
        qwen_base_url: Base URL for OpenAI-compatible Qwen endpoint.
        qwen_model: Model ID for Qwen (e.g. "qwen3:8b", "qwen2.5:72b").
        claude_model: Model ID for Claude.

    Returns:
        Configured LLMProvider instance.
    """
    if provider_name == "claude":
        if not anthropic_api_key:
            raise ValueError("ANTHROPIC_API_KEY required for Claude provider")
        return ClaudeProvider(api_key=anthropic_api_key, model=claude_model)

    if provider_name == "qwen":
        return QwenProvider(
            api_key=qwen_api_key,
            base_url=qwen_base_url or "http://localhost:11434/v1",
            model=qwen_model,
        )

    if provider_name == "demo":
        return DemoProvider()

    # Auto: try Claude → Qwen → Demo
    if anthropic_api_key:
        if anthropic_api_key.startswith("sk-ant-...") or len(anthropic_api_key) < 20:
            logger.warning(
                "ANTHROPIC_API_KEY looks like a placeholder — "
                "falling back to next available provider"
            )
        else:
            return ClaudeProvider(api_key=anthropic_api_key, model=claude_model)

    if qwen_base_url:
        return QwenProvider(
            api_key=qwen_api_key,
            base_url=qwen_base_url,
            model=qwen_model,
        )

    return DemoProvider()


def get_available_providers(
    anthropic_api_key: str = "",
    qwen_base_url: str = "",
) -> list[str]:
    """List available provider names based on current configuration."""
    providers = ["demo"]  # always available
    if anthropic_api_key:
        providers.append("claude")
    if qwen_base_url:
        providers.append("qwen")
    return providers
