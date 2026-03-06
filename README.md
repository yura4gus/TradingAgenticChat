# RateXAI Trading Chat

AI-powered trading chat service within the **RateXAI ecosystem**. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational interface with rich HTML widget cards.

Deployed as a separate K8s pod (Chainlit backend) with a frontend widget (`@ratexai/chat-widget`) embedded into the Legacy Frontend (React + Vike SSR) as a floating sidebar.

**Version:** 0.2.0

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Legacy Frontend (Vike SSR + React)                │
│                                                                     │
│   @ratexai/chat-widget (NPM)                                       │
│   ┌─────────────────────────────────────────────────────────┐       │
│   │  RateXAIChatDrawer  — floating sidebar (Intercom-style) │       │
│   │  React component / vanilla mount() / Web Component      │       │
│   └────────────────────────┬────────────────────────────────┘       │
└────────────────────────────┼────────────────────────────────────────┘
                             │ WebSocket
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                    Chainlit Backend (K8s pod)                        │
│                                                                     │
│   app.py ←→ Agent Personas ←→ Templates ←→ HTML Widgets             │
│          ←→ LLM Providers (Claude / Qwen / Demo)                    │
│          ←→ Structured Logging (JSON + trace_id)                    │
│          ←→ MCP Context Bus (retry + circuit breaker)               │
│                                                                     │
├────────────┬──────────────────────┬─────────────────────────────────┤
│            │                      │                                  │
│            ▼                      ▼                                  │
│  ┌──────────────────┐   ┌──────────────────────────┐                │
│  │ Financial Layer   │   │    MCP Context Bus       │                │
│  │ (execution)       │   │    (unified data)        │                │
│  │                   │   │                          │                │
│  │ Orders, Balances, │   │ Technical, On-chain,     │                │
│  │ PnL, Positions    │   │ News, Portfolio,         │                │
│  │                   │   │ Execution State          │                │
│  └──────────────────┘   └──────────────────────────┘                │
│                                                                     │
├─────────────────────────────────────────────────────────────────────┤
│                    Shared RateXAI Infrastructure                     │
│                                                                     │
│   PostgreSQL (profiles, credits, chat history)                      │
│   Redis (sessions, rate limiting, ephemeral state)                  │
│                                                                     │
│   3-tier lookup: session → Redis → PostgreSQL                       │
└─────────────────────────────────────────────────────────────────────┘
```

### Chat Layer Modules

| Module | Responsibility |
|---|---|
| `app.py` | Chainlit bootstrap: lifecycle hooks, CORS override, SIGTERM handler, trace_id binding, message routing |
| `chat/session_state.py` | Async state API, pluggable storage backend, 3-tier profile lookup, shutdown hook |
| `chat/storage.py` | `StorageBackend` ABC — `MemoryBackend` (dev/tests) / `RedisBackend` (production) |
| `chat/database.py` | PostgreSQL persistence (asyncpg) — profiles, credits, chat history, auto-table-creation |
| `chat/handlers.py` | All 25 template handlers, dashboard, analyze, trade plan, NLP, widget dispatch |
| `chat/actions.py` | `@cl.action_callback` handlers: confirm/cancel, position management, template executor |
| `logging_config.py` | Structured logging: `_JSONFormatter`, `_TextFormatter`, `get_logger()`, `bind_trace_id()` via contextvars |

### V7.0 Core Flow

```
Select Token → Auto-Widgets Dashboard → Setup Card → Confirm → Execute
```

## Features

- **5 Agent Personas** — Scalper, Day Trader, Swing, Researcher, Institutional — each with specialized horizons, timeframes, and trading rules
- **5-Screen Smart Onboarding** — Risk profile, trading style, goals, risk management defaults — auto-generates full working config
- **27 HTML Widget Renderers** — Market Mood, Whale Tracker, Token On-chain, Narrative Pulse, Portfolio Analysis, BTC Analysis, Setup Card, Position Status, Trade Receipt, Risk Warning, Compare, Decision Trace, Idea Card, Orders Status, DEX Alert, and more
- **25 Use Case Templates** — Natural language triggers mapped to structured widget+action flows, all wired to handler functions
- **Multi-LLM Provider System** — Claude (production), Qwen/Ollama (free/testing), Demo (no API) with automatic fallback
- **Credit Economy** — Tiered monetization with free daily credits, deposit bonuses, and Pro/Elite subscriptions
- **Pluggable Storage** — `MemoryBackend` (dev) / `RedisBackend` (production) via `REDIS_URL` env var
- **PostgreSQL Persistence** — Profiles, credits, chat history persisted to shared RateXAI database
- **3-Tier State Lookup** — Session cache → Redis → PostgreSQL with write-through
- **Structured Logging** — JSON/text formatters with per-request `trace_id` via contextvars
- **MCP Resilience** — Per-endpoint circuit breaker (CLOSED/OPEN/HALF_OPEN) + async retry with exponential backoff + jitter, no external deps
- **CORS Configuration** — `CORS_ALLOWED_ORIGINS` env var patched into Chainlit config at startup
- **Graceful Shutdown** — SIGTERM/SIGINT handlers close Redis + PostgreSQL connections
- **Widget NPM Package** — `@ratexai/chat-widget` with 4 integration modes (React, vanilla JS, Web Component, floating drawer)
- **K8s Deployment** — Full manifests (namespace, configmap, secret, deployment with probes, service, ingress, HPA)
- **GitLab CI** — 4-stage pipeline: lint → test (with coverage) → Docker build → widget publish
- **Library Package** — Embeddable `trading_chat` client with 44 public type exports
- **MCP Integrations** — Graphiti episodic memory, Knowledge Base, 5 MCP server types, RLM
- **Mock Scenarios** — Full demo data for all widget types, no external services required

## Project Structure

```
TradingAgenticChat/
├── app.py                      # Chainlit bootstrap (lifecycle, CORS, SIGTERM, routing)
├── logging_config.py           # Structured logging (JSON/text, trace_id)
├── Makefile                    # Dev commands: lint, test, check, fix, run, widget
├── Dockerfile                  # K8s-ready (multi-stage, non-root, healthcheck)
├── pyproject.toml              # Project config, dependencies, coverage settings
├── .env.example                # Environment variable template
├── .gitlab-ci.yml              # GitLab CI pipeline (lint → test → build → widget)
├── .chainlit/config.toml       # Chainlit UI configuration
├── chainlit.md                 # Chainlit welcome markdown
│
├── chat/                       # Chat orchestration package
│   ├── session_state.py        # Async state API, storage backend, 3-tier lookup
│   ├── storage.py              # StorageBackend ABC + MemoryBackend + RedisBackend
│   ├── database.py             # PostgreSQL persistence (asyncpg, auto-create tables)
│   ├── handlers.py             # 25 template handlers + dashboard, analyze, NLP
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
│   ├── snapshot.py             # ContextSnapshot builder (passes MCP to all providers)
│   └── providers/              # Data source providers (all accept optional `mcp` param)
│       ├── technical.py        # TA indicators, levels, trend
│       ├── onchain.py          # Whale data, supply distribution
│       ├── news.py             # Headlines, sentiment
│       ├── portfolio.py        # Balances, exposure, risk budget
│       └── execution.py        # Active orders, positions
│
├── mcp_bus/                    # MCP Context Bus
│   └── orchestrator.py         # Widget data aggregation (1200+ lines)
│
├── execution/                  # Financial layer interface
│   └── financial_layer.py      # Order execution client (execute_plan implemented)
│
├── integrations/               # External integrations + resilience
│   ├── base.py                 # BaseIntegration ABC, health checks
│   ├── resilience.py           # retry_with_backoff() + CircuitBreaker (no external deps)
│   ├── mcp_servers.py          # MCPServerClient with retry + circuit breaker
│   ├── graphiti.py             # Graphiti episodic memory
│   ├── knowledge_base.py       # Knowledge base service
│   └── rlm.py                  # Reinforcement learning from market feedback
│
├── mock/                       # Mock scenario data
│   └── scenarios.py            # Demo data for all widget types
│
├── widgets/                    # Widget renderers
│   ├── html/                   # HTML widget renderers (27 files)
│   │   ├── __init__.py         # All HTML renderer exports
│   │   ├── base.py             # Base card structure + RX CSS design tokens
│   │   ├── actions.py          # WidgetAction system (HTML callback buttons)
│   │   ├── tokens.py           # RX design token variables
│   │   ├── setup_card.py       # Trade setup card
│   │   ├── confirm.py          # Confirm execution dialog
│   │   ├── position_status.py  # Live position status
│   │   ├── trade_receipt.py    # Execution receipt
│   │   ├── market_mood.py      # Sentiment gauge
│   │   ├── whale_tracker.py    # Whale flows + transactions
│   │   ├── token_onchain.py    # Token safety analysis
│   │   ├── quick_stats.py      # Price/volume/cap stats
│   │   ├── flow_pressure.py    # Buy/sell pressure bars
│   │   ├── levels.py           # Support/resistance ladder
│   │   ├── indicators.py       # Technical indicator signals
│   │   ├── narrative_pulse.py  # Sector catalysts + movers
│   │   ├── portfolio_analysis.py  # Holdings + risk
│   │   ├── btc_analysis.py     # Comprehensive BTC report
│   │   ├── profile_update.py   # User profile display
│   │   ├── risk_warning.py     # Position risk alerts
│   │   ├── compare.py          # Side-by-side asset comparison
│   │   ├── decision_trace.py   # Agent decision audit trail
│   │   ├── idea_card.py        # AI trade idea card
│   │   ├── orders_status.py    # Active orders table
│   │   ├── news_event.py       # News + on-chain events
│   │   ├── dex_alert.py        # DEX liquidity alerts
│   │   └── snapshot.py         # Context snapshot card
│   ├── onboarding_widget.py    # Onboarding summary (markdown)
│   └── snapshot_widget.py      # Context snapshot (markdown)
│
├── templates/                  # Use case template system
│   └── registry.py             # 25 UseCaseTemplate definitions + TemplateRegistry
│
├── trading_chat/               # Library package (embeddable client)
│   ├── __init__.py             # 44 public API exports
│   ├── client.py               # TradingChatClient
│   ├── config.py               # TradingChatConfig
│   └── types.py                # Type re-exports (enums, models, cards)
│
├── frontend-vike/              # Frontend — Vike SSR + React + Chainlit client
│   ├── src/
│   │   ├── components/         # ChatView, Sidebar, TokenTabs, MessageBubble
│   │   ├── widget/             # NPM widget package source
│   │   │   ├── drawer.tsx      # RateXAIChatDrawer (floating sidebar)
│   │   │   ├── index.ts        # Widget exports (4 integration modes)
│   │   │   ├── register.ts     # Web Component registration
│   │   │   └── web-component.ts
│   │   ├── lib/embed.tsx        # SSR guards, compact mode
│   │   └── styles/             # RX design system CSS + drawer styles
│   ├── widget.d.ts             # TypeScript declarations for @ratexai/chat-widget
│   ├── widget.package.json     # NPM package config
│   ├── vite.widget.config.ts   # ESM + CJS widget build
│   ├── vite.widget-umd.config.ts # UMD widget build
│   └── package.json            # Frontend dependencies + scripts
│
├── deploy/                     # Deployment manifests
│   └── k8s/                    # Kubernetes
│       ├── namespace.yaml      # ratexai-chat namespace
│       ├── configmap.yaml      # Non-secret config (LLM provider, URLs, CORS, logging)
│       ├── secret.yaml         # API keys, DB/Redis URLs (template — no real values)
│       ├── deployment.yaml     # Pod spec (probes, non-root, resource limits)
│       ├── service.yaml        # ClusterIP service
│       ├── ingress.yaml        # Ingress with WebSocket + sticky sessions
│       └── hpa.yaml            # Horizontal Pod Autoscaler
│
└── tests/                      # Test suite (190 tests across 24 files)
    ├── test_smoke.py            # Module imports, singletons, handler registration
    ├── test_agents.py           # Agent persona creation and plan generation
    ├── test_auto_config.py      # Auto-config from onboarding inputs
    ├── test_context_providers.py # 5 context providers (MCP fallback to demo)
    ├── test_credits.py          # Credit economy (spending, access, tiers)
    ├── test_financial_layer.py  # FinancialLayer execution client
    ├── test_html_widgets.py     # 25+ HTML widget render tests
    ├── test_integrations.py     # Integration module interfaces
    ├── test_library.py          # trading_chat package exports
    ├── test_llm_provider.py     # LLM provider factory + selection
    ├── test_logging_config.py   # Structured logging (formatters, trace_id)
    ├── test_mcp_servers.py      # MCPServerClient + circuit breaker integration
    ├── test_mock_scenarios.py   # Mock scenario data
    ├── test_position.py         # Position tracking + evaluation
    ├── test_rate_limiter.py     # Rate limiting (async MemoryBackend API)
    ├── test_resilience.py       # CircuitBreaker + retry_with_backoff
    ├── test_session_lifecycle.py # Async session state (3-tier lookup, cleanup)
    ├── test_snapshot.py         # Context snapshot building
    ├── test_storage_backend.py  # MemoryBackend + create_backend factory
    ├── test_templates.py        # Template matching (keyword + regex)
    ├── test_trade_plan.py       # Trade plan models
    ├── test_v7_widgets.py       # V7.0 dashboard widgets
    ├── test_widget_rendering.py # Widget rendering pipeline
    └── test_widgets.py          # Legacy widget tests
```

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Chat Framework | Chainlit 2.0+ (payload-based Actions API) |
| LLM (production) | Anthropic Claude (via `anthropic` SDK) |
| LLM (free/testing) | Qwen via Ollama/vLLM/Together (OpenAI-compatible) |
| LLM (offline) | Demo mode — rule-based plans, no API required |
| Data Models | Pydantic 2.0+ |
| HTTP Client | httpx |
| State (ephemeral) | Redis 5.0+ (via `redis[hiredis]`) |
| State (persistent) | PostgreSQL (via `asyncpg`) |
| Frontend | React 18 + Vike SSR + `@chainlit/react-client` |
| Widget Package | `@ratexai/chat-widget` (ESM + CJS + UMD) |
| Container | Docker (multi-stage, non-root) |
| Orchestration | Kubernetes (self-hosted) |
| CI Pipeline | GitLab CI (lint → test → build → widget publish) |
| CD | Argo CD (watches container registry) |
| Linting | Ruff (line-length 100, rules E/F/I/W) |
| Testing | pytest + pytest-asyncio + pytest-cov |
| Coverage | Cobertura XML + `--cov-fail-under=70` |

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
| `make test` | Run pytest with coverage |
| `make check` | Run lint + tests (CI gate) |
| `make run` | Start Chainlit app with hot reload |
| `make frontend` | Build frontend-vike |
| `make frontend-dev` | Start frontend dev server |
| `make widget` | Build `@ratexai/chat-widget` NPM package |
| `make dev-all` | Run backend + frontend together |

### Install Variants

```bash
pip install -e "."              # Core only
pip install -e ".[dev]"         # + pytest, ruff, pytest-cov
pip install -e ".[redis]"       # + redis[hiredis]
pip install -e ".[postgres]"    # + asyncpg
pip install -e ".[production]"  # + redis + asyncpg
```

## Environment Variables

| Variable | Description | Default | Required |
|---|---|---|---|
| `LLM_PROVIDER` | LLM provider selection (`auto`/`claude`/`qwen`/`demo`) | `auto` | No |
| `ANTHROPIC_API_KEY` | Claude API key | — | No |
| `QWEN_BASE_URL` | Qwen-compatible API endpoint (Ollama/vLLM/Together) | — | No |
| `QWEN_MODEL` | Qwen model identifier | `qwen3:8b` | No |
| `QWEN_API_KEY` | API key for Qwen endpoint | `not-needed` | No |
| `FINANCIAL_LAYER_URL` | Financial execution layer API URL | `http://localhost:8001` | No |
| `FINANCIAL_LAYER_API_KEY` | API key for the financial layer | — | No |
| `MARKET_DATA_URL` | Market data provider URL | — | No |
| `ONCHAIN_DATA_URL` | On-chain data provider URL | — | No |
| `NEWS_DATA_URL` | News data provider URL | — | No |
| `REDIS_URL` | Redis connection URL (enables `RedisBackend`) | — | No |
| `DATABASE_URL` | PostgreSQL connection URL (enables persistent profiles/credits) | — | No |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed origins (patched into Chainlit config) | — | No |
| `LOG_LEVEL` | Logging level | `INFO` | No |
| `LOG_FORMAT` | Log format: `text` or `json` | `text` | No |
| `RATE_LIMIT_MAX_REQUESTS` | Max requests per sliding window | `10` | No |
| `RATE_LIMIT_WINDOW_SECONDS` | Sliding window duration in seconds | `60` | No |
| `CHAINLIT_AUTH_SECRET` | Chainlit authentication secret | — | No |

**LLM Provider Modes:**
- `auto` — tries Claude first, falls back to Qwen, then Demo
- `claude` — Anthropic Claude (requires `ANTHROPIC_API_KEY`)
- `qwen` — Qwen via OpenAI-compatible API (Ollama, vLLM, Together)
- `demo` — rule-based fallback, no API key needed

**Storage Modes:**
- No `REDIS_URL` → `MemoryBackend` (in-process, for dev/tests)
- `REDIS_URL` set → `RedisBackend` (production, multi-pod)
- `DATABASE_URL` set → PostgreSQL persistence on top of either backend

All services have stub/demo implementations, so the application runs fully without external services configured.

## State Management

### 3-Tier Lookup

When loading a user profile:
1. **Session cache** — in-memory, fastest (current Chainlit session)
2. **Redis** — shared across pods, ephemeral (if `REDIS_URL` is set)
3. **PostgreSQL** — persistent, source of truth (if `DATABASE_URL` is set)

Writes go to all tiers simultaneously (write-through). On session start, the system checks Redis first, then PostgreSQL, and caches the result in the session.

### Storage Backend API

All state operations are **async**:
- `save_coin_context()` / `restore_coin_context()` — per-asset state
- `update_profile()` / `get_global_profile()` — user profile CRUD
- `cleanup_session()` — session teardown
- `shutdown_storage()` — close Redis + PostgreSQL connections (called on SIGTERM)

### Rate Limiting

- Redis: sorted set sliding window pattern (ZREMRANGEBYSCORE + ZCARD + ZADD)
- Memory: in-process dict with timestamp deque
- Configured via `RATE_LIMIT_MAX_REQUESTS` and `RATE_LIMIT_WINDOW_SECONDS`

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

All V7.0 widgets render as styled HTML cards using the RX design system (`widgets/html/`). Each widget uses CSS custom properties (`--rx-*`) for consistent dark terminal theming. CSS isolation is via `rx-` class prefix (no Shadow DOM — React synthetic events and Recoil require same DOM tree).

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
| **DEX_ALERT** | DEX liquidity change notifications with severity levels |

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
| **SNAPSHOT** | Full context summary: technical, on-chain, news, risk flags, portfolio |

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

25 templates with natural language triggers, all wired to handler functions in `chat/handlers.py`:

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
| **profiling** | "setup profile", "configure" | Free | Run onboarding, save profile |
| **asset_snapshot** | "full snapshot", "deep dive" | 5 cr | Complete asset context snapshot |
| **quick_research** | "quick look", "brief on $X" | 2 cr | Mood + narrative pulse combo |
| **risk_overview** | "risk check", "risk overview" | 5 cr | Portfolio analysis + risk warnings |
| **orders_status** | "my orders", "order status" | Free | Active orders table |
| **pre_trade** | "pre-trade", "before I trade" | 5 cr | Snapshot + trade plan combo |
| **confirm_execute** | "execute", "confirm trade" | 5 cr | Confirm pending plan |
| **cancel_orders** | "cancel orders", "cancel all" | Free | Cancel orders for an asset |
| **position_management** | "manage position", "my positions" | Free | Position status + actions |
| **level_monitoring** | "watch levels", "alerts" | 2 cr | Key levels + alert setup |
| **decision_audit** | "why did you", "show reasoning" | Free | Agent decision trace |
| **profile_recast** | "change profile", "re-onboard" | Free | Re-run onboarding |
| **analysis_only** | "analysis only", "no trade" | 5 cr | Snapshot without execution |
| **trade_ideas** | "ideas", "trade ideas" | 1 cr | AI-generated trade ideas |
| **compare** | "compare", "vs" | 2 cr | Side-by-side asset comparison |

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

Unrecognized messages are handled through keyword-based intent detection (word-boundary regex `\b...\b`) or a help menu listing all available commands.

## Widget NPM Package

The `@ratexai/chat-widget` package provides 4 integration modes for the Legacy Frontend:

```bash
npm install @ratexai/chat-widget --registry https://npm.pkg.github.com
```

### 1. React Component (recommended)

```tsx
import { RateXAIChatDrawer } from '@ratexai/chat-widget';

function App() {
  return <RateXAIChatDrawer serverUrl="wss://chat.ratex.ai" />;
}
```

### 2. Floating Drawer (Intercom-style sidebar)

```tsx
import { RateXAIChatDrawer } from '@ratexai/chat-widget';

// Renders FAB button → slide-in panel, Escape to close, lazy mount/unmount
<RateXAIChatDrawer serverUrl="wss://chat.ratex.ai" compact />
```

### 3. Vanilla JS

```js
import { mount } from '@ratexai/chat-widget';
mount(document.getElementById('chat'), { serverUrl: 'wss://chat.ratex.ai' });
```

### 4. Web Component

```html
<ratexai-chat server-url="wss://chat.ratex.ai"></ratexai-chat>
```

### SSR Safety

The widget is SSR-safe — no `window` or `document` access at import time. When using Vike SSR, wrap with `clientOnly()`:

```tsx
import { clientOnly } from 'vike-react/clientOnly';
const Chat = clientOnly(() => import('@ratexai/chat-widget').then(m => m.RateXAIChatDrawer));
```

### Build

```bash
cd frontend-vike
npm ci
npm run build:widget   # ESM + CJS + UMD → dist-widget/
```

## Library API

The `trading_chat` package provides an embeddable Python client with 44 public type exports:

```python
from trading_chat import TradingChatClient, TradingChatConfig, UserProfile, TradePlan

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

# Build a context snapshot (MCP-aware — tries live data, falls back to demo)
snapshot = await client.build_snapshot("ETH", profile)

# Generate a trade plan
plan = await agent.generate_plan(snapshot, profile)

# Get auto-widget dashboard
dashboard = await client.get_dashboard("ETH")
# Returns: {"QUICK_STATS": ..., "FLOW_PRESSURE": ..., "MARKET_MOOD": ..., ...}

# Execute a confirmed trade plan
position = await client.execute_plan(plan)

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
    knowledge_base_url="",          # Knowledge base service
    graphiti_url="",                # Graphiti memory service
    default_assets=["BTC", "ETH", "SOL", "BNB", "ARB"],
    debug=False,
)
```

## MCP Integration & Resilience

### MCP Server Types

| Server | Data Provided |
|---|---|
| **On-chain** | Whale transactions, smart money, DEX volume, liquidity, token safety |
| **Market** | Price, orderbook, funding rate, liquidations, open interest |
| **Trading** | Order execution, positions, orders, fills, balances |
| **Social** | Sentiment score, CT mentions, news feed, trending topics |
| **Indicators** | RSI, MACD, EMA, Bollinger, volume profile, pattern detection |

### Circuit Breaker

Per-endpoint circuit breaker with three states:
- **CLOSED** — normal operation
- **OPEN** — after N failures within a time window, all calls fail fast
- **HALF_OPEN** — after recovery timeout, a single probe request is allowed; success → CLOSED, failure → OPEN

### Retry with Backoff

Async retry with exponential backoff + jitter (no external dependencies):
- Configurable `max_retries`, `base_delay`, `max_delay`, `jitter`
- Configurable `retryable_exceptions` tuple
- All context providers try MCP server first, fall back to `_DEMO_DATA`

### Other Integrations

| Integration | Module | Description |
|---|---|---|
| **Graphiti** | `integrations/graphiti.py` | Episodic memory — trade outcomes, user preferences |
| **Knowledge Base** | `integrations/knowledge_base.py` | Structured knowledge retrieval for agent reasoning |
| **RLM** | `integrations/rlm.py` | Reinforcement learning from market feedback |

All integrations implement `BaseIntegration` with health checks, connection lifecycle, and graceful degradation via `safe_call()`.

## Structured Logging

### Formatters

- **`_TextFormatter`** — human-readable with `[trace_id]` prefix for local dev
- **`_JSONFormatter`** — structured JSON with `trace_id`, `event`, `extra` fields for production

Selected via `LOG_FORMAT` env var (`text` or `json`). Log level via `LOG_LEVEL`.

### Trace ID

A `trace_id` is generated per request via `bind_trace_id()` (Python `contextvars`). It flows through all log entries within a request, enabling distributed tracing:

```
session_start → message_received → intent_routed → template_matched →
credit_spent → widget_rendered → action_callback → plan_executed
```

MCP-specific events: `mcp_call_start`, `mcp_call_ok`, `mcp_call_error`, `mcp_circuit_open`.

## Deployment

### Kubernetes

Full K8s manifests in `deploy/k8s/`:

```bash
kubectl apply -f deploy/k8s/namespace.yaml
kubectl apply -f deploy/k8s/configmap.yaml
kubectl apply -f deploy/k8s/secret.yaml      # Fill in real values first
kubectl apply -f deploy/k8s/deployment.yaml
kubectl apply -f deploy/k8s/service.yaml
kubectl apply -f deploy/k8s/ingress.yaml
kubectl apply -f deploy/k8s/hpa.yaml
```

The deployment includes:
- Readiness, liveness, and startup probes
- Non-root user (`runAsNonRoot: true`)
- Resource limits (100m–500m CPU, 256Mi–512Mi memory)
- HPA for auto-scaling
- Ingress with WebSocket support + sticky sessions
- Secrets managed via sealed-secrets or external-secrets operator

Argo CD watches the container registry and auto-deploys new images tagged on `main`.

### Docker

```bash
docker build -t ratexai-chat .
docker run -p 8000:8000 --env-file .env ratexai-chat
```

### CI/CD

**GitLab CI** (`.gitlab-ci.yml`) — primary pipeline:

| Stage | Job | Description |
|---|---|---|
| lint | `ruff-check` | `ruff check .` + `ruff format --check .` |
| test | `pytest` | pytest with coverage (Cobertura XML artifact) |
| test | `pytest-312` | Python 3.12 compatibility (allow_failure) |
| test | `frontend-typecheck` | TypeScript type check |
| build | `docker-build` | Build + push to `registry.ratexai.io` (main/tags only) |
| widget | `widget-publish` | Build + publish `@ratexai/chat-widget` to GitHub Packages (manual) |

Required CI/CD variables: `GITHUB_NPM_TOKEN` (GitHub PAT with `packages:write` for widget publish).

**GitHub Actions** (`.github/workflows/ci.yml`) — secondary pipeline:
- Python 3.11 + 3.12 matrix: ruff + pytest with coverage artifact
- Frontend: typecheck + full build + widget build

## Testing

```bash
# Run all tests (190 tests across 24 files)
make test          # or: python -m pytest -q

# Run with verbose output
python -m pytest -v

# Run specific test module
python -m pytest tests/test_agents.py -v

# Run with coverage report
python -m pytest --cov-report=html

# Lint + tests together (CI gate)
make check
```

### Coverage

Coverage is enforced at **70% minimum** (`--cov-fail-under=70`). Scope includes all packages:
`chat`, `credits`, `execution`, `context`, `integrations`, `mcp_bus`, `agents`, `models`, `widgets`, `llm`, `templates`, `mock`, `onboarding`, `trading_chat`.

Coverage reports are generated as:
- Terminal with missing lines (`--cov-report=term-missing`)
- Cobertura XML (`coverage.xml`) — uploaded as CI artifact

### Test Categories

| Category | Files | Tests |
|---|---|---|
| Smoke & imports | `test_smoke.py` | Module imports, singletons, handler registration |
| Agents | `test_agents.py` | Persona creation, plan generation |
| Storage & state | `test_storage_backend.py`, `test_session_lifecycle.py`, `test_rate_limiter.py` | MemoryBackend, async state API, rate limiting |
| MCP & resilience | `test_mcp_servers.py`, `test_resilience.py`, `test_context_providers.py` | MCPServerClient, CircuitBreaker, retry, providers |
| Logging | `test_logging_config.py` | Formatters, trace_id, get_logger |
| Execution | `test_financial_layer.py` | FinancialLayer client |
| Widgets | `test_html_widgets.py`, `test_v7_widgets.py`, `test_widgets.py`, `test_widget_rendering.py` | 27 HTML renderers, dashboard |
| Models | `test_trade_plan.py`, `test_position.py`, `test_snapshot.py` | Pydantic models, snapshot building |
| Credits | `test_credits.py` | Spending, access control, tiers |
| Templates | `test_templates.py` | Keyword + regex matching |
| Config | `test_auto_config.py`, `test_llm_provider.py` | Onboarding auto-config, LLM factory |
| Library | `test_library.py` | `trading_chat` package exports |
| Other | `test_integrations.py`, `test_mock_scenarios.py` | Integration interfaces, mock data |

> **Note:** Tests requiring Chainlit imports are gracefully skipped when the package is not installed. Async tests (`asyncio_mode = "auto"`) require Python 3.11+.

## Development

### Code Style

- **Linter:** Ruff with `line-length = 100`, targeting Python 3.11
- **Rules:** `E` (errors), `F` (pyflakes), `I` (imports), `W` (warnings)
- **Tests:** pytest with `asyncio_mode = "auto"`, `pytest-cov` with fail-under

```bash
make lint      # check for lint violations
make fix       # auto-fix lint violations
make format    # format code
make check     # lint + tests (full CI gate)
make widget    # build @ratexai/chat-widget
```

### Key Design Principles

- **Service, Not Standalone** — Trading Chat is a module within the RateXAI ecosystem, not a standalone product. It connects to shared PostgreSQL/Redis and deploys as a K8s pod.
- **Chat = Control Plane** — The chat layer handles analysis, planning, confirmation, and monitoring. It never executes trades directly.
- **Financial Layer = Execution** — All order placement, modification, and cancellation goes through the financial layer API.
- **MCP = Context Bus** — A single orchestrator aggregates data from all providers, feeding agents a unified snapshot.
- **Persona-Based Agents** — Each agent persona has specialized rules, horizons, and risk parameters tuned to a trading style.
- **Pluggable Storage** — `StorageBackend` ABC with `MemoryBackend` (tests/dev) and `RedisBackend` (production). PostgreSQL layered on top for persistence.
- **Resilience First** — Circuit breaker + retry with backoff on all MCP calls. Context providers fall back to demo data. Graceful shutdown on SIGTERM.
- **SSR-Safe Widget** — No `window`/`document` at import time. CSS isolation via `rx-` prefix (no Shadow DOM). 4 integration modes.
- **Structured Observability** — JSON logging with per-request `trace_id` via contextvars. Structured event logs at every business-critical point.
- **Chainlit 2.x Actions API** — All interactive buttons use `payload` dict (not `value` string) and `tooltip` (not `description`).
- **HTML Widget System** — 27 renderers using RX design system with CSS custom properties, replacing legacy markdown.
- **Multi-LLM Fallback** — Automatic provider selection: Claude → Qwen → Demo, ensuring the app always works regardless of API availability.
- **Stub-First Development** — All external services have demo/stub implementations, enabling full functionality without infrastructure.
