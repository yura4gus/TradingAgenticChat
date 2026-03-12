"""Widget emission — send_widget, WidgetBatch, helpers.

Extracted from ``state_emitters.py`` in Phase 2 architecture split.
"""

from __future__ import annotations

from typing import Any

from chat.handlers.emitter_common import _buffer_state_event, logger
from chat.message_bus import bus
from runtime.session.bindings import typed_session as ts
from widgets.html.contract import WidgetOutput


async def send_widget(
    html: str | WidgetOutput, widget_type: str = "", asset: str = ""
) -> None:
    """Send a widget as inline HTML content."""
    if isinstance(html, WidgetOutput):
        wo = html
        html = wo.html
        widget_type = widget_type or wo.widget_type
        asset = asset or wo.asset

    resolved_asset = (asset or "").upper()
    if resolved_asset:
        active_asset = ts.asset
        active_symbol = active_asset.symbol if active_asset else ""
        if active_symbol and resolved_asset != active_symbol:
            logger.warning(
                "Asset mismatch in send_widget: widget=%s active=%s type=%s",
                resolved_asset,
                active_symbol,
                widget_type,
                extra={
                    "event": "asset_mismatch_widget",
                    "widget_asset": resolved_asset,
                    "active_asset": active_symbol,
                    "widget_type": widget_type,
                },
            )
            # P0.1: Fail-closed — queue widget to correct CoinSession for
            # later hydration replay instead of sending to the wrong chat.
            try:
                from runtime.session.state import get_coin_session

                cs = get_coin_session(resolved_asset)
                if isinstance(html, str) and html.strip():
                    html = f'<div data-asset="{resolved_asset}" data-widget-type="{widget_type}">{html}</div>'
                cs.append_widget(
                    {
                        "html": html,
                        "widget_type": widget_type,
                        "asset": resolved_asset,
                    }
                )
            except Exception:
                logger.debug("Failed to queue mismatched widget for %s", resolved_asset)
            return  # BLOCK: do not send to wrong chat

    if resolved_asset and isinstance(html, str) and html.strip():
        html = f'<div data-asset="{resolved_asset}" data-widget-type="{widget_type}">{html}</div>'

    logger.info(
        "Widget rendered",
        extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
    )

    if resolved_asset:
        try:
            from runtime.session.state import get_coin_session

            cs = get_coin_session(resolved_asset)
            cs.append_widget(
                {
                    "html": html,
                    "widget_type": widget_type,
                    "asset": resolved_asset,
                }
            )
        except Exception:
            logger.debug("Failed to track widget in CoinSession for %s", resolved_asset)

    await bus.send_widget(html, widget_type, resolved_asset)


def _widget_sources(payloads: dict[str, object]) -> dict[str, str]:
    """Extract data source label for each widget payload."""
    result: dict[str, str] = {}
    for key, payload in payloads.items():
        src = ""
        if hasattr(payload, "meta") and hasattr(payload.meta, "data_source"):
            src = payload.meta.data_source or ""
        if not src and hasattr(payload, "__dict__"):
            src = getattr(payload, "data_source", "")
        result[key] = src or "unknown"
    return result


def _widget_completeness(payloads: dict[str, object]) -> dict[str, float]:
    result: dict[str, float] = {}
    for key, payload in payloads.items():
        if hasattr(payload, "model_dump"):
            data = payload.model_dump()
        elif isinstance(payload, dict):
            data = payload
        elif hasattr(payload, "__dict__"):
            data = vars(payload)
        else:
            result[key] = 1.0
            continue

        if not isinstance(data, dict) or not data:
            result[key] = 0.0
            continue

        total = 0
        filled = 0
        for value in data.values():
            total += 1
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            if isinstance(value, (list, dict)) and len(value) == 0:
                continue
            filled += 1
        result[key] = round(filled / max(1, total), 3)
    return result


class WidgetBatch:
    """Collect multiple widgets and send them in a single assistant message."""

    def __init__(self) -> None:
        self._widgets: list[tuple[str, str, str]] = []
        self._lines: list[str] = []

    def add_widget(
        self, html: str | WidgetOutput, widget_type: str = "", asset: str = ""
    ) -> None:
        if isinstance(html, WidgetOutput):
            wo = html
            html = wo.html
            widget_type = widget_type or wo.widget_type
            asset = asset or wo.asset
        logger.info(
            "Widget rendered",
            extra={"event": "widget_rendered", "widget_type": widget_type, "asset": asset},
        )
        self._widgets.append((html, widget_type, asset))

    def add_note(self, text: str) -> None:
        self._lines.append(text)

    async def send(self, *, actions: list[dict] | None = None) -> None:
        for html, widget_type, asset in self._widgets:
            # P0.1: Apply same fail-closed mismatch check as send_widget()
            resolved = (asset or "").upper()
            if resolved:
                active_asset = ts.asset
                active_sym = active_asset.symbol if active_asset else ""
                if active_sym and resolved != active_sym:
                    logger.warning(
                        "Asset mismatch in WidgetBatch.send: widget=%s active=%s type=%s",
                        resolved, active_sym, widget_type,
                        extra={"event": "asset_mismatch_widget_batch",
                               "widget_asset": resolved, "active_asset": active_sym},
                    )
                    try:
                        from runtime.session.state import get_coin_session
                        cs = get_coin_session(resolved)
                        cs.append_widget({"html": html, "widget_type": widget_type, "asset": resolved})
                    except Exception:
                        pass
                    continue  # skip sending to wrong chat
            await bus.send_widget(html, widget_type, asset)
        content = "\n\n".join(self._lines)
        if actions:
            await bus.ask_action(content, actions)
        elif content:
            await bus.send_message(content)
