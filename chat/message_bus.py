"""Message bus abstraction — single point of coupling for message delivery.

Phase 0: ``ChainlitMessageBus`` delegates to ``cl.Message``, ``cl.Step``,
``cl.CustomElement``, ``cl.AskActionMessage``, ``cl.AskUserMessage``,
and the ``__RX_STATE__`` transport hack.

Phase 1+: Swap to ``EventStoreMessageBus`` that writes to the EventStore
and streams via WebSocket.

Usage::

    from chat.message_bus import bus
    await bus.send_message("Hello")
    await bus.send_widget(html, "DASHBOARD", "ETH")
    await bus.send_state({"event": "request_state", ...})
    response = await bus.ask_action("Pick one", [("Yes", "yes"), ("No", "no")])
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from typing import Any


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


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

bus: MessageBus = ChainlitMessageBus()
