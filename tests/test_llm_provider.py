"""Tests for multi-model LLM provider abstraction."""

import pytest

from llm.factory import create_llm_provider, get_available_providers
from llm.provider import ClaudeProvider, DemoProvider, LLMResponse, QwenProvider

# ---------------------------------------------------------------------------
# LLMResponse
# ---------------------------------------------------------------------------


def test_llm_response_fields():
    r = LLMResponse(text="hello", model="test-1", provider="demo")
    assert r.text == "hello"
    assert r.model == "test-1"
    assert r.provider == "demo"
    assert r.usage == {}


def test_llm_response_with_usage():
    r = LLMResponse(text="hi", model="m", provider="p", usage={"input_tokens": 10})
    assert r.usage["input_tokens"] == 10


# ---------------------------------------------------------------------------
# DemoProvider
# ---------------------------------------------------------------------------


def test_demo_provider_is_available():
    p = DemoProvider()
    assert p.is_available is True
    assert p.name == "demo"
    assert p.model_id == "demo-local"


@pytest.mark.asyncio
async def test_demo_provider_generate():
    p = DemoProvider()
    r = await p.generate(system="sys", user_message="msg")
    assert r.text == ""
    assert r.provider == "demo"


# ---------------------------------------------------------------------------
# ClaudeProvider
# ---------------------------------------------------------------------------


def test_claude_provider_not_available_without_key():
    p = ClaudeProvider(api_key="")
    assert p.is_available is False


def test_claude_provider_available_with_key():
    p = ClaudeProvider(api_key="sk-test-key")
    assert p.is_available is True
    assert p.name == "claude"
    assert "claude" in p.model_id


def test_claude_provider_custom_model():
    p = ClaudeProvider(api_key="key", model="claude-haiku-4-5-20251001")
    assert p.model_id == "claude-haiku-4-5-20251001"


# ---------------------------------------------------------------------------
# QwenProvider
# ---------------------------------------------------------------------------


def test_qwen_provider_available():
    p = QwenProvider(base_url="http://localhost:11434/v1")
    assert p.is_available is True
    assert p.name == "qwen"


def test_qwen_provider_custom_model():
    p = QwenProvider(model="qwen2.5:72b")
    assert p.model_id == "qwen2.5:72b"


def test_qwen_provider_not_available_without_url():
    p = QwenProvider(base_url="")
    assert p.is_available is False


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------


def test_factory_auto_claude():
    """Auto mode with valid Claude key → ClaudeProvider."""
    p = create_llm_provider(
        provider_name="auto",
        anthropic_api_key="sk-ant-api03-real-key-that-is-long-enough-for-validation",
    )
    assert isinstance(p, ClaudeProvider)


def test_factory_auto_placeholder():
    """Auto mode with placeholder Claude key → falls through to DemoProvider."""
    p = create_llm_provider(provider_name="auto", anthropic_api_key="sk-ant-...")
    assert isinstance(p, DemoProvider)


def test_factory_auto_qwen_unreachable():
    """Auto mode with unreachable Qwen URL → falls through to DemoProvider."""
    p = create_llm_provider(
        provider_name="auto",
        qwen_base_url="http://localhost:19999/v1",
    )
    assert isinstance(p, DemoProvider)


def test_factory_auto_demo():
    """Auto mode with nothing configured → DemoProvider."""
    p = create_llm_provider(provider_name="auto")
    assert isinstance(p, DemoProvider)


def test_factory_explicit_claude():
    p = create_llm_provider(
        provider_name="claude",
        anthropic_api_key="sk-ant-api03-real-key-that-is-long-enough-for-validation",
    )
    assert isinstance(p, ClaudeProvider)


def test_factory_explicit_claude_without_key():
    with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
        create_llm_provider(provider_name="claude")


def test_factory_explicit_qwen():
    p = create_llm_provider(provider_name="qwen")
    assert isinstance(p, QwenProvider)


def test_factory_explicit_demo():
    p = create_llm_provider(provider_name="demo")
    assert isinstance(p, DemoProvider)


# ---------------------------------------------------------------------------
# Available providers
# ---------------------------------------------------------------------------


def test_available_providers_minimal():
    providers = get_available_providers()
    assert "demo" in providers
    assert "claude" not in providers
    assert "qwen" not in providers


def test_available_providers_with_claude():
    providers = get_available_providers(anthropic_api_key="sk-test")
    assert "claude" in providers
    assert "demo" in providers


def test_available_providers_with_qwen():
    providers = get_available_providers(qwen_base_url="http://localhost:11434/v1")
    assert "qwen" in providers
    assert "demo" in providers


def test_available_providers_all():
    providers = get_available_providers(
        anthropic_api_key="sk-test",
        qwen_base_url="http://localhost:11434/v1",
    )
    assert "claude" in providers
    assert "qwen" in providers
    assert "demo" in providers
