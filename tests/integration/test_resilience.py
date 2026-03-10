"""Tests for integrations/resilience.py — retry and circuit breaker."""

from __future__ import annotations

import time

import pytest

from integrations.resilience import CircuitBreaker, CircuitState, retry_with_backoff

# ── retry_with_backoff ────────────────────────────────────────────────


class TestRetryWithBackoff:
    async def test_succeeds_first_attempt(self):
        call_count = 0

        async def success():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = await retry_with_backoff(success, max_retries=3, base_delay=0.01)
        assert result == "ok"
        assert call_count == 1

    async def test_retries_on_failure_then_succeeds(self):
        call_count = 0

        async def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("fail")
            return "ok"

        result = await retry_with_backoff(
            flaky,
            max_retries=3,
            base_delay=0.01,
            max_delay=0.05,
        )
        assert result == "ok"
        assert call_count == 3

    async def test_exhausts_retries_and_raises(self):
        call_count = 0

        async def always_fail():
            nonlocal call_count
            call_count += 1
            raise ConnectionError("always fail")

        with pytest.raises(ConnectionError, match="always fail"):
            await retry_with_backoff(
                always_fail,
                max_retries=2,
                base_delay=0.01,
                max_delay=0.02,
            )
        assert call_count == 3  # 1 initial + 2 retries

    async def test_zero_retries_means_single_attempt(self):
        call_count = 0

        async def fail_once():
            nonlocal call_count
            call_count += 1
            raise ValueError("no retry")

        with pytest.raises(ValueError, match="no retry"):
            await retry_with_backoff(fail_once, max_retries=0, base_delay=0.01)
        assert call_count == 1

    async def test_only_retries_specified_exceptions(self):
        call_count = 0

        async def wrong_error():
            nonlocal call_count
            call_count += 1
            raise TypeError("not retryable")

        with pytest.raises(TypeError):
            await retry_with_backoff(
                wrong_error,
                max_retries=3,
                base_delay=0.01,
                retryable_exceptions=(ConnectionError,),
            )
        assert call_count == 1  # Not retried

    async def test_passes_args_and_kwargs(self):
        async def adder(a, b, extra=0):
            return a + b + extra

        result = await retry_with_backoff(
            adder,
            1,
            2,
            extra=10,
            max_retries=0,
            base_delay=0.01,
        )
        assert result == 13


# ── CircuitBreaker ────────────────────────────────────────────────────


class TestCircuitBreaker:
    def test_starts_closed(self):
        cb = CircuitBreaker(name="test")
        assert cb.state == CircuitState.CLOSED
        assert cb.allow_request() is True

    def test_stays_closed_under_threshold(self):
        cb = CircuitBreaker(name="test", failure_threshold=5)
        for _ in range(4):
            cb.record_failure()
        assert cb.state == CircuitState.CLOSED
        assert cb.allow_request() is True

    def test_opens_at_threshold(self):
        cb = CircuitBreaker(name="test", failure_threshold=3, window_seconds=60.0)
        for _ in range(3):
            cb.record_failure()
        assert cb.state == CircuitState.OPEN
        assert cb.allow_request() is False

    def test_success_resets_to_closed(self):
        cb = CircuitBreaker(name="test", failure_threshold=2)
        cb.record_failure()
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        # Simulate recovery: force half-open
        cb._state = CircuitState.HALF_OPEN
        cb._half_open_in_flight = False

        assert cb.allow_request() is True  # probe allowed
        cb.record_success()
        assert cb.state == CircuitState.CLOSED
        assert cb.allow_request() is True

    def test_half_open_allows_one_probe(self):
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_seconds=0.01)
        cb.record_failure()
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        # Wait for recovery
        time.sleep(0.02)
        assert cb.state == CircuitState.HALF_OPEN

        # First request goes through
        assert cb.allow_request() is True
        # Second request blocked while probe in flight
        assert cb.allow_request() is False

    def test_half_open_probe_failure_reopens(self):
        cb = CircuitBreaker(name="test", failure_threshold=2, recovery_seconds=0.01)
        cb.record_failure()
        cb.record_failure()

        time.sleep(0.02)
        assert cb.state == CircuitState.HALF_OPEN

        cb.allow_request()  # start probe
        cb.record_failure()  # probe fails
        assert cb.state == CircuitState.OPEN

    def test_reset_clears_state(self):
        cb = CircuitBreaker(name="test", failure_threshold=2)
        cb.record_failure()
        cb.record_failure()
        assert cb.state == CircuitState.OPEN

        cb.reset()
        assert cb.state == CircuitState.CLOSED
        assert cb.allow_request() is True

    def test_old_failures_expire_from_window(self):
        cb = CircuitBreaker(
            name="test",
            failure_threshold=3,
            window_seconds=0.05,
        )
        cb.record_failure()
        cb.record_failure()
        time.sleep(0.06)  # Failures expire
        cb.record_failure()
        # Only 1 failure in window — should still be closed
        assert cb.state == CircuitState.CLOSED

    def test_open_rejects_all_requests(self):
        cb = CircuitBreaker(name="test", failure_threshold=1, recovery_seconds=60.0)
        cb.record_failure()
        assert cb.state == CircuitState.OPEN
        for _ in range(10):
            assert cb.allow_request() is False
