"""Common helpers shared across state emitter modules.

Extracted from ``state_emitters.py`` in Phase 2 architecture split.
"""

from __future__ import annotations

import uuid
from typing import Any

from runtime.session.bindings import typed_session as ts
from logging_config import get_logger

logger = get_logger(__name__)

# Maximum entries in the request_asset_map before pruning oldest
_REQUEST_ASSET_MAP_MAX = 200


def _buffer_state_event(asset_symbol: str, payload: dict) -> None:
    symbol = (asset_symbol or "").upper()
    if not symbol:
        return
    try:
        from runtime.session.state import get_coin_session

        cs = get_coin_session(symbol)
        cs.buffer_state_event(payload)
    except Exception:
        logger.debug("Failed to buffer state event for %s", symbol)


def _guard_request_asset(request_id: str, asset_symbol: str) -> str:
    """Pin request->asset mapping and prevent cross-session bleed."""
    rid = (request_id or "").strip()
    symbol = (asset_symbol or "").upper().strip()
    if not rid:
        return symbol

    request_asset_map = ts.request_asset_map
    mapped = str(request_asset_map.get(rid, "")).upper().strip()

    if mapped and symbol and mapped != symbol:
        logger.warning(
            "Cross-session bleed prevented",
            extra={
                "event": "request_asset_guard",
                "request_id": rid,
                "mapped_asset": mapped,
                "incoming_asset": symbol,
            },
        )
        return mapped

    if mapped:
        return mapped

    if symbol:
        request_asset_map[rid] = symbol
        if len(request_asset_map) > _REQUEST_ASSET_MAP_MAX:
            oldest = next(iter(request_asset_map.keys()))
            request_asset_map.pop(oldest, None)
        ts.request_asset_map = request_asset_map
    return symbol


def _request_meta(params: dict | None, fallback_kind: str) -> tuple[str, str]:
    source = params or {}
    request_id = str(source.get("__request_id", "")).strip() or uuid.uuid4().hex[:10]
    request_kind = str(source.get("__request_kind", "")).strip() or fallback_kind
    asset_symbol = str(source.get("__asset_symbol", "")).strip().upper()
    if request_id and asset_symbol:
        request_asset_map = ts.request_asset_map
        request_asset_map[request_id] = asset_symbol
        ts.request_asset_map = request_asset_map
    return request_id, request_kind
