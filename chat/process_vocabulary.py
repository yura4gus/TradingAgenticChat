"""Process vocabulary — RateXAI product-style labels for process steps.

Single source of truth for all user-facing step labels and agent display names.
Frontend renders these labels as-is — no independent derivation.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Step vocabulary: stage_id → (active verb, product noun)
# Active: "Analyzing Market Pulse"
# Completed: "Market Pulse"
# ---------------------------------------------------------------------------

STEP_VOCABULARY: dict[str, tuple[str, str]] = {
    # Core data stages
    "quick_stats":     ("Checking",     "Alpha Snapshot"),
    "market_mood":     ("Analyzing",    "Market Pulse"),
    "flow_pressure":   ("Scanning",     "Flow Pressure"),
    "levels":          ("Mapping",      "Price Levels"),
    "indicators":      ("Reading",      "Technical Signals"),
    "whale_tracker":   ("Tracking",     "Whale Pressure"),
    # Context / snapshot
    "snapshot":        ("Building",     "Market Context"),
    "context":         ("Building",     "Market Context"),
    "collecting":      ("Building",     "Market Context"),
    # Trade / execution
    "trade_plan":      ("Preparing",    "Trade Setup"),
    "setup":           ("Preparing",    "Trade Setup"),
    "execution":       ("Finalizing",   "Execution View"),
    "confirm":         ("Finalizing",   "Execution View"),
    # Risk / portfolio
    "risk":            ("Validating",   "Risk View"),
    "portfolio":       ("Reviewing",    "Portfolio View"),
    "rebalance":       ("Preparing",    "Rebalance Plan"),
    # Research / sentiment
    "narrative_pulse": ("Scanning",     "Narrative Pulse"),
    "global_feed":     ("Scanning",     "Global Feed"),
    "token_onchain":   ("Checking",     "Token Safety"),
    "btc_analysis":    ("Analyzing",    "BTC Deep Dive"),
    # Summary / finalization
    "summary":         ("Preparing",    "Decision Trace"),
    "finalizing":      ("Finalizing",   "Summary"),
    # General
    "thinking":        ("Thinking",     "Processing"),
    "researching":     ("Researching",  "Analysis"),
    "analyzing":       ("Analyzing",    "Analysis"),
    "reviewing":       ("Reviewing",    "Context"),
}

# ---------------------------------------------------------------------------
# Agent display names
# ---------------------------------------------------------------------------

AGENT_DISPLAY_NAMES: dict[str, str] = {
    "technical":           "Trend Agent",
    "onchain_flow":        "Whale Agent",
    "sentiment_news":      "Sentiment Agent",
    "execution_decision":  "Risk Agent",
    "coordinator":         "Coordinator",
    "composite":           "Analysis Agent",
}

# ---------------------------------------------------------------------------
# Task header templates per request kind
# ---------------------------------------------------------------------------

_TASK_HEADERS: dict[str, str] = {
    "dashboard":        "Building Dashboard for {asset}",
    "analyze":          "Analyzing {asset}",
    "btc_analysis":     "Analyzing {asset}",
    "trade_setup":      "Preparing Trade Setup for {asset}",
    "pre_trade":        "Preparing Trade Setup for {asset}",
    "sentiment":        "Analyzing Market Pulse for {asset}",
    "whale_tracker":    "Tracking Whale Pressure for {asset}",
    "token_safety":     "Checking Token Safety for {asset}",
    "narrative":        "Scanning Narrative Pulse",
    "daily_alpha":      "Building Alpha Snapshot for {asset}",
    "quick_research":   "Researching {asset}",
    "risk_overview":    "Reviewing Risk View for {asset}",
    "portfolio":        "Reviewing Portfolio",
    "rebalance":        "Preparing Rebalance Plan",
    "trade_ideas":      "Generating Trade Ideas for {asset}",
    "compare":          "Comparing {asset}",
    "orders":           "Checking Orders for {asset}",
    "status":           "Reviewing Positions for {asset}",
    "profiling":        "Updating Profile",
    "follow_up":        "Reviewing Context",
    "global_feed":      "Scanning Global Feed",
    "execution":        "Preparing Execution for {asset}",
    "modify_setup":     "Updating Setup for {asset}",
}

# Completion headers — noun form for done state
_TASK_COMPLETION_HEADERS: dict[str, str] = {
    "dashboard":        "Dashboard for {asset}",
    "analyze":          "Analysis for {asset}",
    "btc_analysis":     "Analysis for {asset}",
    "trade_setup":      "Trade Setup for {asset}",
    "pre_trade":        "Trade Setup for {asset}",
    "sentiment":        "Market Mood for {asset}",
    "whale_tracker":    "Whale Tracker for {asset}",
    "token_safety":     "Token Safety for {asset}",
    "narrative":        "Narrative Pulse",
    "daily_alpha":      "Alpha Snapshot for {asset}",
    "quick_research":   "Research for {asset}",
    "risk_overview":    "Risk View for {asset}",
    "portfolio":        "Portfolio Review",
    "rebalance":        "Rebalance Plan",
    "trade_ideas":      "Trade Ideas for {asset}",
    "compare":          "Comparison for {asset}",
    "orders":           "Orders for {asset}",
    "status":           "Positions for {asset}",
    "profiling":        "Profile Update",
    "follow_up":        "Context Review",
    "global_feed":      "Global Feed",
    "execution":        "Execution for {asset}",
    "modify_setup":     "Setup for {asset}",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def step_label(stage_id: str, phase: str = "active") -> str:
    """Return the user-facing label for a process step.

    Args:
        stage_id: Internal stage identifier (e.g. "market_mood")
        phase: "active" → "Analyzing Market Pulse", "completed" → "Market Pulse"
    """
    entry = STEP_VOCABULARY.get(stage_id)
    if not entry:
        # Fallback: humanize the stage_id
        humanized = stage_id.replace("_", " ").title()
        if phase == "completed":
            return humanized
        return f"Processing {humanized}"
    verb, noun = entry
    if phase == "completed":
        return noun
    return f"{verb} {noun}"


def agent_display_name(agent_id: str) -> str:
    """Return the product-style display name for an agent."""
    return AGENT_DISPLAY_NAMES.get(agent_id, agent_id.replace("_", " ").title())


def task_header_for_kind(request_kind: str, asset_symbol: str = "") -> str:
    """Return the task header line for a given request kind."""
    asset = (asset_symbol or "").upper()
    if not asset or asset == "GENERAL":
        asset = "Market"
    template = _TASK_HEADERS.get(request_kind, "Processing {asset}")
    return template.format(asset=asset)


def completion_header_for_kind(request_kind: str, asset_symbol: str = "") -> str:
    """Return the noun-form completion header for a given request kind."""
    asset = (asset_symbol or "").upper()
    if not asset or asset == "GENERAL":
        asset = "Market"
    template = _TASK_COMPLETION_HEADERS.get(request_kind, "{asset}")
    return template.format(asset=asset)
