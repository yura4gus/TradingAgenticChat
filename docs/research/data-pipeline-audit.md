# RateXAI Data Pipeline Audit: MCP → LLM Integration

> **Date:** 2026-03-12 | **Status:** Complete audit of current data flows
> **Context:** Maps every data source, its current state (live/demo/missing), and how it reaches the LLM

---

## 1. File Locations Reference

### MCP Providers (Data Fetching Layer)
- `mcp_bus/_base_provider.py` — Base class with LLM helpers and price context builders
- `mcp_bus/market_data.py` — OHLCV fetching, indicator computation (13 indicators), level calculation
- `mcp_bus/technical_provider.py` — LevelsCard, IndicatorsCard generation with fallback chain
- `mcp_bus/onchain_provider.py` — QuickStats, FlowPressure, WhaleTracker, TokenOnchain cards
- `mcp_bus/sentiment_provider.py` — MarketMood, NarrativePulse, GlobalFeed generation
- `mcp_bus/composite_provider.py` — BTC_ANALYSIS, Portfolio, auto-widget orchestration
- `mcp_bus/orchestrator.py` — MCPOrchestrator facade with domain provider delegation
- `mcp_bus/price_fetcher.py` — CoinGecko/Binance live price anchoring

### Agent/Prompt Building
- `agents/base.py` — BaseAgent with system prompt templates and demo plan generation
- `agents/day_trader_agent.py` — Day trader persona with ATR-based risk rules
- `agents/scalper_agent.py` — Scalper persona with tight stops
- `agents/swing_agent.py` — Swing trader persona
- `agents/institutional_agent.py` — Institutional trader persona
- `agents/researcher_agent.py` — Research/analysis focused
- `agents/orchestrator.py` — Agent execution with pipeline tracing, snapshot building, parallel widget fetching
- `agents/widget_prompts.py` — Widget → owner agent mapping

### Widget Schemas & Models
- `models/widgets.py` — All 20+ Pydantic models (QUICK_STATS, MARKET_MOOD, LEVELS, INDICATORS, etc.)
- `models/trade_plan.py` — TradePlan, EntryOrder, TakeProfitLevel schemas
- `models/context.py` — ContextSnapshot model definition

### Context & Snapshot Building
- `context/snapshot.py` — build_snapshot() orchestration, ContextSnapshot assembly
- `context/providers/technical.py` — fetch_technical() with MCP fallback
- `context/providers/news.py` — fetch_news() with demo headlines
- `context/providers/onchain.py` — fetch_onchain() with whale data
- `context/providers/portfolio.py` — fetch_portfolio() with user holdings
- `context/providers/execution.py` — fetch_execution_state() with order status

### LLM Research & Generation
- `llm/research.py` — LLMResearchProvider with widget schema descriptions, generate_widget_data()
- `llm/provider.py` — LLMProvider interface
- `llm/factory.py` — LLM initialization

### Knowledge Base (Unimplemented)
- `integrations/knowledge_base.py` — TradingPattern models and stub methods for 250+ pattern search

---

## 2. Critical Data Flows

### Flow 1: Dashboard Widget Fetch (V7.0 Core)

```
User views dashboard →
  Phase 0: fetch_live_price(asset) via CoinGecko
  ↓
  Phase 1: get_quick_stats(asset) → QuickStatsCard
  ↓
  Phase 2: Parallel async.gather() [5 coroutines]:
    • get_flow_pressure(asset, price_context)
    • get_market_mood(asset, price_context)
    • get_levels(asset, price_context)
    • get_indicators(asset, price_context)
    • get_whale_tracker(asset, price_context)
  ↓
  Each provider fallback chain:
    1. Try RateXAI MCP server call
    2. Try real API (Binance/CoinGecko) + compute
    3. Try LLM widget generation with schema + price_context
    4. Fall back to hardcoded demo data
  ↓
  Return dict with 6 widgets to frontend
```

**Price Context Injection (CRITICAL):**
```python
price_context = f"""LIVE MARKET DATA (source: CoinGecko):
- {asset} current price: ${price:,.2f}
- 24h change: {change:+.2f}%
- 24h volume: ${vol:,.0f}

CRITICAL: Use these EXACT values as anchors."""
```
This string is passed to EVERY widget generator, ensuring all support/resistance/indicators are consistent.

### Flow 2: Trade Plan Generation

```
User requests trade plan →
  build_snapshot(asset, user_id, mcp, timeframes) →
    Parallel fetch 5 providers:
      • fetch_technical() → price, S/R levels, 13 indicators
      • fetch_onchain() → net_flow, smart_money, whale_txs, dex_volume
      • fetch_news() → [headlines with sentiment & relevance]
      • fetch_portfolio() → total_value, positions, exposure_pct, risk_budget
      • fetch_execution_state() → active_orders, pending_fills
    Derived risk_flags: ["RSI overbought", "Volume declining", ...]
  ↓
  ContextSnapshot (~3-5 KB JSON)
  ↓
  trade_agent.generate_plan(snapshot, profile) →
    system_prompt: "{persona_rules}" + trading rules
    user_msg: json.dumps(snapshot) + json.dumps(profile)
  ↓
  LLM returns: TradePlan JSON
```

### Flow 3: LLM Widget Generation (When MCP/APIs Unavailable)

```
get_levels(asset, price_context) →
  Try MCP? → Try Binance API? → Try LLM:
    LLMResearchProvider.generate_widget_data(
      widget_type="LEVELS",
      schema_description=WIDGET_SCHEMAS["LEVELS"],
      extra_context=price_context
    )
  → Parse JSON → LevelsCard(...)
```

---

## 3. Data Freshness & Confidence

| Data Source | Freshness | Confidence | Fallback Chain |
|-------------|-----------|-----------|---|
| **Price (CoinGecko)** | Real-time (< 1s) | 95% | Binance API → demo |
| **OHLCV (Binance)** | Real-time 1h candles | 92% | Demo data |
| **Indicators (Computed)** | Real-time from OHLCV | 92% | Demo values |
| **Support/Resistance** | Real-time from 200 candles | 90% | Demo levels |
| **Flow Pressure** | Real-time from ticker | 85% | Demo flows |
| **Fear & Greed Index** | Live (daily update) | 80% | Hardcoded |
| **Whale Flows** | **DEMO only** | 25% | All demo |
| **News/Headlines** | **DEMO only** | 25% | All demo |
| **Market Mood** | F&G + demo signals | 40% | Pure demo |
| **Portfolio Data** | **DEMO only** | 0% | All demo |
| **LLM Generated Widgets** | AI-estimated | 55-70% | Depends on price_context |

---

## 4. What's Missing (Gap Analysis)

| Feature | Current Status | Impact |
|---------|---|---|
| **Blogger/Influencer Data** | Not implemented | Can't assess narrative shifts |
| **Social Trend Analysis** | Fear & Greed only | Missing community sentiment |
| **Real News Feeds** | Demo hardcoded only | Can't react to breaking news |
| **Holder Analysis** | Demo stub only | Can't assess whale accumulation |
| **Chart Patterns** | S/R only, no pattern detection | Missing H&S, Triangles, Flags |
| **Pattern Recognition** | 250+ patterns claimed, all stubs | Agents can't match setups |
| **Real Onchain Events** | Demo only | Can't track liquidity, contracts |
| **Liquidation Cascade** | Not computed | Can't use liquidation clusters |
| **Volume Profile** | VWAP single value only | Missing POC, VA, nodes |
| **Options Flow** | None | Missing unusual activity signals |
| **Funding Rates** | Mentioned but not computed | Can't assess leverage extremes |
| **Exchange Reserves** | None | Can't track exchange flows |
| **Correlation Matrix** | None | Can't assess diversification |

---

## 5. Integration Pattern for New Data Sources

```
Step 1: Define WidgetCard model in models/widgets.py
Step 2: Add widget schema to WIDGET_SCHEMAS in llm/research.py
Step 3: Create provider class extending BaseProvider in mcp_bus/
Step 4: Implement fallback chain: MCP → Real API → LLM → Demo
Step 5: Register provider in MCPOrchestrator.__init__()
Step 6: Add fetch function in context/providers/
Step 7: Add field to ContextSnapshot model
Step 8: Call fetch in build_snapshot()
→ Agents automatically receive new data in snapshot
```

---

## 6. Token Budget

- **Typical Snapshot:** 3-5 KB (~800-1200 tokens)
- **Widget Card:** 0.5-1.5 KB each (~100-400 tokens)
- **Full Dashboard (6 widgets):** ~6 KB (~1500 tokens)
- **Agent Prompt (snapshot + profile):** ~8-10 KB (~2500 tokens)
- **Remaining Context:** ~190 KB for conversation history + reasoning

System is extremely token-efficient. No compression needed at current scale.

---

## 7. Key Insight: Price Anchor

The price context injection at step 2 of the dashboard flow is **critical**. Without it, LLM-generated levels could be 2x or 0.5x actual price. With it, all derived data (levels, indicators, sentiment) stays consistent with real market state.

This pattern should be preserved and extended when DATA-004 (MCP provider evolution) switches from LLM-generated to Spark-computed data.
