"""Tests for HTML widget renderers via MCP data sources."""

import pytest

from mcp_bus.orchestrator import MCPOrchestrator
from widgets.html import (
    render_btc_analysis_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_portfolio_analysis_html,
    render_token_onchain_html,
    render_whale_tracker_html,
)


@pytest.fixture
def mcp_client():
    return MCPOrchestrator()


@pytest.mark.asyncio
async def test_market_mood_render(mcp_client):
    card = await mcp_client.get_market_mood("BTC")
    html = render_market_mood_html(card)
    assert "rx-widget" in html
    assert "BTC" in html
    assert "data-widget" in html


@pytest.mark.asyncio
async def test_whale_tracker_render(mcp_client):
    card = await mcp_client.get_whale_tracker("SOL")
    html = render_whale_tracker_html(card)
    assert "rx-widget" in html
    assert "SOL" in html


@pytest.mark.asyncio
async def test_token_onchain_render(mcp_client):
    card = await mcp_client.get_token_onchain("PEPE")
    html = render_token_onchain_html(card)
    assert "rx-widget" in html
    assert "PEPE" in html


@pytest.mark.asyncio
async def test_narrative_pulse_render(mcp_client):
    card = await mcp_client.get_narrative_pulse("Privacy")
    html = render_narrative_pulse_html(card)
    assert "rx-widget" in html
    assert "Privacy" in html


@pytest.mark.asyncio
async def test_portfolio_analysis_render(mcp_client):
    card = await mcp_client.get_portfolio_analysis("test-user")
    html = render_portfolio_analysis_html(card)
    assert "rx-widget" in html
    assert "PORTFOLIO" in html


@pytest.mark.asyncio
async def test_btc_analysis_render(mcp_client):
    card = await mcp_client.get_btc_analysis()
    html = render_btc_analysis_html(card)
    assert "rx-widget" in html
    assert "BTC" in html
    assert "Base" in html


@pytest.mark.asyncio
async def test_global_feed(mcp_client):
    feed = await mcp_client.get_global_feed()
    assert len(feed) == 3
    types = {item["type"] for item in feed}
    assert "ONCHAIN_EVENT" in types
    assert "NEWS" in types
    assert "SETUP" in types
