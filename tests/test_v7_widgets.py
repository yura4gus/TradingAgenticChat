"""Tests for V7.0 core flow widgets."""

import pytest

from mcp_bus.orchestrator import MCPOrchestrator
from widgets.quick_stats_widget import render_quick_stats
from widgets.flow_pressure_widget import render_flow_pressure
from widgets.levels_widget import render_levels
from widgets.indicators_widget import render_indicators
from widgets.setup_widget import render_setup_card
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan


@pytest.fixture
def mcp_client():
    return MCPOrchestrator()


@pytest.mark.asyncio
async def test_quick_stats_render(mcp_client):
    card = await mcp_client.get_quick_stats("BTC")
    widget = render_quick_stats(card)
    assert "QUICK STATS" in widget
    assert "BTC" in widget
    assert "$68,000" in widget
    assert "#1" in widget


@pytest.mark.asyncio
async def test_flow_pressure_render(mcp_client):
    card = await mcp_client.get_flow_pressure("ETH")
    widget = render_flow_pressure(card)
    assert "FLOW PRESSURE" in widget
    assert "ETH" in widget
    assert "BUY DOMINANT" in widget
    assert "65/100" in widget


@pytest.mark.asyncio
async def test_levels_render(mcp_client):
    card = await mcp_client.get_levels("BTC")
    widget = render_levels(card)
    assert "KEY LEVELS" in widget
    assert "BTC" in widget
    assert "68,000" in widget
    assert "Support" in widget
    assert "Resistance" in widget


@pytest.mark.asyncio
async def test_indicators_render(mcp_client):
    card = await mcp_client.get_indicators("ETH", "1h")
    widget = render_indicators(card)
    assert "INDICATORS" in widget
    assert "ETH" in widget
    assert "RSI(14)" in widget
    assert "MACD" in widget
    assert "BUY" in widget


@pytest.mark.asyncio
async def test_auto_widgets_dashboard(mcp_client):
    dashboard = await mcp_client.get_auto_widgets("BTC")
    assert "QUICK_STATS" in dashboard
    assert "FLOW_PRESSURE" in dashboard
    assert "MARKET_MOOD" in dashboard
    assert "LEVELS" in dashboard
    assert "INDICATORS" in dashboard
    assert "WHALE_ACTIVITY" in dashboard
    assert dashboard["QUICK_STATS"].asset == "BTC"


def test_setup_card_render():
    plan = TradePlan(
        plan_id="test",
        snapshot_id="test-snap",
        asset="ETH",
        side=OrderSide.BUY,
        timeframe="1h",
        allocation_pct=5.0,
        allocation_risk_units=1.0,
        entries=[EntryOrder(price=3100.0, size_pct=100.0)],
        stop_loss=3000.0,
        take_profits=[
            TakeProfitLevel(price=3400.0, close_pct=40.0, label="TP1"),
            TakeProfitLevel(price=3600.0, close_pct=30.0, label="TP2"),
            TakeProfitLevel(price=3800.0, close_pct=30.0, label="TP3"),
        ],
        expected_rr=2.5,
        thesis="Bullish setup on ETH",
        invalidation="Break below $3000",
        cancel_conditions=["Volume drops"],
    )
    widget = render_setup_card(plan)
    assert "SETUP: ETH LONG" in widget
    assert "$3,100.00" in widget
    assert "Stop Loss" in widget
    assert "TP1" in widget
    assert "TP2" in widget
    assert "TP3" in widget
    assert "Thesis" in widget
    assert "Invalidation" in widget
    assert "Ready for execution" in widget
