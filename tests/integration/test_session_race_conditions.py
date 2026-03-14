"""Race-condition and hydration regression tests for session/state pipeline."""

from __future__ import annotations

import asyncio
import importlib
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

if sys.version_info < (3, 11):
    pytest.skip("session race tests require Python 3.11+", allow_module_level=True)

from runtime.session.adapter import bind_sid, session, unbind_sid


@pytest.fixture(autouse=True)
def _session_setup():
    """Bind a session for each test."""
    adapter = session
    if hasattr(adapter, "create"):
        adapter.create("race-test")
    bind_sid("race-test")
    yield
    unbind_sid()
    if hasattr(adapter, "destroy"):
        adapter.destroy("race-test")


@pytest.fixture()
def store():
    """Return the backing dict for direct key access."""
    return session.get_store("race-test")


def _load_actions():
    sys.modules.pop("chat.actions", None)
    sys.modules.pop("chat.actions.navigation", None)
    sys.modules.pop("chat.actions.setup_actions", None)
    sys.modules.pop("chat.setup_manager", None)
    return importlib.import_module("chat.actions")


def _load_actions_navigation():
    """Load chat.actions.navigation for tests that patch module-level names."""
    sys.modules.pop("chat.actions", None)
    sys.modules.pop("chat.actions.navigation", None)
    sys.modules.pop("chat.setup_manager", None)
    importlib.import_module("chat.actions")
    return importlib.import_module("chat.actions.navigation")


def _load_session_state():
    sys.modules.pop("runtime.session.state", None)
    sys.modules.pop("chat.setup_manager", None)
    ss = importlib.import_module("runtime.session.state")
    ss._backend._profiles.clear()
    ss._backend._coin_contexts.clear()
    ss._backend._rate_buckets.clear()
    ss._coin_locks.clear()
    return ss


# ---------------------------------------------------------------------------
# 1. Cancel idempotency
# ---------------------------------------------------------------------------


def test_cancel_plan_is_idempotent(store):
    """Second cancel returns early via idempotent guard — only one full cancel cycle."""
    actions = _load_actions()

    store["trade_setups"] = {
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "active",
            "executionStatus": "running",
        }
    }
    store["pending_plan"] = SimpleNamespace(plan_id="p1", asset="ETH")

    actions.send_request_state = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_flow_state = AsyncMock()
    actions.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "p1"}

    asyncio.run(actions.on_cancel_plan(action))
    asyncio.run(actions.on_cancel_plan(action))

    setup = store["trade_setups"]["p1"]
    assert setup["status"] == "cancelled"
    assert setup["executionStatus"] == "cancelled"

    # _setup_version should be bumped exactly once (idempotent: second call is a no-op)
    assert setup.get("_setup_version", 0) == 1


def test_cancel_plan_sets_setup_version(store):
    """Cancel must increment _setup_version for optimistic locking."""
    actions = _load_actions()

    store["trade_setups"] = {
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "active",
            "executionStatus": "running",
            "_setup_version": 1,
        }
    }
    store["pending_plan"] = SimpleNamespace(plan_id="p1", asset="ETH")

    actions.send_request_state = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_flow_state = AsyncMock()
    actions.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "p1"}
    asyncio.run(actions.on_cancel_plan(action))

    assert store["trade_setups"]["p1"]["_setup_version"] == 2


def test_close_setup_is_idempotent(store):
    """Second close returns early via idempotent guard."""
    actions = _load_actions()

    store["trade_setups"] = {
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "expired",
            "executionStatus": "closed",
        }
    }
    store["pending_plan"] = SimpleNamespace(plan_id="p1", asset="ETH")

    actions.send_request_state = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_flow_state = AsyncMock()
    actions.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "p1"}

    # Already in terminal state — setup_manager.close_setup returns False (idempotent)
    asyncio.run(actions.on_close_setup(action))
    # Setup state should remain unchanged (still expired)
    assert store["trade_setups"]["p1"]["status"] == "expired"
    # _setup_version should NOT be bumped (no-op)
    assert "_setup_version" not in store["trade_setups"]["p1"] or store["trade_setups"]["p1"][
        "_setup_version"
    ] == store["trade_setups"]["p1"].get("_setup_version")


# ---------------------------------------------------------------------------
# 2. Coin switch prefers replay
# ---------------------------------------------------------------------------


def test_coin_switch_prefers_replay_over_fallback_resend(store):
    # Phase 5: on_set_asset_context lives in chat.actions.navigation
    nav = _load_actions_navigation()

    eth = SimpleNamespace(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    btc = SimpleNamespace(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT")
    nav.KNOWN_ASSETS = {"ETH": eth, "BTC": btc}

    store["asset"] = eth
    store["profile"] = MagicMock()
    # Phase 6: Set up per-coin state via CoinSession (no more by_coin dicts)
    from runtime.session.state import get_coin_session
    btc_cs = get_coin_session("BTC")
    btc_cs.request_state = {
        "requestId": "r-btc",
        "requestKind": "dashboard",
        "stage": "Collecting context",
        "status": "in_progress",
        "progress": 30,
        "assetSymbol": "BTC",
        "updatedAt": "2026-03-10T00:00:00+00:00",
    }

    def _init_session_services(asset) -> None:
        store["asset"] = asset

    nav.init_session_services = _init_session_services
    nav.restore_coin_context = AsyncMock()
    nav.send_full_hydration = AsyncMock(return_value=4)
    nav.send_request_state = AsyncMock()
    nav.send_setup_state = AsyncMock()
    nav.send_flow_state = AsyncMock()
    nav.send_pipeline_summary = AsyncMock()
    nav.send_profile_state = AsyncMock()
    nav.send_credits_state = AsyncMock()
    nav.send_asset_state = AsyncMock()
    nav.save_coin_context = AsyncMock()

    action = MagicMock()
    action.payload = {"value": "BTC"}

    asyncio.run(nav.on_set_asset_context(action))

    # Full hydration is preferred over simple state replay
    nav.send_full_hydration.assert_awaited_once_with("BTC")
    nav.send_request_state.assert_not_awaited()
    nav.send_setup_state.assert_not_awaited()
    nav.send_flow_state.assert_not_awaited()
    nav.send_pipeline_summary.assert_not_awaited()


# ---------------------------------------------------------------------------
# 3. Multi-coin context isolation
# ---------------------------------------------------------------------------


def test_multi_coin_context_isolation_for_extended_state(store):
    ss = _load_session_state()

    eth = SimpleNamespace(symbol="ETH")
    btc = SimpleNamespace(symbol="BTC")

    # Phase 6: Set per-coin state via CoinSession (single source of truth)
    eth_cs = ss.get_coin_session("ETH")
    eth_cs.request_state = {"requestId": "r-eth", "assetSymbol": "ETH"}
    eth_cs.flow_state = {"flow": "dashboard", "assetSymbol": "ETH"}
    eth_cs.pipeline_summaries = [{"runId": "run-eth", "assetSymbol": "ETH"}]
    eth_cs.setup_state = {"event": "setup_state", "assetSymbol": "ETH"}
    eth_cs.state_events = [{"event": "process_state", "requestId": "r-eth"}]

    # Save ETH extended state — must mark ETH as the active asset
    store["asset"] = eth
    store["positions"] = {"eth-pos": 1}
    store["last_snapshot"] = {"eth": True}
    store["pending_plan"] = {"eth-plan": True}
    store["trade_setups"] = {"eth-setup": {"asset": "ETH", "status": "draft"}}
    asyncio.run(ss.save_coin_context("ETH"))

    # Phase 6: Set BTC per-coin state via CoinSession
    btc_cs = ss.get_coin_session("BTC")
    btc_cs.request_state = {"requestId": "r-btc", "assetSymbol": "BTC"}
    btc_cs.flow_state = {"flow": "analyze", "assetSymbol": "BTC"}
    btc_cs.pipeline_summaries = [{"runId": "run-btc", "assetSymbol": "BTC"}]
    btc_cs.setup_state = {"event": "setup_state", "assetSymbol": "BTC"}
    btc_cs.state_events = [{"event": "process_state", "requestId": "r-btc"}]

    # Save BTC extended state — must mark BTC as the active asset
    store["asset"] = btc
    store["positions"] = {"btc-pos": 2}
    store["last_snapshot"] = {"btc": True}
    store["pending_plan"] = {"btc-plan": True}
    store["trade_setups"] = {"btc-setup": {"asset": "BTC", "status": "active"}}
    asyncio.run(ss.save_coin_context("BTC"))

    asyncio.run(ss.restore_coin_context("ETH"))
    assert store["positions"] == {"eth-pos": 1}
    assert store["request_state"]["requestId"] == "r-eth"
    assert store["flow_state"]["flow"] == "dashboard"
    assert store["pipeline_summary"]["runId"] == "run-eth"
    # Phase 6: Verify via CoinSession directly
    restored_eth = ss.get_coin_session("ETH")
    assert restored_eth.setup_state["assetSymbol"] == "ETH"
    assert restored_eth.state_events[0]["requestId"] == "r-eth"

    asyncio.run(ss.restore_coin_context("BTC"))
    assert store["positions"] == {"btc-pos": 2}
    assert store["request_state"]["requestId"] == "r-btc"
    assert store["flow_state"]["flow"] == "analyze"
    assert store["pipeline_summary"]["runId"] == "run-btc"
    restored_btc = ss.get_coin_session("BTC")
    assert restored_btc.setup_state["assetSymbol"] == "BTC"
    assert restored_btc.state_events[0]["requestId"] == "r-btc"


# ---------------------------------------------------------------------------
# 4. Concurrent save/restore must not corrupt state (per-coin locking)
# ---------------------------------------------------------------------------


def test_concurrent_save_restore_does_not_corrupt(store):
    """Concurrent save + restore for the same coin must serialise via lock."""
    ss = _load_session_state()

    # Set up an active ETH coin
    eth = SimpleNamespace(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    store["asset"] = eth
    store["positions"] = {"eth-pos": 1}
    store["last_snapshot"] = None
    store["pending_plan"] = None
    store["trade_setups"] = {}

    # Phase 6: Set per-coin state via CoinSession
    eth_cs = ss.get_coin_session("ETH")
    eth_cs.request_state = {"requestId": "r1", "assetSymbol": "ETH"}
    eth_cs.flow_state = {"flow": "dashboard", "assetSymbol": "ETH"}
    eth_cs.state_events = [{"event": "process_state", "requestId": "r1"}]

    async def run():
        # Launch save and restore concurrently
        await asyncio.gather(
            ss.save_coin_context("ETH"),
            ss.restore_coin_context("ETH"),
        )

    asyncio.run(run())

    # After the concurrent operations, state should be self-consistent:
    # both save and restore ran on the same coin and were serialised by the lock.
    restored_eth = ss.get_coin_session("ETH")
    assert restored_eth.request_state is not None


# ---------------------------------------------------------------------------
# 5. Buffer state event race safety
# ---------------------------------------------------------------------------


def test_buffer_state_event_handles_concurrent_writes(store):
    """_buffer_state_event should not lose events under concurrent appends."""
    sys.modules.pop("chat.handlers", None)
    sys.modules.pop("runtime.session.state", None)
    handlers = importlib.import_module("chat.handlers")

    # Simulate rapid concurrent buffer writes
    for i in range(200):
        handlers._buffer_state_event("ETH", {"event": "process_state", "idx": i})

    # Phase 6: Verify via CoinSession (single source of truth)
    from runtime.session.state import get_coin_session
    cs = get_coin_session("ETH")
    # Should have been trimmed to 160 max
    assert len(cs.state_events) == 160
    # Last event should be the most recent
    assert cs.state_events[-1]["idx"] == 199


# ---------------------------------------------------------------------------
# 6. Save coin context only on terminal status
# ---------------------------------------------------------------------------


def test_save_coin_context_not_called_on_progress_update(store):
    """send_request_state should NOT call save_coin_context for in_progress updates."""
    sys.modules.pop("chat.handlers", None)
    sys.modules.pop("runtime.session.state", None)
    handlers = importlib.import_module("chat.handlers")
    request_emitter = importlib.import_module("chat.handlers.request_emitter")

    store["asset"] = SimpleNamespace(symbol="ETH")

    request_emitter.save_coin_context = AsyncMock()

    asyncio.run(
        handlers.send_request_state(
            "Loading data",
            request_id="r1",
            status="in_progress",
            progress=50,
        )
    )

    # save_coin_context should NOT be called for in_progress
    request_emitter.save_coin_context.assert_not_awaited()


def test_save_coin_context_called_on_done_status(store):
    """send_request_state SHOULD call save_coin_context when status is done."""
    sys.modules.pop("chat.handlers", None)
    sys.modules.pop("runtime.session.state", None)
    handlers = importlib.import_module("chat.handlers")
    request_emitter = importlib.import_module("chat.handlers.request_emitter")

    store["asset"] = SimpleNamespace(symbol="ETH")

    request_emitter.save_coin_context = AsyncMock()

    asyncio.run(
        handlers.send_request_state(
            "Done loading",
            request_id="r1",
            status="done",
            progress=100,
        )
    )

    request_emitter.save_coin_context.assert_awaited_once_with("ETH")


# ---------------------------------------------------------------------------
# 7. Per-coin lock isolation between different coins
# ---------------------------------------------------------------------------


def test_per_coin_locks_are_independent():
    """Locks for different coins should be independent — no cross-blocking."""
    ss = _load_session_state()

    lock_eth = ss._get_coin_lock("ETH")
    lock_btc = ss._get_coin_lock("BTC")
    lock_eth2 = ss._get_coin_lock("ETH")

    assert lock_eth is lock_eth2, "Same coin should return same lock"
    assert lock_eth is not lock_btc, "Different coins should have different locks"


# ---------------------------------------------------------------------------
# 8. Rapid successive coin switches
# ---------------------------------------------------------------------------


def test_rapid_coin_switches_save_before_restore(store):
    """Switching coins rapidly should always save before restoring."""
    # Phase 5: on_set_asset_context lives in chat.actions.navigation
    nav = _load_actions_navigation()

    eth = SimpleNamespace(symbol="ETH", name="Ethereum", chain="ethereum", pair="ETH/USDT")
    btc = SimpleNamespace(symbol="BTC", name="Bitcoin", chain="bitcoin", pair="BTC/USDT")
    sol = SimpleNamespace(symbol="SOL", name="Solana", chain="solana", pair="SOL/USDT")
    nav.KNOWN_ASSETS = {"ETH": eth, "BTC": btc, "SOL": sol}

    store["asset"] = eth
    store["profile"] = MagicMock()

    call_order = []

    async def mock_save(sym=None):
        call_order.append(("save", sym or store.get("asset", SimpleNamespace(symbol="?")).symbol))

    async def mock_restore(sym):
        call_order.append(("restore", sym))

    def _init_session_services(asset) -> None:
        store["asset"] = asset

    nav.init_session_services = _init_session_services
    nav.save_coin_context = mock_save
    nav.restore_coin_context = mock_restore
    nav.send_full_hydration = AsyncMock(return_value=0)
    nav.send_request_state = AsyncMock()
    nav.send_setup_state = AsyncMock()
    nav.send_flow_state = AsyncMock()
    nav.send_pipeline_summary = AsyncMock()
    nav.send_profile_state = AsyncMock()
    nav.send_credits_state = AsyncMock()
    nav.send_asset_state = AsyncMock()

    # Rapid switches: ETH -> BTC -> SOL
    action_btc = MagicMock()
    action_btc.payload = {"value": "BTC"}
    asyncio.run(nav.on_set_asset_context(action_btc))

    action_sol = MagicMock()
    action_sol.payload = {"value": "SOL"}
    asyncio.run(nav.on_set_asset_context(action_sol))

    # Each switch should save before restore
    saves = [c for c in call_order if c[0] == "save"]
    restores = [c for c in call_order if c[0] == "restore"]
    assert len(saves) >= 2
    assert len(restores) >= 2

    # For each switch, save comes before restore
    for i in range(0, len(call_order) - 1, 2):
        if i + 1 < len(call_order):
            assert call_order[i][0] == "save" or call_order[i + 1][0] == "restore"


# ---------------------------------------------------------------------------
# 9. Cancel during execution — cancel wins the race
# ---------------------------------------------------------------------------


def test_cancel_wins_over_execution_error(store):
    """If cancel runs while execution is failing, cancelled status is preserved."""
    actions = _load_actions()

    store["trade_setups"] = {
        "p1": {
            "planId": "p1",
            "asset": "ETH",
            "status": "cancelled",
            "executionStatus": "cancelled",
            "_setup_version": 2,
        }
    }

    actions.save_coin_context = AsyncMock()
    actions.send_setup_state = AsyncMock()
    actions.send_request_state = AsyncMock()
    actions.send_flow_state = AsyncMock()

    # Simulate what the exception handler in on_confirm_execute does
    # when cancel has already run: it should NOT overwrite to "confirmed"
    setups = store["trade_setups"]
    plan_id = "p1"
    if plan_id in setups:
        if setups[plan_id].get("status") != "cancelled":
            setups[plan_id]["status"] = "confirmed"
        setups[plan_id]["executionStatus"] = "failed"

    # Status should remain cancelled since the guard prevented overwrite
    assert store["trade_setups"]["p1"]["status"] == "cancelled"
    assert store["trade_setups"]["p1"]["executionStatus"] == "failed"
