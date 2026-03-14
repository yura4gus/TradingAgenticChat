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

    def _sid_connected(self, sid: str | None) -> bool:
        if not sid or not self._sio:
            return False
        try:
            if not hasattr(self._sio, "manager"):
                return True
            return bool(self._sio.manager.is_connected(sid, namespace="/"))
        except Exception:
            return True

    def _get_chat_id(self, asset_symbol: str = "") -> str:
        """Resolve chat_id from CoinSession for a specific (or active) asset."""
        try:
            from runtime.session.adapter import session

            symbol = (asset_symbol or "").upper()
            if not symbol:
                asset = session.get("asset")
                if asset and hasattr(asset, "symbol"):
                    symbol = str(asset.symbol or "").upper()
            if symbol:
                from runtime.session.state import get_coin_session

                cs = get_coin_session(symbol)
                return str(cs.chat_id or "")
        except Exception:
            pass
        return ""

    def _get_asset_symbol(self) -> str:
        """Resolve active asset symbol from session."""
        try:
            from runtime.session.adapter import session

            asset = session.get("asset")
            if asset and hasattr(asset, "symbol"):
                return asset.symbol
        except Exception:
            pass
        return ""

    def _asset_for_request(self, request_id: str | None) -> str:
        """Resolve pinned asset symbol for a request_id."""
        rid = (request_id or "").strip()
        if not rid:
            return ""
        try:
            from runtime.session.bindings import typed_session as ts

            return str((ts.request_asset_map or {}).get(rid, "") or "").upper()
        except Exception:
            return ""

    def _resolve_context(
        self,
        *,
        request_id: str | None = None,
        asset_symbol: str = "",
        chat_id: str = "",
    ) -> tuple[str, str]:
        """Resolve non-empty (asset_symbol, chat_id) for all outbound events."""
        rid = (request_id or "").strip()
        resolved_asset = (asset_symbol or "").upper().strip()
        if not resolved_asset and rid:
            resolved_asset = self._asset_for_request(rid)
        if not resolved_asset:
            resolved_asset = (self._get_asset_symbol() or "").upper().strip()

        resolved_chat = (chat_id or "").strip()
        if not resolved_chat:
            resolved_chat = self._get_chat_id(resolved_asset)
        if not resolved_chat:
            resolved_chat = self._get_chat_id()

        return resolved_asset, resolved_chat

    def _make_msg(
        self,
        content: str,
        *,
        elements: list[dict] | None = None,
        msg_id: str | None = None,
        asset_symbol: str = "",
        chat_id: str = "",
    ) -> dict:
        resolved_asset, resolved_chat = self._resolve_context(
            asset_symbol=asset_symbol,
            chat_id=chat_id,
        )
        return {
            "id": msg_id or uuid.uuid4().hex,
            "chatId": resolved_chat,
            "assetSymbol": resolved_asset,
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
            sid,
            self._sio is not None,
            len(content),
        )
        if not sid or not self._sio or not self._sid_connected(sid):
            return
        request_id: str | None = None
        try:
            from chat.persistence_v2 import (
                append_assistant_message_chunk,
                finalize_assistant_message,
                persist_assistant_message,
            )
            from runtime.requests.context import get_current_asset_symbol, get_current_request_id
            from runtime.session.adapter import session

            request_state = session.get("request_state") or {}
            request_id = request_state.get("requestId") if isinstance(request_state, dict) else None
            if not request_id:
                request_id = get_current_request_id() or None
            request_asset = self._asset_for_request(request_id)
            if not request_asset:
                request_asset = (get_current_asset_symbol() or "").upper()
            msg = self._make_msg(
                content,
                asset_symbol=request_asset,
                chat_id=self._get_chat_id(request_asset),
            )
            await self._sio.emit("new_message", msg, to=sid)
            if request_id:
                chunks = [content[i : i + 240] for i in range(0, len(content), 240)] or [""]
                for idx, chunk in enumerate(chunks):
                    await append_assistant_message_chunk(request_id=request_id, chunk=chunk)
                    await self._sio.emit(
                        "message_chunk",
                        {
                            "requestId": request_id,
                            "index": idx,
                            "delta": chunk,
                            "done": idx == (len(chunks) - 1),
                            "createdAt": _now_iso(),
                        },
                        to=sid,
                    )
                await finalize_assistant_message(request_id=request_id)
            else:
                await persist_assistant_message(content=content, request_id=None)
        except Exception:
            msg = self._make_msg(content)
            await self._sio.emit("new_message", msg, to=sid)
            logger.debug("Failed to persist assistant message", exc_info=True)

    async def send_widget(self, html: str, widget_type: str = "", asset: str = "") -> None:
        sid = self._get_sid()
        logger.info(
            "BUS send_widget sid=%s has_sio=%s type=%s asset=%s",
            sid,
            self._sio is not None,
            widget_type,
            asset,
        )
        if not sid or not self._sio or not self._sid_connected(sid):
            return
        resolved_asset, chat_id = self._resolve_context(asset_symbol=asset)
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
        msg = self._make_msg(html, elements=elements, asset_symbol=resolved_asset, chat_id=chat_id)
        msg["assetSymbol"] = resolved_asset
        await self._sio.emit("new_message", msg, to=sid)
        try:
            from chat.persistence_v2 import persist_assistant_message
            from runtime.requests.context import get_current_request_id
            from runtime.session.adapter import session

            request_state = session.get("request_state") or {}
            request_id = request_state.get("requestId") if isinstance(request_state, dict) else None
            if not request_id:
                request_id = get_current_request_id() or None
            widget_stub = f"[widget:{widget_type}]"
            await persist_assistant_message(content=widget_stub, request_id=request_id)
        except Exception:
            logger.debug("Failed to persist widget message", exc_info=True)

    async def send_state(self, payload: dict[str, Any]) -> None:
        sid = self._get_sid()
        logger.info(
            "BUS send_state sid=%s has_sio=%s event=%s",
            sid,
            self._sio is not None,
            payload.get("event", "?"),
        )
        if not sid or not self._sio or not self._sid_connected(sid):
            return
        request_id = str(payload.get("requestId") or "")
        resolved_asset, resolved_chat = self._resolve_context(
            request_id=request_id,
            asset_symbol=str(payload.get("assetSymbol") or ""),
            chat_id=str(payload.get("chatId") or ""),
        )
        payload = {
            **payload,
            "assetSymbol": resolved_asset,
            "chatId": resolved_chat,
        }
        # Emulate the __RX_STATE__ transport — send as a step output
        step_id = uuid.uuid4().hex
        step = {
            "id": step_id,
            "name": "State",
            "type": "tool",
            "chatId": resolved_chat,
            "assetSymbol": resolved_asset,
            "output": f"__RX_STATE__:{json.dumps(payload, separators=(',', ':'))}",
            "createdAt": _now_iso(),
        }
        await self._sio.emit("new_message", step, to=sid)

    async def send_step_output(self, name: str, output: str) -> None:
        sid = self._get_sid()
        if not sid or not self._sio or not self._sid_connected(sid):
            return
        resolved_asset, resolved_chat = self._resolve_context()
        step_id = uuid.uuid4().hex
        step = {
            "id": step_id,
            "name": name,
            "type": "tool",
            "chatId": resolved_chat,
            "assetSymbol": resolved_asset,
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
        if not sid or not self._sio or not self._sid_connected(sid):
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
                "chatId": msg.get("chatId", ""),
                "assetSymbol": msg.get("assetSymbol", ""),
            }
            await self._sio.emit("action", action_event, to=sid)
        # Note: In the current implementation, action responses come back via
        # a separate client_message. We don't block here.
        return None

    async def ask_user(self, content: str, timeout: int = 120) -> str | None:
        sid = self._get_sid()
        if not sid or not self._sio or not self._sid_connected(sid):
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
