"""Single source of truth for the command catalog.

Every place that needs the list of user-facing commands (help widget,
hot-commands, routing) imports from here instead of maintaining its own copy.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class CommandEntry:
    """One user-facing command."""

    label: str
    description: str
    cost: str
    trigger: str  # text to send when the user clicks the command
    intent: str  # maps to resolve_explicit_intent() name
    billing_task: str  # key for run_billed / record_billing_event
    is_free: bool = True


# Canonical list — order defines display order in the help widget.
COMMAND_CATALOG: list[CommandEntry] = [
    CommandEntry("Dashboard", "Auto-widget overview for current asset", "Free", "dashboard", "dashboard", "dashboard"),
    CommandEntry("Market Mood", "Sentiment and momentum pulse", "1 cr", "market mood", "market_mood", "sentiment", is_free=False),
    CommandEntry("Show Whales", "Whale flows and notable transactions", "2 cr", "show whales", "whale_tracker", "WHALE_TRACKER", is_free=False),
    CommandEntry("Today's Alpha", "Curated trade setups for today", "2 cr", "today's alpha", "daily_alpha", "SETUP", is_free=False),
    CommandEntry("Analyze", "Comprehensive analysis card", "5 cr", "analyze", "analyze", "analyze", is_free=False),
    CommandEntry("Snapshot", "Raw full context snapshot", "5 cr", "snapshot", "snapshot", "analyze", is_free=False),
    CommandEntry("Plan", "Generate trade plan with entry/SL/TP", "5 cr", "plan", "trade_plan", "trade_plan", is_free=False),
    # token_safety uses a dynamic trigger — see build_catalog_tuples()
    CommandEntry("Ideas", "AI-generated trade ideas", "1 cr", "ideas", "ideas", "ideas", is_free=False),
    CommandEntry("Compare", "Token comparison and relative edge", "2 cr", "compare", "compare", "compare", is_free=False),
    CommandEntry("Orders", "Active orders and fill status", "Free", "orders", "orders", "orders"),
    CommandEntry("Risk", "Risk warnings and exposure checks", "Free", "risk", "risk", "risk"),
    CommandEntry("Audit", "Decision trace and reasoning factors", "Free", "audit", "audit", "audit"),
    CommandEntry("Feed", "Global market and on-chain events", "Free", "feed", "feed", "feed"),
    CommandEntry("Status", "Open positions and position state", "Free", "status", "status", "status"),
    CommandEntry("Model", "Current LLM/provider information", "Free", "model", "model", "model"),
    CommandEntry("Reset Profile", "Re-run onboarding and profile setup", "Free", "reset profile", "reset_profile", "reset_profile"),
]

# Separate entry for token_safety (trigger depends on current asset symbol)
TOKEN_SAFETY_ENTRY = CommandEntry(
    "Is {token} Safe?",
    "On-chain safety deep dive and risk flags",
    "3 cr",
    "is {token} safe",
    "token_safety",
    "TOKEN_ONCHAIN",
    is_free=False,
)


def build_catalog_tuples(token: str = "BTC") -> list[tuple[str, str, str, str]]:
    """Return the catalog as (label, description, cost, trigger) tuples.

    This is the format expected by ``render_command_catalog_html()``.
    """
    result: list[tuple[str, str, str, str]] = []
    for cmd in COMMAND_CATALOG:
        if cmd.intent == "trade_plan":
            # Insert token_safety right after Plan
            result.append((cmd.label, cmd.description, cmd.cost, cmd.trigger))
            result.append((
                TOKEN_SAFETY_ENTRY.label.format(token=token),
                TOKEN_SAFETY_ENTRY.description,
                TOKEN_SAFETY_ENTRY.cost,
                TOKEN_SAFETY_ENTRY.trigger.format(token=token.lower()),
            ))
            continue
        result.append((cmd.label, cmd.description, cmd.cost, cmd.trigger))
    return result
