"""Tests for integrations/mcp_servers.py — MCPServerClient and helpers."""

from __future__ import annotations

from integrations.base import IntegrationStatus
from integrations.mcp_servers import MCPServerClient, MCPServerType, create_mcp_servers

# ── MCPServerClient ───────────────────────────────────────────────────


class TestMCPServerClient:
    def test_init_stores_fields(self):
        client = MCPServerClient(
            server_type=MCPServerType.MARKET,
            base_url="http://localhost:8001",
            api_key="test-key",
        )
        assert client.server_type == MCPServerType.MARKET
        assert client.base_url == "http://localhost:8001"
        assert client.api_key == "test-key"
        assert client.name == "mcp_market"
        assert client._connected is False

    def test_init_strips_trailing_slash(self):
        client = MCPServerClient(
            server_type=MCPServerType.ONCHAIN,
            base_url="http://localhost:8002/",
        )
        assert client.base_url == "http://localhost:8002"

    def test_init_empty_url(self):
        client = MCPServerClient(server_type=MCPServerType.SOCIAL)
        assert client.base_url == ""

    async def test_connect_no_url_returns_false(self):
        client = MCPServerClient(server_type=MCPServerType.SOCIAL)
        result = await client.connect()
        assert result is False

    async def test_connect_unreachable_returns_false(self):
        client = MCPServerClient(
            server_type=MCPServerType.MARKET,
            base_url="http://localhost:99999",
        )
        result = await client.connect()
        assert result is False
        assert client._connected is False

    async def test_disconnect_clears_client(self):
        client = MCPServerClient(
            server_type=MCPServerType.MARKET,
            base_url="http://localhost:8001",
        )
        # Force client creation
        _ = client._get_client()
        assert client._client is not None

        await client.disconnect()
        assert client._client is None
        assert client._connected is False

    async def test_health_check_disconnected(self):
        client = MCPServerClient(server_type=MCPServerType.TRADING)
        health = await client.health_check()
        assert health.name == "mcp_trading"
        assert health.status == IntegrationStatus.DISCONNECTED
        assert "Not configured" in health.message

    async def test_call_no_url_returns_none(self):
        client = MCPServerClient(server_type=MCPServerType.INDICATORS)
        result = await client.call("get_rsi", {"asset": "BTC"})
        assert result is None

    async def test_call_unreachable_returns_none(self):
        client = MCPServerClient(
            server_type=MCPServerType.MARKET,
            base_url="http://localhost:99999",
        )
        result = await client.call("get_price", {"asset": "BTC"})
        assert result is None
        assert client._connected is False

    async def test_subscribe_returns_sub_id(self):
        client = MCPServerClient(server_type=MCPServerType.MARKET)
        sub_id = await client.subscribe("price:BTC")
        assert sub_id == "sub_market_price:BTC"

    async def test_unsubscribe_returns_true(self):
        client = MCPServerClient(server_type=MCPServerType.MARKET)
        result = await client.unsubscribe("sub_market_price:BTC")
        assert result is True


# ── create_mcp_servers ────────────────────────────────────────────────


class TestCreateMCPServers:
    def test_creates_all_five_types(self):
        servers = create_mcp_servers()
        assert len(servers) == 5
        for stype in MCPServerType:
            assert stype in servers
            assert isinstance(servers[stype], MCPServerClient)

    def test_assigns_urls_from_endpoints(self):
        endpoints = {
            "market": "http://market:8001",
            "onchain": "http://onchain:8002",
            "social": "",
            "indicators": "http://indicators:8004",
            "trading": "http://trading:8005",
        }
        servers = create_mcp_servers(endpoints)

        assert servers[MCPServerType.MARKET].base_url == "http://market:8001"
        assert servers[MCPServerType.ONCHAIN].base_url == "http://onchain:8002"
        assert servers[MCPServerType.SOCIAL].base_url == ""
        assert servers[MCPServerType.INDICATORS].base_url == "http://indicators:8004"
        assert servers[MCPServerType.TRADING].base_url == "http://trading:8005"

    def test_empty_endpoints_creates_unconfigured_clients(self):
        servers = create_mcp_servers({})
        for server in servers.values():
            assert server.base_url == ""

    def test_none_endpoints_creates_unconfigured_clients(self):
        servers = create_mcp_servers(None)
        for server in servers.values():
            assert server.base_url == ""


# ── MCPServerType enum ────────────────────────────────────────────────


class TestMCPServerType:
    def test_has_five_members(self):
        assert len(MCPServerType) == 5

    def test_values(self):
        assert MCPServerType.ONCHAIN.value == "onchain"
        assert MCPServerType.MARKET.value == "market"
        assert MCPServerType.TRADING.value == "trading"
        assert MCPServerType.SOCIAL.value == "social"
        assert MCPServerType.INDICATORS.value == "indicators"
