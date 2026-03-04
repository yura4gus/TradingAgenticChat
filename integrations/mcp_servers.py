"""MCP Server integration interfaces.

Phase 4 defines 5 MCP server types:
1. On-chain Server — blockchain data, whale tracking, DEX analytics
2. Market Server — prices, orderbook, funding, liquidations
3. Trading Server — execution, positions, orders
4. Social Server — sentiment, CT mentions, news
5. Indicators Server — TA indicators, pattern detection, signals
"""

from __future__ import annotations

import logging
from enum import Enum
from typing import Any

import httpx

from integrations.base import BaseIntegration, IntegrationHealth, IntegrationStatus

logger = logging.getLogger(__name__)


class MCPServerType(str, Enum):
    ONCHAIN = "onchain"
    MARKET = "market"
    TRADING = "trading"
    SOCIAL = "social"
    INDICATORS = "indicators"


class MCPServerClient(BaseIntegration):
    """Generic MCP server client.

    Each MCP server type provides different data:
    - ONCHAIN: whale_txs, smart_money, dex_volume, liquidity, token_safety
    - MARKET: price, orderbook, funding_rate, liquidations, open_interest
    - TRADING: execute_order, positions, orders, fills, balances
    - SOCIAL: sentiment_score, ct_mentions, news_feed, trending_topics
    - INDICATORS: rsi, macd, ema, bollinger, volume_profile, patterns
    """

    def __init__(
        self,
        server_type: MCPServerType,
        base_url: str = "",
        api_key: str = "",
    ):
        self.server_type = server_type
        self.name = f"mcp_{server_type.value}"
        self.base_url = base_url.rstrip("/") if base_url else ""
        self.api_key = api_key
        self._connected = False
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers: dict[str, str] = {"Accept": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=5.0,
                headers=headers,
            )
        return self._client

    async def connect(self) -> bool:
        if not self.base_url:
            return False
        try:
            client = self._get_client()
            resp = await client.get("/health")
            self._connected = resp.status_code < 500
        except Exception:
            # Service not reachable — that's OK, we fall back to mock
            self._connected = False
        return self._connected

    async def disconnect(self) -> None:
        self._connected = False
        if self._client:
            await self._client.aclose()
            self._client = None

    async def health_check(self) -> IntegrationHealth:
        return IntegrationHealth(
            name=self.name,
            status=IntegrationStatus.CONNECTED
            if self._connected
            else IntegrationStatus.DISCONNECTED,
            message=f"{self.server_type.value} MCP ready" if self._connected else "Not configured",
        )

    async def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Call an MCP server method via JSON-RPC over HTTP.

        Makes a POST request to the server's base URL with a JSON-RPC
        style payload.  Returns the ``result`` field from the response,
        or ``None`` if the service is unreachable / returns an error.
        """
        if not self.base_url:
            return None

        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": 1,
        }

        try:
            client = self._get_client()
            resp = await client.post("/rpc", json=payload)
            resp.raise_for_status()
            data = resp.json()
            if "error" in data:
                logger.warning("MCP %s.%s error: %s", self.server_type.value, method, data["error"])
                return None
            self._connected = True
            return data.get("result")
        except Exception as exc:
            logger.debug("MCP %s.%s unreachable: %s", self.server_type.value, method, exc)
            self._connected = False
            return None

    async def subscribe(self, channel: str, callback: Any = None) -> str:
        """Subscribe to a real-time data channel.

        Args:
            channel: Channel name (e.g., "price:BTC", "whale_alerts").
            callback: Async callback function for updates.

        Returns:
            Subscription ID.
        """
        # Stub
        return f"sub_{self.server_type.value}_{channel}"

    async def unsubscribe(self, subscription_id: str) -> bool:
        """Unsubscribe from a data channel."""
        # Stub
        return True


def create_mcp_servers(
    endpoints: dict[str, str] | None = None,
) -> dict[MCPServerType, MCPServerClient]:
    """Create all 5 MCP server clients from endpoint configuration.

    Args:
        endpoints: Dict mapping server type name to URL.
            Keys: "onchain", "market", "trading", "social", "indicators"
    """
    endpoints = endpoints or {}
    servers = {}

    for server_type in MCPServerType:
        url = endpoints.get(server_type.value, "")
        servers[server_type] = MCPServerClient(
            server_type=server_type,
            base_url=url,
        )

    return servers
