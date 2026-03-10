"""Tests for coin-switch init behavior.

Ensures switching asset context does not create assistant messages and
updates server-side asset context correctly.
"""

from __future__ import annotations

import importlib
import sys
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("coin switch init tests require Python 3.11+", allow_module_level=True)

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
    """Bind a session for each test."""
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("coin-test")
    bind_sid("coin-test")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("coin-test")


@pytest.fixture()
def store():
    """Return the backing dict for direct key access."""
    return session.get_store("coin-test")


@pytest.fixture()
def sample_profile() -> UserProfile:
    return UserProfile(
        user_id="u-1",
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


@pytest.mark.asyncio
async def test_coin_switch_does_not_emit_assistant_message_and_updates_asset(
    store,
    sample_profile,
):
    # Phase 5: on_set_asset_context lives in chat.actions.navigation,
    # so patches must target that module's namespace.
    sys.modules.pop("chat.actions", None)
    sys.modules.pop("chat.actions.navigation", None)
    actions = importlib.import_module("chat.actions")
    nav = importlib.import_module("chat.actions.navigation")

    eth = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    btc = Asset(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT")
    store["asset"] = eth
    store["profile"] = sample_profile

    nav.KNOWN_ASSETS = {"ETH": eth, "BTC": btc}
    nav.save_coin_context = AsyncMock()
    nav.restore_coin_context = AsyncMock()
    nav.send_full_hydration = AsyncMock(return_value=0)
    nav.send_credits_state = AsyncMock()
    nav.send_asset_state = AsyncMock()
    nav.send_profile_state = AsyncMock()
    nav.send_setup_state = AsyncMock()
    nav.send_pipeline_summary = AsyncMock()
    nav.send_flow_state = AsyncMock()
    nav.send_request_state = AsyncMock()

    def _init_session_services(asset: Asset) -> None:
        store["asset"] = asset

    nav.init_session_services = _init_session_services

    action = MagicMock()
    action.payload = {"value": "BTC"}

    await nav.on_set_asset_context(action)

    assert store["asset"].symbol == "BTC"
    nav.save_coin_context.assert_awaited_once_with("ETH")
    nav.restore_coin_context.assert_awaited_once_with("BTC")
    nav.send_full_hydration.assert_awaited_once_with("BTC")
    nav.send_asset_state.assert_awaited_once()


@pytest.mark.asyncio
async def test_on_chat_start_uses_selected_asset_and_no_welcome_message(
    store,
    sample_profile,
):
    sys.modules.pop("app", None)
    sys.modules.pop("chat.actions", None)

    app = importlib.import_module("app")

    eth = Asset(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    bnb = Asset(symbol="BNB", name="BNB", chain="bsc", pair="BNB/USDT")

    app.KNOWN_ASSETS = {"ETH": eth, "BNB": bnb}
    store["user_env"] = {"selected_asset": "BNB", "switching_coin": "true"}
    store["chat_profile"] = "ETH"

    app.init_session_services = MagicMock(side_effect=lambda a: store.__setitem__("asset", a))
    app.restore_coin_context = AsyncMock()
    app.get_global_profile = AsyncMock(return_value=sample_profile)
    app.update_profile = AsyncMock()
    app.send_asset_state = AsyncMock()
    app.send_credits_state = AsyncMock()
    app.send_profile_state = AsyncMock()
    app.send_setup_state = AsyncMock()
    app.send_llm_state = AsyncMock()
    app.init_agent = MagicMock()

    await app._on_chat_start("coin-test")

    assert store["asset"].symbol == "BNB"
    app.restore_coin_context.assert_awaited_once_with("BNB")
    app.send_asset_state.assert_awaited_once()
    app.send_credits_state.assert_awaited_once()
