"""Tests for V7.0 core flow HTML widgets."""

import pytest

from mcp_bus.orchestrator import MCPOrchestrator
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)
from widgets.html import (
    render_flow_pressure_html,
    render_indicators_html,
    render_levels_html,
    render_quick_stats_html,
    render_setup_card_html,
)


@pytest.fixture
def mcp_client():
    return MCPOrchestrator()


@pytest.mark.asyncio
async def test_quick_stats_render(mcp_client):
    card = await mcp_client.get_quick_stats("BTC")
    html = render_quick_stats_html(card)
    assert "rx-widget" in html
    assert "BTC" in html
    assert "data-widget" in html


@pytest.mark.asyncio
async def test_flow_pressure_render(mcp_client):
    card = await mcp_client.get_flow_pressure("ETH")
    html = render_flow_pressure_html(card)
    assert "rx-widget" in html
    assert "ETH" in html


@pytest.mark.asyncio
async def test_levels_render(mcp_client):
    card = await mcp_client.get_levels("BTC")
    html = render_levels_html(card)
    assert "rx-widget" in html
    assert "BTC" in html


@pytest.mark.asyncio
async def test_indicators_render(mcp_client):
    card = await mcp_client.get_indicators("ETH", "1h")
    html = render_indicators_html(card)
    assert "rx-widget" in html
    assert "ETH" in html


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
    profile = UserProfile(
        user_id="test",
        style=TradingStyle.DAY,
        risk_profile=RiskProfile.BALANCED,
        goals=[UserGoal.OPPORTUNITIES],
        risk_config=RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        analysis_config=AnalysisConfig(
            default_timeframes=["15m", "1h", "4h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical", "onchain", "orderbook", "news"],
        ),
        widget_config=WidgetConfig(),
    )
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
    html = render_setup_card_html(plan, profile)
    assert "rx-widget" in html
    assert "ETH" in html
    assert "3,100" in html
    assert "TP1" in html
    assert "TP2" in html
    assert "TP3" in html
