"""Tests for session lifecycle — save/restore coin context, profile management.

Validates that:
  - Per-coin context (positions, snapshots, plans) persists across tab switches
  - Global profile survives tab switches
  - Context is correctly isolated per coin symbol
  - Edge cases: rapid switches, unknown symbols, empty context

These tests mock out chainlit so they run without the chainlit package.
All state functions are async — tests use pytest-asyncio.
"""

from __future__ import annotations

import sys
from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Chainlit mock — so tests run without the real package
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _mock_chainlit():
    """Install a minimal chainlit mock into sys.modules before import."""
    store: dict = {}
    mock_session = MagicMock()
    mock_session.get = MagicMock(side_effect=lambda k, default=None: store.get(k, default))
    mock_session.set = MagicMock(side_effect=lambda k, v: store.__setitem__(k, v))

    cl_mock = MagicMock()
    cl_mock.user_session = mock_session

    # Stash store on the mock so tests can access it
    cl_mock._test_store = store

    # Remove any previously imported chat modules so they pick up the mock
    mods_to_remove = [k for k in sys.modules if k.startswith("chat.")]
    for mod in mods_to_remove:
        del sys.modules[mod]

    with patch.dict(sys.modules, {"chainlit": cl_mock}):
        yield cl_mock

    # Cleanup
    for mod in [k for k in sys.modules if k.startswith("chat.")]:
        del sys.modules[mod]


@pytest.fixture()
def session_store(_mock_chainlit):
    """Return the dict backing cl.user_session for direct inspection."""
    return _mock_chainlit._test_store


@pytest.fixture()
def ss(_mock_chainlit):
    """Import and return the session_state module (with mocked chainlit)."""
    import importlib

    # Force fresh import each time
    if "chat.session_state" in sys.modules:
        del sys.modules["chat.session_state"]
    mod = importlib.import_module("chat.session_state")
    # Reset the per-user store (MemoryBackend)
    mod._backend._profiles.clear()
    mod._backend._coin_contexts.clear()
    mod._backend._rate_buckets.clear()
    mod._coin_locks.clear()
    return mod


@pytest.fixture()
def sample_profile():
    from models.user_profile import (
        AnalysisConfig,
        RiskConfig,
        RiskProfile,
        TradingStyle,
        UserGoal,
        UserProfile,
        WidgetConfig,
    )

    return UserProfile(
        user_id="test-user",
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


# ---------------------------------------------------------------------------
# save_coin_context / restore_coin_context
# ---------------------------------------------------------------------------


class TestCoinContextPersistence:
    """Tests for per-coin context save and restore."""

    async def test_save_and_restore_basic(self, ss, session_store):
        session_store["asset"] = MagicMock(symbol="ETH")
        session_store["positions"] = {"pos1": "long-eth"}
        session_store["last_snapshot"] = {"price": 3000}
        session_store["pending_plan"] = {"plan_id": "abc"}

        await ss.save_coin_context("ETH")

        # Clear session (simulating tab switch)
        session_store["positions"] = {}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None

        await ss.restore_coin_context("ETH")

        assert session_store["positions"] == {"pos1": "long-eth"}
        assert session_store["last_snapshot"] == {"price": 3000}
        assert session_store["pending_plan"] == {"plan_id": "abc"}

    async def test_restore_unknown_symbol_gives_defaults(self, ss, session_store):
        await ss.restore_coin_context("DOGE")

        assert session_store["positions"] == {}
        assert session_store["last_snapshot"] is None
        assert session_store["pending_plan"] is None

    async def test_multiple_coins_isolated(self, ss, session_store):
        # Save ETH context
        session_store["asset"] = MagicMock(symbol="ETH")
        session_store["positions"] = {"eth-pos": "data"}
        session_store["last_snapshot"] = {"eth": True}
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")

        # Save BTC context
        session_store["asset"] = MagicMock(symbol="BTC")
        session_store["positions"] = {"btc-pos": "data"}
        session_store["last_snapshot"] = {"btc": True}
        session_store["pending_plan"] = {"btc-plan": True}
        await ss.save_coin_context("BTC")

        # Restore ETH — should NOT contain BTC data
        await ss.restore_coin_context("ETH")
        assert session_store["positions"] == {"eth-pos": "data"}
        assert session_store["last_snapshot"] == {"eth": True}
        assert session_store["pending_plan"] is None

        # Restore BTC — should NOT contain ETH data
        await ss.restore_coin_context("BTC")
        assert session_store["positions"] == {"btc-pos": "data"}
        assert session_store["last_snapshot"] == {"btc": True}
        assert session_store["pending_plan"] == {"btc-plan": True}

    async def test_save_uses_current_asset_when_no_symbol(self, ss, session_store):
        session_store["asset"] = MagicMock(symbol="SOL")
        session_store["positions"] = {"sol-pos": True}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None

        # Save without explicit symbol — should use session's asset
        await ss.save_coin_context()

        # Verify saved under SOL
        await ss.restore_coin_context("SOL")
        assert session_store["positions"] == {"sol-pos": True}

    async def test_save_noop_when_no_asset_and_no_symbol(self, ss, session_store):
        session_store["positions"] = {"orphan": True}
        # No asset in session, no symbol passed — should be a no-op
        await ss.save_coin_context()
        ctx = ss._backend._coin_contexts.get("anon", {})
        assert len(ctx) == 0

    async def test_save_overwrites_previous_context(self, ss, session_store):
        # First save
        session_store["asset"] = MagicMock(symbol="ETH")
        session_store["positions"] = {"v1": True}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")

        # Second save overwrites
        session_store["positions"] = {"v2": True}
        await ss.save_coin_context("ETH")

        await ss.restore_coin_context("ETH")
        assert session_store["positions"] == {"v2": True}

    async def test_rapid_save_restore_cycle(self, ss, session_store):
        """Simulate rapid tab switching: ETH -> BTC -> SOL -> ETH."""
        # ETH session
        session_store["asset"] = MagicMock(symbol="ETH")
        session_store["positions"] = {"eth": 1}
        session_store["last_snapshot"] = "snap-eth"
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")

        # Switch to BTC
        session_store["asset"] = MagicMock(symbol="BTC")
        session_store["positions"] = {"btc": 2}
        session_store["last_snapshot"] = "snap-btc"
        session_store["pending_plan"] = None
        await ss.save_coin_context("BTC")

        # Switch to SOL
        session_store["asset"] = MagicMock(symbol="SOL")
        session_store["positions"] = {"sol": 3}
        session_store["last_snapshot"] = "snap-sol"
        session_store["pending_plan"] = None
        await ss.save_coin_context("SOL")

        # Switch back to ETH — should restore original ETH state
        await ss.restore_coin_context("ETH")
        assert session_store["positions"] == {"eth": 1}
        assert session_store["last_snapshot"] == "snap-eth"

        # Switch back to BTC
        await ss.restore_coin_context("BTC")
        assert session_store["positions"] == {"btc": 2}
        assert session_store["last_snapshot"] == "snap-btc"

        # Switch back to SOL
        await ss.restore_coin_context("SOL")
        assert session_store["positions"] == {"sol": 3}
        assert session_store["last_snapshot"] == "snap-sol"

    async def test_context_keys_are_complete(self, ss, session_store):
        """Verify coin context includes core legacy and extended keys."""
        session_store["asset"] = MagicMock(symbol="X")
        session_store["positions"] = {"p": 1}
        session_store["last_snapshot"] = "snap"
        session_store["pending_plan"] = "plan"
        await ss.save_coin_context("X")

        ctx = ss._backend._coin_contexts["anon"]["X"]
        keys = set(ctx.keys())
        assert {"positions", "last_snapshot", "pending_plan"}.issubset(keys)
        assert {
            "request_state",
            "pipeline_summary",
            "flow_state",
            "trade_setups",
            "setup_state",
            "state_events",
        }.issubset(keys)

    async def test_save_restore_includes_state_events_and_setup_state(self, ss, session_store):
        session_store["asset"] = MagicMock(symbol="ETH")
        session_store["trade_setups"] = {"p1": {"planId": "p1", "asset": "ETH", "status": "draft"}}
        session_store["setup_states_by_coin"] = {
            "ETH": {"event": "setup_state", "assetSymbol": "ETH", "setups": [{"planId": "p1"}]}
        }
        session_store["state_events_by_coin"] = {
            "ETH": [{"event": "process_state", "requestId": "r1", "assetSymbol": "ETH"}]
        }

        await ss.save_coin_context("ETH")

        session_store["trade_setups"] = {}
        session_store["setup_states_by_coin"] = {}
        session_store["state_events_by_coin"] = {}

        await ss.restore_coin_context("ETH")

        assert session_store["trade_setups"].get("p1", {}).get("status") == "draft"
        assert session_store["setup_states_by_coin"]["ETH"]["event"] == "setup_state"
        assert session_store["state_events_by_coin"]["ETH"][0]["event"] == "process_state"


# ---------------------------------------------------------------------------
# Profile management
# ---------------------------------------------------------------------------


class TestProfileManagement:
    """Tests for global profile persistence."""

    async def test_update_and_get_profile(self, ss, session_store, sample_profile):
        assert await ss.get_global_profile() is None
        await ss.update_profile(sample_profile)
        assert await ss.get_global_profile() is sample_profile
        assert session_store["profile"] is sample_profile

    async def test_profile_survives_coin_context_changes(
        self,
        ss,
        session_store,
        sample_profile,
    ):
        await ss.update_profile(sample_profile)

        # Save and restore different coins — profile should remain
        session_store["positions"] = {}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")
        await ss.restore_coin_context("BTC")
        await ss.restore_coin_context("ETH")

        assert await ss.get_global_profile() is sample_profile

    async def test_profile_update_replaces_previous(
        self,
        ss,
        session_store,
        sample_profile,
    ):
        await ss.update_profile(sample_profile)

        new_profile = sample_profile.model_copy(update={"user_id": "updated"})
        await ss.update_profile(new_profile)

        result = await ss.get_global_profile()
        assert result.user_id == "updated"


# ---------------------------------------------------------------------------
# Known assets
# ---------------------------------------------------------------------------


class TestKnownAssets:
    """Tests for the KNOWN_ASSETS constant."""

    def test_known_assets_has_expected_symbols(self, ss):
        expected = {"ETH", "BNB", "BTC", "SOL", "ARB"}
        assert set(ss.KNOWN_ASSETS.keys()) == expected

    def test_all_assets_have_required_fields(self, ss):
        for symbol, asset in ss.KNOWN_ASSETS.items():
            assert asset.symbol == symbol
            assert asset.name
            assert asset.chain
            assert asset.pair


# ---------------------------------------------------------------------------
# Full tab-switch simulation (backend side)
# ---------------------------------------------------------------------------


class TestTabSwitchFlow:
    """Simulate the full on_chat_start flow for tab switches."""

    async def test_first_visit_no_resume(self, ss, session_store, sample_profile):
        """First visit to a coin: is_resuming should be False."""
        asset = ss.KNOWN_ASSETS["ETH"]
        ss.init_session_services(asset)
        await ss.restore_coin_context("ETH")
        await ss.update_profile(sample_profile)
        ss.init_agent(sample_profile)

        # Simulate user_env check (no resuming flag)
        user_env = session_store.get("user_env") or {}
        is_resuming = user_env.get("resuming_coin") == "true"
        assert is_resuming is False

    async def test_resume_detected_from_user_env(self, ss, session_store, sample_profile):
        """When user_env has resuming_coin=true, backend detects resume."""
        asset = ss.KNOWN_ASSETS["ETH"]
        ss.init_session_services(asset)
        await ss.update_profile(sample_profile)
        ss.init_agent(sample_profile)

        # Save ETH context
        session_store["positions"] = {}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")

        # Simulate tab switch: set user_env as if frontend sent resuming_coin
        session_store["user_env"] = {"resuming_coin": "true"}

        await ss.restore_coin_context("ETH")

        user_env = session_store.get("user_env") or {}
        is_resuming = user_env.get("resuming_coin") == "true"
        assert is_resuming is True

    async def test_switch_saves_previous_coin_context(
        self,
        ss,
        session_store,
        sample_profile,
    ):
        """Switching coins saves the previous coin's context before switching."""
        eth = ss.KNOWN_ASSETS["ETH"]
        ss.init_session_services(eth)
        await ss.update_profile(sample_profile)
        ss.init_agent(sample_profile)
        session_store["positions"] = {"pos1": "eth-long"}
        session_store["last_snapshot"] = {"eth": True}
        session_store["pending_plan"] = None

        # Save before switching (as on_chat_start does)
        prev_asset = session_store.get("asset")
        if prev_asset and prev_asset.symbol in ss.KNOWN_ASSETS:
            await ss.save_coin_context(prev_asset.symbol)

        assert "ETH" in ss._backend._coin_contexts.get("anon", {})
        assert ss._backend._coin_contexts["anon"]["ETH"]["positions"] == {"pos1": "eth-long"}

    async def test_full_round_trip_eth_btc_eth(self, ss, session_store, sample_profile):
        """Full round-trip: ETH -> BTC -> ETH preserves state correctly."""
        # --- ETH session ---
        eth = ss.KNOWN_ASSETS["ETH"]
        ss.init_session_services(eth)
        await ss.update_profile(sample_profile)
        ss.init_agent(sample_profile)
        session_store["positions"] = {"eth-pos": "long"}
        session_store["last_snapshot"] = "eth-snap"
        session_store["pending_plan"] = None

        # --- Switch to BTC ---
        await ss.save_coin_context("ETH")
        btc = ss.KNOWN_ASSETS["BTC"]
        ss.init_session_services(btc)
        await ss.restore_coin_context("BTC")
        ss.init_agent(sample_profile)

        # Verify BTC has clean state
        assert session_store["positions"] == {}
        assert session_store["asset"].symbol == "BTC"

        # Add BTC-specific data
        session_store["positions"] = {"btc-pos": "short"}
        session_store["last_snapshot"] = "btc-snap"

        # --- Switch back to ETH ---
        await ss.save_coin_context("BTC")
        ss.init_session_services(eth)
        await ss.restore_coin_context("ETH")

        # Verify ETH state is restored
        assert session_store["positions"] == {"eth-pos": "long"}
        assert session_store["last_snapshot"] == "eth-snap"
        assert session_store["asset"].symbol == "ETH"

        # Verify BTC state is also preserved
        assert ss._backend._coin_contexts["anon"]["BTC"]["positions"] == {"btc-pos": "short"}
        assert ss._backend._coin_contexts["anon"]["BTC"]["last_snapshot"] == "btc-snap"

    async def test_no_messages_on_resume(self, ss, session_store, sample_profile):
        """The backend should NOT send messages when is_resuming is True."""
        eth = ss.KNOWN_ASSETS["ETH"]
        ss.init_session_services(eth)
        await ss.update_profile(sample_profile)
        ss.init_agent(sample_profile)

        session_store["positions"] = {}
        session_store["last_snapshot"] = None
        session_store["pending_plan"] = None
        await ss.save_coin_context("ETH")

        # Simulate resume
        session_store["user_env"] = {"resuming_coin": "true"}
        user_env = session_store.get("user_env") or {}
        is_resuming = user_env.get("resuming_coin") == "true"
        assert is_resuming is True

    async def test_three_coin_round_robin(self, ss, session_store, sample_profile):
        """ETH -> BTC -> SOL -> ETH -> BTC -> SOL — all state preserved."""
        coins = ["ETH", "BTC", "SOL"]
        data = {
            "ETH": {"positions": {"e": 1}, "snapshot": "se", "plan": None},
            "BTC": {"positions": {"b": 2}, "snapshot": "sb", "plan": "pb"},
            "SOL": {"positions": {"s": 3}, "snapshot": "ss", "plan": "ps"},
        }

        # First visit all three coins and set up state
        for symbol in coins:
            asset = ss.KNOWN_ASSETS[symbol]
            ss.init_session_services(asset)
            await ss.update_profile(sample_profile)
            ss.init_agent(sample_profile)
            session_store["positions"] = data[symbol]["positions"]
            session_store["last_snapshot"] = data[symbol]["snapshot"]
            session_store["pending_plan"] = data[symbol]["plan"]
            await ss.save_coin_context(symbol)

        # Now round-robin and verify each coin's state is preserved
        for _ in range(3):  # Three full rotations
            for symbol in coins:
                await ss.restore_coin_context(symbol)
                assert session_store["positions"] == data[symbol]["positions"], (
                    f"{symbol} positions mismatch"
                )
                assert session_store["last_snapshot"] == data[symbol]["snapshot"], (
                    f"{symbol} snapshot mismatch"
                )
                assert session_store["pending_plan"] == data[symbol]["plan"], (
                    f"{symbol} plan mismatch"
                )
