"""Use case template registry.

Templates define pre-built flows that map natural language triggers
to structured widget+action sequences.

20 use cases covering the full trading lifecycle:
 1. Profiling (smart onboarding)
 2. Asset snapshot
 3. Quick research
 4. Portfolio dashboard
 5. Risk overview
 6. Orders status
 7. Pre-trade analysis
 8. One-click confirm
 9. Batch execution
10. Cancel orders
11. Position management
12. Risk warning (auto)
13. Level monitoring (auto)
14. AI trade ideas
15. Cross-asset navigation
16. Asset comparison
17. Trade receipt
18. Analysis-only mode
19. Decision audit
20. Profile recast
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class UseCaseTemplate:
    """A pre-built use case flow."""

    name: str
    triggers: list[str]  # keyword patterns that activate this template
    credit_cost: str  # task type for credit lookup
    requires_wallet: bool = False
    requires_deposit: bool = False
    description: str = ""
    widget_types: list[str] = field(default_factory=list)  # widgets this flow renders
    auto_trigger: bool = False  # True if system-initiated (not user text)

    def matches(self, text: str) -> tuple[bool, dict[str, str]]:
        """Check if the text matches any of this template's triggers.

        Returns (matched, extracted_params).
        """
        text_lower = text.lower().strip()
        for trigger in self.triggers:
            if trigger.startswith("re:"):
                pattern = trigger[3:]
                match = re.search(pattern, text_lower)
                if match:
                    return True, match.groupdict()
            elif trigger in text_lower:
                return True, {}
        return False, {}


# ---------------------------------------------------------------------------
# Template definitions — 20 use cases
# ---------------------------------------------------------------------------

TEMPLATES: list[UseCaseTemplate] = [
    # 1. Profiling (smart onboarding)
    UseCaseTemplate(
        name="profiling",
        triggers=[
            "set up my profile",
            "onboarding",
            "change my profile",
            "profile setup",
            "get started",
        ],
        credit_cost="quick_qa",
        description="Run 5-screen smart onboarding: risk, style, goals, RM defaults",
        widget_types=["PROFILE_UPDATE"],
    ),
    # 2. Asset snapshot
    UseCaseTemplate(
        name="asset_snapshot",
        triggers=[
            r"what's happening with \$?(?P<token>\w+)",
            r"whats happening with \$?(?P<token>\w+)",
            r"show me \$?(?P<token>\w+)",
            r"(?P<token>\w+) snapshot",
            "what's going on",
            "what's happening",
            "whats happening",
        ],
        credit_cost="analyze",
        description="Full asset snapshot: TA, on-chain, news, sentiment, risk flags",
        widget_types=[
            "QUICK_STATS",
            "FLOW_PRESSURE",
            "MARKET_MOOD",
            "LEVELS",
            "INDICATORS",
            "WHALE_TRACKER",
        ],
    ),
    # 3. Quick research
    UseCaseTemplate(
        name="quick_research",
        triggers=[
            r"why is \$?(?P<token>\w+) (?P<direction>dropping|falling|pumping|rising|dumping)",
            r"what (?:happened|is happening) (?:with|to) \$?(?P<token>\w+)",
            "explain",
            "why is",
            "what news",
            "what happened",
        ],
        credit_cost="quick_qa",
        description="Quick research brief: causes, sources, scenarios, monitoring points",
        widget_types=["NEWS", "MARKET_MOOD"],
    ),
    # 4. Portfolio dashboard
    UseCaseTemplate(
        name="portfolio_analysis",
        triggers=[
            "analyze my portfolio",
            "check my wallet",
            "portfolio analysis",
            "my portfolio",
            "wallet analysis",
            "show my portfolio",
            "portfolio",
        ],
        credit_cost="PORTFOLIO_ANALYSIS",
        requires_wallet=True,
        description="Holdings, allocation, PnL, exposure by asset/sector, concentration warnings",
        widget_types=["PORTFOLIO_ANALYSIS"],
    ),
    # 5. Risk overview
    UseCaseTemplate(
        name="risk_overview",
        triggers=[
            "my risk",
            "risk overview",
            "total risk",
            "risk profile",
            "what's my risk",
            "whats my risk",
            "risk exposure",
            "drawdown",
        ],
        credit_cost="PORTFOLIO_ANALYSIS",
        requires_wallet=True,
        description="Drawdown, VaR proxy, largest risks, hedge suggestions",
        widget_types=["PORTFOLIO_ANALYSIS", "RISK_WARNING"],
    ),
    # 6. Orders status
    UseCaseTemplate(
        name="orders_status",
        triggers=[
            r"(?:what's|whats|what is) (?:the status of |up with )?my (?:order|orders)"
            r"(?: (?:on|for) \$?(?P<token>\w+))?",
            r"orders? (?:status|for) \$?(?P<token>\w+)",
            "my orders",
            "order status",
            "pending orders",
        ],
        credit_cost="quick_qa",
        description="Pending/filled/partial/cancelled orders with fill prices and linked SL/TP",
        widget_types=["ORDERS_STATUS"],
    ),
    # 7. Pre-trade analysis
    UseCaseTemplate(
        name="pre_trade",
        triggers=[
            r"(?:i )?want to (?:buy|long|sell|short) \$?(?P<token>\w+)",
            r"should i (?:buy|sell) \$?(?P<token>\w+)",
            r"what do you think (?:about|of) (?:buying|selling) \$?(?P<token>\w+)",
            r"analyze \$?(?P<token>\w+) for (?:a )?trade",
            r"trade idea (?:for )?\$?(?P<token>\w+)",
        ],
        credit_cost="trade_plan",
        description="Snapshot + ready preset entry/SL/TP + risk/reward + invalidation",
        widget_types=["QUICK_STATS", "LEVELS", "INDICATORS", "SETUP"],
    ),
    # 8. One-click confirm
    UseCaseTemplate(
        name="confirm_execute",
        triggers=[
            "ok do it",
            "execute",
            "confirm",
            "let's go",
            "lets go",
            "place the order",
            "place order",
            "go ahead",
        ],
        credit_cost="trade_plan",
        requires_deposit=True,
        description="Confirm widget with parameters, one confirmation step",
        widget_types=["CONFIRM"],
    ),
    # 9. Batch execution (handled by financial layer after confirm)
    # Not user-triggered — system flow after confirm_execute
    # 10. Cancel orders
    UseCaseTemplate(
        name="cancel_orders",
        triggers=[
            r"cancel (?:all )?(?:orders? )?(?:on |for )?\$?(?P<token>\w+)",
            r"cancel (?:everything|all)(?: on \$?(?P<token>\w+))?",
            "cancel order",
            "cancel all",
        ],
        credit_cost="quick_qa",
        requires_wallet=True,
        description="Find orders, show what will be cancelled, confirm, cancel, show status",
        widget_types=["ORDERS_STATUS"],
    ),
    # 11. Position management
    UseCaseTemplate(
        name="position_management",
        triggers=[
            r"(?:what (?:should i )?do with|manage) (?:my )?position"
            r"(?: (?:on|for) \$?(?P<token>\w+))?",
            "move stop",
            "partial exit",
            "partial close",
            "take profit",
            "close position",
            "reduce exposure",
        ],
        credit_cost="quick_qa",
        requires_wallet=True,
        description="Move stop, partial take, hold, invalidate, reduce exposure",
        widget_types=["POSITION_STATUS"],
    ),
    # 12. Risk warning (auto-triggered)
    UseCaseTemplate(
        name="risk_warning",
        triggers=[],  # System-initiated, no user triggers
        credit_cost="quick_qa",
        auto_trigger=True,
        description="Auto-alert on drawdown, exposure breach, frequency, emotional patterns",
        widget_types=["RISK_WARNING"],
    ),
    # 13. Level monitoring (auto-triggered)
    UseCaseTemplate(
        name="level_monitoring",
        triggers=[
            "set alert",
            "monitor level",
            "watch level",
            "notify me",
            "alert when",
        ],
        credit_cost="quick_qa",
        description="Background level/trigger monitoring with alert events",
        widget_types=["LEVELS"],
    ),
    # 14. AI trade ideas
    UseCaseTemplate(
        name="trade_ideas",
        triggers=[
            "suggest a trade",
            "give me ideas",
            "trade ideas",
            "what should i trade",
            "find setups",
            "screening",
            "scan",
        ],
        credit_cost="SETUP",
        description="2-5 idea cards with entry/SL/TP, confidence, rationale",
        widget_types=["IDEA_CARD"],
    ),
    # 15. Cross-asset navigation (UI-triggered via idea card click)
    # Not user-text-triggered — handled by navigate action
    # 16. Asset comparison
    UseCaseTemplate(
        name="compare",
        triggers=[
            r"\$?(?P<token_a>\w+) vs \$?(?P<token_b>\w+)",
            r"compare \$?(?P<token_a>\w+) (?:and|with|vs) \$?(?P<token_b>\w+)",
            r"which is better,? \$?(?P<token_a>\w+) or \$?(?P<token_b>\w+)",
        ],
        credit_cost="analyze",
        description="Side-by-side metrics, risk, trend, smart money, style preference",
        widget_types=["COMPARE"],
    ),
    # 17. Trade receipt (auto after execution)
    UseCaseTemplate(
        name="trade_receipt",
        triggers=[],  # System-initiated after execution
        credit_cost="quick_qa",
        auto_trigger=True,
        description="Post-execution: fill price, PnL, levels, review conditions",
        widget_types=["TRADE_RECEIPT"],
    ),
    # 18. Analysis-only mode
    UseCaseTemplate(
        name="analysis_only",
        triggers=[
            "analyze only",
            "no execution",
            "just analysis",
            "simulation",
            "simulate",
            "export preset",
            "save alert",
        ],
        credit_cost="analyze",
        description="Same presets/widgets but export/simulate/save instead of execute",
        widget_types=["SETUP", "LEVELS", "INDICATORS"],
    ),
    # 19. Decision audit
    UseCaseTemplate(
        name="decision_audit",
        triggers=[
            "why did you",
            "explain your decision",
            "why this trade",
            "audit",
            "decision trace",
            "why do you suggest",
            "show me your reasoning",
        ],
        credit_cost="quick_qa",
        description="Signals used, weights, critical factors, risk flags",
        widget_types=["DECISION_TRACE"],
    ),
    # 20. Profile recast
    UseCaseTemplate(
        name="profile_recast",
        triggers=[
            r"i(?:'m| am) now (?P<style>scalp|day|swing|position|long)",
            "change my style",
            "change risk",
            "update profile",
            "switch to",
            "new risk profile",
        ],
        credit_cost="quick_qa",
        description="Update profile, recalculate defaults, apply to future presets",
        widget_types=["PROFILE_UPDATE"],
    ),
    # Existing templates that cover additional angles
    UseCaseTemplate(
        name="daily_alpha",
        triggers=[
            "today's alpha",
            "daily alpha",
            "daily brief",
            "morning brief",
            "give me alpha",
            "alpha",
        ],
        credit_cost="SETUP",
        description="Top movers + narratives + 2-3 setup cards + mood",
        widget_types=["MARKET_MOOD", "NARRATIVE_PULSE", "IDEA_CARD"],
    ),
    UseCaseTemplate(
        name="token_safety",
        triggers=[
            re.escape("is $") + r"(?P<token>\w+) safe",
            r"rug check (?P<token>\w+)",
            r"check \$(?P<token>\w+)",
            r"is (?P<token>\w+) safe",
            r"safety (?P<token>\w+)",
        ],
        credit_cost="TOKEN_ONCHAIN",
        description="On-chain deep dive, safety score, risk flags",
        widget_types=["TOKEN_ONCHAIN"],
    ),
    UseCaseTemplate(
        name="rebalance",
        triggers=[
            "rebalance",
            "change allocation",
            "rebalance to",
            "adjust portfolio",
        ],
        credit_cost="rebalance",
        requires_wallet=True,
        requires_deposit=True,
        description="Show current allocation, calculate trades, execute rebalance",
        widget_types=["PORTFOLIO_ANALYSIS", "CONFIRM"],
    ),
    UseCaseTemplate(
        name="sentiment",
        triggers=[
            r"sentiment (?:on |for )?\$?(?P<token>\w+)",
            r"what are people saying about \$?(?P<token>\w+)",
            r"mood (?:on |for )?\$?(?P<token>\w+)",
            "market mood",
            "sentiment",
            "what's the mood",
            "whats the mood",
        ],
        credit_cost="MARKET_MOOD",
        description="Social sentiment, funding rates, fear/greed breakdown",
        widget_types=["MARKET_MOOD"],
    ),
    UseCaseTemplate(
        name="whale_tracker",
        triggers=[
            "show whales",
            "whale tracker",
            "whale moves",
            "whales",
            "smart money",
        ],
        credit_cost="WHALE_TRACKER",
        description="Supply distribution, whale flows, notable transactions",
        widget_types=["WHALE_TRACKER"],
    ),
    UseCaseTemplate(
        name="narrative",
        triggers=[
            "what's trending",
            "whats trending",
            "trending",
            "narratives",
            "narrative pulse",
            "what's hot",
        ],
        credit_cost="NARRATIVE_PULSE",
        description="Weekly catalysts, sector movement, catch-up plays",
        widget_types=["NARRATIVE_PULSE"],
    ),
    UseCaseTemplate(
        name="btc_analysis",
        triggers=[
            "analyze btc",
            "btc analysis",
            "full btc",
            "bitcoin analysis",
        ],
        credit_cost="BTC_ANALYSIS",
        description="Comprehensive BTC report: TLDR, mood, levels, scenarios",
        widget_types=["BTC_ANALYSIS"],
    ),
]

# Make trigger patterns use regex when they contain regex syntax
for t in TEMPLATES:
    t.triggers = [f"re:{tr}" if any(c in tr for c in r"(?+*\[") else tr for tr in t.triggers]


class TemplateRegistry:
    """Registry for use case templates."""

    def __init__(self):
        self.templates = {t.name: t for t in TEMPLATES}

    def match(self, text: str) -> tuple[UseCaseTemplate | None, dict[str, str]]:
        """Find the first template that matches the user text.

        Returns (template, extracted_params) or (None, {}).
        """
        for template in TEMPLATES:
            if template.auto_trigger:
                continue  # Skip auto-triggered templates
            matched, params = template.matches(text)
            if matched:
                return template, params
        return None, {}

    def get(self, name: str) -> UseCaseTemplate | None:
        return self.templates.get(name)

    def list_user_templates(self) -> list[UseCaseTemplate]:
        """Return all user-triggerable templates (excludes auto-triggered)."""
        return [t for t in TEMPLATES if not t.auto_trigger]

    def list_auto_templates(self) -> list[UseCaseTemplate]:
        """Return all auto-triggered templates."""
        return [t for t in TEMPLATES if t.auto_trigger]
