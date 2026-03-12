"""Message bus abstraction — Socket.IO-based message delivery.

Phase 4: ``SocketIOMessageBus`` emits events via python-socketio,
matching the protocol expected by the React frontend client.

Usage::

    from chat.message_bus import bus
    await bus.send_message("Hello")
    await bus.send_widget(html, "DASHBOARD", "ETH")
    await bus.send_state({"event": "request_state", ...})
"""

from __future__ import annotations

import json
import os
import uuid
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


class SocketIOMessageBus(MessageBus):
    """Emits Socket.IO events matching the React frontend chat client protocol."""

    def __init__(self) -> None:
        self._sio: Any = None  # set by server.py after sio is created

    def attach_sio(self, sio: Any) -> None:
        """Attach the Socket.IO server instance (called once at startup)."""
        self._sio = sio

    def _get_sid(self) -> str | None:
        from runtime.session.adapter import get_current_sid

        return get_current_sid()

    def _get_chat_id(self) -> str:
        """Resolve the active chat_id from the current CoinSession."""
        try:
            from runtime.session.adapter import session

            asset = session.get("asset")
            if asset and hasattr(asset, "symbol"):
                from runtime.session.state import get_coin_session

                cs = get_coin_session(asset.symbol)
                return cs.chat_id
        except Exception:
            pass
        return ""

    def _get_asset_symbol(self) -> str:
        """Resolve the active asset symbol from session (user's current tab)."""
        try:
            from runtime.session.adapter import session

            asset = session.get("asset")
            if asset and hasattr(asset, "symbol"):
                return asset.symbol
        except Exception:
            pass
        return ""

    def _get_request_asset(self) -> str:
        """Resolve asset from the currently executing pipeline context.

        Uses a per-Task contextvar set by ``handler_span`` / ``workflow_span``.
        This is scoped to the asyncio Task, so concurrent pipelines for
        different coins each see their own asset — even when the user has
        switched tabs in between.

        Falls back to ``request_state.assetSymbol`` (session-global) if the
        contextvar is not set (e.g., code running outside a handler span).
        """
        try:
            from runtime.requests.context import get_pipeline_asset

            cv = get_pipeline_asset()
            if cv:
                return cv
        except Exception:
            pass
        # Fallback: session-global request_state (unreliable with concurrent pipelines)
        try:
            from runtime.session.adapter import session

            rs = session.get("request_state")
            if rs and isinstance(rs, dict):
                return (rs.get("assetSymbol") or "").upper()
        except Exception:
            pass
        return ""

    def _make_msg(
        self,
        content: str,
        *,
        elements: list[dict] | None = None,
        msg_id: str | None = None,
    ) -> dict:
        return {
            "id": msg_id or uuid.uuid4().hex,
            "chatId": self._get_chat_id(),
            "assetSymbol": self._get_asset_symbol(),
            "content": content,
            "createdAt": _now_iso(),
            "author": "assistant",
            "type": "assistant_message",
            "elements": elements or [],
        }

    async def send_message(self, content: str) -> None:
        sid = self._get_sid()
        logger.info(
            "BUS send_message sid=%s has_sio=%s content_len=%d",
            sid, self._sio is not None, len(content),
        )
        if not sid or not self._sio:
            return

        # Fail-closed: detect cross-coin message delivery.
        # request_asset = the coin this message belongs to (from pipeline context)
        # active_symbol = the coin the user is currently viewing
        request_asset = self._get_request_asset()
        active_symbol = self._get_asset_symbol()
        if request_asset and active_symbol and request_asset != active_symbol:
            logger.warning(
                "Asset mismatch in send_message: msg_asset=%s active=%s content_len=%d",
                request_asset, active_symbol, len(content),
            )
            # Queue to correct CoinSession for hydration replay
            try:
                from runtime.session.state import get_coin_session

                cs = get_coin_session(request_asset)
                cs.append_message({"content": content, "asset": request_asset})
            except Exception:
                logger.debug("Failed to queue mismatched message for %s", request_asset)
            return  # BLOCK: do not send to wrong chat

        msg = self._make_msg(content)
        # Override assetSymbol with request_asset if available (more accurate
        # than active_symbol when request context differs)
        if request_asset:
            msg["assetSymbol"] = request_asset
        await self._sio.emit("new_message", msg, to=sid)

    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        sid = self._get_sid()
        logger.info(
            "BUS send_widget sid=%s has_sio=%s type=%s asset=%s",
            sid, self._sio is not None, widget_type, asset,
        )
        if not sid or not self._sio:
            return
        resolved_asset = (asset or "").upper()

        # Bus-level fail-closed: block widget if its asset differs from the
        # user's active tab.  The higher-level widget_emitter also checks, but
        # this guards against direct bus.send_widget() calls (e.g., hydration
        # edge cases, WidgetBatch fallthrough).
        if resolved_asset:
            active_symbol = self._get_asset_symbol()
            if active_symbol and resolved_asset != active_symbol:
                logger.warning(
                    "BUS asset mismatch in send_widget: widget=%s active=%s type=%s",
                    resolved_asset, active_symbol, widget_type,
                )
                try:
                    from runtime.session.state import get_coin_session

                    cs = get_coin_session(resolved_asset)
                    cs.append_widget({"html": html, "widget_type": widget_type, "asset": resolved_asset})
                except Exception:
                    pass
                return  # BLOCK

        chat_id = self._get_chat_id()
        elements = []
        if html:
            el_id = uuid.uuid4().hex
            elements.append(
                {
                    "id": el_id,
                    "type": "custom",
                    "name": "WidgetCard",
                    "display": "inline",
                    "chatId": chat_id,
                    "assetSymbol": resolved_asset,
                    "props": {
                        "html": html,
                        "widgetType": widget_type,
                        "asset": resolved_asset,
                    },
                }
            )
            # Send element event
            await self._sio.emit("element", elements[0], to=sid)
        msg = self._make_msg(html, elements=elements)
        msg["assetSymbol"] = resolved_asset
        await self._sio.emit("new_message", msg, to=sid)

    # State events that should be blocked on asset mismatch.
    # System events (hydration_start, hydration_complete, chat_state, credits_state, etc.)
    # must always be delivered regardless of active coin.
    _ASSET_GATED_STATE_EVENTS = frozenset({
        "request_state", "process_state", "process_step", "request_record",
    })

    async def send_state(self, payload: dict[str, Any]) -> None:
        sid = self._get_sid()
        logger.info(
            "BUS send_state sid=%s has_sio=%s event=%s",
            sid, self._sio is not None, payload.get("event", "?"),
        )
        if not sid or not self._sio:
            return

        # Fail-closed: block request-specific state events when they belong
        # to a different coin than the user is viewing.  The event is already
        # buffered in the correct CoinSession by the caller (_buffer_state_event).
        # Hydration events are exempt — they're replayed during deliberate coin
        # switches and must always reach the frontend.
        event_type = payload.get("event", "")
        payload_asset = (payload.get("assetSymbol") or "").upper()
        is_hydration = bool(payload.get("isHydration"))
        if (
            event_type in self._ASSET_GATED_STATE_EVENTS
            and payload_asset
            and not is_hydration
        ):
            active_symbol = self._get_asset_symbol()
            if active_symbol and payload_asset != active_symbol:
                logger.warning(
                    "Asset mismatch in send_state: event=%s payload_asset=%s active=%s",
                    event_type, payload_asset, active_symbol,
                )
                return  # BLOCK: event already buffered to CoinSession

        # Inject chatId into state payload if not already present
        if "chatId" not in payload:
            payload = {**payload, "chatId": self._get_chat_id()}
        # Emulate the __RX_STATE__ transport — send as a step output
        step_id = uuid.uuid4().hex
        step = {
            "id": step_id,
            "name": "State",
            "type": "tool",
            "chatId": payload.get("chatId", ""),
            "output": f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}",
            "createdAt": _now_iso(),
        }
        await self._sio.emit("new_message", step, to=sid)

    async def send_step_output(self, name: str, output: str) -> None:
        sid = self._get_sid()
        if not sid or not self._sio:
            return
        step_id = uuid.uuid4().hex
        step = {
            "id": step_id,
            "name": name,
            "type": "tool",
            "output": output,
            "createdAt": _now_iso(),
        }
        await self._sio.emit("new_message", step, to=sid)

    async def ask_action(
        self,
        content: str,
        actions: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        sid = self._get_sid()
        if not sid or not self._sio:
            return None
        # Send message with actions as separate action events
        msg = self._make_msg(content)
        await self._sio.emit("new_message", msg, to=sid)
        for a in actions:
            action_event = {
                "id": uuid.uuid4().hex,
                "name": a.get("name", "action"),
                "label": a.get("label", ""),
                "payload": a.get("payload", {}),
                "tooltip": a.get("tooltip", ""),
                "forId": msg["id"],
            }
            await self._sio.emit("action", action_event, to=sid)
        # Note: In the current implementation, action responses come back via
        # a separate client_message. We don't block here.
        return None

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        sid = self._get_sid()
        if not sid or not self._sio:
            return None
        msg = self._make_msg(content)
        await self._sio.emit("new_message", msg, to=sid)
        # Non-blocking — actual user input comes back through on_message
        return None


class DualWriteMessageBus(MessageBus):
    """Phase 1 bus — delegates to primary AND appends to the EventStore."""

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
        context_id = self._resolve_context()
        if context_id is None:
            return
        try:
            from runtime.contracts import EventEnvelope, EventType
            from runtime.events.event_store import get_event_store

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
        await self._record_event(
            "widget",
            {
                "html": html,
                "widget_type": widget_type,
                "asset": (asset or "").upper(),
            },
        )

    async def send_state(self, payload: dict[str, Any]) -> None:
        await self._primary.send_state(payload)
        event_type = payload.get("event", "request_state")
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
        await self._record_event(
            "action_prompt",
            {
                "content": content,
                "actions": actions,
                "response": result,
            },
        )
        return result

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        result = await self._primary.ask_user(content, timeout)
        await self._record_event(
            "message",
            {
                "content": content,
                "direction": "ask_user",
                "response": result,
            },
        )
        return result


def _default_context_resolver() -> str | None:
    """Resolve current context_id from session."""
    from runtime.session.adapter import session

    asset = session.get("asset")
    if asset and hasattr(asset, "symbol"):
        return f"coin:{asset.symbol}"
    return None


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_primary_bus = SocketIOMessageBus()


def _create_bus() -> MessageBus:
    """Create the appropriate MessageBus based on configuration."""
    if os.environ.get("DUAL_WRITE_EVENTS", "").lower() in ("1", "true", "yes"):
        logger.info("MessageBus: dual-write mode enabled (SocketIO + EventStore)")
        return DualWriteMessageBus(_primary_bus)
    return _primary_bus


bus: MessageBus = _create_bus()


def get_sio_bus() -> SocketIOMessageBus:
    """Return the underlying SocketIO bus for server.py to attach sio."""
    return _primary_bus
