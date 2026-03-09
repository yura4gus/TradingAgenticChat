# RateXAI Trading Chat

AI-powered trading control plane built on Chainlit. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational chat interface with rich HTML widget cards.

**Version:** 0.3.0

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                      Chat Layer                           │
│   (analysis, plans, confirms, monitoring, HTML widgets)   │
│                                                           │
│   Chainlit UI  ←→  Agent Personas  ←→  Templates          │
│                ←→  LLM Providers (Claude / Qwen / Demo)   │
└──────────────┬───────────────────────┬───────────────────┘
               │                       │
               ▼                       ▼
┌──────────────────────┐   ┌───────────────────────────┐
│   Financial Layer    │   │      MCP Context Bus      │
│  (execution +        │   │  (unified data from all   │
│   accounting)        │   │   providers)              │
│                      │   │                           │
│  Orders, Balances,   │   │  Technical, On-chain,     │
│  PnL, Positions      │   │  News, Portfolio,         │
│                      │   │  Execution State          │
└──────────────────────┘   └───────────────────────────┘
```

### Chat Layer Modules

The chat orchestration layer (`app.py` + `chat/` package) is split into focused modules:

| Module | Responsibility |
|---|---|
| `app.py` | Thin bootstrap: Chainlit lifecycle hooks, chat profiles, message routing |
| `chat/session_state.py` | Global state: known assets, singletons, save/restore per-coin context, profile management |
| `chat/handlers.py` | All business-logic handlers: dashboard, analyze, trade plan, feed, NLP, widget dispatch |
| `chat/actions.py` | All `@cl.action_callback` handlers: confirm/cancel, position management, template executor |

### V7.0 Core Flow

```
Select Token → Auto-Widgets Dashboard → Setup Card → Confirm → Execute
```

## Features

- **5 Agent Personas** — Scalper, Day Trader, Swing, Researcher, Institutional — each with specialized horizons, timeframes, and trading rules
- **5-Screen Smart Onboarding** — Risk profile, trading style, goals, risk management defaults — auto-generates full working config
- **20+ HTML Widget Types** — Market Mood, Whale Tracker, Token On-chain, Narrative Pulse, Portfolio Analysis, BTC Analysis, Setup Card, Position Status, Trade Receipt, Risk Warning, Compare, Decision Trace, Idea Card, Orders Status, and more
- **Multi-LLM Provider System** — Claude (production), Qwen/Ollama (free/testing), Demo (no API) with automatic fallback
- **Credit Economy** — Tiered monetization with free daily credits, deposit bonuses, and Pro/Elite subscriptions
- **Use Case Templates** — Natural language triggers mapped to structured widget+action flows
- **Library Package** — Embeddable `trading_chat` client for platform integration
- **Phase 4 Integrations** — Graphiti episodic memory, Knowledge Base, 5 MCP server types, RLM
- **Mock Scenarios** — Full demo data for all widget types, no external services required
- **RateXAI Design System v1.0** — Unified visual tokens (colors, typography, breakpoints) synced across SCSS, Python backend, and TypeScript
- **Structured Logging** — JSON/text log format with configurable level via `LOG_LEVEL` and `LOG_FORMAT` env vars
- **CI/CD Pipeline** — GitHub Actions for lint + tests on Python 3.11/3.12
- **Production Docker** — Multi-stage build, non-root user, health check

## Project Structure

```
TradingAgenticChat/
├── app.py                      # Chainlit bootstrap (lifecycle, profiles, routing)
├── logging_config.py           # Structured logging setup (JSON/text, LOG_LEVEL)
├── Dockerfile                  # Multi-stage production build (non-root, health check)
├── Makefile                    # Dev commands: lint, test, check, fix, run, dev-all
├── pyproject.toml              # Project config & dependencies
├── .env.example                # Environment variable template
├── chainlit.md                 # Chainlit welcome markdown
├── .chainlit/config.toml       # Chainlit UI configuration
├── .github/workflows/ci.yml   # GitHub Actions CI (lint + test, Python 3.11/3.12)
│
├── chat/                       # Chat orchestration package
│   ├── __init__.py
│   ├── session_state.py        # Global state, save/restore context, profile
│   ├── handlers.py             # Widget/template handlers (dashboard, analyze, etc.)
│   └── actions.py              # @cl.action_callback handlers + template executor
│
├── agents/                     # Trading agent personas
│   ├── base.py                 # BaseAgent ABC with LLM integration
│   ├── factory.py              # Agent factory (style → persona mapping)
│   ├── scalper_agent.py        # Scalper (2h–24h horizon)
│   ├── day_trader_agent.py     # Day Trader (1–7d horizon)
│   ├── swing_agent.py          # Swing Trader (1–4w horizon)
│   ├── researcher_agent.py     # Researcher (analysis-only)
│   ├── institutional_agent.py  # Institutional (3–12mo horizon)
│   ├── trade_plan_agent.py     # Trade plan generation helpers
│   └── position_agent.py       # Live position evaluation
│
├── models/                     # Pydantic data models
│   ├── user_profile.py         # UserProfile, RiskConfig, AnalysisConfig
│   ├── trade_plan.py           # TradePlan, EntryOrder, TakeProfitLevel
│   ├── position.py             # Position, OrderState, ExecutionStatus
│   ├── asset.py                # Asset (symbol, chain, pair)
│   └── widgets.py              # All widget card models (20+ types)
│
├── onboarding/                 # Smart onboarding system
│   ├── flow.py                 # 5-screen interactive onboarding
│   └── auto_config.py          # Auto-config generator from inputs
│
├── llm/                        # LLM provider system
│   ├── provider.py             # BaseLLMProvider ABC
│   └── factory.py              # Provider factory (auto/claude/qwen/demo)
│
├── credits/                    # Credit economy
│   └── manager.py              # CreditManager, costs, tiers, access
│
├── context/                    # Context snapshot system
│   ├── snapshot.py             # ContextSnapshot builder
│   └── providers/              # Data source providers
│       ├── technical.py        # TA indicators, levels, trend
│       ├── onchain.py          # Whale data, supply distribution
│       ├── news.py             # Headlines, sentiment
│       ├── portfolio.py        # Balances, exposure, risk budget
│       └── execution.py        # Active orders, positions
│
├── mcp_bus/                    # MCP Context Bus (renamed to avoid collision with `mcp` pip package)
│   └── orchestrator.py         # Widget data aggregation
│
├── mock/                       # Mock scenario data
│   └── scenarios.py            # Demo data for all widget types
│
├── widgets/                    # Widget renderers
│   ├── onboarding_widget.py    # Onboarding summary (markdown)
│   ├── snapshot_widget.py      # Context snapshot (markdown)
│   ├── *_widget.py             # Legacy markdown renderers
│   └── html/                   # HTML widget renderers (V7.0)
│       ├── __init__.py         # All HTML renderer exports
│       ├── base.py             # Base card structure + RX CSS
│       ├── actions.py          # WidgetAction system (HTML buttons)
│       ├── setup_card.py       # Trade setup card
│       ├── confirm.py          # Confirm execution dialog
│       ├── position_status.py  # Live position status
│       ├── trade_receipt.py    # Execution receipt
│       ├── market_mood.py      # Sentiment gauge
│       ├── whale_tracker.py    # Whale flows + transactions
│       ├── token_onchain.py    # Token safety analysis
│       ├── quick_stats.py      # Price/volume/cap stats
│       ├── flow_pressure.py    # Buy/sell pressure bars
│       ├── levels.py           # Support/resistance ladder
│       ├── indicators.py       # Technical indicator signals
│       ├── narrative_pulse.py  # Sector catalysts + movers
│       ├── portfolio_analysis.py  # Holdings + risk
│       ├── btc_analysis.py     # Comprehensive BTC report
│       ├── profile_update.py   # User profile display
│       ├── risk_warning.py     # Position risk alerts
│       ├── compare.py          # Side-by-side asset comparison
│       ├── decision_trace.py   # Agent decision audit trail
│       ├── idea_card.py        # AI trade idea card
│       ├── orders_status.py    # Active orders table
│       ├── news_event.py       # News/on-chain events
│       └── tokens.py           # RX design token variables
│
├── templates/                  # Use case template system
│   └── registry.py             # Template matching & registry
│
├── execution/                  # Financial layer interface
│   └── financial_layer.py      # Order execution client
│
├── integrations/               # Phase 4 integrations
│   ├── base.py                 # BaseIntegration ABC
│   ├── graphiti.py             # Graphiti episodic memory
│   ├── knowledge_base.py       # Knowledge base service
│   ├── mcp_servers.py          # 5 MCP server types
│   └── rlm.py                  # RLM integration
│
├── trading_chat/               # Library package (embeddable client)
│   ├── __init__.py             # Public API exports
│   ├── client.py               # TradingChatClient
│   ├── config.py               # TradingChatConfig
│   └── types.py                # Re-exported types
│
├── frontend-vike/              # Frontend (ACTIVE) — Vike SSR + React + Chainlit client
│   ├── src/components/         # ChatView, Sidebar, TokenTabs, MessageBubble, etc.
│   ├── src/design-system.ts    # RateXAI Design System v1.0 (TypeScript single source of truth)
│   ├── src/styles/             # SCSS: _colors, _vars, _text-size, _media-queries, _mixins
│   ├── src/styles/onboarding.scss  # Legacy onboarding styles (5 partials)
│   └── vercel.json             # Vercel deployment config
│
├── frontend/                   # Frontend (LEGACY) — original Chainlit React client
│
└── tests/                      # Test suite (311 passed, 5 skipped)
    ├── test_smoke.py           # Module import + singleton smoke tests
    ├── test_agents.py
    ├── test_auto_config.py
    ├── test_credits.py
    ├── test_html_widgets.py
    ├── test_integrations.py
    ├── test_library.py
    ├── test_llm_provider.py
    ├── test_mock_scenarios.py
    ├── test_position.py
    ├── test_session_lifecycle.py  # Per-coin session save/restore
    ├── test_snapshot.py
    ├── test_templates.py
    ├── test_trade_plan.py
    ├── test_v7_widgets.py
    ├── test_widget_rendering.py   # Widget HTML structure validation
    └── test_widgets.py
```

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Chat UI | Chainlit 2.9+ (payload-based Actions API) |
| Frontend | Vike SSR + React 18 + TypeScript 5 + SCSS |
| Design System | RateXAI v1.0 (Work Sans, `#901dea` accent, dark terminal) |
| LLM (production) | Anthropic Claude (via `anthropic` SDK) |
| LLM (free/testing) | Qwen via Ollama/vLLM/Together (OpenAI-compatible) |
| LLM (offline) | Demo mode — rule-based plans, no API required |
| Data Models | Pydantic 2.0+ |
| HTTP Client | httpx |
| Linting | Ruff |
| Testing | pytest + pytest-asyncio (311 tests) |
| CI/CD | GitHub Actions (Python 3.11 + 3.12 matrix) |
| Container | Docker multi-stage (python:3.11-slim, non-root) |
| Deploy | Railway (backend) + Vercel (frontend) |

## Quick Start

```bash
# Clone the repository
git clone <repo-url>
cd TradingAgenticChat

# Install with dev dependencies
make dev           # or: pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run quality checks
make check         # lint + tests

# Run the application
make run           # or: chainlit run app.py -w
```

The application starts at `http://localhost:8000` with a dark-themed trading terminal UI.

### Makefile Commands

| Command | Description |
|---|---|
| `make help` | Show all available commands |
| `make dev` | Install with dev dependencies |
| `make lint` | Run ruff linter |
| `make fix` | Auto-fix lint violations |
| `make format` | Format code with ruff |
| `make test` | Run pytest |
| `make check` | Run lint + tests (CI gate) |
| `make run` | Start Chainlit app with hot reload |
| `make dev-all` | Run backend (port 8000) + frontend (port 5175) together |
| `make frontend` | Build frontend-vike |
| `make frontend-dev` | Start frontend dev server |
| `make widget` | Build @ratexai/chat-widget npm package |

## Environment Variables

| Variable | Description | Default | Required |
|---|---|---|---|
| `LLM_PROVIDER` | LLM provider selection | `auto` | No |
| `ANTHROPIC_API_KEY` | Claude API key for LLM agent reasoning | — | No |
| `QWEN_BASE_URL` | Qwen-compatible API endpoint (Ollama/vLLM/Together) | `http://localhost:11434/v1` | No |
| `QWEN_MODEL` | Qwen model identifier | `qwen3:8b` | No |
| `QWEN_API_KEY` | API key for Qwen endpoint | `not-needed` | No |
| `FINANCIAL_LAYER_URL` | Financial execution layer API URL | — | No |
| `FINANCIAL_LAYER_API_KEY` | API key for the financial layer | — | No |
| `MARKET_DATA_URL` | Market data provider URL | — | No |
| `ONCHAIN_DATA_URL` | On-chain data provider URL | — | No |
| `NEWS_DATA_URL` | News data provider URL | — | No |
| `CHAINLIT_AUTH_SECRET` | Chainlit authentication secret | — | No |
| `LOG_LEVEL` | Logging level | `INFO` | No |
| `LOG_FORMAT` | Log output format (`text` or `json`) | `text` | No |

**LLM Provider Modes:**
- `auto` — tries Claude first, falls back to Qwen, then Demo
- `claude` — Anthropic Claude (requires `ANTHROPIC_API_KEY`)
- `qwen` — Qwen via OpenAI-compatible API (Ollama, vLLM, Together)
- `demo` — rule-based fallback, no API key needed

All services have stub/demo implementations, so the application runs fully without external services configured.

## Agent Personas

The system selects an agent persona based on the user's trading style from onboarding:

| Persona | Horizon | Default Timeframes | Style Mapping | Focus |
|---|---|---|---|---|
| **Scalper** | 2h–24h | 1m, 5m, 15m | `scalp` | Tight stops (1 ATR), quick entries/exits |
| **Day Trader** | 1–7 days | 15m, 1h, 4h | `day`, `intraday` | Intraday structure, 1.5–2 ATR stops |
| **Swing** | 1–4 weeks | 4h, 1d, 1w | `swing` | Trend following, 2.5 ATR structure stops |
| **Researcher** | Analysis-only | 1d, 1w, 1M | Goals: `learn`/`narratives` | Deep research, no execution |
| **Institutional** | 3–12 months | 1d, 1w, 1M | `long`, `position` | Macro thesis, wide 4 ATR stops |

Each agent uses Claude to generate structured JSON trade plans. Without an API key, a rule-based fallback produces demo plans.

## Widget System

All V7.0 widgets render as styled HTML cards using the RX design system (`widgets/html/`). Each widget uses CSS custom properties for consistent dark terminal theming.

### Dashboard Widgets (V7.0 Auto-Widgets)

| Widget | Description |
|---|---|
| **QUICK_STATS** | Price, 24h change, volume, market cap, ATH, rank, supply, FDV |
| **FLOW_PRESSURE** | Real-time buy/sell pressure across 5m/1h/4h/24h, overall bias, large orders |
| **MARKET_MOOD** | Sentiment score (0–100), fear/greed gauge, components (funding, liquidations, RSI) |
| **LEVELS** | Key support/resistance with strength, touch count, and source (structure/fibo/pivot) |
| **INDICATORS** | 12 technical indicators with buy/sell/neutral signals per timeframe |
| **WHALE_TRACKER** | Supply distribution, 24h net flow, notable whale transactions with signals |

### Analysis & Reporting Widgets

| Widget | Description |
|---|---|
| **TOKEN_ONCHAIN** | Creator info, buy/sell pressure, risk flags, safety score (0–100) |
| **NARRATIVE_PULSE** | Sector catalysts, movers (leader/follow/lagging), patterns, suggested plays |
| **PORTFOLIO_ANALYSIS** | Holdings breakdown, MTD change, risk notes, rebalance suggestions |
| **BTC_ANALYSIS** | Comprehensive report: sentiment, dominance, RSI, key levels, scenario probabilities |
| **COMPARE** | Side-by-side asset comparison (price, volume, sentiment, technicals) |
| **NEWS_EVENT** | News headlines and on-chain events with impact signals |

### Trade & Position Widgets

| Widget | Description |
|---|---|
| **SETUP_CARD** | V7.0 trade setup: entries, stop-loss, take-profits, R:R, thesis, invalidation |
| **CONFIRM** | Pre-execution confirmation dialog with order details and risk check |
| **TRADE_RECEIPT** | Post-execution receipt: fill price, fees, position ID, order status |
| **POSITION_STATUS** | Live position: entry avg, PnL, order states, risk warnings, suggestions |
| **ORDERS_STATUS** | Active orders table with status, fill %, and time-in-force |
| **RISK_WARNING** | Position risk alerts with severity levels and suggested actions |
| **DECISION_TRACE** | Agent decision audit trail: data sources, reasoning steps, confidence |
| **IDEA_CARD** | AI-generated trade idea with thesis, entry zone, and targets |
| **PROFILE_UPDATE** | User profile display: risk config, analysis settings, trading defaults |

### Legacy Widgets (Markdown)

| Widget | Description |
|---|---|
| **SNAPSHOT** | Full context summary: technical, on-chain, news, risk flags, portfolio |
| **ONBOARDING_SUMMARY** | User profile summary after onboarding completion |

## Credit Economy

### Subscription Tiers

| Tier | Price | Daily Credits | Access Level |
|---|---|---|---|
| **Free** (no deposit) | — | 1000/day | Basic tasks only |
| **Free** ($100+ deposit) | — | 50/day | Basic tasks + trade execution |
| **Pro** | $29/mo | Unlimited | Basic + Standard + Advanced |
| **Elite** | $99/mo | Unlimited | All tasks including Premium |

### Credit Costs

| Cost | Credits | Task Types |
|---|---|---|
| Free | 0 | News alerts, on-chain events, DEX alerts |
| Basic | 1 | Market mood, price check, flow pressure |
| Standard | 2–3 | Whale tracker, setup, narrative pulse, token on-chain |
| Advanced | 5 | Full analysis, portfolio review, trade plan |
| Premium | 10 | Deep research report, rebalance execution |

Trade execution requires a minimum $50 deposit (non-custodial, via OKX DEX).

## Use Case Templates

Natural language triggers automatically route to structured flows:

| Template | Triggers | Cost | Description |
|---|---|---|---|
| **sentiment** | "market mood", "sentiment on $X" | 1 cr | Social sentiment, funding rates, fear/greed |
| **whale_tracker** | "show whales", "smart money" | 2 cr | Supply distribution, whale flows, notable txs |
| **daily_alpha** | "today's alpha", "daily brief" | 2 cr | Top movers + narratives + setup cards |
| **token_safety** | "is $TOKEN safe?", "rug check" | 3 cr | On-chain deep dive, safety score, risk flags |
| **portfolio_analysis** | "analyze my portfolio" | 5 cr | Holdings, allocation, risk, rebalance |
| **btc_analysis** | "analyze btc", "bitcoin analysis" | 5 cr | Comprehensive BTC report with scenarios |
| **narrative** | "what's trending", "narratives" | 3 cr | Weekly catalysts, sector movement |
| **rebalance** | "rebalance", "adjust portfolio" | 10 cr | Calculate and execute rebalance trades |

## Chat Commands

| Command | Aliases | Cost | Description |
|---|---|---|---|
| `dashboard` | `dash`, `widgets`, `overview` | Free | Auto-widget dashboard for selected token |
| `analyze` | `analysis`, `snapshot`, `context` | 5 cr | Full context snapshot with all data sources |
| `plan` | `trade`, `trade plan`, `setup` | 5 cr | AI-generated trade plan with setup card |
| `status` | `position`, `positions` | Free | Show all active position statuses |
| `orders` | `order status` | Free | Show active orders with fill status |
| `settings` | `profile`, `config` | Free | Display onboarding profile summary |
| `feed` | `global`, `global feed` | Free | Live events: on-chain, news, setups |
| `credits` | `balance` | Free | Show current credit balance |
| `ideas` | `trade ideas`, `idea` | 1 cr | AI-generated trade ideas |
| `compare` | `vs` | 2 cr | Side-by-side asset comparison |
| `risk` | `risk warning`, `warnings` | Free | Position risk warnings |
| `audit` | `trace`, `decision` | Free | Agent decision audit trace |
| `model` | `llm`, `provider` | Free | Current LLM provider info |
| `reset profile` | `re-onboard`, `new profile`, `reset settings` | Free | Re-run onboarding to change settings |

Unrecognized messages are handled through keyword-based intent detection (buy/sell/analyze keywords) or a help menu listing all available commands.

### Session Persistence

- **Onboarding runs once** — the user profile persists across all asset tabs. Switching between ETH, BTC, SOL etc. does not re-trigger onboarding.
- **Per-coin context** — positions, snapshots, and pending trade plans are stored per asset. Switching tabs preserves and restores each coin's state.
- **Reset profile** — users can re-run onboarding at any time via `reset profile` command.
- **Note:** In the current version, state is stored in-memory (module-level). A server restart clears all data. Production deployment should use a database backend.

## Library API

The `trading_chat` package provides an embeddable client for platform integration:

```python
from trading_chat import TradingChatClient, TradingChatConfig

# Initialize
config = TradingChatConfig(anthropic_api_key="sk-ant-...")
client = TradingChatClient(config)

# Create user profile from onboarding inputs
profile = client.create_profile(
    user_id="user-123",
    style="day",           # scalp, day, intraday, swing, long, position
    risk="balanced",       # conservative, balanced, aggressive
    goals=["opportunities", "protect"],
)

# Get the appropriate agent persona
agent = client.get_agent(profile)  # → DayTraderAgent

# Build a context snapshot
snapshot = await client.build_snapshot("ETH", profile)

# Generate a trade plan
plan = await agent.generate_plan(snapshot, profile)

# Get auto-widget dashboard
dashboard = await client.get_dashboard("ETH")
# Returns: {"QUICK_STATS": ..., "FLOW_PRESSURE": ..., "MARKET_MOOD": ..., ...}

# Fetch individual widgets
mood = await client.get_widget("MARKET_MOOD", "BTC")
whales = await client.get_widget("WHALE_TRACKER", "ETH")

# Execute a confirmed trade plan
position = await client.execute_plan(plan)

# Position management
await client.modify_stop(position.position_id, new_price=3200.0)
await client.partial_close(position.position_id, close_pct=50.0)
await client.cancel_position(position.position_id)

# Credit management
can_trade = client.credit_manager.can_afford(profile, "trade_plan")
```

### Configuration

```python
TradingChatConfig(
    anthropic_api_key="",           # Claude API key (optional — enables LLM agents)
    financial_layer_url="",         # Execution API endpoint
    financial_layer_api_key="",     # Execution API key
    mcp_endpoints={},               # MCP server URLs (onchain, market, trading, social, indicators)
    knowledge_base_url="",          # Phase 4 knowledge base
    graphiti_url="",                # Graphiti memory service
    default_assets=["BTC", "ETH", "SOL", "BNB", "ARB"],
    debug=False,
)
```

## Integrations (Phase 4)

| Integration | Module | Description |
|---|---|---|
| **Graphiti** | `integrations/graphiti.py` | Episodic memory — persists trade outcomes, user preferences, agent feedback across sessions |
| **Knowledge Base** | `integrations/knowledge_base.py` | Structured knowledge retrieval for agent reasoning |
| **MCP Servers** | `integrations/mcp_servers.py` | 5 server types: On-chain, Market, Trading, Social, Indicators |
| **RLM** | `integrations/rlm.py` | Reinforcement learning from market feedback |

### MCP Server Types

| Server | Data Provided |
|---|---|
| **On-chain** | Whale transactions, smart money, DEX volume, liquidity, token safety |
| **Market** | Price, orderbook, funding rate, liquidations, open interest |
| **Trading** | Order execution, positions, orders, fills, balances |
| **Social** | Sentiment score, CT mentions, news feed, trending topics |
| **Indicators** | RSI, MACD, EMA, Bollinger, volume profile, pattern detection |

All integrations implement `BaseIntegration` with health checks, connection lifecycle, and graceful degradation via `safe_call()`.

## Testing

```bash
# Run all tests (311 passed, 5 skipped)
make test          # or: python -m pytest -q

# Run specific test modules
python -m pytest tests/test_agents.py -v
python -m pytest tests/test_credits.py -v
python -m pytest tests/test_smoke.py -v

# Lint + tests together (CI gate)
make check
```

Test coverage includes:
- **Smoke tests** — Module imports, singletons, template handler registration, model construction
- Agent persona creation and trade plan generation (5 personas)
- Auto-config generation from onboarding inputs
- Credit economy (spending, access control, tiers)
- HTML widget rendering (22+ V7.0 card types)
- LLM provider factory and selection
- Mock scenario data generation (per-coin dynamic)
- Integration module interfaces (Graphiti, KB, RLM, MCP)
- Library package exports
- Position tracking and evaluation
- Context snapshot building
- Template matching (keyword + regex patterns)
- V7.0 dashboard widget rendering
- Session lifecycle (per-coin save/restore)
- Widget HTML structure validation

> **Note:** 5 tests that require Chainlit runtime (chat/ module imports) are gracefully skipped in environments without the package.

## Development

### Code Style

- **Linter:** Ruff with `line-length = 100`, targeting Python 3.11
- **Rules:** `E` (errors), `F` (pyflakes), `I` (imports), `W` (warnings)
- **Tests:** pytest with `asyncio_mode = "auto"`

```bash
make lint      # check for lint violations
make fix       # auto-fix lint violations
make format    # format code
make check     # lint + tests (full CI gate)
```

### Frontend Status

| Path | Status | Stack | Notes |
|---|---|---|---|
| `frontend-vike/` | **Active** | Vike SSR + React + Chainlit React Client | Deployed via Vercel, uses `@chainlit/react-client` |
| `frontend/` | **Legacy** | React + Vite + Chainlit React Client | Original implementation, not actively maintained |

### Key Design Principles

- **Chat = Control Plane** — The chat layer handles analysis, planning, confirmation, and monitoring. It never executes trades directly.
- **Financial Layer = Execution** — All order placement, modification, and cancellation goes through the financial layer API.
- **MCP = Context Bus** — A single orchestrator aggregates data from all providers, feeding agents a unified snapshot.
- **Persona-Based Agents** — Each agent persona has specialized rules, horizons, and risk parameters tuned to a trading style.
- **Chainlit 2.x Actions API** — All interactive buttons use `payload` dict (not `value` string) and `tooltip` (not `description`). Action callbacks access data via `action.payload["value"]`.
- **HTML Widget System** — All widgets render as styled HTML cards using the RX design system with CSS custom properties, replacing legacy markdown renderers.
- **Multi-LLM Fallback** — Automatic provider selection: Claude → Qwen → Demo, ensuring the app always works regardless of API availability.
- **Stub-First Development** — All external services have demo/stub implementations, enabling full functionality without infrastructure.

## Design System

The RateXAI Unified Design System v1.0 is the single source of truth for all visual properties, synced across three layers:

| Layer | File | Tokens |
|---|---|---|
| TypeScript | `frontend-vike/src/design-system.ts` | Colors, typography, breakpoints, z-index, transitions |
| SCSS | `frontend-vike/src/styles/_colors.scss`, `_vars.scss`, `_text-size.scss`, `_media-queries.scss`, `_mixins.scss` | Compiled CSS tokens |
| Python (widgets) | `widgets/html/tokens.py` | CSS custom properties for server-rendered HTML widgets |

Key design tokens:
- **Font:** Work Sans
- **Accent:** `#901dea` (complement purple)
- **Base:** `#11161b` (background), `#1d2732` (cards), `#ffffff` (text)
- **Status:** `#30fd82` (success), `#ff495f` (danger), `#ff9f44` (warning)
- **Typography:** xs=12px, s=14px, m=16px, l=18px, xl=22px, xxl=24px

## Docker

```bash
# Build production image
docker build -t ratexai-chat .

# Run container
docker run -p 8000:8000 --env-file .env ratexai-chat
```

The Dockerfile uses a multi-stage build with `python:3.11-slim`, runs as non-root user `ratexai`, and includes a health check on port 8000.

## CI/CD

GitHub Actions workflow (`.github/workflows/ci.yml`) runs on push to `main`/`develop` and on PRs:

- **Matrix:** Python 3.11 + 3.12
- **Steps:** Install deps → Ruff lint → Ruff format check → pytest
