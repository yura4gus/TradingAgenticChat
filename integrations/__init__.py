"""Integration interfaces for Phase 4 services.

These abstract interfaces define the contracts for connecting
the Trading Chat library to the RateXAI platform services:
- RLM (Recursive Language Models) for 100K+ token contexts
- Knowledge Base (250+ patterns, 50 scalping)
- MCP Servers (5 types: on-chain, market, trading, social, indicators)
- Graphiti (episodic memory for agent context)
"""

from integrations.base import (
    BaseIntegration,
    IntegrationHealth,
    IntegrationStatus,
)
from integrations.graphiti import GraphitiClient
from integrations.knowledge_base import KnowledgeBaseClient
from integrations.mcp_servers import MCPServerClient, MCPServerType
from integrations.rlm import RLMClient

__all__ = [
    "BaseIntegration",
    "IntegrationHealth",
    "IntegrationStatus",
    "RLMClient",
    "KnowledgeBaseClient",
    "MCPServerClient",
    "MCPServerType",
    "GraphitiClient",
]
