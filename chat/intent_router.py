"""Explicit intent normalization and routing helpers."""

from __future__ import annotations

import re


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


_EXPLICIT_COMMANDS: list[tuple[set[str], str]] = [
    ({"dashboard", "dash", "widgets", "overview"}, "dashboard"),
    ({"analyze", "analysis"}, "analyze"),
    ({"snapshot", "context"}, "snapshot"),
    ({"plan", "trade", "trade plan", "setup"}, "trade_plan"),
    ({"status", "position", "positions"}, "status"),
    ({"orders", "order status"}, "orders"),
    ({"settings", "profile", "config"}, "settings"),
    ({"reset profile", "re-onboard", "new profile", "reset settings"}, "reset_profile"),
    ({"feed", "global", "global feed"}, "feed"),
    ({"credits", "balance"}, "credits"),
    ({"ideas", "trade ideas", "idea"}, "ideas"),
    ({"compare", "vs"}, "compare"),
    ({"risk", "risk warning", "warnings"}, "risk"),
    ({"audit", "trace", "decision"}, "audit"),
    ({"model", "llm", "provider"}, "model"),
    # Widget commands that previously only matched via templates
    ({"market mood", "sentiment", "mood"}, "market_mood"),
    ({"show whales", "whales", "whale tracker", "smart money"}, "whale_tracker"),
    ({"today's alpha", "todays alpha", "daily alpha", "alpha", "daily brief"}, "daily_alpha"),
]


def resolve_explicit_intent(value: str) -> str | None:
    compact = normalize_text(value)
    if not compact:
        return None

    if is_help_query(compact):
        return "help"

    for aliases, intent in _EXPLICIT_COMMANDS:
        if compact in aliases:
            return intent

    # Regex-based intent matching for parameterized commands
    if re.search(r"\b(build|show|create)\b.*\bdashboard\b", compact):
        return "dashboard"
    if re.search(
        r"\b(analyze|analysis|review)\b.*\b(market|trend|price|context|snapshot|btc|eth|sol|bnb|arb|4h|1h|1d|1w)\b",
        compact,
    ):
        if "whale" in compact or "whales" in compact:
            return "whale_tracker"
        if "mood" in compact or "sentiment" in compact:
            return "market_mood"
        if "setup" in compact or "plan" in compact:
            return "trade_plan"
        return "analyze"
    if re.search(
        r"\b(generate|prepare|build)\b.*\b(setup|trade setup|trend following setup|plan)\b", compact
    ):
        return "trade_plan"
    if re.search(r"\b(check|analyzing|analyze|scan)\b.*\b(whale|whales|on chain)\b", compact):
        return "whale_tracker"
    if re.search(r"\b(global\s+feed|market\s+flows|news\s+scan|feed)\b", compact):
        return "feed"
    if re.search(r"\b(active\s+orders|order\s+status)\b", compact):
        return "orders"
    if re.search(r"\b(position\s+status|live\s+position)\b", compact):
        return "status"
    if re.search(r"\b(check|review)\b.*\brisk\b", compact):
        return "risk"
    if re.search(r"\b(explain|review)\b.*\b(decision\s+trace|decision)\b", compact):
        return "audit"

    if re.search(r"\bis\s+\$?\w+\s+safe\b", compact):
        return "token_safety"

    return None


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
