"""Comprehensive mock scenarios for full-cycle testing.

Provides realistic mock data for every use case flow:
  1. Profiling → onboarding summary
  2. Asset snapshot → dashboard with all widgets
  3. Quick research → sentiment + whale + onchain
  4. Risk overview → portfolio analysis
  5. Orders status → active orders
  6. Pre-trade context → setup card
  7. Confirm → execute
  8. Cancel → cancelled orders
  9. Position management → live position
  10. Risk warning → triggered alert
  11. Level monitoring → price alerts
  12. Trade ideas → AI-generated ideas
  13. Compare → side-by-side assets
  14. Trade receipt → post-execution
  15. Analysis-only → researcher flow
  16. Decision audit → trace signals
  17. Profile recast → updated settings
  18. Narrative pulse → trending themes
  19. Global feed → news + events
  20. Full cycle → end-to-end flow
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from models.position import ExecutionStatus, OrderState, Position, PositionStatus
from models.trade_plan import EntryOrder, OrderSide, TakeProfitLevel, TradePlan
from trading_chat.config import DEFAULT_ASSET_SYMBOL
from widgets.html.compare import CompareAsset, CompareData
from widgets.html.confirm import ConfirmData
from widgets.html.decision_trace import DecisionTraceData, TraceSignal
from widgets.html.idea_card import IdeaData
from widgets.html.orders_status import OrderInfo, OrdersStatusData
from widgets.html.risk_warning import RiskWarningData
from widgets.html.trade_receipt import TradeReceiptData


@dataclass
class MockScenarios:
    """Factory for mock data across all use cases."""

    asset: str = DEFAULT_ASSET_SYMBOL

    def _live_price(self) -> float:
        """Try to get live price from session snapshot; return 0 if unavailable."""
        try:
            from runtime.session.adapter import session

            snapshot = session.get("last_snapshot")
            if snapshot is not None:
                technical = getattr(snapshot, "technical", None) or (
                    snapshot if isinstance(snapshot, dict) else {}
                )
                if isinstance(technical, dict):
                    p = technical.get("price", 0)
                    if p and float(p) > 0:
                        return float(p)
        except Exception:
            pass
        return 0

    def trade_plan(self) -> TradePlan:
        """Generate a realistic trade plan for the asset."""
        price = self._live_price()
        if not price:
            _fallback = {"BTC": 68000, "ETH": 3250, "SOL": 142, "BNB": 620, "ARB": 1.2}
            price = _fallback.get(self.asset, 100)

        return TradePlan(
            plan_id=str(uuid.uuid4()),
            snapshot_id=str(uuid.uuid4()),
            asset=self.asset,
            side=OrderSide.BUY,
            timeframe="4h",
            allocation_pct=5.0,
            allocation_risk_units=1.5,
            entries=[
                EntryOrder(price=price * 0.995, size_pct=60.0, order_type="limit"),
                EntryOrder(price=price * 0.985, size_pct=40.0, order_type="limit"),
            ],
            stop_loss=round(price * 0.96, 2),
            take_profits=[
                TakeProfitLevel(price=round(price * 1.03, 2), close_pct=40.0, label="TP1"),
                TakeProfitLevel(price=round(price * 1.06, 2), close_pct=35.0, label="TP2"),
                TakeProfitLevel(price=round(price * 1.10, 2), close_pct=25.0, label="TP3"),
            ],
            expected_rr=2.5,
            thesis=(
                f"Buy {self.asset} on pullback to key support zone. "
                f"Bullish MACD cross on 4h. RSI recovering from oversold. "
                f"Strong bid wall at ${price * 0.985:,.0f}. "
                f"Whale accumulation detected in last 24h."
            ),
            invalidation=(
                f"Break below ${price * 0.96:,.0f} with volume > 2x avg. "
                f"Funding rate turning sharply negative."
            ),
            cancel_conditions=[
                f"Price drops below ${price * 0.96:,.0f}",
                "Funding rate flips negative (>-0.05%)",
                "BTC breaks below $60,000",
                "Volume drops >50% within entry window",
            ],
        )

    def position(self, plan: TradePlan | None = None) -> Position:
        """Generate a mock open position."""
        if plan is None:
            plan = self.trade_plan()

        avg_entry = plan.avg_entry_price()
        current = avg_entry * 1.018  # +1.8% profit

        return Position(
            position_id=str(uuid.uuid4()),
            plan_id=plan.plan_id,
            asset=self.asset,
            side=plan.side.value,
            status=PositionStatus.OPEN,
            entry_avg=round(avg_entry, 2),
            current_price=round(current, 2),
            size=1.5,
            unrealized_pnl=round((current - avg_entry) * 1.5, 2),
            unrealized_pnl_pct=round((current - avg_entry) / avg_entry * 100, 2),
            orders=[
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type="limit_entry",
                    price=plan.entries[0].price,
                    status=ExecutionStatus.FILLED,
                    filled_qty=0.9,
                ),
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type="limit_entry",
                    price=plan.entries[1].price if len(plan.entries) > 1 else plan.entries[0].price,
                    status=ExecutionStatus.FILLED,
                    filled_qty=0.6,
                ),
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type="stop_loss",
                    price=plan.stop_loss,
                    status=ExecutionStatus.PLACED,
                    filled_qty=0,
                ),
                OrderState(
                    order_id=str(uuid.uuid4()),
                    order_type="take_profit",
                    price=plan.take_profits[0].price,
                    status=ExecutionStatus.PLACED,
                    filled_qty=0,
                ),
            ],
            risk_warnings=[
                "Position approaching 1st take-profit level",
                "Funding rate turning slightly negative (-0.01%)",
            ],
            suggestions=[
                "Consider moving stop to breakeven after TP1 hit",
                "Trail stop with 1.5 ATR distance",
            ],
        )

    def confirm_data(self, plan: TradePlan | None = None) -> ConfirmData:
        """Generate confirm dialog data from a plan."""
        if plan is None:
            plan = self.trade_plan()

        avg_entry = plan.avg_entry_price()
        portfolio_value = 47_230  # mock

        return ConfirmData(
            asset=plan.asset,
            side=plan.side.value,
            entry_price=round(avg_entry, 2),
            stop_loss=plan.stop_loss,
            take_profits=[{"price": tp.price, "label": tp.label} for tp in plan.take_profits],
            allocation_pct=plan.allocation_pct,
            allocation_usd=round(portfolio_value * plan.allocation_pct / 100, 2),
            risk_reward=plan.expected_rr,
            plan_id=plan.plan_id,
        )

    def trade_receipt(self, plan: TradePlan | None = None) -> TradeReceiptData:
        """Generate a post-execution trade receipt."""
        if plan is None:
            plan = self.trade_plan()

        avg_entry = plan.avg_entry_price()
        current = avg_entry * 1.005  # just filled, slight slippage up

        return TradeReceiptData(
            asset=plan.asset,
            side=plan.side.value,
            avg_fill_price=round(avg_entry * 1.001, 2),
            filled_qty=1.5,
            total_cost_usd=round(avg_entry * 1.001 * 1.5, 2),
            stop_loss=plan.stop_loss,
            take_profits=[{"price": tp.price, "label": tp.label} for tp in plan.take_profits],
            unrealized_pnl=round((current - avg_entry * 1.001) * 1.5, 2),
            unrealized_pnl_pct=round((current - avg_entry * 1.001) / (avg_entry * 1.001) * 100, 2),
            position_id=str(uuid.uuid4()),
            review_conditions=[
                "Check position after 4h candle close",
                "Monitor BTC correlation if it breaks $66K",
                "Tighten stop if funding goes > -0.03%",
            ],
        )

    def risk_warning(self) -> RiskWarningData:
        """Generate a risk warning alert."""
        return RiskWarningData(
            severity="warning",
            title=f"{self.asset} Approaching Stop Loss",
            description=(
                f"{self.asset} has moved within 1.2% of your stop-loss level. "
                f"Current drawdown: -3.8%. Volume increasing on the sell side."
            ),
            trigger="Price within 1.5% of stop-loss",
            suggested_actions=[
                "Move stop-loss to breakeven if in profit",
                "Reduce position size by 25%",
                "Set alert at the next support level",
                "Review market mood for sentiment shift",
            ],
            asset=self.asset,
            position_id=str(uuid.uuid4()),
        )

    def compare_data(self) -> CompareData:
        """Generate side-by-side comparison data using current asset."""
        # Build per-asset mock data
        _assets = {
            "BTC": CompareAsset(
                symbol="BTC",
                price=68000,
                change_24h_pct=2.4,
                trend="Ranging (1d)",
                smart_money_flow="Accumulation (+$120M)",
                risk_score=28,
                verdict="Consolidating, strong support",
            ),
            "ETH": CompareAsset(
                symbol="ETH",
                price=3250,
                change_24h_pct=1.8,
                trend="Uptrend (4h)",
                smart_money_flow="Accumulation (+$45M)",
                risk_score=35,
                verdict="Bullish bias, good entry zone",
            ),
            "SOL": CompareAsset(
                symbol="SOL",
                price=142,
                change_24h_pct=5.2,
                trend="Strong uptrend (1d)",
                smart_money_flow="Heavy buying (+$82M)",
                risk_score=42,
                verdict="Momentum play, extended",
            ),
            "BNB": CompareAsset(
                symbol="BNB",
                price=620,
                change_24h_pct=-0.8,
                trend="Sideways (4h)",
                smart_money_flow="Neutral (+$5M)",
                risk_score=30,
                verdict="Low volatility, range-bound",
            ),
            "ARB": CompareAsset(
                symbol="ARB",
                price=1.20,
                change_24h_pct=3.1,
                trend="Recovery (4h)",
                smart_money_flow="Light buying (+$8M)",
                risk_score=55,
                verdict="Higher risk, L2 narrative play",
            ),
        }

        # Current asset is asset_a; pick a sensible comparison peer
        _peers = {"BTC": "ETH", "ETH": "BTC", "SOL": "ETH", "BNB": "ETH", "ARB": "ETH"}
        peer = _peers.get(self.asset, "BTC")

        a = _assets.get(self.asset, _assets["ETH"])
        b = _assets.get(peer, _assets["BTC"])

        lower_risk = a if a.risk_score < b.risk_score else b
        higher_mom = b if a.risk_score < b.risk_score else a
        scalp_pick = a.symbol if abs(a.change_24h_pct) > abs(b.change_24h_pct) else b.symbol

        return CompareData(
            asset_a=a,
            asset_b=b,
            conclusion=(
                f"{a.symbol} vs {b.symbol}: "
                f"{lower_risk.symbol} has lower risk. "
                f"{higher_mom.symbol} has stronger momentum."
            ),
            better_for_style={
                "Scalp": f"{scalp_pick} (higher volatility)",
                "Swing": f"{lower_risk.symbol} (lower risk)",
                "Position": f"{lower_risk.symbol} (better r/r)",
            },
        )

    def decision_trace(self, plan: TradePlan | None = None) -> DecisionTraceData:
        """Generate a decision audit trace."""
        if plan is None:
            plan = self.trade_plan()

        return DecisionTraceData(
            asset=plan.asset,
            decision="BUY",
            confidence=78,
            signals=[
                TraceSignal(
                    source="Technical",
                    indicator="MACD (4h)",
                    value="Bullish cross",
                    weight="high",
                    direction="bullish",
                ),
                TraceSignal(
                    source="Technical",
                    indicator="RSI (4h)",
                    value="42 (recovering)",
                    weight="medium",
                    direction="bullish",
                ),
                TraceSignal(
                    source="On-chain",
                    indicator="Whale flow (24h)",
                    value="+$45M net inflow",
                    weight="high",
                    direction="bullish",
                ),
                TraceSignal(
                    source="Sentiment",
                    indicator="Social volume",
                    value="Rising (top 5 CT)",
                    weight="medium",
                    direction="bullish",
                ),
                TraceSignal(
                    source="Funding",
                    indicator="Rate",
                    value="-0.01%",
                    weight="low",
                    direction="bearish",
                ),
                TraceSignal(
                    source="Macro",
                    indicator="BTC correlation",
                    value="0.87 (high)",
                    weight="medium",
                    direction="neutral",
                ),
            ],
            critical_factors=[
                "MACD bullish cross on 4h is the primary signal",
                "Whale accumulation confirms institutional interest",
                "Price sitting on strong support zone ($3,100-$3,150)",
            ],
            risk_flags=[
                "Slightly negative funding rate",
                "High BTC correlation — monitor BTC levels",
                "Volume below 20-day average",
            ],
            plan_id=plan.plan_id,
        )

    def idea_data(self) -> IdeaData:
        """Generate a trade idea card using live price when available."""
        price = self._live_price()
        if not price:
            _fallback = {"BTC": 68000, "ETH": 3250, "SOL": 142, "BNB": 620, "ARB": 1.2}
            price = _fallback.get(self.asset, 100)

        return IdeaData(
            asset=self.asset,
            side="buy",
            timeframe="4h",
            entry_price=round(price * 0.995, 2),
            stop_loss=round(price * 0.96, 2),
            take_profit=round(price * 1.06, 2),
            confidence=72,
            thesis=(
                f"{self.asset} showing bullish divergence on RSI with "
                f"increasing whale accumulation. Key support holding."
            ),
            risk_reward=2.3,
            tags=["momentum", "whale-signal", "support-bounce"],
        )

    def orders_status(self) -> OrdersStatusData:
        """Generate orders status data using live price when available."""
        price = self._live_price()
        if not price:
            _fallback = {"BTC": 68000, "ETH": 3250, "SOL": 142, "BNB": 620, "ARB": 1.2}
            price = _fallback.get(self.asset, 100)

        return OrdersStatusData(
            asset=self.asset,
            orders=[
                OrderInfo(
                    order_id=str(uuid.uuid4())[:8],
                    order_type="Limit Buy",
                    asset=self.asset,
                    side="buy",
                    price=round(price * 0.995, 2),
                    filled_pct=60.0,
                    status="partially_filled",
                    linked_sl=round(price * 0.96, 2),
                    linked_tp=round(price * 1.06, 2),
                ),
                OrderInfo(
                    order_id=str(uuid.uuid4())[:8],
                    order_type="Limit Buy",
                    asset=self.asset,
                    side="buy",
                    price=round(price * 0.985, 2),
                    filled_pct=0.0,
                    status="pending",
                    linked_sl=round(price * 0.96, 2),
                    linked_tp=round(price * 1.06, 2),
                ),
                OrderInfo(
                    order_id=str(uuid.uuid4())[:8],
                    order_type="Stop Loss",
                    asset=self.asset,
                    side="sell",
                    price=round(price * 0.96, 2),
                    filled_pct=0.0,
                    status="placed",
                    linked_sl=0,
                    linked_tp=0,
                ),
            ],
            total_pending=2,
            total_filled=1,
            avg_fill_price=round(price * 0.995, 2),
        )
