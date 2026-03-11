"""Per-request source usage tracker.

Tracks which data providers, LLM calls, and agents were involved in
processing a request. Uses a simple instance-based approach — one tracker
per request, passed through the pipeline.

Phase 2 of Process UX V2.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Generator

from chat.request_record import SourceRecord
from logging_config import get_logger

logger = get_logger(__name__)

# Context-var so any code in the async call chain can access the active tracker
_active_tracker: ContextVar[SourceTracker | None] = ContextVar(
    "source_tracker", default=None
)


def get_tracker() -> SourceTracker | None:
    """Return the currently active SourceTracker (or None)."""
    return _active_tracker.get(None)


class SourceTracker:
    """Collects source usage data for a single request."""

    def __init__(self, request_id: str = "") -> None:
        self.request_id = request_id
        self._calls: list[dict[str, Any]] = []
        self._agents: list[str] = []
        self._total_tokens: int = 0

    # -- Recording API -------------------------------------------------------

    def record_call(
        self,
        provider: str,
        source_type: str = "live",
        *,
        freshness: str = "real-time",
        latency_ms: int = 0,
        tokens: int = 0,
        url: str | None = None,
    ) -> None:
        """Record a data provider or LLM call.

        Args:
            url: Optional source URL for clickable provenance links (#5).
        """
        self._calls.append(
            {
                "provider": provider,
                "source_type": source_type,
                "freshness": freshness,
                "latency_ms": latency_ms,
                "tokens": tokens,
                "url": url,
            }
        )
        self._total_tokens += tokens

    def record_agent(self, agent_name: str) -> None:
        """Record agent involvement."""
        if agent_name and agent_name not in self._agents:
            self._agents.append(agent_name)

    @contextmanager
    def track_call(
        self,
        provider: str,
        source_type: str = "live",
        *,
        freshness: str = "real-time",
    ) -> Generator[dict[str, Any], None, None]:
        """Context manager that auto-records latency."""
        meta: dict[str, Any] = {"tokens": 0}
        start = time.monotonic()
        try:
            yield meta
        finally:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            self.record_call(
                provider,
                source_type,
                freshness=freshness,
                latency_ms=elapsed_ms,
                tokens=meta.get("tokens", 0),
            )

    # -- Aggregation API -----------------------------------------------------

    def get_sources(self) -> list[SourceRecord]:
        """Aggregate calls into SourceRecord list (grouped by provider)."""
        by_provider: dict[str, dict[str, Any]] = {}
        for call in self._calls:
            key = call["provider"]
            if key not in by_provider:
                by_provider[key] = {
                    "provider": key,
                    "source_type": call["source_type"],
                    "freshness": call["freshness"],
                    "calls_count": 0,
                    "tokens_used": 0,
                    "latency_ms": 0,
                    "url": call.get("url"),
                }
            entry = by_provider[key]
            entry["calls_count"] += 1
            entry["tokens_used"] += call.get("tokens", 0)
            entry["latency_ms"] = max(entry["latency_ms"], call.get("latency_ms", 0))
            # Prefer the most specific source type
            if call["source_type"] != "unknown":
                entry["source_type"] = call["source_type"]
            if call["freshness"] != "unknown":
                entry["freshness"] = call["freshness"]
            # #5: Keep first non-null URL for this provider
            if not entry.get("url") and call.get("url"):
                entry["url"] = call["url"]

        return [
            SourceRecord(
                provider=v["provider"],
                source_type=v["source_type"],
                freshness=v["freshness"],
                calls_count=v["calls_count"],
                tokens_used=v["tokens_used"],
                latency_ms=v["latency_ms"],
                url=v.get("url"),
            )
            for v in by_provider.values()
        ]

    def get_agents(self) -> list[str]:
        return list(self._agents)

    def get_data_mode(self) -> str:
        """Determine overall data mode: live / demo / mixed."""
        types = {c["source_type"] for c in self._calls}
        if not types:
            return "unknown"
        if types == {"live"} or types == {"live", "cached"}:
            return "live"
        if types == {"demo"}:
            return "demo"
        return "mixed"

    @property
    def total_tokens(self) -> int:
        return self._total_tokens

    @property
    def total_calls(self) -> int:
        return len(self._calls)


@contextmanager
def request_source_tracker(request_id: str = "") -> Generator[SourceTracker, None, None]:
    """Context manager that sets up a SourceTracker for the current async context."""
    tracker = SourceTracker(request_id)
    token = _active_tracker.set(tracker)
    try:
        yield tracker
    finally:
        _active_tracker.reset(token)
