"""Widget: Onboarding summary card.

Shows the auto-generated configuration after the 5-screen onboarding.
"""

from __future__ import annotations

from models.user_profile import UserProfile


def render_onboarding_summary(profile: UserProfile) -> str:
    """Render a structured onboarding summary widget as markdown."""

    rc = profile.risk_config
    ac = profile.analysis_config
    rm = profile.rm_defaults

    stop_label = {
        "fixed": "Fixed %",
        "atr": "ATR-based",
        "structure": "Structure-based",
        "percentage": "Percentage",
    }.get(rc.stop_loss_type, rc.stop_loss_type)

    trailing = "Yes" if rc.trailing_stop else "No"

    goals_str = ", ".join(g.value.title() for g in profile.goals) if profile.goals else "General"

    return f"""\
## Your Trading Profile is Ready

| Setting | Value |
|---|---|
| **Risk Profile** | {profile.risk_profile.value.title()} |
| **Style** | {profile.style.value.title()} |
| **Goals** | {goals_str} |
| **Experience** | {profile.experience_level.value.title()} |
| **Subscription** | {profile.subscription_tier.value.title()} |
| **Credits** | {profile.credits_balance}/day |

### Risk Management (auto-configured)

| Parameter | Value |
|---|---|
| Risk per trade | {rc.risk_per_trade_pct}% |
| Max drawdown | {rc.max_drawdown_pct}% |
| Max daily trades | {rc.max_daily_trades} |
| Stop-loss type | {stop_label} |
| Trailing stop | {trailing} |
| Max position size | {rc.max_position_size_pct}% |

### Your Trading Defaults

| Parameter | Value |
|---|---|
| Position size | {rm.position_size_pct}% of deposit |
| Default SL | {rm.default_sl_pct}% |
| Default TP | {rm.default_tp_pct}% |
| Max slippage | {rm.max_slippage_pct}% |
| Auto-close unfilled | {rm.max_order_wait_minutes}min |
| Auto-close stale | {rm.max_position_age_days}d |

### Analysis Settings

| Parameter | Value |
|---|---|
| Timeframes | {", ".join(ac.default_timeframes)} |
| Analysis depth | {ac.analysis_depth.title()} |
| Signal strictness | {ac.signal_strictness.title()} |
| Data priority | {" -> ".join(ac.data_priority)} |

---
*You can adjust any setting later via chat. Open an asset tab to start trading.*"""
