"""Tests for HTML widget renderers."""

import pytest

from context.snapshot import ContextSnapshot
from mcp_bus.orchestrator import MCPOrchestrator
from models.position import ExecutionStatus, OrderState, Position, PositionStatus
from models.widgets import CardMeta as DexAlertMeta
from models.widgets import DexAlertCard, NewsCard, OnchainEventCard
from widgets.html import (
    render_btc_analysis_html,
    render_compare_html,
    render_confirm_html,
    render_decision_trace_html,
    render_dex_alert_html,
    render_flow_pressure_html,
    render_idea_card_html,
    render_indicators_html,
    render_levels_html,
    render_market_mood_html,
    render_narrative_pulse_html,
    render_news_html,
    render_onchain_event_html,
    render_orders_status_html,
    render_portfolio_analysis_html,
    render_position_status_html,
    render_profile_update_html,
    render_quick_stats_html,
    render_risk_warning_html,
    render_setup_card_html,
    render_snapshot_html,
    render_token_onchain_html,
    render_trade_receipt_html,
    render_whale_tracker_html,
)
from widgets.html.compare import CompareAsset, CompareData
from widgets.html.confirm import ConfirmData
from widgets.html.decision_trace import DecisionTraceData, TraceSignal
from widgets.html.idea_card import IdeaData
from widgets.html.orders_status import OrderInfo, OrdersStatusData
from widgets.html.risk_warning import RiskWarningData
from widgets.html.trade_receipt import TradeReceiptData


@pytest.fixture
def orchestrator():
    return MCPOrchestrator()


def _assert_widget(html: str, widget_type: str):
    """Check widget HTML has proper structure."""
    assert f'data-widget="{widget_type}"' in html
    assert 'class="rx-widget' in html
    assert "rx-widget__header" in html


async def test_market_mood_html(orchestrator):
    card = await orchestrator.get_market_mood("BTC")
    html = render_market_mood_html(card)
    _assert_widget(html, "MARKET_MOOD")
    assert "rx-sentiment-scale" in html
    assert "MARKET MOOD" in html


async def test_whale_tracker_html(orchestrator):
    card = await orchestrator.get_whale_tracker("SOL")
    html = render_whale_tracker_html(card)
    _assert_widget(html, "WHALE_TRACKER")
    assert "rx-tx" in html
    assert "Supply Distribution" in html


async def test_token_onchain_html(orchestrator):
    card = await orchestrator.get_token_onchain("PEPE")
    html = render_token_onchain_html(card)
    _assert_widget(html, "TOKEN_ONCHAIN")
    assert "Safety Score" in html
    assert "rx-alert" in html


async def test_narrative_pulse_html(orchestrator):
    card = await orchestrator.get_narrative_pulse("Privacy")
    html = render_narrative_pulse_html(card)
    _assert_widget(html, "NARRATIVE_PULSE")
    assert "Catalyst" in html


async def test_portfolio_analysis_html(orchestrator):
    card = await orchestrator.get_portfolio_analysis("user-1")
    html = render_portfolio_analysis_html(card)
    _assert_widget(html, "PORTFOLIO_ANALYSIS")
    assert "Allocation" in html
    assert "Rebalance" in html


async def test_btc_analysis_html(orchestrator):
    card = await orchestrator.get_btc_analysis()
    html = render_btc_analysis_html(card)
    _assert_widget(html, "BTC_ANALYSIS")
    assert "Scenarios" in html
    assert "Key Levels" in html


async def test_quick_stats_html(orchestrator):
    card = await orchestrator.get_quick_stats("BTC")
    html = render_quick_stats_html(card)
    _assert_widget(html, "QUICK_STATS")
    assert "rx-kv-grid" in html


async def test_flow_pressure_html(orchestrator):
    card = await orchestrator.get_flow_pressure("BTC")
    html = render_flow_pressure_html(card)
    _assert_widget(html, "FLOW_PRESSURE")
    assert "rx-split-bar" in html


async def test_levels_html(orchestrator):
    card = await orchestrator.get_levels("BTC")
    html = render_levels_html(card)
    _assert_widget(html, "LEVELS")
    assert "rx-level" in html


async def test_indicators_html(orchestrator):
    card = await orchestrator.get_indicators("BTC")
    html = render_indicators_html(card)
    _assert_widget(html, "INDICATORS")
    assert "rx-dot" in html


async def test_setup_card_html():
    from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan

    plan = TradePlan(
        plan_id="test-plan",
        snapshot_id="snap-1",
        asset="ETH",
        side=OrderSide.BUY,
        timeframe="4h",
        allocation_pct=5.0,
        allocation_risk_units=1.0,
        entries=[EntryOrder(price=3200, size_pct=100)],
        stop_loss=3000,
        expected_rr=3.0,
        take_profits=[TakeProfitLevel(price=3500, close_pct=50, label="TP1")],
        thesis="Breakout above resistance",
        invalidation="Lose $3000",
        cancel_conditions=["Price drops below $2950"],
    )
    html = render_setup_card_html(plan)
    _assert_widget(html, "SETUP")
    assert "Breakout" in html
    assert 'data-action="execute"' in html


async def test_position_status_html():
    pos = Position(
        position_id="pos-1",
        plan_id="plan-1",
        asset="ETH",
        side="buy",
        status=PositionStatus.OPEN,
        entry_avg=3200,
        current_price=3350,
        unrealized_pnl=150,
        unrealized_pnl_pct=4.7,
        orders=[
            OrderState(
                order_id="o1", order_type="entry", price=3200, status=ExecutionStatus.FILLED
            ),
            OrderState(order_id="o2", order_type="stop", price=3000, status=ExecutionStatus.PLACED),
        ],
        risk_warnings=["Position is 4.7% in profit"],
        suggestions=["Consider moving stop to breakeven"],
    )
    html = render_position_status_html(pos)
    _assert_widget(html, "POSITION_STATUS")
    assert "Move Stop" in html


async def test_news_html():
    card = NewsCard(
        headline="Fed holds rates", impact="medium", assets=["BTC", "ETH"], source="Reuters"
    )
    html = render_news_html(card, age="15m ago")
    _assert_widget(html, "NEWS")
    assert "rx-widget--inline" in html


async def test_onchain_event_html():
    card = OnchainEventCard(
        description="$45M moved", amount_usd=45_000_000, context="Same wallets", asset="MULTI"
    )
    html = render_onchain_event_html(card, age="2m ago")
    _assert_widget(html, "ONCHAIN_EVENT")


async def test_trade_receipt_html():
    data = TradeReceiptData(
        asset="ETH",
        side="buy",
        avg_fill_price=3200,
        filled_qty=1.5,
        total_cost_usd=4800,
        stop_loss=3000,
        take_profits=[{"price": 3500, "label": "TP1"}],
        unrealized_pnl=75,
        unrealized_pnl_pct=1.6,
        position_id="pos-1",
        review_conditions=["Check if RSI stays above 50"],
    )
    html = render_trade_receipt_html(data)
    _assert_widget(html, "TRADE_RECEIPT")


async def test_risk_warning_html():
    data = RiskWarningData(
        severity="critical",
        title="Drawdown Alert",
        description="Portfolio is down 8% today",
        trigger="Daily drawdown exceeded 7% threshold",
        suggested_actions=["Reduce position sizes", "Tighten stops"],
        asset="BTC",
        position_id="pos-1",
    )
    html = render_risk_warning_html(data)
    _assert_widget(html, "RISK_WARNING")
    assert "Drawdown Alert" in html


async def test_compare_html():
    data = CompareData(
        asset_a=CompareAsset(
            symbol="ETH",
            price=3250,
            change_24h_pct=1.8,
            trend="uptrend",
            smart_money_flow="+$2.1M",
            risk_score=35,
        ),
        asset_b=CompareAsset(
            symbol="SOL",
            price=142,
            change_24h_pct=5.2,
            trend="bullish",
            smart_money_flow="+$800K",
            risk_score=55,
        ),
        conclusion="ETH is safer; SOL has more upside potential",
        better_for_style={"Swing": "ETH", "Scalp": "SOL"},
    )
    html = render_compare_html(data)
    _assert_widget(html, "COMPARE")
    assert "VS" in html


async def test_decision_trace_html():
    data = DecisionTraceData(
        asset="BTC",
        decision="BUY",
        confidence=78,
        signals=[
            TraceSignal(
                source="technical", indicator="RSI", value="32", weight="high", direction="bullish"
            ),
        ],
        critical_factors=["RSI oversold + whale accumulation"],
        risk_flags=["High volatility environment"],
    )
    html = render_decision_trace_html(data)
    _assert_widget(html, "DECISION_TRACE")
    assert "BUY" in html


async def test_profile_update_html():
    from trading_chat import TradingChatClient, TradingChatConfig

    client = TradingChatClient(TradingChatConfig())
    profile = client.create_profile(style="swing", risk="balanced", goals=["opportunities"])
    html = render_profile_update_html(profile)
    _assert_widget(html, "PROFILE_UPDATE")
    assert "Swing" in html


async def test_orders_status_html():
    data = OrdersStatusData(
        asset="ETH",
        orders=[
            OrderInfo(
                order_id="o1",
                order_type="entry",
                asset="ETH",
                side="buy",
                price=3200,
                filled_pct=0,
                status="pending",
            ),
        ],
        total_pending=1,
        total_filled=0,
        avg_fill_price=0,
    )
    html = render_orders_status_html(data)
    _assert_widget(html, "ORDERS_STATUS")


async def test_idea_card_html():
    data = IdeaData(
        asset="SOL",
        side="buy",
        timeframe="4h",
        entry_price=142,
        stop_loss=135,
        take_profit=160,
        confidence=72,
        thesis="Breakout above $140 resistance",
        risk_reward=2.6,
        tags=["breakout", "momentum"],
    )
    html = render_idea_card_html(data)
    _assert_widget(html, "IDEA_CARD")
    assert "rx-widget--compact" in html


async def test_confirm_html():
    data = ConfirmData(
        asset="ETH",
        side="buy",
        entry_price=3200,
        stop_loss=3000,
        take_profits=[{"price": 3500, "label": "TP1"}],
        allocation_pct=5.0,
        allocation_usd=2400,
        risk_reward=3.0,
        plan_id="plan-1",
    )
    html = render_confirm_html(data)
    _assert_widget(html, "CONFIRM")
    assert 'data-action="execute"' in html
    assert 'data-confirm="true"' in html


async def test_snapshot_html():
    snapshot = ContextSnapshot(
        asset="BTC",
        technical={
            "indicators": {"RSI_14": 55, "MACD": "bullish"},
            "support_levels": [60000, 58000],
            "resistance_levels": [65000],
        },
        onchain={"whale_transactions_24h": 32, "exchange_net_flow": -120.5},
        news=[
            {"title": "BTC ETF inflows surge", "sentiment": "positive"},
            {"title": "Regulatory crackdown fears", "sentiment": "negative"},
        ],
        risk_flags=["RSI approaching overbought territory"],
        portfolio={"available_risk_pct": 8.5, "total_equity_usd": 50000},
    )
    html = render_snapshot_html(snapshot)
    _assert_widget(html, "SNAPSHOT")
    assert "Technical Analysis" in html
    assert "Key Levels" in html
    assert "On-Chain Metrics" in html
    assert "News &amp; Social" in html
    assert "Risk Flags" in html
    assert "Portfolio &amp; Risk" in html
    # Verify support/resistance rendering
    assert "rx-level--support" in html
    assert "rx-level--resistance" in html


async def test_snapshot_html_minimal():
    """Snapshot with no optional data still renders."""
    snapshot = ContextSnapshot(asset="ETH")
    html = render_snapshot_html(snapshot)
    _assert_widget(html, "SNAPSHOT")
    assert "CONTEXT SNAPSHOT" in html


async def test_dex_alert_html():
    card = DexAlertCard(
        description="Large liquidity removal on Uniswap V3 ETH/USDC pool",
        asset="ETH",
        liquidity_change=-2_500_000,
        meta=DexAlertMeta(source_count=3, confidence=82, updated_ago="1m ago"),
    )
    html = render_dex_alert_html(card)
    _assert_widget(html, "DEX_ALERT")
    assert "rx-widget--inline" in html
    assert "Large liquidity removal" in html
    assert "Liquidity Change" in html
    # High severity for >= $1M change
    assert "HIGH" in html


async def test_dex_alert_html_low_severity():
    """DEX alert with small liquidity change should be low severity."""
    card = DexAlertCard(
        description="Minor swap on PancakeSwap",
        asset="BNB",
        liquidity_change=5_000,
        meta=DexAlertMeta(source_count=1, confidence=60, updated_ago="5m ago"),
    )
    html = render_dex_alert_html(card)
    _assert_widget(html, "DEX_ALERT")
    assert "LOW" in html


async def test_include_styles_flag(orchestrator):
    """Verify that include_styles=False omits the <style> block."""
    card = await orchestrator.get_market_mood("BTC")
    with_styles = render_market_mood_html(card, include_styles=True)
    without_styles = render_market_mood_html(card, include_styles=False)
    assert "<style>" in with_styles
    assert "<style>" not in without_styles
    # Both still have the widget structure
    assert 'data-widget="MARKET_MOOD"' in without_styles


async def test_all_dashboard_widgets_html(orchestrator):
    """Render all V7.0 auto-widget HTML and verify structure."""
    widgets = await orchestrator.get_auto_widgets("BTC")
    renderers = {
        "QUICK_STATS": render_quick_stats_html,
        "FLOW_PRESSURE": render_flow_pressure_html,
        "MARKET_MOOD": render_market_mood_html,
        "LEVELS": render_levels_html,
        "INDICATORS": render_indicators_html,
        "WHALE_ACTIVITY": render_whale_tracker_html,
    }
    for widget_type, card in widgets.items():
        renderer = renderers.get(widget_type)
        if renderer:
            html = renderer(card, include_styles=False)
            assert 'class="rx-widget' in html, f"{widget_type} missing rx-widget class"
