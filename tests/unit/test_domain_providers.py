"""Tests for Phase 2 domain providers (technical, onchain, sentiment, composite).

These tests exercise the demo fallback path (no MCP servers, no LLM)
to validate that each provider produces valid typed card objects.
"""

from __future__ import annotations

import asyncio

from mcp_bus.orchestrator import MCPOrchestrator


def _mcp() -> MCPOrchestrator:
    """Create orchestrator with no real servers (all demo fallback)."""
    return MCPOrchestrator()


# ---------------------------------------------------------------------------
# Technical provider
# ---------------------------------------------------------------------------


class TestTechnicalProvider:
    def test_get_levels_demo_btc(self):
        m = _mcp()
        card = asyncio.run(m.get_levels("BTC"))
        assert card.asset == "BTC"
        assert card.current_price > 0
        assert len(card.levels) > 0
        assert card.meta.data_source in ("demo", "binance", "mcp", "llm")

    def test_get_levels_demo_unknown_asset(self):
        m = _mcp()
        card = asyncio.run(m.get_levels("XYZ"))
        assert card.asset == "XYZ"
        assert len(card.levels) >= 2

    def test_get_indicators_demo_eth(self):
        m = _mcp()
        card = asyncio.run(m.get_indicators("ETH"))
        assert card.asset == "ETH"
        assert card.overall_signal in ("buy", "sell", "neutral", "strong_buy", "strong_sell")
        assert len(card.indicators) > 0

    def test_get_indicators_demo_unknown_asset(self):
        m = _mcp()
        card = asyncio.run(m.get_indicators("DOGE"))
        assert card.overall_signal == "neutral"


# ---------------------------------------------------------------------------
# Onchain provider
# ---------------------------------------------------------------------------


class TestOnchainProvider:
    def test_get_quick_stats_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_quick_stats("BTC"))
        assert card.asset == "BTC"
        # demo/live — price can be 0 in pure demo mode
        assert hasattr(card, "price")

    def test_get_flow_pressure_demo_sol(self):
        m = _mcp()
        card = asyncio.run(m.get_flow_pressure("SOL"))
        assert card.asset == "SOL"
        assert card.overall_bias in ("bullish", "bearish", "neutral")
        assert len(card.flows) > 0

    def test_get_whale_tracker_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_whale_tracker("ETH"))
        assert card.asset == "ETH"
        assert len(card.notable_txs) > 0

    def test_get_token_onchain_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_token_onchain("PEPE"))
        assert card.asset == "PEPE"
        assert card.safety_score > 0


# ---------------------------------------------------------------------------
# Sentiment provider
# ---------------------------------------------------------------------------


class TestSentimentProvider:
    def test_get_market_mood_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_market_mood("BTC"))
        assert card.asset == "BTC"
        assert 0 <= card.mood.score <= 100

    def test_get_narrative_pulse_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_narrative_pulse())
        assert card.narrative == "Market"
        assert len(card.sector_movers) > 0


# ---------------------------------------------------------------------------
# Composite provider
# ---------------------------------------------------------------------------


class TestCompositeProvider:
    def test_get_btc_analysis_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_btc_analysis("BTC"))
        assert card.asset == "BTC"
        assert len(card.scenarios) > 0

    def test_get_btc_analysis_unknown_asset(self):
        m = _mcp()
        card = asyncio.run(m.get_btc_analysis("UNKNOWN"))
        assert card.asset == "UNKNOWN"
        assert card.current_price > 0

    def test_get_portfolio_analysis_demo(self):
        m = _mcp()
        card = asyncio.run(m.get_portfolio_analysis("user-1"))
        assert card.total_value_usd > 0
        assert len(card.holdings) > 0


# ---------------------------------------------------------------------------
# Orchestrator facade integrity
# ---------------------------------------------------------------------------


class TestOrchestratorFacade:
    def test_has_llm_research_false_by_default(self):
        m = _mcp()
        assert m.has_llm_research is False

    def test_generate_followup_returns_empty_without_llm(self):
        m = _mcp()
        result = asyncio.run(m.generate_followup("test?", "BTC"))
        assert result == ""

    def test_generate_summary_returns_empty_without_llm(self):
        m = _mcp()
        result = asyncio.run(m.generate_summary("LEVELS", "BTC", {}))
        assert result == ""
