"""Tests for new widget renderers."""

import pytest

from mcp_bus.orchestrator import MCPOrchestrator
from widgets.btc_analysis_widget import render_btc_analysis
from widgets.market_mood_widget import render_market_mood
from widgets.narrative_pulse_widget import render_narrative_pulse
from widgets.portfolio_analysis_widget import render_portfolio_analysis
from widgets.token_onchain_widget import render_token_onchain
from widgets.whale_tracker_widget import render_whale_tracker


@pytest.fixture
def mcp_client():
    return MCPOrchestrator()


@pytest.mark.asyncio
async def test_market_mood_render(mcp_client):
    card = await mcp_client.get_market_mood("BTC")
    widget = render_market_mood(card)
    assert "MARKET MOOD" in widget
    assert "BTC" in widget
    assert "Cautious" in widget


@pytest.mark.asyncio
async def test_whale_tracker_render(mcp_client):
    card = await mcp_client.get_whale_tracker("SOL")
    widget = render_whale_tracker(card)
    assert "WHALE TRACKER" in widget
    assert "SOL" in widget
    assert "Whales" in widget
    assert "Binance" in widget


@pytest.mark.asyncio
async def test_token_onchain_render(mcp_client):
    card = await mcp_client.get_token_onchain("PEPE")
    widget = render_token_onchain(card)
    assert "ONCHAIN DEEP DIVE" in widget
    assert "PEPE" in widget
    assert "72/100" in widget
    assert "No honeypot" in widget


@pytest.mark.asyncio
async def test_narrative_pulse_render(mcp_client):
    card = await mcp_client.get_narrative_pulse("Privacy")
    widget = render_narrative_pulse(card)
    assert "NARRATIVE PULSE" in widget
    assert "Privacy" in widget
    assert "XMR" in widget
    assert "Leader" in widget


@pytest.mark.asyncio
async def test_portfolio_analysis_render(mcp_client):
    card = await mcp_client.get_portfolio_analysis("test-user")
    widget = render_portfolio_analysis(card)
    assert "PORTFOLIO ANALYSIS" in widget
    assert "$47,230" in widget
    assert "BTC" in widget
    assert "Reduce" in widget


@pytest.mark.asyncio
async def test_btc_analysis_render(mcp_client):
    card = await mcp_client.get_btc_analysis()
    widget = render_btc_analysis(card)
    assert "BTC ANALYSIS" in widget
    assert "45.7" in widget  # RSI
    assert "58" in widget  # Dominance
    assert "Base" in widget
    assert "Bear" in widget
    assert "Bull" in widget


@pytest.mark.asyncio
async def test_global_feed(mcp_client):
    feed = await mcp_client.get_global_feed()
    assert len(feed) == 3
    types = {item["type"] for item in feed}
    assert "ONCHAIN_EVENT" in types
    assert "NEWS" in types
    assert "SETUP" in types
