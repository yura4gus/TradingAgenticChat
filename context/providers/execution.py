"""Execution state provider.

In production: calls financial layer API for active orders,
pending executions, and order history for the asset.
Stub implementation returns realistic demo data.
"""

from __future__ import annotations

from typing import Any


async def fetch_execution_state(user_id: str, asset: str) -> dict[str, Any]:
    """Fetch execution state for a user and asset.

    TODO: Replace with real financial layer API call.
    """
    return {
        "active_orders": [],
        "pending_orders": [],
        "recent_fills": [],
        "has_open_position": False,
    }
