from chat.intent_router import (
    is_help_query,
    normalize_text,
    resolve_context_intent,
    resolve_explicit_intent,
)


def test_normalize_text_compacts_spaces_and_punctuation():
    assert normalize_text("  What can   you do??? ") == "what can you do"


def test_help_query_english_and_russian():
    assert is_help_query("What can you do?")
    assert is_help_query("show commands")
    assert is_help_query("что ты умеешь делать?")


def test_explicit_intent_resolution_core_commands():
    assert resolve_explicit_intent("dashboard") == "dashboard"
    assert resolve_explicit_intent("analyze") == "analyze"
    assert resolve_explicit_intent("snapshot") == "snapshot"
    assert resolve_explicit_intent("trade plan") == "trade_plan"


def test_explicit_intent_prefers_help_over_templates():
    assert resolve_explicit_intent("What can you do?") == "help"


def test_non_explicit_query_returns_none():
    assert resolve_explicit_intent("why is sol pumping") is None


def test_context_intent_resolution_for_flow_actions():
    assert resolve_context_intent("modify order", {"flow": "orders_flow"}) == "setup_modify"
    assert resolve_context_intent("cancel all eth", {"flow": "orders_flow"}) == "orders_cancel_all"
    assert resolve_context_intent("confirm execute", {"flow": "setup_flow"}) == "setup_confirm"


def test_explicit_intent_market_mood():
    assert resolve_explicit_intent("market mood") == "market_mood"
    assert resolve_explicit_intent("sentiment") == "market_mood"
    assert resolve_explicit_intent("mood") == "market_mood"


def test_explicit_intent_whale_tracker():
    assert resolve_explicit_intent("show whales") == "whale_tracker"
    assert resolve_explicit_intent("whales") == "whale_tracker"
    assert resolve_explicit_intent("whale tracker") == "whale_tracker"
    assert resolve_explicit_intent("smart money") == "whale_tracker"


def test_explicit_intent_daily_alpha():
    assert resolve_explicit_intent("today's alpha") == "daily_alpha"
    assert resolve_explicit_intent("daily alpha") == "daily_alpha"
    assert resolve_explicit_intent("alpha") == "daily_alpha"


def test_explicit_intent_token_safety():
    assert resolve_explicit_intent("is ETH safe?") == "token_safety"
    assert resolve_explicit_intent("is $SOL safe") == "token_safety"
    assert resolve_explicit_intent("is BTC safe") == "token_safety"
