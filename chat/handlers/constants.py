"""Handler constants — stage labels, process standards, expanded kinds.

Extracted from the monolithic ``chat/handlers.py`` in Phase 3.
Pure data — no business logic, no I/O, no imports beyond stdlib.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Unified process layer vocabulary
# ---------------------------------------------------------------------------

STAGE_LABELS: dict[str, str] = {
    "collecting": "Collecting market context",
    "analyzing": "Analyzing market context",
    "building_dashboard": "Building dashboard widgets",
    "building_mood": "Building market mood",
    "building_flow": "Building flow pressure",
    "building_levels": "Building price levels",
    "building_indicators": "Building indicators",
    "building_whales": "Building whale tracker",
    "building_stats": "Building quick stats",
    "building_snapshot": "Building context snapshot",
    "building_setup": "Building trade setup",
    "building_ideas": "Building trade ideas",
    "building_comparison": "Building comparison",
    "checking_risk": "Checking risk exposure",
    "checking_orders": "Checking active orders",
    "checking_positions": "Checking positions",
    "checking_safety": "Checking token safety",
    "reviewing_trace": "Reviewing decision trace",
    "preparing_plan": "Preparing trade plan",
    "preparing_analysis": "Preparing analysis",
    "preparing_feed": "Preparing global feed",
    "preparing_portfolio": "Preparing portfolio view",
    "preparing_profile": "Preparing profile",
    "finalizing": "Finalizing results",
}

# Handlers that use expanded mode (multi-widget, show steps)
_EXPANDED_KINDS: frozenset[str] = frozenset(
    {
        "dashboard",
        "analyze",
        "trade_setup",
        "pre_trade",
        "risk_overview",
        "quick_research",
        "daily_alpha",
    }
)

_PROCESS_STANDARD: dict[str, dict[str, object]] = {
    "dashboard": {
        "task": "Building Dashboard for {asset}",
        "steps": [
            "Collecting market context",
            "Checking price action",
            "Scanning whale activity",
            "Building dashboard widgets",
            "Preparing final summary",
        ],
        "widgets": [
            "gathering market snapshot",
            "building mood widget",
            "building whale widget",
            "building flow widget",
            "preparing summary",
        ],
    },
    "analyze": {
        "task": "Analyzing {asset} on 4H",
        "steps": [
            "Collecting market context",
            "Checking price action",
            "Checking on-chain signals",
            "Reviewing market mood",
            "Preparing final summary",
        ],
        "widgets": ["gathering market snapshot", "preparing summary"],
    },
    "trade_setup": {
        "task": "Preparing Trend Setup for {asset}",
        "steps": [
            "Collecting market context",
            "Analyzing trend",
            "Checking risk",
            "Building setup widget",
            "Preparing execution logic",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "sentiment": {
        "task": "Analyzing Market Mood for {asset}",
        "steps": ["Collecting market context", "Reviewing market mood", "Building mood widget"],
        "widgets": ["building mood widget", "preparing summary"],
    },
    "whale_tracker": {
        "task": "Checking Whale Activity for {asset}",
        "steps": [
            "Collecting market context",
            "Checking on-chain signals",
            "Building whale widget",
        ],
        "widgets": ["building whale widget", "preparing summary"],
    },
    "trade_ideas": {
        "task": "Generating Trade Ideas for {asset}",
        "steps": ["Collecting market context", "Analyzing trend", "Building setup widget"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "token_safety": {
        "task": "Checking Safety for {asset}",
        "steps": [
            "Collecting market context",
            "Checking on-chain signals",
            "Building safety widget",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "narrative": {
        "task": "Scanning Narratives for {asset}",
        "steps": ["Collecting market context", "Scanning market flows", "Building flow widget"],
        "widgets": ["building flow widget", "preparing summary"],
    },
    "portfolio": {
        "task": "Reviewing Portfolio",
        "steps": ["Collecting market context", "Checking risk", "Building setup widget"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "rebalance": {
        "task": "Preparing Rebalance",
        "steps": ["Collecting market context", "Checking risk", "Preparing summary"],
        "widgets": ["preparing summary"],
    },
    "profiling": {
        "task": "Updating Profile",
        "steps": ["Reviewing previous context", "Building setup widget", "Preparing summary"],
        "widgets": ["preparing summary"],
    },
    "orders": {
        "task": "Checking Orders for {asset}",
        "steps": [
            "Collecting execution context",
            "Checking order state",
            "Preparing order summary",
        ],
        "widgets": ["preparing summary"],
    },
    "status": {
        "task": "Reviewing Positions for {asset}",
        "steps": [
            "Collecting execution context",
            "Checking position state",
            "Preparing status summary",
        ],
        "widgets": ["preparing summary"],
    },
    "execution": {
        "task": "Preparing Execution Logic for {asset}",
        "steps": ["Checking risk", "Submitting execution", "Building execution widgets"],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "modify_setup": {
        "task": "Updating Setup for {asset}",
        "steps": [
            "Reviewing previous context",
            "Applying setup changes",
            "Preparing setup summary",
        ],
        "widgets": ["building setup widget", "preparing summary"],
    },
    "follow_up": {
        "task": "Interpreting Previous Context",
        "steps": ["Reviewing previous context", "Interpreting widget", "Summarizing signal"],
        "widgets": ["preparing summary"],
    },
}
