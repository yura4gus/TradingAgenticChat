"""Tests for rate limiting via the MemoryBackend storage layer."""

import asyncio

import pytest

from chat.storage import MemoryBackend


@pytest.fixture
def backend():
    return MemoryBackend()


async def test_allows_within_limit(backend):
    assert await backend.rate_limit_check("user1", max_requests=3, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=3, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=3, window_seconds=10.0) is True


async def test_denies_over_limit(backend):
    assert await backend.rate_limit_check("user1", max_requests=2, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=2, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=2, window_seconds=10.0) is False


async def test_users_are_isolated(backend):
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is False
    # Different user should still be allowed
    assert await backend.rate_limit_check("user2", max_requests=1, window_seconds=10.0) is True


async def test_sliding_window_expires(backend):
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=0.1) is True
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=0.1) is False
    # Wait for window to expire
    await asyncio.sleep(0.15)
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=0.1) is True


async def test_cleanup_user(backend):
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is False
    # Cleanup resets the user
    await backend.cleanup_user("user1")
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is True


async def test_cleanup_nonexistent_user(backend):
    # Should not raise
    await backend.cleanup_user("nobody")


async def test_zero_max_requests_denies_all(backend):
    assert await backend.rate_limit_check("user1", max_requests=0, window_seconds=10.0) is False


async def test_profile_storage(backend):
    """Verify profile get/set via MemoryBackend."""
    from trading_chat import TradingChatClient, TradingChatConfig

    client = TradingChatClient(TradingChatConfig())
    profile = client.create_profile(style="swing", risk="balanced", goals=["opportunities"])

    assert await backend.get_profile("user1") is None
    await backend.set_profile("user1", profile)
    restored = await backend.get_profile("user1")
    assert restored is not None
    assert restored.user_id == profile.user_id


async def test_coin_context_storage(backend):
    """Verify coin context save/restore via MemoryBackend."""
    ctx = {"positions": {"pos1": "long-eth"}, "last_snapshot": {"price": 3000}}
    await backend.save_coin_context("user1", "ETH", ctx)
    restored = await backend.restore_coin_context("user1", "ETH")
    assert restored == ctx

    # Unknown symbol returns empty dict
    assert await backend.restore_coin_context("user1", "UNKNOWN") == {}


async def test_cleanup_preserves_other_users(backend):
    """Cleanup for one user should not affect another."""
    assert await backend.rate_limit_check("user1", max_requests=1, window_seconds=10.0) is True
    assert await backend.rate_limit_check("user2", max_requests=1, window_seconds=10.0) is True
    await backend.cleanup_user("user1")
    # user2 rate limit data should be intact
    assert await backend.rate_limit_check("user2", max_requests=1, window_seconds=10.0) is False
