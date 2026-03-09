"""Tests for chat/storage.py — MemoryBackend (unit tests, no Redis needed)."""

from __future__ import annotations

import pytest

from chat.storage import MemoryBackend, create_backend
from models.user_profile import (
    AnalysisConfig,
    RiskConfig,
    RiskProfile,
    TradingStyle,
    UserGoal,
    UserProfile,
    WidgetConfig,
)


def _make_profile(**overrides) -> UserProfile:
    """Build a valid minimal UserProfile."""
    defaults = {
        "user_id": "test-user",
        "credits_balance": 50,
        "style": TradingStyle.DAY,
        "risk_profile": RiskProfile.BALANCED,
        "goals": [UserGoal.OPPORTUNITIES],
        "risk_config": RiskConfig(
            risk_per_trade_pct=1.0,
            max_drawdown_pct=5.0,
            max_daily_trades=8,
            stop_loss_type="atr",
            trailing_stop=True,
            max_position_size_pct=12.0,
        ),
        "analysis_config": AnalysisConfig(
            default_timeframes=["1h"],
            analysis_depth="standard",
            signal_strictness="standard",
            data_priority=["technical"],
        ),
        "widget_config": WidgetConfig(),
    }
    defaults.update(overrides)
    return UserProfile(**defaults)


@pytest.fixture
def backend():
    return MemoryBackend()


# ── Profiles ──────────────────────────────────────────────────────────


class TestMemoryBackendProfiles:
    async def test_set_and_get_profile(self, backend: MemoryBackend):
        profile = _make_profile(user_id="alice")
        await backend.set_profile("alice", profile)

        result = await backend.get_profile("alice")
        assert result is not None
        assert result.user_id == "alice"
        assert result.credits_balance == 50

    async def test_get_nonexistent_profile(self, backend: MemoryBackend):
        result = await backend.get_profile("nobody")
        assert result is None

    async def test_overwrite_profile(self, backend: MemoryBackend):
        await backend.set_profile("alice", _make_profile(credits_balance=50))
        await backend.set_profile("alice", _make_profile(credits_balance=100))

        result = await backend.get_profile("alice")
        assert result.credits_balance == 100

    async def test_multiple_users(self, backend: MemoryBackend):
        await backend.set_profile("alice", _make_profile(user_id="alice"))
        await backend.set_profile("bob", _make_profile(user_id="bob"))

        alice = await backend.get_profile("alice")
        bob = await backend.get_profile("bob")
        assert alice.user_id == "alice"
        assert bob.user_id == "bob"


# ── Coin contexts ────────────────────────────────────────────────────


class TestMemoryBackendCoinContexts:
    async def test_save_and_restore(self, backend: MemoryBackend):
        ctx = {"positions": {"ETH": {"side": "long"}}, "last_snapshot": "snap-1"}
        await backend.save_coin_context("alice", "ETH", ctx)

        result = await backend.restore_coin_context("alice", "ETH")
        assert result == ctx

    async def test_restore_nonexistent_returns_empty(self, backend: MemoryBackend):
        result = await backend.restore_coin_context("alice", "ETH")
        assert result == {}

    async def test_different_symbols_isolated(self, backend: MemoryBackend):
        await backend.save_coin_context("alice", "ETH", {"positions": {"eth": True}})
        await backend.save_coin_context("alice", "BTC", {"positions": {"btc": True}})

        eth = await backend.restore_coin_context("alice", "ETH")
        btc = await backend.restore_coin_context("alice", "BTC")
        assert eth["positions"]["eth"] is True
        assert btc["positions"]["btc"] is True

    async def test_different_users_isolated(self, backend: MemoryBackend):
        await backend.save_coin_context("alice", "ETH", {"a": 1})
        await backend.save_coin_context("bob", "ETH", {"b": 2})

        assert (await backend.restore_coin_context("alice", "ETH"))["a"] == 1
        assert (await backend.restore_coin_context("bob", "ETH"))["b"] == 2


# ── Rate limiting ────────────────────────────────────────────────────


class TestMemoryBackendRateLimiting:
    async def test_allows_under_limit(self, backend: MemoryBackend):
        for _ in range(5):
            assert await backend.rate_limit_check("alice", max_requests=5, window_seconds=60.0)

    async def test_blocks_at_limit(self, backend: MemoryBackend):
        for _ in range(3):
            assert await backend.rate_limit_check("alice", max_requests=3, window_seconds=60.0)

        # 4th request should be blocked
        assert not await backend.rate_limit_check("alice", max_requests=3, window_seconds=60.0)

    async def test_different_users_independent(self, backend: MemoryBackend):
        # Fill alice's bucket
        for _ in range(3):
            await backend.rate_limit_check("alice", max_requests=3, window_seconds=60.0)

        # Bob should still be allowed
        assert await backend.rate_limit_check("bob", max_requests=3, window_seconds=60.0)


# ── Cleanup ──────────────────────────────────────────────────────────


class TestMemoryBackendCleanup:
    async def test_cleanup_removes_all_data(self, backend: MemoryBackend):
        await backend.set_profile("alice", _make_profile())
        await backend.save_coin_context("alice", "ETH", {"x": 1})
        await backend.rate_limit_check("alice", max_requests=10, window_seconds=60.0)

        await backend.cleanup_user("alice")

        assert await backend.get_profile("alice") is None
        assert await backend.restore_coin_context("alice", "ETH") == {}

    async def test_cleanup_nonexistent_user_no_error(self, backend: MemoryBackend):
        # Should not raise
        await backend.cleanup_user("nobody")


# ── Close ─────────────────────────────────────────────────────────────


class TestMemoryBackendClose:
    async def test_close_is_noop(self, backend: MemoryBackend):
        # MemoryBackend.close() is inherited from StorageBackend — no-op
        await backend.close()


# ── create_backend factory ────────────────────────────────────────────


class TestCreateBackend:
    def test_creates_memory_backend_without_redis_url(self, monkeypatch):
        monkeypatch.delenv("REDIS_URL", raising=False)
        backend = create_backend()
        assert isinstance(backend, MemoryBackend)

    def test_creates_memory_backend_with_empty_redis_url(self, monkeypatch):
        monkeypatch.setenv("REDIS_URL", "")
        backend = create_backend()
        assert isinstance(backend, MemoryBackend)

    def test_creates_memory_backend_with_whitespace_redis_url(self, monkeypatch):
        monkeypatch.setenv("REDIS_URL", "   ")
        backend = create_backend()
        assert isinstance(backend, MemoryBackend)
