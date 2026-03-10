"""Execution state provider.

In production: calls financial layer MCP server for active orders,
pending executions, and order history for the asset.
Falls back to built-in demo data when MCP is unavailable.
"""

from __future__ import annotations

from typing import Any

from logging_config import get_logger

logger = get_logger(__name__)


async def fetch_execution_state(
    user_id: str,
    asset: str,
    mcp: Any | None = None,
) -> dict[str, Any]:
    """Fetch execution state for a user and asset.

    If an MCPOrchestrator is provided, tries the MCP trading server first.
    Falls back to built-in demo data.
    """
    if mcp is not None:
        try:
            from integrations.mcp_servers import MCPServerType

            result = await mcp._server(MCPServerType.TRADING).call(
                "get_execution_state",
                {"user_id": user_id, "asset": asset},
            )
            if result and isinstance(result, dict):
                logger.debug("Execution state from MCP for %s/%s", user_id, asset)
                return result
        except Exception:
            logger.debug("MCP execution fetch failed for %s/%s, using demo", user_id, asset)

    return {
        "active_orders": [],
        "pending_orders": [],
        "recent_fills": [],
        "has_open_position": False,
    }
