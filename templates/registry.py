"""Use case template registry.

Templates define pre-built flows that map natural language triggers
to structured widget+action sequences.

Template 1: "Analyze my portfolio"
Template 2: "Give me today's alpha"
Template 3: "Is $TOKEN safe?"
Template 4: "Rebalance to X%"
Template 5: "What's the sentiment on $X?"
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
# Template definitions
# ---------------------------------------------------------------------------

TEMPLATES: list[UseCaseTemplate] = [
    UseCaseTemplate(
        name="portfolio_analysis",
        triggers=[
            "analyze my portfolio",
            "check my wallet",
            "portfolio analysis",
            "my portfolio",
            "wallet analysis",
            "portfolio",
        ],
        credit_cost="PORTFOLIO_ANALYSIS",
        requires_wallet=True,
        description="Fetch wallet holdings, show allocation, risk, rebalance suggestions",
    ),
    UseCaseTemplate(
        name="daily_alpha",
        triggers=[
            "today's alpha",
            "daily alpha",
            "what should i trade",
            "daily brief",
            "morning brief",
            "give me alpha",
            "alpha",
        ],
        credit_cost="SETUP",
        description="Top movers + narratives + 2-3 setup cards + mood",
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
    ),
]

# Make trigger patterns use regex when they contain regex syntax
for t in TEMPLATES:
    t.triggers = [
        f"re:{tr}" if any(c in tr for c in r"(?+*\[") else tr
        for tr in t.triggers
    ]


class TemplateRegistry:
    """Registry for use case templates."""

    def __init__(self):
        self.templates = {t.name: t for t in TEMPLATES}

    def match(self, text: str) -> tuple[UseCaseTemplate | None, dict[str, str]]:
        """Find the first template that matches the user text.

        Returns (template, extracted_params) or (None, {}).
        """
        for template in TEMPLATES:
            matched, params = template.matches(text)
            if matched:
                return template, params
        return None, {}

    def get(self, name: str) -> UseCaseTemplate | None:
        return self.templates.get(name)
