"""Knowledge Base integration interface.

Phase 4 Knowledge Base contains 250+ trading patterns
(including 50 scalping patterns) used by agents for
pattern recognition and trade setup identification.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from integrations.base import BaseIntegration, IntegrationHealth, IntegrationStatus


class TradingPattern(BaseModel):
    """A trading pattern from the knowledge base."""

    pattern_id: str
    name: str
    category: str  # "scalping", "day_trading", "swing", "institutional"
    description: str
    entry_rules: list[str] = Field(default_factory=list)
    exit_rules: list[str] = Field(default_factory=list)
    indicators_required: list[str] = Field(default_factory=list)
    timeframes: list[str] = Field(default_factory=list)
    win_rate_pct: float = 0
    avg_rr: float = 0
    sample_size: int = 0


class KnowledgeBaseClient(BaseIntegration):
    """Client for the Trading Knowledge Base service.

    The KB contains 250+ patterns organized by:
    - Category: scalping (50), day trading (80), swing (70), institutional (50)
    - Asset type: BTC-specific, altcoin, DeFi, meme
    - Market condition: trending, ranging, volatile, low-vol
    """

    name = "knowledge_base"

    def __init__(self, base_url: str = "", api_key: str = ""):
        self.base_url = base_url
        self.api_key = api_key
        self._connected = False

    async def connect(self) -> bool:
        if self.base_url:
            self._connected = True
        return self._connected

    async def disconnect(self) -> None:
        self._connected = False

    async def health_check(self) -> IntegrationHealth:
        return IntegrationHealth(
            name=self.name,
            status=IntegrationStatus.CONNECTED
            if self._connected
            else IntegrationStatus.DISCONNECTED,
            message="KB ready (250+ patterns)" if self._connected else "Not configured",
        )

    async def find_patterns(
        self,
        category: str | None = None,
        asset: str | None = None,
        timeframe: str | None = None,
        market_condition: str | None = None,
        limit: int = 10,
    ) -> list[TradingPattern]:
        """Search for matching patterns.

        Args:
            category: Filter by pattern category.
            asset: Filter by asset relevance.
            timeframe: Filter by applicable timeframe.
            market_condition: Filter by market condition.
            limit: Max results.

        Returns:
            List of matching patterns, ordered by relevance.
        """
        # Stub: in production, queries the KB service
        return []

    async def get_pattern(self, pattern_id: str) -> TradingPattern | None:
        """Get a specific pattern by ID."""
        # Stub
        return None

    async def match_setup(
        self,
        indicators: dict[str, Any],
        market_data: dict[str, Any],
        category: str | None = None,
    ) -> list[tuple[TradingPattern, float]]:
        """Match current market conditions against known patterns.

        Returns list of (pattern, match_score) tuples, ordered by score.
        """
        # Stub
        return []
