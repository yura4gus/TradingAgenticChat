"""Widget: Onboarding summary card.

Shows the auto-generated configuration after the 3-step onboarding.
"""

from __future__ import annotations

from models.user_profile import UserProfile


def render_onboarding_summary(profile: UserProfile) -> str:
    """Render a structured onboarding summary widget as markdown."""

    rc = profile.risk_config
    ac = profile.analysis_config

    stop_label = {
        "fixed": "Fixed %",
        "atr": "ATR-based",
        "structure": "Structure-based",
        "percentage": "Percentage",
    }.get(rc.stop_loss_type, rc.stop_loss_type)

    trailing = "Yes" if rc.trailing_stop else "No"

    research_note = ""
    if profile.goal.value == "research":
        research_note = "\n> **Research mode** — execution is disabled, analysis-only.\n"

    return f"""\
## Your Trading Profile is Ready

| Setting | Value |
|---|---|
| **Goal** | {profile.goal.value.title()} |
| **Style** | {profile.style.value.title()} |
| **Risk Profile** | {profile.risk_profile.value.title()} |
{research_note}
### Risk Management (auto-configured)

| Parameter | Value |
|---|---|
| Risk per trade | {rc.risk_per_trade_pct}% |
| Max drawdown | {rc.max_drawdown_pct}% |
| Max daily trades | {rc.max_daily_trades} |
| Stop-loss type | {stop_label} |
| Trailing stop | {trailing} |
| Max position size | {rc.max_position_size_pct}% |

### Analysis Settings

| Parameter | Value |
|---|---|
| Timeframes | {', '.join(ac.default_timeframes)} |
| Analysis depth | {ac.analysis_depth.title()} |
| Signal strictness | {ac.signal_strictness.title()} |
| Data priority | {' → '.join(ac.data_priority)} |

---
*You can adjust any setting later via chat commands. Open an asset tab to start trading.*"""
