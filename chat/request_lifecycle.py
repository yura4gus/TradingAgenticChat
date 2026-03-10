"""RequestLifecycle — unified request/process state with explicit state machine.

Phase 6: Replaces the dual ``request_state`` / ``process_state`` event system
with a single ``RequestLifecycle`` model that enforces valid state transitions.

The lifecycle is:

    accepted → in_progress → done
                           → stopped
                           → failed

Invalid transitions (e.g. ``done → in_progress``) are logged and rejected.

Usage::

    from chat.request_lifecycle import RequestLifecycle, LifecycleStatus

    lc = RequestLifecycle.create("req-001", "dashboard", "BTC")
    lc = lc.transition("in_progress", stage="Collecting", progress=10)
    lc = lc.transition("done", stage="Ready", progress=100)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)


class LifecycleStatus(str, Enum):
    """Valid states for a request lifecycle."""

    ACCEPTED = "accepted"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    STOPPED = "stopped"
    FAILED = "failed"


# Valid transitions: from_status → set of allowed to_statuses
_VALID_TRANSITIONS: dict[LifecycleStatus, frozenset[LifecycleStatus]] = {
    LifecycleStatus.ACCEPTED: frozenset(
        {LifecycleStatus.IN_PROGRESS, LifecycleStatus.STOPPED, LifecycleStatus.FAILED}
    ),
    LifecycleStatus.IN_PROGRESS: frozenset(
        {LifecycleStatus.IN_PROGRESS, LifecycleStatus.DONE, LifecycleStatus.STOPPED, LifecycleStatus.FAILED}
    ),
    LifecycleStatus.DONE: frozenset(),  # terminal
    LifecycleStatus.STOPPED: frozenset(),  # terminal
    LifecycleStatus.FAILED: frozenset(),  # terminal
}

TERMINAL_STATUSES: frozenset[LifecycleStatus] = frozenset(
    {LifecycleStatus.DONE, LifecycleStatus.STOPPED, LifecycleStatus.FAILED}
)


@dataclass(frozen=True)
class RequestLifecycle:
    """Immutable snapshot of a request's lifecycle state.

    Each ``transition()`` call returns a new instance (immutable pattern).
    Invalid transitions are rejected with a warning log.
    """

    request_id: str
    request_kind: str
    asset_symbol: str
    status: LifecycleStatus
    progress: int  # 0-100
    stages: tuple[str, ...]
    current_stage: str
    mode: str  # "compact" or "expanded"
    created_at: str
    updated_at: str

    @classmethod
    def create(
        cls,
        request_id: str,
        request_kind: str,
        asset_symbol: str,
        *,
        mode: str = "compact",
    ) -> RequestLifecycle:
        """Factory: create a new lifecycle in ACCEPTED state."""
        now = datetime.now(timezone.utc).isoformat()
        return cls(
            request_id=request_id,
            request_kind=request_kind,
            asset_symbol=asset_symbol,
            status=LifecycleStatus.ACCEPTED,
            progress=0,
            stages=(),
            current_stage="",
            mode=mode,
            created_at=now,
            updated_at=now,
        )

    @property
    def is_terminal(self) -> bool:
        return self.status in TERMINAL_STATUSES

    def transition(
        self,
        to_status: str | LifecycleStatus,
        *,
        stage: str = "",
        progress: int | None = None,
        mode: str | None = None,
    ) -> RequestLifecycle:
        """Return a new lifecycle with the given status transition.

        If the transition is invalid, logs a warning and returns self unchanged.
        """
        if isinstance(to_status, str):
            try:
                target = LifecycleStatus(to_status)
            except ValueError:
                logger.warning(
                    "Invalid lifecycle status %r for request %s",
                    to_status,
                    self.request_id,
                )
                return self
        else:
            target = to_status

        allowed = _VALID_TRANSITIONS.get(self.status, frozenset())
        if target not in allowed:
            logger.warning(
                "Invalid lifecycle transition %s → %s for request %s",
                self.status.value,
                target.value,
                self.request_id,
            )
            return self

        new_stages = self.stages
        if stage and stage not in self.stages:
            new_stages = (*self.stages, stage)

        return RequestLifecycle(
            request_id=self.request_id,
            request_kind=self.request_kind,
            asset_symbol=self.asset_symbol,
            status=target,
            progress=max(0, min(100, progress)) if progress is not None else self.progress,
            stages=new_stages,
            current_stage=stage or self.current_stage,
            mode=mode or self.mode,
            created_at=self.created_at,
            updated_at=datetime.now(timezone.utc).isoformat(),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a dict suitable for session storage or event payload."""
        return {
            "requestId": self.request_id,
            "requestKind": self.request_kind,
            "assetSymbol": self.asset_symbol,
            "status": self.status.value,
            "progress": self.progress,
            "stages": list(self.stages),
            "currentStage": self.current_stage,
            "mode": self.mode,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RequestLifecycle:
        """Deserialize from a dict."""
        return cls(
            request_id=str(data.get("requestId", "")),
            request_kind=str(data.get("requestKind", "")),
            asset_symbol=str(data.get("assetSymbol", "")),
            status=LifecycleStatus(data.get("status", "accepted")),
            progress=int(data.get("progress", 0)),
            stages=tuple(str(s) for s in data.get("stages", [])),
            current_stage=str(data.get("currentStage", "")),
            mode=str(data.get("mode", "compact")),
            created_at=str(data.get("createdAt", "")),
            updated_at=str(data.get("updatedAt", "")),
        )
