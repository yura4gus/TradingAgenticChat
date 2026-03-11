"""Shared base for domain data providers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from integrations.mcp_servers import MCPServerClient, MCPServerType
from logging_config import get_logger
from mcp_bus.market_data import fetch_24h_ticker
from mcp_bus.price_fetcher import build_price_context, fetch_live_price

if TYPE_CHECKING:
    from llm.research import LLMResearchProvider

logger = get_logger(__name__)


class BaseProvider:
    """Mixin with common MCP/LLM/price helpers."""

    def __init__(
        self,
        servers: dict[MCPServerType, MCPServerClient],
        llm_research: LLMResearchProvider | None = None,
    ) -> None:
        self._servers = servers
        self._llm_research = llm_research

    # -- server access -------------------------------------------------------
    def _server(self, stype: MCPServerType) -> MCPServerClient:
        return self._servers[stype]

    # -- LLM helpers ---------------------------------------------------------
    @property
    def has_llm_research(self) -> bool:
        return self._llm_research is not None and self._llm_research.is_available

    def _record_source(
        self,
        provider: str,
        source_type: str = "live",
        *,
        freshness: str = "real-time",
        latency_ms: int = 0,
        tokens: int = 0,
        url: str | None = None,
    ) -> None:
        """Record a source call in the active SourceTracker (if any)."""
        try:
            from chat.source_tracker import get_tracker

            tracker = get_tracker()
            if tracker:
                tracker.record_call(
                    provider, source_type,
                    freshness=freshness, latency_ms=latency_ms, tokens=tokens,
                    url=url,
                )
        except Exception:
            pass

    async def _try_llm_widget(
        self,
        widget_type: str,
        asset: str,
        model_cls: type,
        extra_context: str = "",
    ):
        """Try to generate widget data via LLM research provider."""
        if not self.has_llm_research:
            return None
        from llm.research import WIDGET_SCHEMAS

        schema = WIDGET_SCHEMAS.get(widget_type)
        if not schema:
            return None

        import time as _time

        t0 = _time.monotonic()
        data = await self._llm_research.generate_widget_data(
            widget_type,
            asset,
            schema,
            extra_context,
        )
        latency = int((_time.monotonic() - t0) * 1000)

        if not data:
            return None
        try:
            result = model_cls.model_validate(data)
            if hasattr(result, "meta") and hasattr(result.meta, "data_source"):
                result.meta.data_source = "llm"
            self._record_source(
                f"llm_{widget_type.lower()}",
                "llm",
                freshness="AI-generated",
                latency_ms=latency,
            )
            return result
        except Exception:
            logger.debug("LLM research data failed validation for %s/%s", widget_type, asset)
            return None

    # -- price context -------------------------------------------------------
    async def _ensure_price_context(self, asset: str, price_context: str = "") -> str:
        """Auto-fetch live price context from CoinGecko or Binance if not provided."""
        if price_context:
            return price_context
        live = await fetch_live_price(asset)
        if live and live.get("price"):
            self._record_source("coingecko", "live", freshness="real-time")
            return build_price_context(live)
        ticker = await fetch_24h_ticker(asset)
        if ticker and ticker.get("lastPrice"):
            self._record_source("binance", "live", freshness="real-time")
            try:
                price = float(ticker["lastPrice"])
                change = float(ticker.get("priceChangePercent", 0))
                vol = float(ticker.get("quoteVolume", 0))
                return (
                    f"LIVE MARKET DATA (source: Binance):\n"
                    f"- {asset} current price: ${price:,.2f}\n"
                    f"- 24h change: {change:+.2f}%\n"
                    f"- 24h volume: ${vol:,.0f}\n"
                    f"\nCRITICAL: Use these EXACT values as anchors."
                )
            except (ValueError, TypeError):
                pass
        return ""
