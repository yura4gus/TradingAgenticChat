"""Shared helpers for action callbacks."""

from __future__ import annotations

import uuid

from logging_config import get_logger

logger = get_logger(__name__)


def _action_request_meta(kind: str, asset_symbol: str = "") -> tuple[str, dict[str, str]]:
    request_id = uuid.uuid4().hex[:10]
    return request_id, {
        "__request_id": request_id,
        "__request_kind": kind,
        "__asset_symbol": asset_symbol.upper(),
    }


def _log_action_intent(command: str, route: str, handler: str, source: str = "hot_command") -> None:
    logger.info(
        "Intent decision",
        extra={
            "event": "intent_decision",
            "query": command,
            "route": route,
            "handler": handler,
            "source": source,
        },
    )
