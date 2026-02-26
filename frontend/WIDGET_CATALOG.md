# RateXAI Widget Catalog — Frontend Developer Guide

Reference for all widget types, their HTML structure, CSS classes, data attributes, and action patterns.

## Architecture

```
Python Backend                          React Frontend
─────────────────                       ───────────────────
Pydantic Model  → HTML Renderer  →      WidgetRenderer.tsx
(models/*.py)     (widgets/html/*.py)   (dangerouslySetInnerHTML)
                                              │
                                              ▼
                                        useWidgetAction hook
                                        (data-action click handler)
```

**Two rendering modes:**
1. **HTML mode** (default) — Python renders complete HTML with embedded CSS. React just injects it.
2. **Native React mode** — Replace `WidgetRenderer` with native React components using TypeScript types from `src/types/widgets.ts`.

## CSS Architecture

### Design Tokens

All visual styling is driven by CSS custom properties prefixed with `--rx-`.

```css
:root {
  /* Override any token to retheme */
  --rx-color-primary: #58a6ff;
  --rx-color-bg-card: #161b22;
  --rx-color-buy: #3fb950;
  --rx-color-sell: #f85149;
  --rx-font-family: 'Inter', sans-serif;
  --rx-font-mono: 'JetBrains Mono', monospace;
  /* ... see widgets/html/tokens.py for full list */
}
```

Token categories:
| Prefix | Purpose |
|---|---|
| `--rx-color-*` | Colors (bg, text, borders, semantic) |
| `--rx-spacing-*` | Spacing scale (4px base: xs/sm/md/lg/xl) |
| `--rx-radius-*` | Border radii (sm/md/lg/full) |
| `--rx-font-*` | Typography (family, sizes, weights) |
| `--rx-shadow-*` | Shadows (sm/md/lg) |
| `--rx-transition-*` | Animations (fast/normal) |
| `--rx-gauge-*` | Progress bar dimensions |

### BEM Class Convention

```
rx-{block}__{element}--{modifier}
```

| Block | Description |
|---|---|
| `rx-widget` | Card container |
| `rx-gauge` | Progress/gauge bar |
| `rx-split-bar` | Buy/sell split bar |
| `rx-stat` | Key-value stat row |
| `rx-kv-grid` | Key-value grid layout |
| `rx-section` | Titled section |
| `rx-tag` | Inline tag/chip |
| `rx-dot` | Signal dot |
| `rx-badge` | Header badge |
| `rx-action` | Action button |
| `rx-actions` | Action button group |
| `rx-table` | Data table |
| `rx-level` | Price level row |
| `rx-tx` | Transaction row |
| `rx-alert` | Alert/warning box |
| `rx-sentiment-scale` | Sentiment gradient bar |
| `rx-meta` | Footer metadata |

## Widget Card Structure

Every widget follows this HTML structure:

```html
<div class="rx-widget rx-widget--{type}" data-widget="{TYPE}" data-asset="{ASSET}">
  <!-- Header -->
  <div class="rx-widget__header">
    <div class="rx-widget__header-left">
      <span class="rx-widget__icon">🎭</span>
      <span class="rx-widget__title">MARKET MOOD</span>
      <span class="rx-widget__asset">BTC</span>
    </div>
    <div class="rx-widget__header-right">
      <span class="rx-widget__subtitle">2m ago</span>
      <span class="rx-badge rx-badge--live">Live</span>
    </div>
  </div>

  <!-- Body -->
  <div class="rx-widget__body">
    <!-- Widget-specific content -->
  </div>

  <!-- Footer -->
  <div class="rx-widget__footer">
    <div class="rx-widget__meta">
      <span class="rx-meta__sources">12 sources</span>
      <span class="rx-meta__confidence">Conf: 72%</span>
      <span class="rx-meta__updated">2m ago</span>
    </div>
    <div class="rx-actions rx-actions--row">
      <button class="rx-action rx-action--primary" data-action="execute" data-plan-id="...">
        Apply to Order
      </button>
    </div>
  </div>
</div>
```

## Data Attributes

| Attribute | Location | Description |
|---|---|---|
| `data-widget` | Card root | Widget type: `MARKET_MOOD`, `SETUP`, etc. |
| `data-asset` | Card root | Asset symbol: `BTC`, `ETH`, etc. |
| `data-action` | Button | Action type: `navigate`, `execute`, `callback`, `toggle`, `external` |
| `data-plan-id` | Button/Card | Trade plan ID for execution actions |
| `data-position-id` | Button/Card | Position ID for position management |
| `data-confirm` | Button | `"true"` if requires confirmation dialog |
| `data-{key}` | Button | Additional payload passed to action handler |

## Action System

### Action Types

| Type | Payload | Behavior |
|---|---|---|
| `navigate` | `{ asset, view }` | Open asset tab / change view |
| `execute` | `{ plan-id }` | Send trade to financial layer |
| `callback` | `{ message }` | Send message to chat agent |
| `toggle` | `{ target }` | Show/hide section |
| `external` | `{ url }` | Open external URL |

### Button Variants

| CSS Class | Use |
|---|---|
| `rx-action--primary` | Main CTA (execute, confirm) |
| `rx-action--secondary` | Secondary actions (navigate, details) |
| `rx-action--danger` | Destructive (cancel, close) |
| `rx-action--success` | Positive (confirm) |
| `rx-action--ghost` | Tertiary (dismiss, toggle) |

## Widget Type Reference

### Dashboard Widgets (V7.0 Auto-Widgets)

#### QUICK_STATS
Token overview at a glance.
- **CSS:** `rx-widget--quick-stats`
- **Body:** `rx-kv-grid--cols-3` with price, volume, market cap, ATH, rank, FDV
- **Actions:** None (informational)

#### FLOW_PRESSURE
Real-time buy/sell flow.
- **CSS:** `rx-widget--flow-pressure`
- **Body:** `rx-table` with timeframe rows, `rx-split-bar` per row
- **Components:** bias strength display, large orders tags

#### MARKET_MOOD
Sentiment scale (0-100) with fear/greed breakdown.
- **CSS:** `rx-widget--market-mood`
- **Body:** `rx-sentiment-scale` gradient bar, fear/greed signals in `rx-stat` rows
- **Components:** mood score display, trend 7D, components section

#### LEVELS
Key support/resistance.
- **CSS:** `rx-widget--levels`
- **Body:** `rx-level` rows with `--resistance`/`--support`/`--current` modifiers
- **Components:** nearest support/resistance summary, strength/source tags

#### INDICATORS
Technical indicator summary.
- **CSS:** `rx-widget--indicators`
- **Body:** buy/sell/neutral count summary, stacked bar, `rx-table` with signal dots
- **Components:** `rx-dot--bullish`/`bearish`/`neutral`, `rx-tag` signals

#### WHALE_TRACKER
Supply distribution + whale movements.
- **CSS:** `rx-widget--whale-tracker`
- **Body:** `rx-gauge` bars for distribution, `rx-stat` for flows, `rx-tx` for transactions
- **Actions:** `callback` → "show whales detailed"

### Analysis Widgets

#### TOKEN_ONCHAIN
Creator info + safety score.
- **CSS:** `rx-widget--token-onchain`
- **Body:** creator stats, `rx-split-bar` pressure bars, `rx-alert` risk flags, `rx-gauge` safety
- **Actions:** `callback` → trade plan, `navigate` → chart

#### NARRATIVE_PULSE
Sector catalysts and rotation patterns.
- **CSS:** `rx-widget--narrative-pulse`
- **Body:** `rx-alert--info` catalyst, sector movers with change%, pattern/insight
- **Actions:** `callback` → view setup

#### PORTFOLIO_ANALYSIS
Holdings + risk + rebalance.
- **CSS:** `rx-widget--portfolio-analysis`
- **Body:** total value, `rx-gauge` allocations, `rx-alert` risk notes, rebalance suggestions
- **Actions:** `callback` → customize allocation, `callback` → execute rebalance

#### BTC_ANALYSIS
Comprehensive BTC report.
- **CSS:** `rx-widget--btc-analysis`
- **Body:** `rx-kv-grid` TLDR metrics, `rx-level` key levels, scenario probability cards

### Trade Widgets

#### SETUP
Primary trade setup card.
- **CSS:** `rx-widget--setup`
- **Data:** `data-plan-id`, `data-side`
- **Body:** entry/SL/TP with percentage calculations, risk management grid, thesis, invalidation
- **Actions:** `callback` → modify, `execute` → apply to order (confirm required)

#### CONFIRM
One-click confirmation dialog.
- **CSS:** `rx-widget--confirm`
- **Body:** trade summary in `rx-stat` rows, `rx-alert--warning` disclaimer
- **Actions:** `callback` → cancel, `execute` → confirm (confirm required)

#### POSITION_STATUS
Live position tracking.
- **CSS:** `rx-widget--position-status`
- **Body:** PnL hero, orders table, risk warnings, suggestions
- **Actions:** `callback` → move stop / partial close / close all

#### ORDERS_STATUS
Pending/filled orders list.
- **CSS:** `rx-widget--orders-status`
- **Body:** pending/filled counts, orders table with status tags
- **Actions:** `callback` → cancel all, `callback` → refresh

#### TRADE_RECEIPT
Post-execution confirmation.
- **CSS:** `rx-widget--trade-receipt`
- **Body:** fill details grid, active SL/TP levels, review conditions
- **Actions:** None (informational)

### Event Widgets (Inline Cards)

#### NEWS
News headline card.
- **CSS:** `rx-widget--news rx-widget--inline`
- **Body:** headline, asset tags
- **Actions:** `navigate` → open asset

#### ONCHAIN_EVENT
Whale alert / on-chain event.
- **CSS:** `rx-widget--onchain-event rx-widget--inline`
- **Body:** amount, description, context quote
- **Actions:** `callback` → show on chart

### Meta Widgets

#### RISK_WARNING
Automatic risk alert.
- **CSS:** `rx-widget--risk-warning rx-widget--alert`
- **Body:** severity alert, trigger, numbered suggested actions
- **Actions:** `callback` → reduce exposure / tighten stop / dismiss

#### COMPARE
Side-by-side asset comparison.
- **CSS:** `rx-widget--compare`
- **Body:** two-column layout with metrics, style preferences, conclusion
- **Actions:** `navigate` → open each asset

#### DECISION_TRACE
Agent reasoning audit.
- **CSS:** `rx-widget--decision-trace`
- **Body:** decision summary, signals table, critical factors, risk flags
- **Actions:** None (informational)

#### IDEA_CARD
AI-suggested trade setup.
- **CSS:** `rx-widget--idea-card rx-widget--compact`
- **Body:** entry/SL/TP with percentage, R:R badge, thesis, tags
- **Actions:** `navigate` → open asset chat, `callback` → view full setup

#### PROFILE_UPDATE
Profile recast confirmation.
- **CSS:** `rx-widget--profile-update`
- **Body:** current profile grid, risk config, analysis config, changes highlight
- **Actions:** `callback` → customize further, `callback` → start trading

## Use Case → Widget Mapping

| # | Use Case | Widgets | Trigger Type |
|---|---|---|---|
| 1 | Profiling | PROFILE_UPDATE | User text |
| 2 | Asset Snapshot | QUICK_STATS, FLOW, MOOD, LEVELS, INDICATORS, WHALES | User text |
| 3 | Quick Research | NEWS, MARKET_MOOD | User text |
| 4 | Portfolio Dashboard | PORTFOLIO_ANALYSIS | User text |
| 5 | Risk Overview | PORTFOLIO_ANALYSIS, RISK_WARNING | User text |
| 6 | Orders Status | ORDERS_STATUS | User text |
| 7 | Pre-Trade Analysis | QUICK_STATS, LEVELS, INDICATORS, SETUP | User text |
| 8 | One-Click Confirm | CONFIRM | User text |
| 9 | Batch Execution | TRADE_RECEIPT | System (after confirm) |
| 10 | Cancel Orders | ORDERS_STATUS | User text |
| 11 | Position Management | POSITION_STATUS | User text |
| 12 | Risk Warning | RISK_WARNING | System (auto) |
| 13 | Level Monitoring | LEVELS | User text |
| 14 | AI Trade Ideas | IDEA_CARD | User text |
| 15 | Cross-Asset Nav | — (navigate action) | UI click |
| 16 | Asset Comparison | COMPARE | User text |
| 17 | Trade Receipt | TRADE_RECEIPT | System (auto) |
| 18 | Analysis-Only | SETUP, LEVELS, INDICATORS | User text |
| 19 | Decision Audit | DECISION_TRACE | User text |
| 20 | Profile Recast | PROFILE_UPDATE | User text |

## Getting Started

### Option A: Use HTML widgets as-is (fastest)

Just render the HTML string from Python in Chainlit (already configured with `unsafe_allow_html = true`). Override CSS custom properties in your stylesheet.

### Option B: Custom React frontend

1. `cd frontend && npm install`
2. `npm run dev` — starts dev server with Chainlit proxy
3. Override tokens via `<ThemeProvider overrides={...}>`
4. Use `<WidgetRenderer html={...} onAction={...} />` for HTML widgets
5. Replace with native React components as needed
6. `npm run build` — outputs to `.chainlit/frontend/`
