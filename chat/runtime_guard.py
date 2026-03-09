"""Runtime configuration validation for safe production startup."""

from __future__ import annotations

import os

from llm.factory import is_production_safe_provider_config


def is_production_env() -> bool:
    value = (
        (os.environ.get("APP_ENV") or os.environ.get("ENVIRONMENT") or os.environ.get("ENV") or "")
        .strip()
        .lower()
    )
    return value in {"prod", "production"}


def validate_runtime_config() -> None:
    """Fail fast when production runtime configuration is unsafe."""
    if not is_production_env():
        return

    missing: list[str] = []
    for key in [
        "CHAINLIT_AUTH_SECRET",
        "DATABASE_URL",
        "REDIS_URL",
        "FINANCIAL_LAYER_URL",
        "CORS_ALLOWED_ORIGINS",
    ]:
        if not os.environ.get(key, "").strip():
            missing.append(key)

    if missing:
        raise RuntimeError(
            "Production startup blocked: missing required env vars: " + ", ".join(missing)
        )

    provider_name = os.environ.get("LLM_PROVIDER", "auto").strip().lower() or "auto"
    if not is_production_safe_provider_config(
        provider_name=provider_name,
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        qwen_base_url=os.environ.get("QWEN_BASE_URL", ""),
    ):
        raise RuntimeError(
            "Production startup blocked: LLM provider configuration"
            " would fall back to demo or is incomplete"
        )
