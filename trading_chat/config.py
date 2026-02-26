"""Configuration for the Trading Chat library."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TradingChatConfig:
    """Configuration for the TradingChatClient.

    Attributes:
        anthropic_api_key: API key for Claude LLM agent reasoning.
            If empty, agents fall back to rule-based demo plans.
        financial_layer_url: URL of the financial execution layer API.
            In production: the Go backend at POST /api/execute.
        financial_layer_api_key: API key for the financial layer.
        mcp_endpoints: Override URLs for MCP server endpoints.
            Keys: "onchain", "market", "trading", "social", "indicators"
        knowledge_base_url: URL for the Phase 4 knowledge base service.
        graphiti_url: URL for the Graphiti memory service.
        default_assets: Default asset list for chat profiles.
        debug: Enable debug logging.
    """

    anthropic_api_key: str = ""
    financial_layer_url: str = ""
    financial_layer_api_key: str = ""
    mcp_endpoints: dict[str, str] = field(default_factory=dict)
    knowledge_base_url: str = ""
    graphiti_url: str = ""
    default_assets: list[str] = field(default_factory=lambda: ["BTC", "ETH", "SOL", "BNB", "ARB"])
    debug: bool = False
