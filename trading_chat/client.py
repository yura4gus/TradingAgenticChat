"""TradingChatClient — main entry point for the Trading Chat library.

This is the class that the RateXAI team uses to embed the trading chat
into their platform. It provides a clean, high-level API for:
- User profile creation and onboarding
- Agent selection based on user persona
- Context snapshot building
- Trade plan generation and execution
- Widget dashboard rendering
- Credit management
- Position management
"""

from __future__ import annotations

from typing import Any

from agents.base import BaseAgent
from agents.factory import create_agent
from agents.position_agent import PositionAgent
from context.snapshot import ContextSnapshot, build_snapshot
from credits.manager import CreditManager
from execution.financial_layer import FinancialLayer
from llm.factory import create_llm_provider, get_available_providers
from llm.provider import LLMProvider
from mcp_bus.orchestrator import MCPOrchestrator
from models.position import Position
from models.trade_plan import TradePlan
from models.user_profile import (
    RiskProfile,
    TradingGoal,
    TradingStyle,
    UserGoal,
    UserProfile,
)
from onboarding.auto_config import build_auto_config, build_hotkeys, build_rm_defaults
from templates.registry import TemplateRegistry
from trading_chat.config import TradingChatConfig


class TradingChatClient:
    """Main client for the RateXAI Trading Chat library.

    This is the integration point for embedding into the RateXAI platform.
    All operations are available through this single client.
    """

    def __init__(self, config: TradingChatConfig | None = None):
        self._config = config or TradingChatConfig()

        # LLM provider
        self._llm = create_llm_provider(
            provider_name=self._config.llm_provider,
            anthropic_api_key=self._config.anthropic_api_key,
            qwen_api_key=self._config.qwen_api_key,
            qwen_base_url=self._config.qwen_base_url,
            qwen_model=self._config.qwen_model,
        )

        # Internal services
        self._mcp = MCPOrchestrator()
        self._credit_manager = CreditManager()
        self._template_registry = TemplateRegistry()
        self._position_agent = PositionAgent()
        self._financial_layer = FinancialLayer(
            base_url=self._config.financial_layer_url,
            api_key=self._config.financial_layer_api_key,
        )

    # ------------------------------------------------------------------
    # Profile & Onboarding
    # ------------------------------------------------------------------

    def create_profile(
        self,
        user_id: str = "default",
        style: str = "day",
        risk: str = "balanced",
        goals: list[str] | None = None,
    ) -> UserProfile:
        """Create a user profile from onboarding inputs.

        Args:
            user_id: Unique user identifier.
            style: Trading style ("scalp", "day", "intraday", "swing", "long", "position").
            risk: Risk profile ("conservative", "balanced", "aggressive").
            goals: List of goal strings
                ("protect", "opportunities", "execute", "narratives", "learn").

        Returns:
            Fully configured UserProfile.
        """
        trading_style = TradingStyle(style)
        risk_profile = RiskProfile(risk)
        user_goals = [UserGoal(g) for g in (goals or ["opportunities"])]

        # Auto-generate configs from inputs
        risk_config, analysis_config, widget_config = build_auto_config(
            goal=TradingGoal.TRADING,  # Derived from goals
            style=trading_style,
            risk_profile=risk_profile,
        )

        rm_defaults = build_rm_defaults(trading_style, risk_profile)
        hotkeys = build_hotkeys(trading_style)

        return UserProfile(
            user_id=user_id,
            style=trading_style,
            risk_profile=risk_profile,
            goals=user_goals,
            risk_config=risk_config,
            analysis_config=analysis_config,
            widget_config=widget_config,
            rm_defaults=rm_defaults,
            hotkeys=hotkeys,
        )

    # ------------------------------------------------------------------
    # Agent Selection
    # ------------------------------------------------------------------

    @property
    def llm(self) -> LLMProvider:
        """Access the active LLM provider."""
        return self._llm

    @property
    def available_providers(self) -> list[str]:
        """List available LLM provider names."""
        return get_available_providers(
            anthropic_api_key=self._config.anthropic_api_key,
            qwen_base_url=self._config.qwen_base_url,
        )

    def get_agent(self, profile: UserProfile) -> BaseAgent:
        """Get the appropriate trading agent persona for the user profile.

        Maps user's trading style to agent:
          SCALP → ScalperAgent
          DAY → DayTraderAgent
          SWING → SwingAgent
          LONG → InstitutionalAgent
          Research goals → ResearcherAgent
        """
        return create_agent(profile, llm=self._llm)

    # ------------------------------------------------------------------
    # Context & Snapshots
    # ------------------------------------------------------------------

    async def build_snapshot(
        self,
        asset: str,
        profile: UserProfile,
    ) -> ContextSnapshot:
        """Build a unified context snapshot for the given asset.

        Calls all data providers via MCP orchestrator (with demo fallback).
        """
        return await build_snapshot(
            asset=asset,
            user_id=profile.user_id,
            timeframes=profile.analysis_config.default_timeframes,
            mcp=self._mcp,
        )

    # ------------------------------------------------------------------
    # Dashboard & Widgets
    # ------------------------------------------------------------------

    async def get_dashboard(self, asset: str) -> dict[str, Any]:
        """V7.0 core flow: get all auto-widget cards for a token.

        Returns dict of widget_type -> card object.
        """
        return await self._mcp.get_auto_widgets(asset)

    async def get_widget(self, widget_type: str, asset: str, **kwargs: Any) -> Any:
        """Fetch a single widget card by type.

        Args:
            widget_type: One of "MARKET_MOOD", "WHALE_TRACKER", "TOKEN_ONCHAIN",
                "NARRATIVE_PULSE", "PORTFOLIO_ANALYSIS", "BTC_ANALYSIS",
                "QUICK_STATS", "FLOW_PRESSURE", "LEVELS", "INDICATORS".
            asset: Asset symbol.
            **kwargs: Additional parameters (e.g., timeframe for indicators).
        """
        method_map = {
            "MARKET_MOOD": lambda: self._mcp.get_market_mood(asset),
            "WHALE_TRACKER": lambda: self._mcp.get_whale_tracker(asset),
            "TOKEN_ONCHAIN": lambda: self._mcp.get_token_onchain(asset),
            "NARRATIVE_PULSE": lambda: self._mcp.get_narrative_pulse(
                kwargs.get("narrative", "Market")
            ),
            "PORTFOLIO_ANALYSIS": lambda: self._mcp.get_portfolio_analysis(
                kwargs.get("user_id", "")
            ),
            "BTC_ANALYSIS": lambda: self._mcp.get_btc_analysis(),
            "QUICK_STATS": lambda: self._mcp.get_quick_stats(asset),
            "FLOW_PRESSURE": lambda: self._mcp.get_flow_pressure(asset),
            "LEVELS": lambda: self._mcp.get_levels(asset),
            "INDICATORS": lambda: self._mcp.get_indicators(asset, kwargs.get("timeframe", "1h")),
        }

        fetcher = method_map.get(widget_type)
        if fetcher:
            return await fetcher()
        raise ValueError(f"Unknown widget type: {widget_type}")

    async def get_global_feed(self) -> list[dict[str, Any]]:
        """Get global feed items (events, news, setups)."""
        return await self._mcp.get_global_feed()

    # ------------------------------------------------------------------
    # Trade Plans
    # ------------------------------------------------------------------

    async def generate_plan(
        self,
        asset: str,
        profile: UserProfile,
        snapshot: ContextSnapshot | None = None,
    ) -> TradePlan:
        """Generate a trade plan for the given asset.

        If no snapshot is provided, builds one first.
        Uses the appropriate agent persona based on user profile.
        """
        if snapshot is None:
            snapshot = await self.build_snapshot(asset, profile)

        agent = self.get_agent(profile)
        return await agent.generate_plan(snapshot, profile)

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    async def execute_plan(self, plan: TradePlan) -> Position:
        """Send a confirmed trade plan to the financial layer for execution."""
        return await self._financial_layer.execute_plan(plan)

    async def cancel_position(self, position_id: str) -> dict[str, Any]:
        """Cancel all orders for a position."""
        return await self._financial_layer.cancel_orders(position_id)

    async def modify_stop(self, position_id: str, new_price: float) -> dict[str, Any]:
        """Move stop-loss for a position."""
        return await self._financial_layer.modify_stop(position_id, new_price)

    async def partial_close(self, position_id: str, close_pct: float) -> dict[str, Any]:
        """Partially close a position."""
        return await self._financial_layer.partial_close(position_id, close_pct)

    # ------------------------------------------------------------------
    # Position Management
    # ------------------------------------------------------------------

    def evaluate_position(
        self,
        position: Position,
        snapshot: ContextSnapshot,
        profile: UserProfile,
    ) -> Position:
        """Evaluate a position against current data and return suggestions."""
        return self._position_agent.evaluate(position, snapshot, profile)

    # ------------------------------------------------------------------
    # Credits
    # ------------------------------------------------------------------

    @property
    def credit_manager(self) -> CreditManager:
        """Access the credit manager for credit checks and spending."""
        return self._credit_manager

    # ------------------------------------------------------------------
    # Templates
    # ------------------------------------------------------------------

    def match_template(self, text: str) -> tuple[Any, dict[str, str]]:
        """Match user text against use case templates.

        Returns (template, extracted_params) or (None, {}).
        """
        return self._template_registry.match(text)

    @property
    def template_registry(self) -> TemplateRegistry:
        """Access the template registry."""
        return self._template_registry

    # ------------------------------------------------------------------
    # MCP Orchestrator (for advanced use)
    # ------------------------------------------------------------------

    @property
    def mcp(self) -> MCPOrchestrator:
        """Direct access to the MCP orchestrator."""
        return self._mcp
