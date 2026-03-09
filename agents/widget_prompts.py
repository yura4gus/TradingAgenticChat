"""Widget prompt ownership map for agent pipeline."""

from __future__ import annotations

WIDGET_PROMPTS = {
    "QUICK_STATS": {"prompt_id": "widget.quick_stats.v1", "owner": "onchain_flow"},
    "FLOW_PRESSURE": {"prompt_id": "widget.flow_pressure.v1", "owner": "onchain_flow"},
    "MARKET_MOOD": {"prompt_id": "widget.market_mood.v1", "owner": "sentiment_news"},
    "LEVELS": {"prompt_id": "widget.levels.v1", "owner": "technical"},
    "INDICATORS": {"prompt_id": "widget.indicators.v1", "owner": "technical"},
    "WHALE_TRACKER": {"prompt_id": "widget.whale_tracker.v1", "owner": "onchain_flow"},
    "TOKEN_ONCHAIN": {"prompt_id": "widget.token_onchain.v1", "owner": "onchain_flow"},
    "NARRATIVE_PULSE": {"prompt_id": "widget.narrative_pulse.v1", "owner": "sentiment_news"},
    "PORTFOLIO_ANALYSIS": {
        "prompt_id": "widget.portfolio_analysis.v1",
        "owner": "execution_decision",
    },
    "BTC_ANALYSIS": {"prompt_id": "widget.btc_analysis.v1", "owner": "coordinator"},
    "IDEA_CARD": {"prompt_id": "widget.idea_card.v1", "owner": "execution_decision"},
    "COMPARE": {"prompt_id": "widget.compare.v1", "owner": "coordinator"},
    "RISK_WARNING": {"prompt_id": "widget.risk_warning.v1", "owner": "execution_decision"},
    "DECISION_TRACE": {"prompt_id": "widget.decision_trace.v1", "owner": "execution_decision"},
    "SETUP": {"prompt_id": "widget.setup_confirm.v1", "owner": "execution_decision"},
    "CONFIRM": {"prompt_id": "widget.setup_confirm.v1", "owner": "execution_decision"},
}
