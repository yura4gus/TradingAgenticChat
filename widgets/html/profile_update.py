"""HTML Widget: Profile Update — recast/update of user profile settings."""

from __future__ import annotations

from models.user_profile import UserProfile
from widgets.html.actions import ActionGroup, ActionVariant, callback_action
from widgets.html.base import (
    CardHeader,
    WidgetCard,
    _esc,
    kv_grid,
    section,
    stat_row,
    tag,
)


def render_profile_update_html(
    profile: UserProfile, changes: dict | None = None, include_styles: bool = True
) -> str:
    header = CardHeader(
        icon="👤",
        title="PROFILE UPDATE",
        badge="Applied",
        badge_variant="live",
    )

    # Current profile
    body = kv_grid(
        [
            ("Style", profile.style.value.title()),
            ("Risk Profile", profile.risk_profile.value.title()),
            ("Experience", profile.experience_level.value.title()),
            ("Goals", ", ".join(g.value.title() for g in profile.goals)),
        ],
        columns=2,
    )

    # Risk config
    rc = profile.risk_config
    risk_html = ""
    risk_html += stat_row("Risk per Trade", f"{rc.risk_per_trade_pct:.1f}%")
    risk_html += stat_row("Max Drawdown", f"{rc.max_drawdown_pct:.0f}%")
    risk_html += stat_row("Max Daily Trades", str(rc.max_daily_trades))
    risk_html += stat_row("Stop-Loss Type", rc.stop_loss_type)
    risk_html += stat_row("Max Position Size", f"{rc.max_position_size_pct:.0f}%")
    body += section("Risk Config", risk_html)

    # Analysis config
    ac = profile.analysis_config
    analysis_html = ""
    analysis_html += stat_row("Timeframes", ", ".join(ac.default_timeframes))
    analysis_html += stat_row("Analysis Depth", ac.analysis_depth)
    analysis_html += stat_row("Signal Strictness", ac.signal_strictness)
    body += section("Analysis Config", analysis_html)

    # Changes highlight
    if changes:
        changes_html = ""
        for field_name, (old_val, new_val) in changes.items():
            changes_html += (
                f'<div style="display:flex;align-items:center;gap:var(--rx-spacing-sm);'
                f"padding:var(--rx-spacing-sm);background:var(--rx-color-info-bg);"
                f'border-radius:var(--rx-radius-sm);margin:var(--rx-spacing-xs) 0">'
                f'<span style="font-weight:var(--rx-font-weight-medium)">{_esc(field_name)}</span>'
                f"{tag(str(old_val), 'danger')} <span>\u2192</span> {tag(str(new_val), 'success')}"
                f"</div>"
            )
        body += section("Changes Applied", changes_html)

    actions = ActionGroup(
        actions=[
            callback_action("Customize Further", "customize settings", icon="⚙️"),
            callback_action("Start Trading", "dashboard", variant=ActionVariant.PRIMARY, icon="🚀"),
        ]
    )

    widget = WidgetCard(
        widget_type="PROFILE_UPDATE",
        header=header,
        body_html=body,
        actions=actions,
    )
    return widget.to_html(include_styles=include_styles)
