"""Route-level tests for chat.command_router.route_command behavior."""

from __future__ import annotations

import asyncio
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

if sys.version_info < (3, 11):
    pytest.skip("app routing tests require Python 3.11+", allow_module_level=True)

from runtime.session.adapter import bind_sid, session, unbind_sid
from models.asset import Asset
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


@pytest.fixture(autouse=True)
def _session_setup():
    """Bind a test sid and clean up after each test."""
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("test-sid")
    bind_sid("test-sid")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("test-sid")


@pytest.fixture()
def sample_profile() -> UserProfile:
    return UserProfile(
        user_id="u-routing",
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
            default_timeframes=["1h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical"],
        ),
        widget_config=WidgetConfig(),
    )


def test_route_unknown_uses_natural_language(sample_profile):
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    with patch("chat.handlers.handle_natural_language", new_callable=AsyncMock) as mock_nl:
        from chat.command_router import route_command

        asyncio.run(route_command("hm maybe later", sample_profile, asset, request_id="test-req"))

        mock_nl.assert_awaited_once()
        call_args = mock_nl.call_args
        assert call_args[0][0] == "hm maybe later"
        assert call_args[0][1] == asset
        assert call_args[0][2] == sample_profile


def test_route_help_intent_renders_catalog(sample_profile):
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    with patch("chat.handlers.handle_natural_language", new_callable=AsyncMock) as mock_nl:
        from chat.command_router import route_command

        asyncio.run(route_command("what can you do", sample_profile, asset, request_id="test-req"))

        # Help intent should NOT fall through to NL handler
        mock_nl.assert_not_awaited()


def test_route_context_cancel_in_setup_flow(sample_profile):
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    session.set("flow_state", {"flow": "setup_flow"})
    session.set(
        "trade_setups",
        {"setup-1": {"status": "active", "executionStatus": "running", "asset": "ETH"}},
    )

    # Mock the storage backend to avoid actual persistence
    import runtime.session.state as ss

    ss._backend = MagicMock()
    ss._backend.save_coin_context = AsyncMock()
    ss._backend.restore_coin_context = AsyncMock(return_value={})

    from chat.command_router import route_command

    asyncio.run(route_command("cancel", sample_profile, asset, request_id="test-req"))

    setups = session.get("trade_setups")
    assert setups["setup-1"]["status"] == "cancelled"
    assert setups["setup-1"]["executionStatus"] == "cancelled"
    assert setups["setup-1"].get("_setup_version", 0) >= 1
