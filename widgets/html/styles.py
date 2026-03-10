"""Base CSS stylesheet for all widgets — extracted from base.py.

Phase 5: The ~530-line CSS string that was embedded inside ``base.py``
now lives in its own module for maintainability.

Usage::

    from widgets.html.styles import base_styles, invalidate_styles_cache

The ``base_styles()`` function is cached after first call.
Call ``invalidate_styles_cache()`` to force a rebuild (e.g., theme switch).
"""

from __future__ import annotations

from widgets.html.tokens import build_css_tokens

_CACHED_STYLES: str | None = None


def invalidate_styles_cache() -> None:
    """Clear the cached base stylesheet.

    Call this when CSS tokens change (e.g., theme switch in dev mode).
    """
    global _CACHED_STYLES
    _CACHED_STYLES = None


def base_styles() -> str:
    """Return the base CSS for all widgets (tokens + structure).

    Cached after first build. Call ``invalidate_styles_cache()`` to
    force a rebuild (e.g., after token/theme changes).
    """
    global _CACHED_STYLES
    if _CACHED_STYLES is not None:
        return _CACHED_STYLES

    tokens = build_css_tokens()
    _CACHED_STYLES = f"""{tokens}

/* ===== RX Widget Base ===== */
.rx-widget {{
  font-family: var(--rx-font-family);
  font-size: var(--rx-font-size-sm);
  line-height: var(--rx-line-height);
  color: var(--rx-color-text);
  background: var(--rx-color-bg-card);
  border: none;
  border-radius: var(--rx-radius-md);
  overflow: hidden;
  margin: 4px 0;
  transition: background var(--rx-transition-fast);
  width: min(380px, 100%);
  max-width: 380px;
}}

/* Header */
.rx-widget__header {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 8px;
  background: var(--rx-color-bg-section);
}}
.rx-widget__header-left {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
}}
.rx-widget__header-right {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
}}
.rx-widget__icon {{
  font-size: var(--rx-font-size-base);
}}
.rx-widget__title {{
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--rx-color-text-secondary);
}}
.rx-widget__asset {{
  font-weight: var(--rx-font-weight-bold);
  color: var(--rx-color-text);
}}
.rx-widget__subtitle {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-muted);
}}

/* Badge */
.rx-badge {{
  display: inline-flex;
  align-items: center;
  padding: 0 6px;
  border-radius: var(--rx-radius-full);
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  background: var(--rx-color-bg-section);
  color: var(--rx-color-text-secondary);
  border: none;
}}
.rx-badge--live {{
  background: var(--rx-color-success-bg);
  color: var(--rx-color-success);
}}
.rx-badge--buy {{
  background: var(--rx-color-buy-bg);
  color: var(--rx-color-buy);
}}
.rx-badge--sell {{
  background: var(--rx-color-sell-bg);
  color: var(--rx-color-sell);
}}
.rx-badge--info {{
  background: var(--rx-color-info-bg);
  color: var(--rx-color-info);
}}

/* Body */
.rx-widget__body {{
  padding: 4px 8px;
}}

/* Footer */
.rx-widget__footer {{
  padding: 3px 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: var(--rx-spacing-xs);
}}

/* Meta */
.rx-widget__meta {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-xs);
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-muted);
}}

/* ===== Components ===== */

/* Gauge */
.rx-gauge {{
  display: flex;
  align-items: center;
  gap: var(--rx-spacing-sm);
  margin: var(--rx-spacing-xs) 0;
}}
.rx-gauge__track {{
  flex: 1;
  height: 4px;
  background: var(--rx-gauge-bg);
  border-radius: var(--rx-radius-full);
  overflow: hidden;
}}
.rx-gauge__fill {{
  height: 100%;
  border-radius: var(--rx-radius-full);
  transition: width var(--rx-transition-normal);
}}
.rx-gauge--primary .rx-gauge__fill {{ background: var(--rx-color-primary); }}
.rx-gauge--success .rx-gauge__fill {{ background: var(--rx-color-success); }}
.rx-gauge--danger .rx-gauge__fill {{ background: var(--rx-color-danger); }}
.rx-gauge--warning .rx-gauge__fill {{ background: var(--rx-color-warning); }}
.rx-gauge__label {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-secondary);
  min-width: 60px;
}}
.rx-gauge__value {{
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  font-family: var(--rx-font-mono);
  min-width: 30px;
  text-align: right;
}}

/* Split bar (buy/sell) */
.rx-split-bar {{
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 2px 0;
}}
.rx-split-bar__track {{
  flex: 1;
  display: flex;
  height: 4px;
  border-radius: var(--rx-radius-full);
  overflow: hidden;
}}
.rx-split-bar__buy {{ background: var(--rx-color-buy); }}
.rx-split-bar__sell {{ background: var(--rx-color-sell); }}
.rx-split-bar__label {{
  font-size: 10px;
  line-height: 1.1;
  font-family: var(--rx-font-mono);
  min-width: 28px;
  white-space: nowrap;
}}
.rx-split-bar__label--left {{ color: var(--rx-color-buy); text-align: right; }}
.rx-split-bar__label--right {{ color: var(--rx-color-sell); text-align: left; }}

/* Stat row */
.rx-stat {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0;
}}
.rx-stat__icon {{ margin-right: var(--rx-spacing-xs); }}
.rx-stat__label {{
  font-size: 10px;
  color: var(--rx-color-text-secondary);
}}
.rx-stat__value {{
  font-family: var(--rx-font-mono);
  font-size: 10px;
  font-weight: var(--rx-font-weight-medium);
}}
.rx-stat--success .rx-stat__value {{ color: var(--rx-color-success); }}
.rx-stat--danger .rx-stat__value {{ color: var(--rx-color-danger); }}
.rx-stat--warning .rx-stat__value {{ color: var(--rx-color-warning); }}

/* KV Grid */
.rx-kv-grid {{
  display: grid;
  gap: 4px;
  margin: 4px 0;
}}
.rx-kv-grid--cols-2 {{ grid-template-columns: repeat(2, 1fr); }}
.rx-kv-grid--cols-3 {{ grid-template-columns: repeat(3, 1fr); }}
.rx-kv-grid--cols-4 {{ grid-template-columns: repeat(4, 1fr); }}
.rx-kv-grid__item {{
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 4px;
  background: var(--rx-color-bg-section);
  border-radius: var(--rx-radius-sm);
}}
.rx-kv-grid__label {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
}}
.rx-kv-grid__value {{
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  font-family: var(--rx-font-mono);
}}

/* Section */
.rx-section {{
  margin: 4px 0;
}}
.rx-section:first-child {{ margin-top: 0; }}
.rx-section__title {{
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-semibold);
  color: var(--rx-color-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 2px;
  padding-bottom: 0;
}}
.rx-section__content {{
  /* content inherits */
}}

/* Tag */
.rx-tag {{
  display: inline-flex;
  align-items: center;
  padding: 0 6px;
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-medium);
}}
.rx-tag--neutral {{
  background: var(--rx-color-bg-section);
  color: var(--rx-color-text-secondary);
}}
.rx-tag--success {{ background: var(--rx-color-success-bg); color: var(--rx-color-success); }}
.rx-tag--danger {{ background: var(--rx-color-danger-bg); color: var(--rx-color-danger); }}
.rx-tag--warning {{ background: var(--rx-color-warning-bg); color: var(--rx-color-warning); }}
.rx-tag--info {{ background: var(--rx-color-info-bg); color: var(--rx-color-info); }}

/* Signal dot */
.rx-dot {{
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  margin-right: 4px;
}}
.rx-dot--bullish {{ background: var(--rx-color-buy); }}
.rx-dot--bearish {{ background: var(--rx-color-sell); }}
.rx-dot--neutral {{ background: var(--rx-color-neutral); }}

/* ===== Action Buttons ===== */
.rx-actions {{
  display: flex;
  gap: var(--rx-spacing-sm);
}}
.rx-actions--row {{ flex-direction: row; }}
.rx-actions--column {{ flex-direction: column; }}
.rx-actions--spread {{ justify-content: space-between; width: 100%; }}

.rx-action {{
  display: inline-flex;
  align-items: center;
  gap: var(--rx-spacing-xs);
  padding: 3px 8px;
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-xs);
  font-weight: var(--rx-font-weight-medium);
  cursor: pointer;
  border: none;
  transition: all var(--rx-transition-fast);
  white-space: nowrap;
}}
.rx-action--primary {{
  background: var(--rx-color-primary);
  color: #fff;
}}
.rx-action--primary:hover {{
  background: var(--rx-color-primary-hover);
}}
.rx-action--secondary {{
  background: var(--rx-color-bg-section);
  color: var(--rx-color-primary);
}}
.rx-action--secondary:hover {{
  background: var(--rx-color-bg-section);
}}
.rx-action--danger {{
  background: var(--rx-color-danger);
  color: #fff;
}}
.rx-action--success {{
  background: var(--rx-color-success);
  color: #fff;
}}
.rx-action--ghost {{
  background: transparent;
  color: var(--rx-color-text-secondary);
}}
.rx-action--ghost:hover {{
  color: var(--rx-color-text);
}}
.rx-action--disabled {{
  opacity: 0.4;
  cursor: not-allowed;
  pointer-events: none;
}}

/* ===== Table ===== */
.rx-table {{
  width: 100%;
  border-collapse: collapse;
  font-size: 11px;
  line-height: 1.2;
}}
.rx-table th {{
  text-align: left;
  font-weight: var(--rx-font-weight-medium);
  color: var(--rx-color-text-muted);
  padding: 2px 5px;
  border-bottom: none;
  font-size: 10px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  line-height: 1.2;
  white-space: nowrap;
}}
.rx-table td {{
  padding: 2px 5px;
  border-bottom: none;
  font-family: var(--rx-font-mono);
  line-height: 1.25;
  vertical-align: middle;
}}
.rx-table tr:last-child td {{ border-bottom: none; }}

.rx-table--compact th,
.rx-table--compact td {{
  padding-top: 1px;
  padding-bottom: 1px;
}}

.rx-cell--mono {{
  font-family: var(--rx-font-mono);
  white-space: nowrap;
}}

.rx-cell--num {{
  font-family: var(--rx-font-mono);
  text-align: right;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}}

.rx-cell--split {{
  min-width: 120px;
}}

.rx-num--success {{ color: var(--rx-color-success); }}
.rx-num--danger {{ color: var(--rx-color-danger); }}

/* ===== Command Catalog ===== */
.rx-catalog__hint {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-secondary);
  margin-bottom: 6px;
}}

.rx-catalog__desc {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-secondary);
  margin-top: 1px;
}}

.rx-catalog__table td {{
  vertical-align: top;
}}

.rx-catalog__run {{
  border: none;
  background: color-mix(in srgb, var(--rx-color-primary) 16%, transparent);
  color: var(--rx-color-text);
  border-radius: var(--rx-radius-sm);
  padding: 2px 8px;
  font-size: var(--rx-font-size-xs);
  cursor: pointer;
  white-space: nowrap;
}}

.rx-catalog__run:hover {{
  background: color-mix(in srgb, var(--rx-color-primary) 24%, transparent);
}}

/* ===== Sentiment Scale ===== */
.rx-sentiment-scale {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 0;
  position: relative;
}}
.rx-sentiment-scale__track {{
  flex: 1;
  height: 6px;
  border-radius: var(--rx-radius-full);
  background: linear-gradient(to right,
    var(--rx-color-fear-extreme),
    var(--rx-color-fear),
    var(--rx-color-neutral-mood),
    var(--rx-color-greed),
    var(--rx-color-greed-extreme)
  );
  position: relative;
}}
.rx-sentiment-scale__marker {{
  position: absolute;
  top: -4px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--rx-color-text);
  border: none;
  transform: translateX(-50%);
}}

/* ===== Alert/Warning ===== */
.rx-alert {{
  display: flex;
  align-items: flex-start;
  gap: var(--rx-spacing-sm);
  padding: var(--rx-spacing-sm) var(--rx-spacing-md);
  border-radius: var(--rx-radius-sm);
  font-size: var(--rx-font-size-sm);
  margin: var(--rx-spacing-xs) 0;
}}
.rx-alert--warning {{
  background: var(--rx-color-warning-bg);
  color: var(--rx-color-warning);
}}
.rx-alert--danger {{
  background: var(--rx-color-danger-bg);
  color: var(--rx-color-danger);
}}
.rx-alert--success {{
  background: var(--rx-color-success-bg);
  color: var(--rx-color-success);
}}
.rx-alert--info {{
  background: var(--rx-color-info-bg);
  color: var(--rx-color-info);
}}

/* ===== Price Level Ladder ===== */
.rx-level {{
  display: flex;
  align-items: center;
  padding: var(--rx-spacing-xs) var(--rx-spacing-sm);
  gap: var(--rx-spacing-sm);
}}
.rx-level--resistance {{ background: color-mix(in srgb, var(--rx-color-sell) 10%, transparent); }}
.rx-level--support {{ background: color-mix(in srgb, var(--rx-color-buy) 10%, transparent); }}
.rx-level--current {{
  background: var(--rx-color-info-bg);
}}
.rx-level__price {{
  font-family: var(--rx-font-mono);
  font-weight: var(--rx-font-weight-semibold);
  min-width: 80px;
}}
.rx-level__label {{
  font-size: var(--rx-font-size-xs);
  color: var(--rx-color-text-secondary);
  flex: 1;
}}
.rx-level__strength {{
  font-size: var(--rx-font-size-xs);
}}

/* ===== Transaction Row ===== */
.rx-tx {{
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 2px 0;
  font-size: 11px;
  line-height: 1.2;
}}
.rx-tx__icon {{ font-size: 11px; }}
.rx-tx__details {{ flex: 1; }}
.rx-tx__address {{ font-family: var(--rx-font-mono); color: var(--rx-color-text-secondary); }}
.rx-tx__amount {{ font-family: var(--rx-font-mono); font-weight: var(--rx-font-weight-semibold);
  white-space: nowrap; }}
.rx-tx__signal {{ font-size: var(--rx-font-size-xs); }}
"""
    return _CACHED_STYLES
