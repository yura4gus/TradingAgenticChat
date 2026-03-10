"""MCP Orchestrator — thin facade delegating to domain providers.

Aggregates data from all providers and builds typed card objects.
Fallback chain: RateXAI MCP servers -> Binance/CoinGecko real data -> LLM research -> demo data.

Phase 2 refactoring: the 1,800-line monolith is now split into four domain providers:
  - ``TechnicalProvider``  — levels & indicators
  - ``OnchainProvider``    — quick stats, flow pressure, whales, token onchain
  - ``SentimentProvider``  — market mood, narrative pulse, global feed
  - ``CompositeProvider``  — BTC analysis, portfolio, auto-widgets
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from integrations.mcp_servers import create_mcp_servers
from logging_config import get_logger
from mcp_bus.composite_provider import CompositeProvider
from mcp_bus.onchain_provider import OnchainProvider
from mcp_bus.sentiment_provider import SentimentProvider
from mcp_bus.technical_provider import TechnicalProvider

if TYPE_CHECKING:
    from llm.research import LLMResearchProvider
    from models.widgets import (
        BtcAnalysisCard,
        FlowPressureCard,
        IndicatorsCard,
        LevelsCard,
        MarketMoodCard,
        NarrativePulseCard,
        PortfolioAnalysisCard,
        QuickStatsCard,
        TokenOnchainCard,
        WhaleTrackerCard,
    )

logger = get_logger(__name__)


class MCPOrchestrator:
    """Orchestrates MCP calls for all widget types.

    Delegates to domain-specific providers while keeping a single public API
    so existing callers (handlers, pipeline, tests) continue to work unchanged.
    """

    def __init__(self) -> None:
        endpoints = {
            "market": os.environ.get("MARKET_DATA_URL", ""),
            "onchain": os.environ.get("ONCHAIN_DATA_URL", ""),
            "social": os.environ.get("NEWS_DATA_URL", ""),
            "indicators": os.environ.get("MARKET_DATA_URL", ""),
            "trading": os.environ.get("FINANCIAL_LAYER_URL", ""),
        }
        self._servers = create_mcp_servers(endpoints)
        self._llm_research: LLMResearchProvider | None = None

        # Domain providers (share servers and llm_research)
        self._technical = TechnicalProvider(self._servers)
        self._onchain = OnchainProvider(self._servers)
        self._sentiment = SentimentProvider(self._servers)
        self._composite = CompositeProvider(
            self._servers,
            technical=self._technical,
            onchain=self._onchain,
            sentiment=self._sentiment,
        )

    # -- LLM research --------------------------------------------------------

    def attach_llm_research(self, provider: LLMResearchProvider) -> None:
        """Attach an LLM research provider for live-model data generation."""
        self._llm_research = provider
        # Propagate to all domain providers
        for p in (self._technical, self._onchain, self._sentiment, self._composite):
            p._llm_research = provider
        logger.info(
            "LLM research provider attached",
            extra={"event": "llm_research_attached", "provider": provider.llm.name},
        )

    @property
    def has_llm_research(self) -> bool:
        return self._llm_research is not None and self._llm_research.is_available

    # -- LLM generation helpers (kept on orchestrator for backward compat) ----

    async def generate_followup(self, question: str, asset: str, widget_context: str = "") -> str:
        """Generate a conversational follow-up via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_followup(question, asset, widget_context)

    async def generate_summary(self, widget_type: str, asset: str, widget_data: dict) -> str:
        """Generate a short summary via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_summary(widget_type, asset, widget_data)

    async def generate_process_update(
        self,
        request_kind: str,
        asset: str,
        current_stage: str,
        recent_stages: list[str] | None = None,
    ) -> str:
        """Generate a compact process update via LLM research."""
        if not self.has_llm_research:
            return ""
        return await self._llm_research.generate_process_update(
            request_kind=request_kind,
            asset=asset,
            current_stage=current_stage,
            recent_stages=recent_stages,
        )

    # -- Technical domain (delegated) ----------------------------------------

    async def get_levels(self, asset: str, price_context: str = "") -> LevelsCard:
        return await self._technical.get_levels(asset, price_context)

    async def get_indicators(
        self, asset: str, timeframe: str = "1h", price_context: str = ""
    ) -> IndicatorsCard:
        return await self._technical.get_indicators(asset, timeframe, price_context)

    # -- Onchain domain (delegated) ------------------------------------------

    async def get_quick_stats(self, asset: str) -> QuickStatsCard:
        return await self._onchain.get_quick_stats(asset)

    async def get_flow_pressure(self, asset: str, price_context: str = "") -> FlowPressureCard:
        return await self._onchain.get_flow_pressure(asset, price_context)

    async def get_whale_tracker(self, asset: str, price_context: str = "") -> WhaleTrackerCard:
        return await self._onchain.get_whale_tracker(asset, price_context)

    async def get_token_onchain(self, asset: str) -> TokenOnchainCard:
        return await self._onchain.get_token_onchain(asset)

    # -- Sentiment domain (delegated) ----------------------------------------

    async def get_market_mood(self, asset: str, price_context: str = "") -> MarketMoodCard:
        return await self._sentiment.get_market_mood(asset, price_context)

    async def get_narrative_pulse(self, narrative: str = "Market") -> NarrativePulseCard:
        return await self._sentiment.get_narrative_pulse(narrative)

    async def get_global_feed(self) -> list[dict]:
        return await self._sentiment.get_global_feed()

    # -- Composite domain (delegated) ----------------------------------------

    async def get_btc_analysis(self, asset: str = "BTC") -> BtcAnalysisCard:
        return await self._composite.get_btc_analysis(asset)

    async def get_portfolio_analysis(self, user_id: str) -> PortfolioAnalysisCard:
        return await self._composite.get_portfolio_analysis(user_id)

    async def get_auto_widgets(self, asset: str) -> dict:
        return await self._composite.get_auto_widgets(asset)

    # -- Backward-compat shim for tests that call _try_llm_widget directly ---

    async def _try_llm_widget(
        self,
        widget_type: str,
        asset: str,
        model_cls: type,
        extra_context: str = "",
    ):
        """Delegate to the technical provider's base method (backward compat)."""
        return await self._technical._try_llm_widget(widget_type, asset, model_cls, extra_context)
