"""Position management agent (risk-first).

Monitors open positions and provides suggestions:
- Move stop-loss
- Partial exits
- Scenario cancellation
- Rebalance prompts
- Risk / "overheating" warnings
"""

from __future__ import annotations

from context.snapshot import ContextSnapshot
from models.position import Position, PositionStatus
from models.user_profile import UserProfile


class PositionAgent:
    """Agent that monitors and manages open positions."""

    def evaluate(
        self,
        position: Position,
        snapshot: ContextSnapshot,
        profile: UserProfile,
    ) -> Position:
        """Evaluate a position against current snapshot and return updated suggestions."""

        ta = snapshot.technical
        price = ta.get("price", 0.0)
        position.current_price = price

        if position.entry_avg > 0 and position.size > 0:
            if position.side == "buy":
                pnl = (price - position.entry_avg) * position.size
                pnl_pct = ((price - position.entry_avg) / position.entry_avg) * 100
            else:
                pnl = (position.entry_avg - price) * position.size
                pnl_pct = ((position.entry_avg - price) / position.entry_avg) * 100
            position.unrealized_pnl = round(pnl, 2)
            position.unrealized_pnl_pct = round(pnl_pct, 2)

        # Clear previous suggestions
        position.risk_warnings = []
        position.suggestions = []

        # Risk warnings
        self._check_risk_warnings(position, snapshot, profile)

        # Suggestions
        self._generate_suggestions(position, snapshot, profile)

        return position

    def _check_risk_warnings(
        self, position: Position, snapshot: ContextSnapshot, profile: UserProfile
    ) -> None:
        """Check for risk conditions and add warnings."""

        # PnL-based warnings
        max_dd = profile.risk_config.max_drawdown_pct
        if position.unrealized_pnl_pct < -max_dd * 0.5:
            position.risk_warnings.append(
                f"Unrealized loss ({position.unrealized_pnl_pct:.1f}%) "
                f"approaching max drawdown limit ({max_dd}%)"
            )

        if position.unrealized_pnl_pct < -max_dd:
            position.risk_warnings.append(
                f"CRITICAL: Max drawdown limit ({max_dd}%) breached. "
                "Consider closing position."
            )

        # Snapshot risk flags passthrough
        for flag in snapshot.risk_flags:
            position.risk_warnings.append(flag)

        # Overheating check
        portfolio = snapshot.portfolio
        exposure = portfolio.get("total_exposure_pct", 0)
        if exposure > 80:
            position.risk_warnings.append(
                f"Portfolio overexposed ({exposure}%). Consider reducing positions."
            )

    def _generate_suggestions(
        self, position: Position, snapshot: ContextSnapshot, profile: UserProfile
    ) -> None:
        """Generate actionable suggestions for the position."""

        ta = snapshot.technical
        price = ta.get("price", 0.0)

        # Profitable position — suggest partial take
        if position.unrealized_pnl_pct > 5:
            position.suggestions.append(
                f"Position is +{position.unrealized_pnl_pct:.1f}%. "
                "Consider taking partial profits (30-50%)."
            )

        # Move stop to breakeven
        if position.unrealized_pnl_pct > 3 and position.status == PositionStatus.OPEN:
            position.suggestions.append(
                "Move stop-loss to breakeven to protect profits."
            )

        # Trend reversal warning
        trend = ta.get("trend", "neutral")
        if position.side == "buy" and trend == "downtrend":
            position.suggestions.append(
                "Trend has reversed to downtrend. Consider tightening stop or exiting."
            )
        elif position.side == "sell" and trend == "uptrend":
            position.suggestions.append(
                "Trend has reversed to uptrend. Consider tightening stop or exiting."
            )

        # Volume drying up
        vol_change = ta.get("indicators", {}).get("volume_change_pct", 0)
        if vol_change < -30:
            position.suggestions.append(
                "Volume declining significantly. Move may lack conviction."
            )
