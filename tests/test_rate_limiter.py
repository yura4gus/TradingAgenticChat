"""Tests for the per-user RateLimiter in session_state."""

import threading
import time

from chat.session_state import RateLimiter


def test_allows_within_limit():
    rl = RateLimiter(max_requests=3, window_seconds=10.0)
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is True


def test_denies_over_limit():
    rl = RateLimiter(max_requests=2, window_seconds=10.0)
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is False


def test_users_are_isolated():
    rl = RateLimiter(max_requests=1, window_seconds=10.0)
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is False
    # Different user should still be allowed
    assert rl.is_allowed("user2") is True


def test_sliding_window_expires():
    rl = RateLimiter(max_requests=1, window_seconds=0.1)
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is False
    # Wait for window to expire
    time.sleep(0.15)
    assert rl.is_allowed("user1") is True


def test_cleanup_user():
    rl = RateLimiter(max_requests=1, window_seconds=10.0)
    assert rl.is_allowed("user1") is True
    assert rl.is_allowed("user1") is False
    # Cleanup resets the user
    rl.cleanup_user("user1")
    assert rl.is_allowed("user1") is True


def test_cleanup_nonexistent_user():
    rl = RateLimiter(max_requests=5, window_seconds=10.0)
    # Should not raise
    rl.cleanup_user("nobody")


def test_zero_max_requests_denies_all():
    rl = RateLimiter(max_requests=0, window_seconds=10.0)
    assert rl.is_allowed("user1") is False


def test_thread_safety():
    """Verify no crashes under concurrent access."""
    rl = RateLimiter(max_requests=100, window_seconds=10.0)
    errors: list[Exception] = []

    def worker(user_id: str):
        try:
            for _ in range(50):
                rl.is_allowed(user_id)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(f"user{i}",)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == [], f"Thread safety errors: {errors}"


def test_concurrent_same_user():
    """Multiple threads hitting the same user — total allowed should equal max_requests."""
    rl = RateLimiter(max_requests=10, window_seconds=10.0)
    allowed_count = 0
    lock = threading.Lock()

    def worker():
        nonlocal allowed_count
        for _ in range(5):
            if rl.is_allowed("shared"):
                with lock:
                    allowed_count += 1

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # Exactly 10 should be allowed (max_requests=10)
    assert allowed_count == 10
