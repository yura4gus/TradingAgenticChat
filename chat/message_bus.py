"""Message bus abstraction — single point of coupling for message delivery.

Phase 0: ``ChainlitMessageBus`` delegates to ``cl.Message``, ``cl.Step``,
``cl.CustomElement``, ``cl.AskActionMessage``, ``cl.AskUserMessage``,
and the ``__RX_STATE__`` transport hack.

Phase 1: ``DualWriteMessageBus`` wraps the Chainlit bus and also appends
every emission to the EventStore (for audit, replay, and read models).

Usage::

    from chat.message_bus import bus
    await bus.send_message("Hello")
    await bus.send_widget(html, "DASHBOARD", "ETH")
    await bus.send_state({"event": "request_state", ...})
    response = await bus.ask_action("Pick one", [("Yes", "yes"), ("No", "no")])
"""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)


class MessageBus(ABC):
    """Abstract message delivery interface."""

    @abstractmethod
    async def send_message(self, content: str) -> None:
        """Send a plain text/markdown message to the user."""

    @abstractmethod
    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        """Send an HTML widget card to the user."""

    @abstractmethod
    async def send_state(self, payload: dict[str, Any]) -> None:
        """Send a state event via the hidden transport channel (__RX_STATE__)."""

    @abstractmethod
    async def send_step_output(self, name: str, output: str) -> None:
        """Send a tool step with plain output (non-state)."""

    @abstractmethod
    async def ask_action(
        self,
        content: str,
        actions: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Prompt the user with action buttons and return their choice."""

    @abstractmethod
    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        """Prompt the user for free-text input and return their response."""


class ChainlitMessageBus(MessageBus):
    """Default implementation — delegates to Chainlit's message primitives."""

    async def send_message(self, content: str) -> None:
        import chainlit as cl

        await cl.Message(content=content).send()

    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        import chainlit as cl

        resolved_asset = (asset or "").upper()
        elements = []
        if html:
            elements.append(
                cl.CustomElement(
                    name="WidgetCard",
                    props={"html": html, "widgetType": widget_type, "asset": resolved_asset},
                    display="inline",
                )
            )
        await cl.Message(content=html, elements=elements).send()

    async def send_state(self, payload: dict[str, Any]) -> None:
        import chainlit as cl

        async with cl.Step(name="State", type="tool") as step:
            step.output = f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}"

    async def send_step_output(self, name: str, output: str) -> None:
        import chainlit as cl

        async with cl.Step(name=name, type="tool") as step:
            step.output = output

    async def ask_action(
        self,
        content: str,
        actions: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        import chainlit as cl

        cl_actions = [
            cl.Action(
                name=a.get("name", "action"),
                label=a.get("label", ""),
                payload=a.get("payload", {}),
                tooltip=a.get("tooltip", ""),
            )
            for a in actions
        ]
        return await cl.AskActionMessage(content=content, actions=cl_actions).send()

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        import chainlit as cl

        response = await cl.AskUserMessage(content=content, timeout=timeout).send()
        if response and hasattr(response, "content"):
            return response.content
        return None


class DualWriteMessageBus(MessageBus):
    """Phase 1 bus — delegates to Chainlit AND appends to the EventStore.

    The ``context_resolver`` callable returns the current ``context_id``
    string (e.g. ``"coin:ETH"``) from the session.  If it returns None
    or raises, events are still delivered via Chainlit but not stored.
    """

    def __init__(
        self,
        primary: MessageBus,
        context_resolver: callable | None = None,
    ) -> None:
        self._primary = primary
        self._context_resolver = context_resolver or _default_context_resolver

    def _resolve_context(self) -> str | None:
        try:
            return self._context_resolver()
        except Exception:
            return None

    async def _record_event(self, event_type: str, payload: dict[str, Any]) -> None:
        """Append an event to the EventStore (best-effort, never fails delivery)."""
        context_id = self._resolve_context()
        if context_id is None:
            return
        try:
            from trading_chat.contracts import EventEnvelope, EventType
            from trading_chat.event_store import get_event_store

            store = get_event_store()
            event = EventEnvelope(
                context_id=context_id,
                event_type=EventType(event_type),
                payload=payload,
            )
            await store.append(event)
        except Exception:
            logger.debug("DualWrite: failed to record event %s", event_type, exc_info=True)

    async def send_message(self, content: str) -> None:
        await self._primary.send_message(content)
        await self._record_event("message", {"content": content})

    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        await self._primary.send_widget(html, widget_type, asset)
        await self._record_event("widget", {
            "html": html,
            "widget_type": widget_type,
            "asset": (asset or "").upper(),
        })

    async def send_state(self, payload: dict[str, Any]) -> None:
        await self._primary.send_state(payload)
        # Map the payload's "event" field to the right EventType
        event_type = payload.get("event", "request_state")
        # Normalize known state event names
        _STATE_TYPE_MAP = {
            "request_state": "request_state",
            "process_state": "process_state",
            "flow_state": "flow_state",
            "setup_state": "setup_state",
            "pipeline_summary": "pipeline_summary",
            "credits_state": "credits_state",
            "asset_state": "asset_state",
            "profile_state": "profile_state",
            "llm_state": "llm_state",
        }
        mapped = _STATE_TYPE_MAP.get(event_type, "request_state")
        await self._record_event(mapped, payload)

    async def send_step_output(self, name: str, output: str) -> None:
        await self._primary.send_step_output(name, output)
        await self._record_event("step_output", {"name": name, "output": output})

    async def ask_action(
        self,
        content: str,
        actions: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        result = await self._primary.ask_action(content, actions)
        await self._record_event("action_prompt", {
            "content": content,
            "actions": actions,
            "response": result,
        })
        return result

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        result = await self._primary.ask_user(content, timeout)
        await self._record_event("message", {
            "content": content,
            "direction": "ask_user",
            "response": result,
        })
        return result


def _default_context_resolver() -> str | None:
    """Resolve current context_id from the Chainlit session."""
    from chat.session_adapter import session

    asset = session.get("asset")
    if asset and hasattr(asset, "symbol"):
        return f"coin:{asset.symbol}"
    return None


# ---------------------------------------------------------------------------
# Module-level singleton — selected by DUAL_WRITE env var
# ---------------------------------------------------------------------------

def _create_bus() -> MessageBus:
    """Create the appropriate MessageBus based on configuration."""
    primary = ChainlitMessageBus()
    if os.environ.get("DUAL_WRITE_EVENTS", "").lower() in ("1", "true", "yes"):
        logger.info("MessageBus: dual-write mode enabled (Chainlit + EventStore)")
        return DualWriteMessageBus(primary)
    return primary


bus: MessageBus = _create_bus()
