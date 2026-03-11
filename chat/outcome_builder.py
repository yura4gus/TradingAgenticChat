"""Deterministic outcome builders for bottom-line summaries (#8).

Each builder extracts key signals from widget payloads and produces
a 1-3 sentence interpretive summary. No LLM calls — pure data extraction.

Usage::

    from chat.outcome_builder import build_dashboard_outcome

    outcome = build_dashboard_outcome(symbol, widget_payloads)
    await flow.finish("6 widgets built", outcome=outcome)
"""

from __future__ import annotations

from typing import Any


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


def build_sentiment_outcome(symbol: str, card: Any) -> str:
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


def build_whale_outcome(symbol: str, card: Any) -> str:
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


def build_trade_plan_outcome(symbol: str, plan: Any) -> str:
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


def build_token_safety_outcome(symbol: str, card: Any) -> str:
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


def build_risk_outcome(symbol: str, warning: Any) -> str:
    """Build bottom-line from risk warning data."""
    level = _safe(warning, "risk_level") or _safe(warning, "severity", "")
    if level:
        return f"{symbol} risk level: {level}."
    return f"{symbol} risk assessment complete."
