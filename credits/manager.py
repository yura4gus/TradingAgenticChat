"""Credit economy and monetization system.

Credit allocation:
  - Free (no deposit): 1000 credits/day
  - Deposited ($100+):  50 credits/day
  - Pro subscription:    unlimited basic+standard
  - Elite subscription:  unlimited all

Credit costs by task type:
  - Basic (1 cr):    quick price, simple Q&A, market mood
  - Standard (2-3):  setup, whale tracker, narrative pulse
  - Advanced (5):    full analysis, portfolio review
  - Premium (10):    deep research report, rebalance plan
  - Alerts (0):      auto-generated events
"""

from __future__ import annotations

from enum import Enum

from models.user_profile import SubscriptionTier, UserProfile

# Tokens consumed per 1 LLM credit charge.
# Canonical value lives in trading_chat.config.LLM_TOKENS_PER_CREDIT
# but cannot be imported here due to circular dependency.
LLM_TOKENS_PER_CREDIT = 1000


class CreditCost(int, Enum):
    """Credit costs for different task types."""

    FREE = 0
    BASIC = 1
    STANDARD_LOW = 2
    STANDARD = 3
    ADVANCED = 5
    PREMIUM = 10


# Map widget/task types to their credit costs
TASK_COSTS: dict[str, CreditCost] = {
    # Basic (1 credit)
    "MARKET_MOOD": CreditCost.BASIC,
    "price": CreditCost.BASIC,
    "quick_qa": CreditCost.BASIC,
    "FLOW": CreditCost.BASIC,
    "sentiment": CreditCost.BASIC,
    # Standard (2-3 credits)
    "SETUP": CreditCost.STANDARD_LOW,
    "WHALE_TRACKER": CreditCost.STANDARD_LOW,
    "NARRATIVE_PULSE": CreditCost.STANDARD,
    "TOKEN_ONCHAIN": CreditCost.STANDARD,
    "ROTATION": CreditCost.STANDARD_LOW,
    "ACCUMULATION": CreditCost.STANDARD_LOW,
    # Advanced (5 credits)
    "BTC_ANALYSIS": CreditCost.ADVANCED,
    "PORTFOLIO_ANALYSIS": CreditCost.ADVANCED,
    "analyze": CreditCost.ADVANCED,
    "trade_plan": CreditCost.ADVANCED,
    # Premium (10 credits)
    "TOKEN_REPORT": CreditCost.PREMIUM,
    "rebalance": CreditCost.PREMIUM,
    "deep_research": CreditCost.PREMIUM,
    # Free (auto alerts)
    "NEWS": CreditCost.FREE,
    "ONCHAIN_EVENT": CreditCost.FREE,
    "DEX_ALERT": CreditCost.FREE,
}

# Subscription tier access levels
_TIER_ACCESS: dict[SubscriptionTier, set[CreditCost]] = {
    SubscriptionTier.FREE: {CreditCost.FREE, CreditCost.BASIC},
    SubscriptionTier.PRO: {
        CreditCost.FREE,
        CreditCost.BASIC,
        CreditCost.STANDARD_LOW,
        CreditCost.STANDARD,
        CreditCost.ADVANCED,
    },
    SubscriptionTier.ELITE: {
        CreditCost.FREE,
        CreditCost.BASIC,
        CreditCost.STANDARD_LOW,
        CreditCost.STANDARD,
        CreditCost.ADVANCED,
        CreditCost.PREMIUM,
    },
}

# Daily credit limits by user state
_DAILY_CREDITS: dict[str, int] = {
    "no_deposit": 1000,
    "deposited": 50,
}


class CreditManager:
    """Manages credit balance, spending, and access control."""

    def get_task_cost(self, task_type: str) -> CreditCost:
        """Get the credit cost for a task type."""
        return TASK_COSTS.get(task_type, CreditCost.BASIC)

    def can_afford(self, profile: UserProfile, task_type: str) -> bool:
        """Check if user can afford a task."""
        cost = self.get_task_cost(task_type)

        # Unlimited for subscribers (within tier access)
        if profile.subscription_tier in (SubscriptionTier.PRO, SubscriptionTier.ELITE):
            return cost in _TIER_ACCESS[profile.subscription_tier]

        # Credit-based for free users
        return profile.credits_balance >= cost.value

    def has_access(self, profile: UserProfile, task_type: str) -> bool:
        """Check if user's subscription tier grants access to this task type."""
        cost = self.get_task_cost(task_type)
        return cost in _TIER_ACCESS[profile.subscription_tier]

    def spend(self, profile: UserProfile, task_type: str) -> UserProfile:
        """Deduct credits for a task. Returns updated profile."""
        cost = self.get_task_cost(task_type)

        # Subscribers with access don't spend credits
        if profile.subscription_tier != SubscriptionTier.FREE:
            if cost in _TIER_ACCESS[profile.subscription_tier]:
                return profile

        new_balance = max(0, profile.credits_balance - cost.value)
        return profile.model_copy(update={"credits_balance": new_balance})

    def requires_deposit(self, profile: UserProfile, task_type: str) -> bool:
        """Check if a task requires deposit (e.g., trade execution)."""
        execution_tasks = {"confirm_execute", "rebalance", "trade_plan"}
        return task_type in execution_tasks and profile.deposit_amount_usd < 50

    def get_daily_limit(self, profile: UserProfile) -> int:
        """Get user's daily credit limit."""
        if profile.subscription_tier != SubscriptionTier.FREE:
            return -1  # unlimited
        if profile.deposit_amount_usd >= 100:
            return _DAILY_CREDITS["deposited"]
        return _DAILY_CREDITS["no_deposit"]

    def render_credits_status(self, profile: UserProfile) -> str:
        """Render a credits status line for the UI."""
        if profile.subscription_tier == SubscriptionTier.ELITE:
            return "Unlimited (Elite)"
        if profile.subscription_tier == SubscriptionTier.PRO:
            return "Unlimited basic+standard (Pro)"
        limit = self.get_daily_limit(profile)
        return f"{profile.credits_balance}/{limit} credits today"

    def render_exhausted_prompt(self, profile: UserProfile) -> str:
        """Render the 'credits exhausted' activation prompt."""
        return (
            "## Credits Exhausted\n\n"
            "You've used all your daily credits.\n\n"
            "| Tier | Price | What you get |\n"
            "|---|---|---|\n"
            "| **Pro** | $29/mo | Unlimited basic + standard analysis |\n"
            "| **Elite** | $99/mo | Unlimited ALL tasks + premium reports |\n\n"
            "Or deposit $100+ to get **50 credits/day** for free."
        )

    def render_deposit_prompt(self) -> str:
        """Render the 'trade requires deposit' prompt."""
        return (
            "## Trading Requires a Deposit\n\n"
            "This setup looks good! To execute:\n\n"
            "1. Connect wallet\n"
            "2. Deposit min $100\n"
            "3. One-click trade\n\n"
            "| | |\n|---|---|\n"
            "| **Security** | Non-custodial, you control keys |\n"
            "| **Execution** | via OKX DEX aggregator |\n"
        )

    def calculate_dynamic_cost(
        self,
        task_type: str,
        sources: list | None = None,
        steps_count: int = 0,
        agents_count: int = 0,
    ) -> object:
        """Calculate cost breakdown based on actual pipeline work.

        Returns a CostBreakdown instance with dynamic totals.
        """
        from chat.request_record import CostBreakdown

        base = self.get_task_cost(task_type).value
        total_tokens = 0
        llm_cost = 0
        data_cost = 0

        if sources:
            for s in sources:
                tokens = getattr(s, "tokens_used", 0) or 0
                total_tokens += tokens
                stype = getattr(s, "source_type", "")
                provider = getattr(s, "provider", "")
                if stype == "llm" or "llm" in provider:
                    llm_cost += max(1, tokens // LLM_TOKENS_PER_CREDIT)
                elif stype == "live":
                    data_cost += 1

        agent_cost = agents_count
        total = base + llm_cost + data_cost + agent_cost

        return CostBreakdown(
            total_credits=total,
            base_cost=base,
            llm_cost=llm_cost,
            data_cost=data_cost,
            agent_cost=agent_cost,
            steps_count=steps_count,
            agents_count=agents_count,
            providers_count=len(sources) if sources else 0,
            total_tokens=total_tokens,
        )

    def render_first_value_prompt(self, profile: UserProfile) -> str:
        """Render the 'after first value' activation prompt."""
        used = self.get_daily_limit(profile) - profile.credits_balance
        limit = self.get_daily_limit(profile)
        return (
            f"You've used **{used}** of **{limit}** free credits today.\n\n"
            "Deposit $100+ to get:\n"
            "- 50 credits/day (5x more)\n"
            "- Execute trades directly\n"
            "- Real-time whale alerts"
        )
