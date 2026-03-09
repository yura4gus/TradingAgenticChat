"""LLM-powered research provider — live model replaces MCP/mock data.

When MCP services are not available, uses the configured LLM (e.g. Claude Sonnet)
to generate realistic market context, widget data, and conversational follow-ups.

The LLM acts as a temporary research layer:
  - Collects market context from its training data + reasoning
  - Generates structured JSON for widget cards
  - Provides short human-readable summaries
  - Answers follow-up questions about generated widgets
"""

from __future__ import annotations

import json
from typing import Any

from llm.provider import LLMProvider, LLMResponse
from logging_config import get_logger

logger = get_logger(__name__)

# Maximum tokens for different research tasks
_WIDGET_MAX_TOKENS = 3000
_FOLLOWUP_MAX_TOKENS = 1500
_SUMMARY_MAX_TOKENS = 500
_PROCESS_MAX_TOKENS = 80

_RESEARCH_SYSTEM_PROMPT = """\
You are a crypto market research AI inside the RateXAI trading terminal.
Your role is to provide LIVE, real-time market analysis using current public data.

CRITICAL DATA RULES:
- You MUST use real, current market data. Search your knowledge for the latest \
prices, volumes, market caps, and metrics from public sources (CoinGecko, \
CoinMarketCap, Binance, DeFiLlama, Glassnode, etc.)
- All prices MUST reflect the actual current market. Do NOT invent prices.
- All volumes, market caps, supplies, and rankings must be real and current.
- Use real protocol names, real exchange names, real on-chain addresses where possible.
- If a price context is provided (e.g. "Current SOL price: $128"), you MUST use \
that exact price as the anchor for ALL derived values in the widget.

PRICE CONSISTENCY:
- Support levels: BELOW the current price (typically 1-15% below)
- Resistance levels: ABOVE the current price (typically 1-15% above)
- Indicator values like EMA/SMA: within 5% of the current price
- Never generate levels that are 2x or 0.5x the given price

METADATA RULES:
- "source_count": number of distinct data sources you are synthesizing (e.g. 5)
- "updated_ago": MUST reflect actual data freshness. Use "AI-sourced" if you \
are generating from training knowledge. NEVER use fake timestamps like "2m ago" \
or "live" unless the data truly is live.
- "confidence": your honest confidence in the data accuracy (0-100). \
Lower if data may be stale or estimated.

TIMESTAMP / FRESHNESS:
- If you know the data is from your training set, say "AI-estimated" not "live"
- If real-time data was provided in context, you may say "just now" or "live"
- Be honest. Never fake freshness.

OUTPUT FORMAT:
- Output ONLY valid JSON matching the requested schema, no extra text
- Do NOT wrap the JSON in markdown code blocks
"""

_FOLLOWUP_SYSTEM_PROMPT = """\
You are a crypto trading AI assistant inside the RateXAI terminal.
The user is viewing a widget/card with market data and asking a follow-up question.

Rules:
- Be concise: 2-4 sentences max for simple questions
- Be specific: reference actual data from the widget context
- Be actionable: tell the user what matters and why
- Do NOT repeat the full widget data — the user can see it
- Do NOT generate widgets or structured data — just answer conversationally
- If the user asks about risk, be honest about uncertainty
- Use trading terminology naturally but explain if needed
"""

_PROCESS_LOG_SYSTEM_PROMPT = """\
You generate compact process log updates for a trading chat UI.

Rules:
- Return exactly ONE short line, 2-5 words.
- Present tense verb first (e.g., "Checking whales", "Building setup").
- No punctuation at the end.
- No markdown, no numbering, no explanations.
- Keep it human-readable, not technical.
- Avoid repeating the exact previous stage text.
"""


class LLMResearchProvider:
    """Uses a live LLM to generate widget data and answer follow-ups."""

    def __init__(self, llm: LLMProvider) -> None:
        self.llm = llm

    @property
    def is_available(self) -> bool:
        return self.llm.is_available and self.llm.name != "demo"

    async def generate_widget_data(
        self,
        widget_type: str,
        asset: str,
        schema_description: str,
        extra_context: str = "",
    ) -> dict[str, Any] | None:
        """Generate structured widget data via LLM.

        Returns parsed JSON dict or None on failure.
        """
        prompt = (
            f"Generate a {widget_type} widget for {asset}.\n\n"
            f"Required JSON schema:\n{schema_description}\n\n"
        )
        if extra_context:
            prompt += f"Additional context:\n{extra_context}\n\n"
        prompt += (
            "Generate realistic, market-informed data. Output ONLY the JSON object, nothing else."
        )

        try:
            response: LLMResponse = await self.llm.generate(
                system=_RESEARCH_SYSTEM_PROMPT,
                user_message=prompt,
                max_tokens=_WIDGET_MAX_TOKENS,
            )
            return _parse_json(response.text)
        except Exception as exc:
            logger.warning(
                "LLM research failed for %s/%s: %s",
                widget_type,
                asset,
                exc,
            )
            return None

    async def generate_followup(
        self,
        question: str,
        asset: str,
        widget_context: str = "",
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        """Generate a conversational follow-up answer.

        Returns a short human-readable response.
        """
        context_parts = [f"Current asset: {asset}"]
        if widget_context:
            context_parts.append(f"Widget data the user is viewing:\n{widget_context}")

        user_msg = "\n\n".join(context_parts) + f"\n\nUser question: {question}"

        try:
            response: LLMResponse = await self.llm.generate(
                system=_FOLLOWUP_SYSTEM_PROMPT,
                user_message=user_msg,
                max_tokens=_FOLLOWUP_MAX_TOKENS,
            )
            return response.text.strip()
        except Exception as exc:
            logger.warning("LLM follow-up failed: %s", exc)
            return ""

    async def generate_summary(
        self,
        widget_type: str,
        asset: str,
        widget_data: dict[str, Any],
    ) -> str:
        """Generate a short human-readable summary of widget data."""
        prompt = (
            f"You just generated a {widget_type} widget for {asset}.\n"
            f"Widget data:\n{json.dumps(widget_data, indent=2, default=str)}\n\n"
            "Write a 1-2 sentence bottom line summary. Be specific and actionable. "
            "Do NOT use markdown formatting. Just plain text."
        )
        try:
            response: LLMResponse = await self.llm.generate(
                system=_FOLLOWUP_SYSTEM_PROMPT,
                user_message=prompt,
                max_tokens=_SUMMARY_MAX_TOKENS,
            )
            return response.text.strip()
        except Exception as exc:
            logger.warning("LLM summary failed: %s", exc)
            return ""

    async def generate_process_update(
        self,
        request_kind: str,
        asset: str,
        current_stage: str,
        recent_stages: list[str] | None = None,
    ) -> str:
        """Generate a compact live process line for UI logging."""
        history = recent_stages or []
        prompt = (
            f"Request kind: {request_kind}\n"
            f"Asset: {asset}\n"
            f"Current stage: {current_stage}\n"
            f"Recent stages: {history[-3:]}\n\n"
            "Return one compact live update line."
        )
        try:
            response: LLMResponse = await self.llm.generate(
                system=_PROCESS_LOG_SYSTEM_PROMPT,
                user_message=prompt,
                max_tokens=_PROCESS_MAX_TOKENS,
            )
            text = (response.text or "").strip().splitlines()[0].strip()
            return text[:80]
        except Exception as exc:
            logger.warning("LLM process update failed: %s", exc)
            return ""


def _parse_json(text: str) -> dict[str, Any] | None:
    """Parse JSON from LLM response, handling markdown fences."""
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    try:
        result = json.loads(text)
        if isinstance(result, dict):
            return result
        return None
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------------------
# Widget schema descriptions for LLM prompts
# ---------------------------------------------------------------------------

WIDGET_SCHEMAS: dict[str, str] = {
    "MARKET_MOOD": """{
  "asset": "string",
  "mood": {
    "score": int (0-100, fear/greed index),
    "label": "string (e.g. 'Fearful', 'Neutral', 'Greedy', 'Optimistic')",
    "emoji": "string (e.g. 'worried_face', 'neutral_face', 'slightly_smiling_face')",
    "trend_7d": {"from": int, "to": int, "delta": int}
  },
  "signals": {
    "fear": [{"indicator": "string", "value": "string"}],
    "greed": [{"indicator": "string", "value": "string"}]
  },
  "components": {
    "social_sentiment": float (0-100),
    "funding_rate": float (e.g. -0.02),
    "liquidations_24h": float (USD),
    "rsi_daily": float (0-100),
    "dominance": float or null,
    "etf_flow_7d": float or null
  },
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "WHALE_TRACKER": """{
  "asset": "string",
  "supply_distribution": [
    {"label": "string", "emoji": "string", "range_label": "string", "pct": float}
  ],
  "net_flow_24h": float (USD, positive=inflow),
  "inflow_24h": float (USD),
  "outflow_24h": float (USD, negative),
  "notable_txs": [
    {"address_short": "string", "destination": "string", "amount_usd": float,
     "signal": "string", "signal_icon": "warning|check|question"}
  ],
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "QUICK_STATS": """{
  "asset": "string",
  "price": float,
  "change_24h_pct": float,
  "volume_24h": float (USD),
  "market_cap": float (USD),
  "ath": float,
  "ath_change_pct": float (negative = below ATH),
  "rank": int,
  "circulating_supply": float,
  "fdv": float (USD),
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "FLOW_PRESSURE": """{
  "asset": "string",
  "overall_bias": "bullish|bearish|neutral",
  "bias_strength": int (0-100),
  "flows": [
    {"timeframe": "string", "buy_volume": float, "sell_volume": float,
     "net_flow": float, "buy_pct": float, "sell_pct": float}
  ],
  "large_orders_buy": int,
  "large_orders_sell": int,
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "LEVELS": """{
  "asset": "string",
  "current_price": float,
  "levels": [
    {"price": float, "label": "string", "level_type": "support|resistance|pivot|fibo",
     "strength": "weak|medium|strong", "touches": int, "source": "string"}
  ],
  "nearest_support": float,
  "nearest_resistance": float,
  "range_pct": float,
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "INDICATORS": """{
  "asset": "string",
  "timeframe": "1h",
  "overall_signal": "strong_buy|buy|neutral|sell|strong_sell",
  "buy_count": int,
  "sell_count": int,
  "neutral_count": int,
  "indicators": [
    {"name": "string", "value": "string",
     "signal": "bullish|bearish|neutral|overbought|oversold", "timeframe": "string"}
  ],
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "TOKEN_ONCHAIN": """{
  "asset": "string",
  "creator": {
    "address_short": "string", "twitter": "string", "twitter_followers": int,
    "team_wallets": int, "team_holdings_pct": float, "last_team_sell_days": int
  },
  "buy_sell_pressure": [
    {"period": "1H|24H|7D|30D", "buy_pct": float, "sell_pct": float}
  ],
  "risk_flags": [{"flag": "string", "severity": "low|medium|high"}],
  "safety_score": int (0-100),
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "NARRATIVE_PULSE": """{
  "narrative": "string (e.g. 'AI', 'DeFi', 'L2')",
  "catalyst": "string",
  "catalyst_source": "string",
  "catalyst_mentions": int,
  "sector_movers": [
    {"symbol": "string", "change_pct": float, "label": "Leader|Follow|Lagging"}
  ],
  "pattern": "string",
  "insight": "string",
  "suggested_play": "string",
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "BTC_ANALYSIS": """{
  "asset": "BTC",
  "current_price": float,
  "sentiment_score": float (0-100),
  "dominance_pct": float,
  "rsi_daily": float,
  "mood_score": int (0-100),
  "mood_label": "string",
  "key_levels": [
    {"price": float, "label": "string", "level_type": "resistance|support|current"}
  ],
  "scenarios": [
    {"name": "Base|Bear|Bull", "probability_pct": int, "description": "string", "emoji": "string"}
  ],
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
    "IDEA_CARD": """{
  "asset": "string",
  "side": "buy|sell",
  "timeframe": "string",
  "entry_price": float,
  "stop_loss": float,
  "take_profit": float,
  "confidence": int (0-100),
  "thesis": "string (2-3 sentences)",
  "risk_reward": float,
  "tags": ["string"]
}""",
    "COMPARE": """{
  "asset_a": {
    "symbol": "string", "price": float, "change_24h_pct": float,
    "trend": "string", "smart_money_flow": "string",
    "risk_score": int (0-100), "verdict": "string"
  },
  "asset_b": {
    "symbol": "string", "price": float, "change_24h_pct": float,
    "trend": "string", "smart_money_flow": "string",
    "risk_score": int (0-100), "verdict": "string"
  },
  "conclusion": "string",
  "better_for_style": {"Scalp": "string", "Swing": "string", "Position": "string"}
}""",
    "RISK_WARNING": """{
  "severity": "info|warning|critical",
  "title": "string",
  "description": "string (2-3 sentences)",
  "trigger": "string",
  "suggested_actions": ["string"],
  "asset": "string",
  "position_id": ""
}""",
    "DECISION_TRACE": """{
  "asset": "string",
  "decision": "BUY|SELL|HOLD",
  "confidence": int (0-100),
  "signals": [
    {"source": "Technical|On-chain|Sentiment|Funding|Macro",
     "indicator": "string", "value": "string",
     "weight": "high|medium|low", "direction": "bullish|bearish|neutral"}
  ],
  "critical_factors": ["string"],
  "risk_flags": ["string"],
  "plan_id": ""
}""",
    "ORDERS_STATUS": """{
  "asset": "string",
  "orders": [
    {"order_id": "string", "order_type": "string", "asset": "string",
     "side": "buy|sell", "price": float, "filled_pct": float,
     "status": "pending|partially_filled|filled|placed|cancelled",
     "linked_sl": float, "linked_tp": float}
  ],
  "total_pending": int,
  "total_filled": int,
  "avg_fill_price": float
}""",
    "PORTFOLIO_ANALYSIS": """{
  "total_value_usd": float,
  "mtd_change_pct": float,
  "holdings": [
    {"symbol": "string", "allocation_pct": float, "value_usd": float}
  ],
  "risk_notes": ["string"],
  "rebalance_suggestions": [
    {"action": "string", "reason": "string"}
  ],
  "meta": {"source_count": int, "updated_ago": "string (HONEST freshness: 'AI-estimated'/'just now'/'live' — never fake)", "confidence": int (0-100, honest assessment)}
}""",
}
