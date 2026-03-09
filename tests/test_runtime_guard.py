from __future__ import annotations

import pytest

from chat.runtime_guard import validate_runtime_config


def test_validate_runtime_config_noop_outside_production(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    validate_runtime_config()


def test_validate_runtime_config_fails_for_missing_prod_env(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    for key in [
        "CHAINLIT_AUTH_SECRET",
        "DATABASE_URL",
        "REDIS_URL",
        "FINANCIAL_LAYER_URL",
        "CORS_ALLOWED_ORIGINS",
    ]:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(RuntimeError, match="missing required env vars"):
        validate_runtime_config()


def test_validate_runtime_config_fails_for_demo_fallback_in_prod(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CHAINLIT_AUTH_SECRET", "secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://db")
    monkeypatch.setenv("REDIS_URL", "redis://cache")
    monkeypatch.setenv("FINANCIAL_LAYER_URL", "https://execution")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.ratex.ai")
    monkeypatch.setenv("LLM_PROVIDER", "demo")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("QWEN_BASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="LLM provider configuration"):
        validate_runtime_config()


def test_validate_runtime_config_passes_for_safe_prod_config(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CHAINLIT_AUTH_SECRET", "secret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://db")
    monkeypatch.setenv("REDIS_URL", "redis://cache")
    monkeypatch.setenv("FINANCIAL_LAYER_URL", "https://execution")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://app.ratex.ai")
    monkeypatch.setenv("LLM_PROVIDER", "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-valid-key-for-production")

    validate_runtime_config()
