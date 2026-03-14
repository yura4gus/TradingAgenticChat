"""Explicit intent normalization and routing helpers.

Provides ``IntentRouter`` — a structured registry of command intents with
aliases, regex patterns, and context requirements.  The old flat
``_EXPLICIT_COMMANDS`` list is replaced by typed ``IntentDefinition`` objects.

Backward-compatible functions ``resolve_explicit_intent()`` and
``resolve_context_intent()`` delegate to the router singleton.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


def normalize_text(value: str) -> str:
    cleaned = re.sub(r"[?!.,:;]+", " ", value.lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def is_help_query(value: str) -> bool:
    compact = normalize_text(value)
    if not compact:
        return False

    if compact in {
        "what can you do",
        "help",
        "commands",
        "show commands",
        "what are your commands",
        "что ты умеешь",
        "что ты умеешь делать",
        "что умеешь",
        "помощь",
        "команды",
    }:
        return True

    if re.search(r"\bwhat\b.*\bcan\b.*\byou\b.*\bdo\b", compact):
        return True
    if re.search(r"\bwhat\b.*\bcommands\b", compact):
        return True
    if "can you do" in compact or "what can u do" in compact:
        return True
    if "что" in compact and "уме" in compact:
        return True

    return False


# ---------------------------------------------------------------------------
# Structured intent definitions
# ---------------------------------------------------------------------------


@dataclass
class IntentDefinition:
    """A single intent with aliases, patterns, and metadata."""

    name: str
    aliases: set[str] = field(default_factory=set)
    patterns: list[re.Pattern[str]] = field(default_factory=list)
    context_required: str | None = None
    handler: str = ""
    cost_hint: str = "Free"


_INTENT_DEFINITIONS: list[IntentDefinition] = [
    IntentDefinition(
        name="dashboard",
        aliases={"dashboard", "dash", "widgets", "overview"},
        patterns=[re.compile(r"\b(build|show|create)\b.*\bdashboard\b")],
        handler="handle_dashboard",
        cost_hint="Free",
    ),
    IntentDefinition(
        name="analyze",
        aliases={"analyze", "analysis"},
        patterns=[
            re.compile(
                r"\b(analyze|analysis|review)\b.*\b(market|trend|price|context|snapshot|btc|eth|sol|bnb|arb|4h|1h|1d|1w)\b"
            )
        ],
        handler="handle_analyze",
        cost_hint="5 cr",
    ),
    IntentDefinition(
        name="snapshot",
        aliases={"snapshot", "context"},
        handler="handle_snapshot",
        cost_hint="5 cr",
    ),
    IntentDefinition(
        name="trade_plan",
        aliases={"plan", "trade", "trade plan", "setup"},
        patterns=[
            re.compile(
                r"\b(generate|prepare|build)\b.*\b(setup|trade setup|trend following setup|plan)\b"
            )
        ],
        handler="handle_trade_plan",
        cost_hint="5 cr",
    ),
    IntentDefinition(
        name="status",
        aliases={"status", "position", "positions"},
        patterns=[re.compile(r"\b(position\s+status|live\s+position)\b")],
        handler="handle_status",
        cost_hint="Free",
    ),
    IntentDefinition(
        name="orders",
        aliases={"orders", "order status"},
        patterns=[re.compile(r"\b(active\s+orders|order\s+status)\b")],
        handler="handle_orders",
        cost_hint="Free",
    ),
    IntentDefinition(
        name="settings",
        aliases={"settings", "profile", "config"},
        handler="handle_settings",
    ),
    IntentDefinition(
        name="reset_profile",
        aliases={"reset profile", "re-onboard", "new profile", "reset settings"},
        handler="handle_reset_profile",
    ),
    IntentDefinition(
        name="feed",
        aliases={"feed", "global", "global feed"},
        patterns=[re.compile(r"\b(global\s+feed|market\s+flows|news\s+scan|feed)\b")],
        handler="handle_feed",
    ),
    IntentDefinition(
        name="credits",
        aliases={"credits", "balance"},
        handler="handle_credits",
    ),
    IntentDefinition(
        name="ideas",
        aliases={"ideas", "trade ideas", "idea"},
        handler="handle_ideas",
        cost_hint="1 cr",
    ),
    IntentDefinition(
        name="compare",
        aliases={"compare", "vs"},
        handler="handle_compare",
        cost_hint="2 cr",
    ),
    IntentDefinition(
        name="risk",
        aliases={"risk", "risk warning", "warnings"},
        patterns=[re.compile(r"\b(check|review)\b.*\brisk\b")],
        handler="handle_risk",
    ),
    IntentDefinition(
        name="audit",
        aliases={"audit", "trace", "decision"},
        patterns=[re.compile(r"\b(explain|review)\b.*\b(decision\s+trace|decision)\b")],
        handler="handle_audit",
    ),
    IntentDefinition(
        name="model",
        aliases={"model", "llm", "provider"},
        handler="handle_model",
    ),
    IntentDefinition(
        name="market_mood",
        aliases={"market mood", "sentiment", "mood"},
        handler="handle_market_mood",
        cost_hint="1 cr",
    ),
    IntentDefinition(
        name="whale_tracker",
        aliases={"show whales", "whales", "whale tracker", "smart money"},
        patterns=[re.compile(r"\b(check|analyzing|analyze|scan)\b.*\b(whale|whales|on chain)\b")],
        handler="handle_whale_tracker",
        cost_hint="2 cr",
    ),
    IntentDefinition(
        name="daily_alpha",
        aliases={"today's alpha", "todays alpha", "daily alpha", "alpha", "daily brief"},
        handler="handle_daily_alpha",
        cost_hint="2 cr",
    ),
    IntentDefinition(
        name="token_safety",
        patterns=[re.compile(r"\bis\s+\$?\w+\s+safe\b")],
        handler="handle_token_safety",
        cost_hint="3 cr",
    ),
]


class IntentRouter:
    """Structured intent resolver with alias + regex matching."""

    def __init__(self, definitions: list[IntentDefinition] | None = None):
        self._definitions = definitions or _INTENT_DEFINITIONS
        self._alias_map: dict[str, str] = {}
        for defn in self._definitions:
            for alias in defn.aliases:
                self._alias_map[alias] = defn.name

    def resolve(self, text: str) -> str | None:
        """Resolve text to an intent name.

        Checks help queries, then exact alias match, then regex patterns.
        Handles ambiguity for analyze-family intents (whale/mood/plan subcommands).
        """
        compact = normalize_text(text)
        if not compact:
            return None

        if is_help_query(compact):
            return "help"

        # Exact alias match
        if compact in self._alias_map:
            return self._alias_map[compact]

        # Regex pattern matching (with disambiguation)
        for defn in self._definitions:
            for pattern in defn.patterns:
                if pattern.search(compact):
                    if defn.name == "analyze":
                        if "whale" in compact or "whales" in compact:
                            return "whale_tracker"
                        if "mood" in compact or "sentiment" in compact:
                            return "market_mood"
                        if "setup" in compact or "plan" in compact:
                            return "trade_plan"
                    return defn.name

        return None

    def get_definition(self, intent_name: str) -> IntentDefinition | None:
        """Look up an IntentDefinition by name."""
        for defn in self._definitions:
            if defn.name == intent_name:
                return defn
        return None


# Module-level singleton
_router = IntentRouter()


# ---------------------------------------------------------------------------
# Backward-compatible public API
# ---------------------------------------------------------------------------


def resolve_explicit_intent(value: str) -> str | None:
    """Resolve an explicit command intent from user text."""
    return _router.resolve(value)


def resolve_context_intent(value: str, flow_state: dict | None = None) -> str | None:
    """Resolve intents that depend on an active flow/session context."""
    compact = normalize_text(value)
    if not compact:
        return None

    active_flow = str((flow_state or {}).get("flow", "")).lower()

    if "cancel all" in compact and ("order" in compact or active_flow == "orders_flow"):
        return "orders_cancel_all"
    if compact.startswith("orders") or "order status" in compact:
        return "orders"

    if "confirm" in compact and ("execute" in compact or active_flow == "setup_flow"):
        return "setup_confirm"
    if "close setup" in compact:
        return "setup_close"
    if "cancel" in compact and (
        "plan" in compact or "setup" in compact or active_flow == "setup_flow"
    ):
        return "setup_cancel"
    if "modify" in compact or "update" in compact:
        if (
            "plan" in compact
            or "setup" in compact
            or "order" in compact
            or active_flow
            in {
                "setup_flow",
                "execution_flow",
                "orders_flow",
            }
        ):
            return "setup_modify"

    if "execution" in compact and "state" in compact:
        return "execution_state"

    return None
