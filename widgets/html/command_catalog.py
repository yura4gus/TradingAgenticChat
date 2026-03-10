"""Command catalog widget renderer."""

from __future__ import annotations

from html import escape

from widgets.html.base import CardHeader, WidgetCard


def render_command_catalog_html(
    commands: list[tuple[str, str, str, str]],
    *,
    asset: str = "",
    include_styles: bool = True,
    context_hints: list[str] | None = None,
) -> str:
    """Render interactive command catalog widget.

    Args:
        commands: list of (name, description, cost, command_text)
        asset: active asset symbol for metadata
        include_styles: whether to embed base styles
        context_hints: optional context-aware hints shown above the table
    """

    rows = ""
    for name, desc, cost, command_text in commands:
        rows += (
            "<tr>"
            f"<td><strong>{escape(name)}</strong>"
            f"<div class='rx-catalog__desc'>{escape(desc)}</div></td>"
            f"<td class='rx-cell--mono'>{escape(cost)}</td>"
            f"<td class='rx-cell--num'>"
            f"<button type='button' class='rx-catalog__run'"
            f" data-action='callback'"
            f" data-message='{escape(command_text)}'>Run</button></td>"
            "</tr>"
        )

    hints_html = ""
    if context_hints:
        hint_items = "".join(f"<li>{escape(h)}</li>" for h in context_hints)
        hints_html = f"<ul class='rx-catalog__context-hints'>{hint_items}</ul>"

    body = (
        f"{hints_html}"
        "<div class='rx-catalog__hint'>Pick any command to run immediately.</div>"
        "<table class='rx-table rx-table--compact rx-catalog__table'>"
        "<thead><tr><th>Command</th><th>Cost</th><th>Action</th></tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
    )

    card = WidgetCard(
        widget_type="COMMAND_CATALOG",
        header=CardHeader(
            icon="🧭",
            title="Command Catalog",
            badge="Interactive",
            badge_variant="info",
            asset="",
        ),
        body_html=body,
        asset=asset,
    )
    return card.to_html(include_styles=include_styles)
