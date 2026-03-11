"""In-process async task queue for LLM and execution workloads.

Provides bounded concurrency control for expensive operations (LLM calls,
trade execution) to prevent resource exhaustion under load.

Usage::

    from chat.task_queue import task_queue

    result = await task_queue.submit("llm", llm.generate(system=..., user_message=...))
    result = await task_queue.submit("execution", financial_layer.execute_plan(plan))

Queue types:
  - ``llm``       — LLM inference calls (bounded to N concurrent)
  - ``execution`` — Trade execution calls (bounded to M concurrent)
  - ``default``   — Everything else (generous limit)

When the queue is full, ``submit()`` awaits until a slot opens.
This is an in-process solution; for multi-instance deployments,
replace with Celery/RQ/ARQ backed by Redis.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any, Awaitable, TypeVar

from logging_config import get_logger

logger = get_logger(__name__)

T = TypeVar("T")

# ---------------------------------------------------------------------------
# Queue configuration (overridable via env vars)
# ---------------------------------------------------------------------------

_LLM_CONCURRENCY = int(os.environ.get("TASK_QUEUE_LLM_CONCURRENCY", "3"))
_EXEC_CONCURRENCY = int(os.environ.get("TASK_QUEUE_EXEC_CONCURRENCY", "2"))
_DEFAULT_CONCURRENCY = int(os.environ.get("TASK_QUEUE_DEFAULT_CONCURRENCY", "10"))


class _QueueStats:
    """Per-queue statistics."""

    __slots__ = ("submitted", "completed", "failed", "total_wait_ms", "total_exec_ms")

    def __init__(self) -> None:
        self.submitted = 0
        self.completed = 0
        self.failed = 0
        self.total_wait_ms = 0.0
        self.total_exec_ms = 0.0


class TaskQueue:
    """Bounded async task queue with per-type concurrency limits."""

    def __init__(self) -> None:
        self._semaphores: dict[str, asyncio.Semaphore] = {
            "llm": asyncio.Semaphore(_LLM_CONCURRENCY),
            "execution": asyncio.Semaphore(_EXEC_CONCURRENCY),
            "default": asyncio.Semaphore(_DEFAULT_CONCURRENCY),
        }
        self._stats: dict[str, _QueueStats] = {
            name: _QueueStats() for name in self._semaphores
        }

    async def submit(self, queue_name: str, coro: Awaitable[T]) -> T:
        """Submit a coroutine to the named queue.

        Awaits until a concurrency slot is available, then runs the coroutine.
        Returns the coroutine's result or re-raises its exception.
        """
        sem = self._semaphores.get(queue_name)
        if sem is None:
            sem = self._semaphores["default"]
            queue_name = "default"

        stats = self._stats[queue_name]
        stats.submitted += 1
        wait_start = time.monotonic()

        async with sem:
            wait_ms = (time.monotonic() - wait_start) * 1000
            stats.total_wait_ms += wait_ms

            if wait_ms > 100:
                logger.info(
                    "Task queue %s: waited %.0fms for slot",
                    queue_name, wait_ms,
                )

            exec_start = time.monotonic()
            try:
                result = await coro
                stats.completed += 1
                return result
            except Exception:
                stats.failed += 1
                raise
            finally:
                exec_ms = (time.monotonic() - exec_start) * 1000
                stats.total_exec_ms += exec_ms

    def get_stats(self) -> dict[str, dict[str, Any]]:
        """Return queue statistics for monitoring."""
        result = {}
        for name, stats in self._stats.items():
            sem = self._semaphores[name]
            result[name] = {
                "submitted": stats.submitted,
                "completed": stats.completed,
                "failed": stats.failed,
                "active": sem._value if hasattr(sem, "_value") else -1,
                "avg_wait_ms": (
                    stats.total_wait_ms / stats.submitted
                    if stats.submitted > 0
                    else 0
                ),
                "avg_exec_ms": (
                    stats.total_exec_ms / max(stats.completed + stats.failed, 1)
                ),
            }
        return result


# Module-level singleton
task_queue = TaskQueue()
