"""Tests for LLM research provider and MCP integration."""

import pytest

from llm.provider import DemoProvider, LLMResponse
from llm.research import (
    WIDGET_SCHEMAS,
    LLMResearchProvider,
    _parse_json,
)


# ---------------------------------------------------------------------------
# _parse_json
# ---------------------------------------------------------------------------


def test_parse_json_plain():
    assert _parse_json('{"a": 1}') == {"a": 1}


def test_parse_json_with_fences():
    assert _parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_json_with_generic_fences():
    assert _parse_json('```\n{"b": 2}\n```') == {"b": 2}


def test_parse_json_invalid():
    assert _parse_json("not json") is None


def test_parse_json_non_dict():
    assert _parse_json("[1, 2, 3]") is None


def test_parse_json_empty():
    assert _parse_json("") is None


# ---------------------------------------------------------------------------
# WIDGET_SCHEMAS
# ---------------------------------------------------------------------------


def test_widget_schemas_has_all_types():
    expected = {
        "MARKET_MOOD", "WHALE_TRACKER", "QUICK_STATS", "FLOW_PRESSURE",
        "LEVELS", "INDICATORS", "TOKEN_ONCHAIN", "NARRATIVE_PULSE",
        "BTC_ANALYSIS", "IDEA_CARD", "COMPARE", "RISK_WARNING",
        "DECISION_TRACE", "ORDERS_STATUS", "PORTFOLIO_ANALYSIS",
    }
    assert expected == set(WIDGET_SCHEMAS.keys())


def test_widget_schemas_are_strings():
    for key, schema in WIDGET_SCHEMAS.items():
        assert isinstance(schema, str), f"{key} schema is not a string"
        assert len(schema) > 20, f"{key} schema is too short"


# ---------------------------------------------------------------------------
# LLMResearchProvider
# ---------------------------------------------------------------------------


class _FakeLLM:
    name = "fake"
    model_id = "fake-1"

    def __init__(self, response_text=""):
        self._text = response_text

    @property
    def is_available(self):
        return True

    async def generate(self, system, user_message, max_tokens=2000):
        return LLMResponse(text=self._text, model="fake-1", provider="fake")


def test_research_provider_not_available_with_demo():
    provider = LLMResearchProvider(DemoProvider())
    assert provider.is_available is False


def test_research_provider_available_with_real_llm():
    provider = LLMResearchProvider(_FakeLLM())
    assert provider.is_available is True


@pytest.mark.asyncio
async def test_generate_widget_data_valid():
    llm = _FakeLLM(response_text='{"asset": "BTC", "price": 68000}')
    provider = LLMResearchProvider(llm)
    result = await provider.generate_widget_data("QUICK_STATS", "BTC", "schema")
    assert result == {"asset": "BTC", "price": 68000}


@pytest.mark.asyncio
async def test_generate_widget_data_invalid_json():
    llm = _FakeLLM(response_text="not json at all")
    provider = LLMResearchProvider(llm)
    result = await provider.generate_widget_data("QUICK_STATS", "BTC", "schema")
    assert result is None


@pytest.mark.asyncio
async def test_generate_widget_data_with_fences():
    llm = _FakeLLM(response_text='```json\n{"asset": "ETH"}\n```')
    provider = LLMResearchProvider(llm)
    result = await provider.generate_widget_data("QUICK_STATS", "ETH", "schema")
    assert result == {"asset": "ETH"}


@pytest.mark.asyncio
async def test_generate_followup():
    llm = _FakeLLM(response_text="BTC looks bullish here.")
    provider = LLMResearchProvider(llm)
    result = await provider.generate_followup("Is this bullish?", "BTC")
    assert "bullish" in result


@pytest.mark.asyncio
async def test_generate_followup_with_context():
    llm = _FakeLLM(response_text="Based on the dashboard, RSI is recovering.")
    provider = LLMResearchProvider(llm)
    result = await provider.generate_followup(
        "Explain the RSI", "ETH", widget_context="RSI: 42"
    )
    assert result


@pytest.mark.asyncio
async def test_generate_summary():
    llm = _FakeLLM(response_text="ETH showing strength with whale accumulation.")
    provider = LLMResearchProvider(llm)
    result = await provider.generate_summary(
        "WHALE_TRACKER", "ETH", {"net_flow": 4200000}
    )
    assert result


@pytest.mark.asyncio
async def test_generate_widget_data_exception_returns_none():
    class _BrokenLLM(_FakeLLM):
        async def generate(self, system, user_message, max_tokens=2000):
            raise RuntimeError("API down")

    provider = LLMResearchProvider(_BrokenLLM())
    result = await provider.generate_widget_data("QUICK_STATS", "BTC", "schema")
    assert result is None


@pytest.mark.asyncio
async def test_generate_followup_exception_returns_empty():
    class _BrokenLLM(_FakeLLM):
        async def generate(self, system, user_message, max_tokens=2000):
            raise RuntimeError("API down")

    provider = LLMResearchProvider(_BrokenLLM())
    result = await provider.generate_followup("question", "BTC")
    assert result == ""


@pytest.mark.asyncio
async def test_generate_summary_exception_returns_empty():
    class _BrokenLLM(_FakeLLM):
        async def generate(self, system, user_message, max_tokens=2000):
            raise RuntimeError("API down")

    provider = LLMResearchProvider(_BrokenLLM())
    result = await provider.generate_summary("QUICK_STATS", "BTC", {})
    assert result == ""


# ---------------------------------------------------------------------------
# MCPOrchestrator LLM research integration
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_orchestrator_has_llm_research_false_by_default():
    from mcp_bus.orchestrator import MCPOrchestrator

    orc = MCPOrchestrator()
    assert orc.has_llm_research is False


@pytest.mark.asyncio
async def test_mcp_orchestrator_attach_llm_research():
    from mcp_bus.orchestrator import MCPOrchestrator

    orc = MCPOrchestrator()
    fake_llm = _FakeLLM()
    provider = LLMResearchProvider(fake_llm)
    orc.attach_llm_research(provider)
    assert orc.has_llm_research is True


@pytest.mark.asyncio
async def test_mcp_orchestrator_generate_followup():
    from mcp_bus.orchestrator import MCPOrchestrator

    orc = MCPOrchestrator()
    # Without LLM research
    result = await orc.generate_followup("test", "BTC")
    assert result == ""

    # With LLM research
    fake_llm = _FakeLLM(response_text="  Great question about BTC.  ")
    orc.attach_llm_research(LLMResearchProvider(fake_llm))
    result = await orc.generate_followup("test", "BTC")
    assert "BTC" in result


@pytest.mark.asyncio
async def test_mcp_orchestrator_generate_summary():
    from mcp_bus.orchestrator import MCPOrchestrator

    orc = MCPOrchestrator()
    # Without LLM research
    result = await orc.generate_summary("QUICK_STATS", "BTC", {})
    assert result == ""

    # With LLM research
    fake_llm = _FakeLLM(response_text="BTC is consolidating near resistance.")
    orc.attach_llm_research(LLMResearchProvider(fake_llm))
    result = await orc.generate_summary("QUICK_STATS", "BTC", {})
    assert "BTC" in result


@pytest.mark.asyncio
async def test_mcp_try_llm_widget_returns_none_without_provider():
    from mcp_bus.orchestrator import MCPOrchestrator
    from models.widgets import QuickStatsCard

    orc = MCPOrchestrator()
    result = await orc._try_llm_widget("QUICK_STATS", "BTC", QuickStatsCard)
    assert result is None


@pytest.mark.asyncio
async def test_mcp_try_llm_widget_returns_card_on_valid_json():
    from mcp_bus.orchestrator import MCPOrchestrator
    from models.widgets import QuickStatsCard

    valid_json = (
        '{"asset": "BTC", "price": 68000, "change_24h_pct": 2.4, '
        '"volume_24h": 32500000000, "market_cap": 1340000000000, '
        '"ath": 73750, "ath_change_pct": -7.8, "rank": 1, '
        '"circulating_supply": 19600000, "fdv": 1428000000000}'
    )
    orc = MCPOrchestrator()
    orc.attach_llm_research(LLMResearchProvider(_FakeLLM(response_text=valid_json)))
    result = await orc._try_llm_widget("QUICK_STATS", "BTC", QuickStatsCard)
    assert result is not None
    assert result.asset == "BTC"
    assert result.price == 68000


@pytest.mark.asyncio
async def test_mcp_try_llm_widget_unknown_widget_type():
    from mcp_bus.orchestrator import MCPOrchestrator
    from models.widgets import QuickStatsCard

    orc = MCPOrchestrator()
    orc.attach_llm_research(LLMResearchProvider(_FakeLLM()))
    result = await orc._try_llm_widget("UNKNOWN_TYPE", "BTC", QuickStatsCard)
    assert result is None
