"""Route-level tests for app._route_command behavior."""

from __future__ import annotations

import asyncio
import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("app routing tests require Python 3.11+", allow_module_level=True)

from chat.session_adapter import bind_sid, session, unbind_sid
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


def _load_app():
    sys.modules.pop("app", None)
    sys.modules.pop("chat.actions", None)
    sys.modules.pop("chat.setup_manager", None)
    return importlib.import_module("app")


def test_route_unknown_uses_context_hint_not_help(sample_profile):
    app = _load_app()
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    app._send_help_message = AsyncMock()
    app.handle_natural_language = AsyncMock()

    asyncio.run(app._route_command("hm maybe later", sample_profile, asset, request_id="test-req"))

    app.handle_natural_language.assert_awaited_once()
    call_args = app.handle_natural_language.call_args
    assert call_args[0][0] == "hm maybe later"
    assert call_args[0][1] == asset
    assert call_args[0][2] == sample_profile
    app._send_help_message.assert_not_awaited()


def test_route_help_intent_short_circuit(sample_profile):
    app = _load_app()
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    app._send_help_message = AsyncMock()
    app.handle_natural_language = AsyncMock()

    asyncio.run(app._route_command("what can you do", sample_profile, asset, request_id="test-req"))

    app._send_help_message.assert_awaited_once()
    app.handle_natural_language.assert_not_awaited()


def test_route_context_cancel_in_setup_flow(sample_profile):
    app = _load_app()
    asset = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")

    session.set("flow_state", {"flow": "setup_flow"})
    session.set(
        "trade_setups",
        {"setup-1": {"status": "active", "executionStatus": "running", "asset": "ETH"}},
    )

    # Mock the storage backend to avoid actual persistence
    import chat.session_state as ss

    ss._backend = MagicMock()
    ss._backend.save_coin_context = AsyncMock()
    ss._backend.restore_coin_context = AsyncMock(return_value={})

    asyncio.run(app._route_command("cancel", sample_profile, asset, request_id="test-req"))

    setups = session.get("trade_setups")
    assert setups["setup-1"]["status"] == "cancelled"
    assert setups["setup-1"]["executionStatus"] == "cancelled"
    assert setups["setup-1"].get("_setup_version", 0) >= 1
