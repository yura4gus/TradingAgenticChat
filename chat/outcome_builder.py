"""Deterministic outcome builders for bottom-line summaries (#8).

Each builder extracts key signals from widget payloads and produces
a 1-3 sentence interpretive summary. No LLM calls — pure data extraction.

Usage::

    from chat.outcome_builder import build_dashboard_outcome

    outcome = build_dashboard_outcome(symbol, widget_payloads)
    await flow.finish("6 widgets built", outcome=outcome)
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from models.widgets import (
        LevelsCard,
        MarketMoodCard,
        NarrativePulseCard,
        PortfolioAnalysisCard,
        SetupCard,
        TokenOnchainCard,
        WhaleTrackerCard,
    )
    from widgets.html.decision_trace import DecisionTraceData
    from widgets.html.idea_card import IdeaData
    from widgets.html.orders_status import OrdersStatusData
    from widgets.html.risk_warning import RiskWarningData


def _safe(obj: Any, attr: str, default: Any = None) -> Any:
    """Safely get attribute from model or dict."""
    if isinstance(obj, dict):
        return obj.get(attr, default)
    return getattr(obj, attr, default)


def _pct(val: float | None) -> str:
    """Format percentage with sign."""
    if val is None:
        return "?"
    sign = "+" if val > 0 else ""
    return f"{sign}{val:.1f}%"


def _usd(val: float | None) -> str:
    """Compact USD format."""
    if val is None or val == 0:
        return "$0"
    if abs(val) >= 1e9:
        return f"${val / 1e9:.1f}B"
    if abs(val) >= 1e6:
        return f"${val / 1e6:.1f}M"
    if abs(val) >= 1e3:
        return f"${val / 1e3:.0f}K"
    return f"${val:,.0f}"


# ---------------------------------------------------------------------------
# Dashboard outcome
# ---------------------------------------------------------------------------


def build_dashboard_outcome(symbol: str, widget_payloads: dict[str, Any]) -> str:
    """Build bottom-line summary from dashboard widget payloads."""
    parts: list[str] = []

    # Quick stats
    qs = widget_payloads.get("QUICK_STATS")
    if qs:
        price = _safe(qs, "price", 0)
        change = _safe(qs, "change_24h_pct", 0)
        parts.append(f"{symbol} at ${price:,.0f} ({_pct(change)} 24h)")

    # Market mood
    mood_card = widget_payloads.get("MARKET_MOOD")
    if mood_card:
        mood_obj = _safe(mood_card, "mood")
        if mood_obj:
            label = _safe(mood_obj, "label", "")
            score = _safe(mood_obj, "score")
            if label:
                mood_str = label.lower()
                if score is not None:
                    mood_str += f" ({score})"
                parts.append(f"mood: {mood_str}")

    # Flow pressure
    fp = widget_payloads.get("FLOW_PRESSURE")
    if fp:
        bias = _safe(fp, "overall_bias", "neutral")
        parts.append(f"flow: {bias}")

    # Whale tracker
    wt = widget_payloads.get("WHALE_TRACKER")
    if wt:
        net_flow = _safe(wt, "net_flow_24h", 0)
        direction = "accumulation" if net_flow > 0 else "distribution" if net_flow < 0 else "neutral"
        parts.append(f"whales: {direction} ({_usd(net_flow)})")

    if not parts:
        return f"{symbol} dashboard loaded."

    return ". ".join(p.capitalize() if i == 0 else p for i, p in enumerate(parts)) + "."


# ---------------------------------------------------------------------------
# Analysis outcome
# ---------------------------------------------------------------------------


def build_analysis_outcome(symbol: str, widget_payloads: dict[str, Any]) -> str:
    """Build bottom-line from analysis/snapshot widgets."""
    parts: list[str] = []

    mood_card = widget_payloads.get("MARKET_MOOD")
    if mood_card:
        mood_obj = _safe(mood_card, "mood")
        if mood_obj:
            label = _safe(mood_obj, "label", "")
            if label:
                parts.append(f"{symbol} sentiment: {label.lower()}")

    narrative = widget_payloads.get("NARRATIVE_PULSE")
    if narrative:
        headline = _safe(narrative, "headline", "")
        if headline:
            parts.append(headline)

    if not parts:
        return f"{symbol} analysis complete."

    return ". ".join(parts) + "."


# ---------------------------------------------------------------------------
# Sentiment / Market mood outcome
# ---------------------------------------------------------------------------


def build_sentiment_outcome(symbol: str, card: MarketMoodCard) -> str:
    """Build bottom-line from a MarketMoodCard."""
    mood_obj = _safe(card, "mood")
    if not mood_obj:
        return f"{symbol} market mood analyzed."
    label = _safe(mood_obj, "label", "neutral")
    score = _safe(mood_obj, "score")
    result = f"{symbol} mood: {label}"
    if score is not None:
        result += f" ({score}/100)"
    return result + "."


# ---------------------------------------------------------------------------
# Whale tracker outcome
# ---------------------------------------------------------------------------


def build_whale_outcome(symbol: str, card: WhaleTrackerCard) -> str:
    """Build bottom-line from a WhaleTrackerCard."""
    net_flow = _safe(card, "net_flow_24h", 0)
    inflow = _safe(card, "inflow_24h", 0)
    outflow = _safe(card, "outflow_24h", 0)

    if net_flow > 0:
        direction = "net accumulation"
    elif net_flow < 0:
        direction = "net distribution"
    else:
        direction = "balanced flow"

    txs = _safe(card, "notable_txs") or []
    parts = [f"{symbol} whales: {direction} ({_usd(net_flow)} net 24h)"]
    if txs:
        parts.append(f"{len(txs)} notable transaction{'s' if len(txs) > 1 else ''}")
    return ". ".join(parts) + "."


# ---------------------------------------------------------------------------
# Trade plan outcome
# ---------------------------------------------------------------------------


def build_trade_plan_outcome(symbol: str, plan: SetupCard) -> str:
    """Build bottom-line from a trade plan object."""
    direction = _safe(plan, "direction", "")
    entry = _safe(plan, "entry")
    stop = _safe(plan, "stop_loss") or _safe(plan, "stop")
    tp = _safe(plan, "take_profit")
    rr = _safe(plan, "risk_reward") or _safe(plan, "rr_ratio")

    parts = []
    if direction:
        parts.append(f"{symbol} {direction.upper()} setup")
    else:
        parts.append(f"{symbol} trade setup")
    if entry:
        parts.append(f"entry ${entry:,.0f}")
    if stop:
        parts.append(f"stop ${stop:,.0f}")
    if tp:
        parts.append(f"TP ${tp:,.0f}")
    if rr:
        parts.append(f"R:R {rr:.1f}")

    return " | ".join(parts) + "."


# ---------------------------------------------------------------------------
# Token safety outcome
# ---------------------------------------------------------------------------


def build_token_safety_outcome(symbol: str, card: TokenOnchainCard) -> str:
    """Build bottom-line from a TokenOnchainCard."""
    score = _safe(card, "safety_score")
    if score is None:
        return f"{symbol} safety check complete."

    if score >= 80:
        verdict = "appears safe"
    elif score >= 50:
        verdict = "moderate risk"
    else:
        verdict = "high risk — proceed with caution"

    return f"{symbol} safety score: {score}/100 — {verdict}."


# ---------------------------------------------------------------------------
# Risk warning outcome
# ---------------------------------------------------------------------------


def build_risk_outcome(symbol: str, warning: RiskWarningData) -> str:
    """Build bottom-line from risk warning data."""
    level = _safe(warning, "risk_level") or _safe(warning, "severity", "")
    if level:
        return f"{symbol} risk level: {level}."
    return f"{symbol} risk assessment complete."


# ---------------------------------------------------------------------------
# Portfolio outcome
# ---------------------------------------------------------------------------


def build_portfolio_outcome(symbol: str, card: PortfolioAnalysisCard) -> str:
    """Build bottom-line from a PortfolioAnalysisCard."""
    parts: list[str] = []

    total_value = _safe(card, "total_value") or _safe(card, "portfolio_value")
    if total_value:
        parts.append(f"portfolio {_usd(total_value)}")

    pnl = _safe(card, "total_pnl") or _safe(card, "unrealized_pnl")
    if pnl is not None and pnl != 0:
        parts.append(f"P&L {_usd(pnl)}")

    positions = _safe(card, "positions") or _safe(card, "holdings") or []
    if positions:
        count = len(positions) if isinstance(positions, list) else 0
        if count:
            parts.append(f"{count} position{'s' if count > 1 else ''}")

    rebalance = _safe(card, "rebalance_suggestions") or []
    if rebalance:
        parts.append("rebalance suggested")

    if not parts:
        return f"{symbol} portfolio analyzed."
    return ". ".join(p.capitalize() if i == 0 else p for i, p in enumerate(parts)) + "."


def build_risk_overview_outcome(symbol: str, card: PortfolioAnalysisCard, warning: RiskWarningData) -> str:
    """Build bottom-line from portfolio + risk warning combo."""
    parts: list[str] = []

    total_value = _safe(card, "total_value") or _safe(card, "portfolio_value")
    if total_value:
        parts.append(f"portfolio {_usd(total_value)}")

    level = _safe(warning, "risk_level") or _safe(warning, "severity", "")
    if level:
        parts.append(f"risk: {level}")
    else:
        parts.append("risk assessed")

    if not parts:
        return f"{symbol} risk overview complete."
    return ". ".join(p.capitalize() if i == 0 else p for i, p in enumerate(parts)) + "."


# ---------------------------------------------------------------------------
# Narrative pulse outcome
# ---------------------------------------------------------------------------


def build_narrative_outcome(symbol: str, card: NarrativePulseCard) -> str:
    """Build bottom-line from a NarrativePulseCard."""
    headline = _safe(card, "headline", "")
    if headline:
        return headline if headline.endswith(".") else headline + "."
    theme = _safe(card, "theme") or _safe(card, "dominant_narrative", "")
    if theme:
        return f"Market narrative: {theme}."
    return f"{symbol} narrative pulse analyzed."


# ---------------------------------------------------------------------------
# Trade ideas outcome
# ---------------------------------------------------------------------------


def build_trade_ideas_outcome(symbol: str, idea: IdeaData) -> str:
    """Build bottom-line from trade idea data."""
    side = _safe(idea, "side") or _safe(idea, "direction", "")
    thesis = _safe(idea, "thesis_short") or _safe(idea, "thesis", "")
    confidence = _safe(idea, "confidence")

    parts: list[str] = []
    if side:
        parts.append(f"{symbol} {side.upper()} idea")
    else:
        parts.append(f"{symbol} trade idea")
    if confidence:
        parts.append(f"confidence: {confidence}")
    if thesis:
        # Truncate long thesis
        short = thesis[:80] + "..." if len(thesis) > 80 else thesis
        parts.append(short)

    return " — ".join(parts) + "."


# ---------------------------------------------------------------------------
# Pre-trade outcome
# ---------------------------------------------------------------------------


def build_pre_trade_outcome(symbol: str, snapshot: Any, plan: SetupCard) -> str:
    """Build bottom-line from pre-trade package (snapshot + setup)."""
    parts: list[str] = []

    direction = _safe(plan, "direction") or _safe(plan, "side", "")
    if direction:
        parts.append(f"{symbol} {direction.upper()} setup ready")
    else:
        parts.append(f"{symbol} pre-trade package ready")

    entry = _safe(plan, "entry") or _safe(plan, "entry_price")
    if entry:
        parts.append(f"entry ${entry:,.0f}")

    rr = _safe(plan, "risk_reward") or _safe(plan, "rr_ratio")
    if rr:
        parts.append(f"R:R {rr:.1f}")

    return " | ".join(parts) + "."


# ---------------------------------------------------------------------------
# Orders outcome
# ---------------------------------------------------------------------------


def build_orders_outcome(symbol: str, orders_data: OrdersStatusData) -> str:
    """Build bottom-line from orders status data."""
    total_pending = _safe(orders_data, "total_pending", 0)
    total_filled = _safe(orders_data, "total_filled", 0)
    orders = _safe(orders_data, "orders") or []
    count = len(orders) if isinstance(orders, list) else 0

    parts: list[str] = []
    if count:
        parts.append(f"{symbol}: {count} order{'s' if count > 1 else ''}")
    if total_pending:
        parts.append(f"{total_pending} pending")
    if total_filled:
        parts.append(f"{total_filled} filled")

    if not parts:
        return f"{symbol} no active orders."
    return ", ".join(parts) + "."


# ---------------------------------------------------------------------------
# Decision trace outcome
# ---------------------------------------------------------------------------


def build_decision_trace_outcome(symbol: str, trace: DecisionTraceData) -> str:
    """Build bottom-line from decision audit trace."""
    decision = _safe(trace, "decision", "")
    confidence = _safe(trace, "confidence")

    if decision:
        result = f"{symbol} verdict: {decision}"
        if confidence:
            result += f" ({confidence}% confidence)"
        return result + "."
    return f"{symbol} decision trace complete."


# ---------------------------------------------------------------------------
# Levels outcome
# ---------------------------------------------------------------------------


def build_levels_outcome(symbol: str, card: LevelsCard) -> str:
    """Build bottom-line from levels/alerts data."""
    levels = _safe(card, "levels") or _safe(card, "key_levels") or []
    count = len(levels) if isinstance(levels, list) else 0
    if count:
        return f"{symbol}: {count} key level{'s' if count > 1 else ''} tracked."
    return f"{symbol} levels analyzed."


# ---------------------------------------------------------------------------
# Feed outcome
# ---------------------------------------------------------------------------


def build_feed_outcome(items: list) -> str:
    """Build bottom-line from global feed items."""
    if not items:
        return "No feed items available."
    count = len(items)
    types: dict[str, int] = {}
    for item in items:
        t = _safe(item, "type", "unknown")
        types[t] = types.get(t, 0) + 1
    parts = [f"{count} feed item{'s' if count > 1 else ''}"]
    for t, c in types.items():
        parts.append(f"{c} {t.lower()}")
    return ": ".join(parts[:2]) + "."


# ---------------------------------------------------------------------------
# Status (positions) outcome
# ---------------------------------------------------------------------------


def build_status_outcome(positions: dict) -> str:
    """Build bottom-line from active positions."""
    if not positions:
        return "No active positions."
    count = len(positions)
    return f"{count} active position{'s' if count > 1 else ''} tracked."


# ---------------------------------------------------------------------------
# Rebalance outcome
# ---------------------------------------------------------------------------


def build_rebalance_outcome(symbol: str, card: PortfolioAnalysisCard) -> str:
    """Build bottom-line from rebalance workflow."""
    suggestions = _safe(card, "rebalance_suggestions") or []
    total_value = _safe(card, "total_value") or _safe(card, "portfolio_value")

    parts: list[str] = []
    if total_value:
        parts.append(f"portfolio {_usd(total_value)}")
    if suggestions:
        parts.append(f"{len(suggestions)} rebalance suggestion{'s' if len(suggestions) > 1 else ''}")
    else:
        parts.append("portfolio balanced")

    if not parts:
        return f"{symbol} rebalance analysis complete."
    return ". ".join(p.capitalize() if i == 0 else p for i, p in enumerate(parts)) + "."
