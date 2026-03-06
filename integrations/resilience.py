"""Resilience patterns for MCP server integration.

Provides:
  - ``retry_with_backoff()`` — async retry with exponential backoff + jitter
  - ``CircuitBreaker``       — per-endpoint circuit breaker (closed/open/half-open)

No external dependencies (no tenacity).  Uses only stdlib + asyncio.
"""

from __future__ import annotations

import asyncio
import random
import time
from enum import Enum
from typing import Any, Awaitable, Callable

from logging_config import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Retry with exponential backoff
# ---------------------------------------------------------------------------


async def retry_with_backoff(
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    max_retries: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
    jitter: float = 0.25,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    **kwargs: Any,
) -> Any:
    """Execute ``func`` with retry and exponential backoff.

    Args:
        func: Async callable to execute.
        max_retries: Maximum number of retries (0 = no retries, just one attempt).
        base_delay: Initial delay in seconds before first retry.
        max_delay: Maximum delay cap in seconds.
        jitter: Random jitter factor (0.0–1.0) added to delay.
        retryable_exceptions: Tuple of exception types that trigger a retry.

    Returns:
        The return value of ``func``.

    Raises:
        The last exception if all retries are exhausted.
    """
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except retryable_exceptions as exc:
            last_exc = exc
            if attempt == max_retries:
                break

            delay = min(base_delay * (2 ** attempt), max_delay)
            delay += random.uniform(0, jitter * delay)
            logger.debug(
                "Retry attempt %d/%d after %.2fs: %s",
                attempt + 1,
                max_retries,
                delay,
                exc,
                extra={
                    "event": "retry_attempt",
                    "attempt": attempt + 1,
                    "max_retries": max_retries,
                    "delay_s": round(delay, 3),
                },
            )
            await asyncio.sleep(delay)

    raise last_exc  # type: ignore[misc]


# ---------------------------------------------------------------------------
# Circuit Breaker
# ---------------------------------------------------------------------------


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Per-endpoint circuit breaker.

    State machine:
      - CLOSED (normal)    → requests pass through; failures counted
      - OPEN (tripped)     → requests fail immediately; no calls made
      - HALF_OPEN (probing) → one request allowed; success → CLOSED, failure → OPEN

    Args:
        name: Identifier for logging.
        failure_threshold: Number of failures within ``window_seconds`` to trip.
        window_seconds: Sliding window for counting failures.
        recovery_seconds: Time to wait in OPEN state before transitioning to HALF_OPEN.
    """

    def __init__(
        self,
        name: str = "default",
        failure_threshold: int = 5,
        window_seconds: float = 30.0,
        recovery_seconds: float = 60.0,
    ) -> None:
        self.name = name
        self.failure_threshold = failure_threshold
        self.window_seconds = window_seconds
        self.recovery_seconds = recovery_seconds

        self._state = CircuitState.CLOSED
        self._failures: list[float] = []  # timestamps of recent failures
        self._opened_at: float = 0.0
        self._half_open_in_flight = False

    @property
    def state(self) -> CircuitState:
        """Return the current circuit state, auto-transitioning OPEN → HALF_OPEN."""
        if self._state == CircuitState.OPEN:
            if time.monotonic() - self._opened_at >= self.recovery_seconds:
                self._state = CircuitState.HALF_OPEN
                self._half_open_in_flight = False
                logger.info(
                    "Circuit %s: OPEN → HALF_OPEN",
                    self.name,
                    extra={"event": "circuit_half_open", "circuit": self.name},
                )
        return self._state

    def allow_request(self) -> bool:
        """Check if a request is allowed through the circuit.

        Returns:
            True if the request should proceed, False if it should be rejected.
        """
        state = self.state

        if state == CircuitState.CLOSED:
            return True

        if state == CircuitState.HALF_OPEN:
            if not self._half_open_in_flight:
                self._half_open_in_flight = True
                return True
            return False  # Only one probe at a time

        # OPEN
        return False

    def record_success(self) -> None:
        """Record a successful call — resets the circuit to CLOSED."""
        if self._state in (CircuitState.HALF_OPEN, CircuitState.OPEN):
            logger.info(
                "Circuit %s: → CLOSED (success)",
                self.name,
                extra={"event": "circuit_closed", "circuit": self.name},
            )
        self._state = CircuitState.CLOSED
        self._failures.clear()
        self._half_open_in_flight = False

    def record_failure(self) -> None:
        """Record a failed call — may trip the circuit to OPEN."""
        now = time.monotonic()

        if self._state == CircuitState.HALF_OPEN:
            # Probe failed → back to OPEN
            self._state = CircuitState.OPEN
            self._opened_at = now
            self._half_open_in_flight = False
            logger.warning(
                "Circuit %s: HALF_OPEN → OPEN (probe failed)",
                self.name,
                extra={"event": "circuit_open", "circuit": self.name},
            )
            return

        # CLOSED — count failures in window
        cutoff = now - self.window_seconds
        self._failures = [t for t in self._failures if t > cutoff]
        self._failures.append(now)

        if len(self._failures) >= self.failure_threshold:
            self._state = CircuitState.OPEN
            self._opened_at = now
            logger.warning(
                "Circuit %s: CLOSED → OPEN (%d failures in %.0fs)",
                self.name,
                len(self._failures),
                self.window_seconds,
                extra={
                    "event": "circuit_open",
                    "circuit": self.name,
                    "failures": len(self._failures),
                },
            )

    def reset(self) -> None:
        """Force-reset the circuit to CLOSED. Useful in tests."""
        self._state = CircuitState.CLOSED
        self._failures.clear()
        self._half_open_in_flight = False
        self._opened_at = 0.0
