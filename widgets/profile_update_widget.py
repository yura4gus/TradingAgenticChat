"""Widget: Profile Update — profile settings with changes highlight (markdown)."""

from __future__ import annotations

from models.user_profile import UserProfile


def render_profile_update(profile: UserProfile, changes: dict | None = None) -> str:
    """Render a profile update widget as markdown."""
    rc = profile.risk_config
    ac = profile.analysis_config

    lines = [
        "## PROFILE UPDATE\n",
        "| Setting | Value |",
        "|---|---|",
        f"| Style | {profile.style.value.title()} |",
        f"| Risk Profile | {profile.risk_profile.value.title()} |",
        f"| Experience | {profile.experience_level.value.title()} |",
        f"| Goals | {', '.join(g.value.title() for g in profile.goals)} |",
        "\n### Risk Config\n",
        "| Parameter | Value |",
        "|---|---|",
        f"| Risk per Trade | {rc.risk_per_trade_pct:.1f}% |",
        f"| Max Drawdown | {rc.max_drawdown_pct:.0f}% |",
        f"| Max Daily Trades | {rc.max_daily_trades} |",
        f"| Stop-Loss Type | {rc.stop_loss_type} |",
        f"| Max Position Size | {rc.max_position_size_pct:.0f}% |",
        "\n### Analysis Config\n",
        "| Parameter | Value |",
        "|---|---|",
        f"| Timeframes | {', '.join(ac.default_timeframes)} |",
        f"| Analysis Depth | {ac.analysis_depth} |",
        f"| Signal Strictness | {ac.signal_strictness} |",
    ]

    if changes:
        lines.append("\n### Changes Applied\n")
        for field_name, (old_val, new_val) in changes.items():
            lines.append(f"- **{field_name}**: ~~{old_val}~~ -> {new_val}")

    return "\n".join(lines)
