"""LLM provider factory — creates the right provider from config."""

from __future__ import annotations

import os

from llm.provider import ClaudeProvider, DemoProvider, LLMProvider, QwenProvider
from logging_config import get_logger

logger = get_logger(__name__)


def _is_placeholder_key(key: str) -> bool:
    """Check if an API key looks like a placeholder."""
    return (
        not key
        or len(key) < 20
        or key.startswith("sk-ant-...")
        or key in ("your-key-here", "YOUR_API_KEY")
    )


def is_production_safe_provider_config(
    provider_name: str,
    anthropic_api_key: str = "",
    qwen_base_url: str = "",
) -> bool:
    """Return True when config is safe for production use.

    Production-safe means the configured mode cannot silently degrade to demo.
    """
    provider = (provider_name or "auto").strip().lower()

    if provider == "demo":
        return False
    if provider == "claude":
        return not _is_placeholder_key(anthropic_api_key)
    if provider == "qwen":
        return bool(qwen_base_url.strip())
    return (not _is_placeholder_key(anthropic_api_key)) or bool(qwen_base_url.strip())


def _qwen_reachable(base_url: str, timeout: float = 2.0) -> bool:
    """Quick synchronous check whether the Qwen endpoint is reachable."""
    try:
        import urllib.error
        import urllib.request

        url = base_url.rstrip("/") + "/models"
        req = urllib.request.Request(url, method="GET")
        urllib.request.urlopen(req, timeout=timeout)
        return True
    except Exception:
        return False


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
    strict_production = os.environ.get("APP_ENV", "").strip().lower() in {"prod", "production"}
    strict_production = strict_production or os.environ.get("ENVIRONMENT", "").strip().lower() in {
        "prod",
        "production",
    }
    strict_production = strict_production or os.environ.get("ENV", "").strip().lower() in {
        "prod",
        "production",
    }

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
        if strict_production:
            raise ValueError("Demo provider is not allowed in production")
        return DemoProvider()

    # Auto: try Claude → Qwen → Demo
    if anthropic_api_key and not _is_placeholder_key(anthropic_api_key):
        return ClaudeProvider(api_key=anthropic_api_key, model=claude_model)

    if _is_placeholder_key(anthropic_api_key):
        logger.warning(
            "ANTHROPIC_API_KEY looks like a placeholder — falling back to next available provider"
        )

    if qwen_base_url:
        if _qwen_reachable(qwen_base_url):
            logger.info("Qwen endpoint reachable at %s", qwen_base_url)
            return QwenProvider(
                api_key=qwen_api_key,
                base_url=qwen_base_url,
                model=qwen_model,
            )
        logger.warning(
            "Qwen endpoint at %s is not reachable — falling back to demo mode",
            qwen_base_url,
        )

    if strict_production:
        raise ValueError("Production LLM configuration invalid: no non-demo provider available")

    logger.info("Using DemoProvider (rule-based fallback, no API keys needed)")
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
