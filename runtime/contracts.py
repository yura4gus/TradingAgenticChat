"""Event and command envelope contracts for the v2 API.

These Pydantic models define the wire format for all communication between
frontend and backend:

- ``EventEnvelope`` — backend → frontend (state changes, messages, widgets)
- ``CommandEnvelope`` — frontend → backend (user messages, actions, cancel)

Every event/command carries a ``context_id`` so the system can enforce
context isolation and immutable request→context bindings.

Canonical location: ``runtime.contracts``
Backward-compatible import: ``trading_chat.contracts``
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Protocol, TypedDict, runtime_checkable

from pydantic import BaseModel, Field

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class EventType(str, Enum):
    """Types of events the backend can emit."""

    # Domain state
    REQUEST_STATE = "request_state"
    PROCESS_STATE = "process_state"
    FLOW_STATE = "flow_state"
    SETUP_STATE = "setup_state"
    PIPELINE_SUMMARY = "pipeline_summary"
    CREDITS_STATE = "credits_state"
    ASSET_STATE = "asset_state"
    PROFILE_STATE = "profile_state"
    LLM_STATE = "llm_state"

    # Chat
    MESSAGE = "message"
    WIDGET = "widget"
    STEP_OUTPUT = "step_output"
    ACTION_PROMPT = "action_prompt"

    # Lifecycle
    CONTEXT_SWITCH = "context_switch"
    SESSION_START = "session_start"
    SESSION_END = "session_end"


class CommandType(str, Enum):
    """Types of commands the frontend can send."""

    MESSAGE = "message"
    ACTION = "action"
    CANCEL = "cancel"
    CONTEXT_SWITCH = "context_switch"


class TerminalStatus(str, Enum):
    """Terminal statuses for requests — exactly-once enforcement."""

    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    STOPPED = "stopped"


# ---------------------------------------------------------------------------
# Envelopes
# ---------------------------------------------------------------------------


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_id() -> str:
    return uuid.uuid4().hex


class EventEnvelope(BaseModel):
    """A single event emitted by the backend.

    Events are append-only: once written, they are never modified.
    The ``event_id`` is globally unique.  The ``context_id`` ties
    the event to a specific context (``coin:ETH``, ``portfolio:main``, etc.).
    """

    event_id: str = Field(default_factory=_new_id)
    context_id: str
    event_type: EventType
    payload: dict[str, Any] = Field(default_factory=dict)
    request_id: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)

    model_config = {"frozen": True}


# ---------------------------------------------------------------------------
# Typed contracts — Phase 7: mandatory interface layer
# ---------------------------------------------------------------------------


class RequestMeta(TypedDict, total=False):
    """Typed envelope for the request metadata dict passed between components.

    Every handler, service, and workflow receives this as ``params``.
    ``__request_id`` and ``__request_kind`` are always present;
    ``__asset_symbol`` is populated when an asset context is known.
    """

    __request_id: str
    __request_kind: str
    __asset_symbol: str


class ProcessStatePayload(TypedDict, total=False):
    """Wire shape of a ``process_state`` event emitted to the frontend.

    Typed replacement for the ad-hoc dicts built in ``state_emitters.py``.
    """

    event: Literal["process_state"]
    requestId: str
    requestKind: str
    status: str
    progress: int
    assetSymbol: str
    stage: str
    mode: str
    taskHeader: str
    compactStatus: str
    contextLine: str
    expandedSteps: list[str]
    widgetAssemblyStates: list[str]
    finalCompletion: list[str]


class HydrationPayload(TypedDict, total=False):
    """Wire shape of a ``hydration_complete`` event."""

    event: Literal["hydration_complete"]
    isHydration: Literal[True]
    assetSymbol: str
    widgetCount: int
    eventCount: int


@runtime_checkable
class HandlerFn(Protocol):
    """Protocol for domain handler functions.

    All handlers accept an asset, a user profile, and an optional request
    metadata dict.  The ``Protocol`` makes the contract enforceable at
    type-check time (mypy / pyright).
    """

    async def __call__(
        self,
        asset: Any,
        profile: Any,
        params: dict[str, Any] | None = ...,
    ) -> None: ...


@runtime_checkable
class WorkflowFn(Protocol):
    """Protocol for workflow entry-point functions.

    Workflows receive the resolved asset, profile, request_id, and
    request_kind — all extracted from ``RequestMeta`` by the calling handler.
    """

    async def __call__(
        self,
        asset: Any,
        profile: Any,
        request_id: str,
        request_kind: str,
    ) -> Any: ...


@dataclass(frozen=True, slots=True)
class WorkflowResult:
    """Generic outcome of a workflow execution.

    Workflows already define their own result types (``DashboardResult``,
    ``AnalyzeResult``, ``TradePlanResult``).  ``WorkflowResult`` captures
    the observability envelope around any of them.
    """

    workflow: str
    request_id: str
    asset_symbol: str
    success: bool
    elapsed_ms: float
    error: str | None = None
    inner: Any = None  # the workflow-specific result object


class CommandEnvelope(BaseModel):
    """A single command from the frontend.

    Every command carries an ``idempotency_key`` so duplicates can be
    detected and dropped.  The ``context_id`` declares which context
    the command targets.
    """

    command_id: str = Field(default_factory=_new_id)
    context_id: str
    command_type: CommandType
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str = Field(default_factory=_new_id)

    model_config = {"frozen": True}
