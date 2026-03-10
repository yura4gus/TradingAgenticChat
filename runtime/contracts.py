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
from datetime import datetime, timezone
from enum import Enum
from typing import Any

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
