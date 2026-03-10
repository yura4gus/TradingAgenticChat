"""Tests for Phase 4 integration interfaces."""

import pytest

from integrations.base import IntegrationStatus
from integrations.graphiti import GraphitiClient
from integrations.knowledge_base import KnowledgeBaseClient
from integrations.mcp_servers import MCPServerClient, MCPServerType, create_mcp_servers
from integrations.rlm import RLMClient


@pytest.mark.asyncio
async def test_rlm_client_disconnected():
    client = RLMClient()
    health = await client.health_check()
    assert health.status == IntegrationStatus.DISCONNECTED
    assert "Not configured" in health.message


@pytest.mark.asyncio
async def test_rlm_client_stub_analysis():
    client = RLMClient()
    result = await client.analyze_deep_context("BTC", {"price": 68000})
    assert result["status"] == "stub"
    assert result["asset"] == "BTC"


@pytest.mark.asyncio
async def test_knowledge_base_disconnected():
    client = KnowledgeBaseClient()
    health = await client.health_check()
    assert health.status == IntegrationStatus.DISCONNECTED


@pytest.mark.asyncio
async def test_knowledge_base_find_patterns():
    client = KnowledgeBaseClient()
    patterns = await client.find_patterns(category="scalping")
    assert patterns == []  # Stub returns empty


@pytest.mark.asyncio
async def test_mcp_server_types():
    for server_type in MCPServerType:
        client = MCPServerClient(server_type=server_type)
        health = await client.health_check()
        assert health.status == IntegrationStatus.DISCONNECTED
        assert server_type.value in health.name


@pytest.mark.asyncio
async def test_mcp_server_stub_call():
    # Without a base_url, call() returns None (no service to reach)
    client = MCPServerClient(server_type=MCPServerType.ONCHAIN)
    result = await client.call("get_whale_txs", {"asset": "BTC"})
    assert result is None


def test_create_mcp_servers():
    servers = create_mcp_servers()
    assert len(servers) == 5
    assert MCPServerType.ONCHAIN in servers
    assert MCPServerType.MARKET in servers
    assert MCPServerType.TRADING in servers
    assert MCPServerType.SOCIAL in servers
    assert MCPServerType.INDICATORS in servers


def test_create_mcp_servers_with_endpoints():
    servers = create_mcp_servers({"onchain": "http://localhost:8001"})
    assert servers[MCPServerType.ONCHAIN].base_url == "http://localhost:8001"
    assert servers[MCPServerType.MARKET].base_url == ""


@pytest.mark.asyncio
async def test_graphiti_disconnected():
    client = GraphitiClient()
    health = await client.health_check()
    assert health.status == IntegrationStatus.DISCONNECTED


@pytest.mark.asyncio
async def test_graphiti_recall():
    client = GraphitiClient()
    memories = await client.recall("test-user", query="last BTC trade")
    assert memories == []  # Stub returns empty


@pytest.mark.asyncio
async def test_graphiti_user_stats():
    client = GraphitiClient()
    stats = await client.get_user_stats("test-user")
    assert stats["user_id"] == "test-user"
    assert stats["total_trades"] == 0
