"""Jinja2 template engine for widget HTML rendering.

Provides a pre-configured Jinja2 environment with:
  - Auto-escaping enabled (XSS prevention)
  - Custom filters: ``format_usd``, ``format_pct``, ``signal_color``
  - Template directory: ``widgets/templates/``

Usage::

    from widgets.templates import render_template

    html = render_template("quick_stats.html.j2", card=card)
"""

from __future__ import annotations

import os

from jinja2 import Environment, FileSystemLoader, select_autoescape

_TEMPLATE_DIR = os.path.dirname(__file__)


def _format_usd(value: float, compact: bool = True) -> str:
    """Jinja2 filter: format USD value."""
    if compact and abs(value) >= 1e9:
        return f"${value / 1e9:.1f}B"
    if compact and abs(value) >= 1e6:
        return f"${value / 1e6:.1f}M"
    if compact and abs(value) >= 1e3:
        return f"${value / 1e3:.0f}K"
    return f"${value:,.2f}"


def _format_pct(value: float, with_sign: bool = True) -> str:
    """Jinja2 filter: format percentage."""
    sign = "+" if with_sign and value > 0 else ""
    return f"{sign}{value:.1f}%"


def _signal_color(signal: str) -> str:
    """Jinja2 filter: map signal name to CSS variable."""
    mapping = {
        "bullish": "var(--rx-color-buy)",
        "buy": "var(--rx-color-buy)",
        "strong_buy": "var(--rx-color-buy)",
        "bearish": "var(--rx-color-sell)",
        "sell": "var(--rx-color-sell)",
        "strong_sell": "var(--rx-color-sell)",
        "oversold": "var(--rx-color-buy)",
        "overbought": "var(--rx-color-sell)",
    }
    return mapping.get(signal, "var(--rx-color-text-muted)")


def _badge_variant_class(variant: str) -> str:
    """Jinja2 filter: badge variant → CSS class suffix."""
    return f" rx-badge--{variant}" if variant else ""


def _create_env() -> Environment:
    env = Environment(
        loader=FileSystemLoader(_TEMPLATE_DIR),
        autoescape=select_autoescape(["html", "j2"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["format_usd"] = _format_usd
    env.filters["format_pct"] = _format_pct
    env.filters["signal_color"] = _signal_color
    env.filters["badge_variant_class"] = _badge_variant_class
    env.filters["format_usd_full"] = lambda v: _format_usd(v, compact=False)
    return env


_env: Environment | None = None


def get_env() -> Environment:
    """Return the shared Jinja2 environment (created lazily)."""
    global _env
    if _env is None:
        _env = _create_env()
    return _env


def render_template(template_name: str, **kwargs: object) -> str:
    """Render a Jinja2 template with the given context.

    Args:
        template_name: Template filename (e.g. "quick_stats.html.j2").
        **kwargs: Template context variables.

    Returns:
        Rendered HTML string.
    """
    env = get_env()
    tmpl = env.get_template(template_name)
    return tmpl.render(**kwargs)
