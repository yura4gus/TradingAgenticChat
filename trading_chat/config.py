"""Configuration for the Trading Chat library."""

from __future__ import annotations

from dataclasses import dataclass, field

# Default asset when no explicit selection exists.
# Must match frontend constant in frontend-vike/src/lib/constants.ts.
DEFAULT_ASSET_SYMBOL = "BTC"

# ---------------------------------------------------------------------------
# Rate limiting defaults (overridable via env vars)
# ---------------------------------------------------------------------------

RATE_LIMIT_MAX_REQUESTS = 10
"""Maximum requests per sliding window (env: RATE_LIMIT_MAX_REQUESTS)."""

RATE_LIMIT_WINDOW_SECONDS = 60.0
"""Sliding window duration in seconds (env: RATE_LIMIT_WINDOW_SECONDS)."""

# ---------------------------------------------------------------------------
# Coin lock pool cap
# ---------------------------------------------------------------------------

COIN_LOCKS_MAX = 1000
"""Maximum per-coin async locks before LRU eviction (CTX-2)."""

# ---------------------------------------------------------------------------
# LLM cost accounting
# ---------------------------------------------------------------------------

LLM_TOKENS_PER_CREDIT = 1000
"""Tokens consumed per 1 LLM credit charge (tokens // LLM_TOKENS_PER_CREDIT)."""


@dataclass
class TradingChatConfig:
    """Configuration for the TradingChatClient.

    Attributes:
        llm_provider: LLM provider to use: "auto", "claude", "qwen", "demo".
            "auto" tries Claude first, then Qwen, then Demo.
        anthropic_api_key: API key for Claude LLM agent reasoning.
            If empty, agents fall back to rule-based demo plans.
        qwen_base_url: Base URL for Qwen OpenAI-compatible endpoint.
            For Ollama: "http://localhost:11434/v1"
            For vLLM: "http://localhost:8000/v1"
        qwen_model: Qwen model ID (e.g. "qwen3:8b", "qwen2.5:72b").
        qwen_api_key: API key for Qwen endpoint (often "not-needed" for local).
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

    llm_provider: str = "auto"
    anthropic_api_key: str = ""
    qwen_base_url: str = ""
    qwen_model: str = "qwen3:8b"
    qwen_api_key: str = "not-needed"
    financial_layer_url: str = ""
    financial_layer_api_key: str = ""
    mcp_endpoints: dict[str, str] = field(default_factory=dict)
    knowledge_base_url: str = ""
    graphiti_url: str = ""
    default_assets: list[str] = field(default_factory=lambda: ["BTC", "ETH", "SOL", "BNB", "ARB"])
    debug: bool = False
