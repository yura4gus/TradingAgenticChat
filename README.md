# RateXAI Trading Chat

AI-powered trading control plane built on FastAPI + Socket.IO. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational chat interface with rich HTML widget cards.

**Version:** 0.4.0

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                      Chat Layer                           │
│   (analysis, plans, confirms, monitoring, HTML widgets)   │
│                                                           │
│   React UI  ←→  Agent Personas  ←→  Templates             │
│             ←→  LLM Providers (Claude / Qwen / Demo)      │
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

### Backend — FastAPI + Socket.IO

The backend is a custom FastAPI application with python-socketio for real-time WebSocket communication:

- **`app.py`** — FastAPI bootstrap: Socket.IO event handlers, REST endpoints, command routing
- **`chat/message_bus.py`** — Socket.IO message bus: emits `new_message`, `element`, `action`, `task_start`/`task_end` events
- **`chat/session_adapter.py`** — Per-SID session storage with context-variable binding
- **`trading_chat/gateway.py`** — V2 REST API gateway (event-sourcing, idempotency, guards)

### Frontend — React + Socket.IO

The frontend is a custom React application with its own Socket.IO client:

- **`frontend-vike/src/lib/chat-client.ts`** — Custom chat client: Socket.IO connection, Recoil atoms, hooks (`useChatSession`, `useChatMessages`, `useChatInteract`, `useChatData`), `ChatAPI` class
- **`frontend-vike/src/components/ChatView.tsx`** — Main chat UI with multi-coin tabs, message history, action buttons
- **`frontend-vike/src/lib/embed.tsx`** — Embeddable widget for legacy apps (`mount()`/`unmount()`)

### Chat Layer Modules

| Module | Responsibility |
|---|---|
| `app.py` | FastAPI + Socket.IO bootstrap, lifecycle hooks, chat profiles, message routing |
| `chat/session_state.py` | Global state: known assets, singletons, save/restore per-coin context, profile management |
| `chat/handlers.py` | All business-logic handlers: dashboard, analyze, trade plan, feed, NLP, widget dispatch |
| `chat/actions.py` | Action callback handlers: confirm/cancel, position management, template executor |

### Core Flow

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
- **Zero external chat deps** — No Chainlit dependency; custom FastAPI + Socket.IO backend with custom React chat client

## Project Structure

```
TradingAgenticChat/
├── app.py                      # FastAPI + Socket.IO bootstrap (lifecycle, profiles, routing)
├── logging_config.py           # Structured logging setup (JSON/text, LOG_LEVEL)
├── Dockerfile                  # Multi-stage production build (non-root, health check)
├── Makefile                    # Dev commands: lint, test, check, fix, run, dev-all
├── pyproject.toml              # Project config & dependencies
├── .env.example                # Environment variable template
├── .github/workflows/ci.yml   # GitHub Actions CI (lint + test, Python 3.11/3.12)
│
├── chat/                       # Chat orchestration package
│   ├── __init__.py
│   ├── session_state.py        # Global state, save/restore context, profile
│   ├── session_adapter.py      # Per-SID session storage (Socket.IO sessions)
│   ├── message_bus.py          # Socket.IO message bus (new_message, element, action events)
│   ├── handlers.py             # Widget/template handlers (dashboard, analyze, etc.)
│   ├── actions.py              # Action callback handlers + template executor
│   ├── action_registry.py      # Action dispatch registry
│   ├── intent_router.py        # NLP intent resolution (explicit + contextual)
│   ├── setup_manager.py        # Trade setup lifecycle (draft → confirmed → executed)
│   ├── billing.py              # Billing events and credit deduction
│   └── runtime_guard.py        # Runtime config validation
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
├── mcp_bus/                    # MCP Context Bus
│   └── orchestrator.py         # Widget data aggregation
│
├── mock/                       # Mock scenario data
│   └── scenarios.py            # Demo data for all widget types
│
├── widgets/                    # Widget renderers
│   ├── html/                   # HTML widget renderers (V7.0)
│   │   ├── __init__.py         # All HTML renderer exports
│   │   ├── base.py             # Base card structure + RX CSS
│   │   ├── actions.py          # WidgetAction system (HTML buttons)
│   │   └── ...                 # 20+ widget renderers
│   ├── onboarding_widget.py    # Onboarding summary (markdown)
│   └── snapshot_widget.py      # Context snapshot (markdown)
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
│   ├── contracts.py            # Event-sourcing contracts
│   ├── gateway.py              # V2 REST API gateway
│   └── event_store.py          # Event store implementation
│
├── frontend-vike/              # Frontend — React + Socket.IO + Recoil
│   ├── src/lib/chat-client.ts  # Custom chat client (replaces @chainlit/react-client)
│   ├── src/lib/ChatProvider.tsx # RecoilRoot + ChatContext setup
│   ├── src/lib/embed.tsx       # Embeddable widget mount()/unmount()
│   ├── src/components/         # ChatView, Sidebar, TokenTabs, MessageBubble, etc.
│   ├── src/styles/             # SCSS: _colors, _vars, _text-size, _media-queries, _mixins
│   └── vite.config.ts          # Vite config (dev proxy, chunk splitting, embed build)
│
└── tests/                      # Test suite (662 passed, 3 skipped, 66% coverage)
    ├── test_smoke.py            # Module import + singleton smoke tests
    ├── test_gateway.py          # V2 REST API gateway tests
    ├── test_app_routing.py      # Route-level tests with session mocking
    ├── test_session_lifecycle.py # Session save/restore, coin context
    ├── test_session_race_conditions.py # Concurrent access testing
    └── ...                      # 20+ test modules
```

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Backend | FastAPI + python-socketio (ASGI) |
| Frontend | React 18 + TypeScript 5 + Recoil + Socket.IO client + SCSS |
| Chat Client | Custom `chat-client.ts` (Socket.IO hooks + Recoil atoms) |
| Design System | RateXAI v1.0 (Work Sans, `#901dea` accent, dark terminal) |
| LLM (production) | Anthropic Claude (via `anthropic` SDK) |
| LLM (free/testing) | Qwen via Ollama/vLLM/Together (OpenAI-compatible) |
| LLM (offline) | Demo mode — rule-based plans, no API required |
| Data Models | Pydantic 2.0+ |
| HTTP Client | httpx |
| Linting | Ruff |
| Testing | pytest + pytest-asyncio (662 tests, 66% coverage) |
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
make run           # or: uvicorn app:sio_app --host 0.0.0.0 --port 8000 --reload

# Run frontend (in a separate terminal)
make frontend-dev  # or: cd frontend-vike && npm install && npm run dev
```

The backend starts at `http://localhost:8000`, the frontend at `http://localhost:5175`.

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
| `make run` | Start FastAPI + Socket.IO server with hot reload |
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
| `CORS_ALLOWED_ORIGINS` | Comma-separated CORS origins | `localhost:5175,3000,8000` | No |
| `DUAL_WRITE_EVENTS` | Enable event-sourcing dual-write | `false` | No |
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
| `reset profile` | `re-onboard`, `new profile` | Free | Re-run onboarding to change settings |

### Session Persistence

- **Onboarding runs once** — the user profile persists across all asset tabs
- **Per-coin context** — positions, snapshots, and pending trade plans are stored per asset
- **Frontend cache** — per-coin message history cached in localStorage for tab switching
- **Note:** Backend state is in-memory. A server restart clears all data. Production deployment should use a database backend.

## Testing

```bash
# Run all tests (662 passed, 3 skipped, 66% coverage)
make test          # or: python -m pytest -q

# Run specific test modules
python -m pytest tests/test_agents.py -v
python -m pytest tests/test_gateway.py -v

# Lint + tests together (CI gate)
make check

# Frontend type check
cd frontend-vike && npx tsc --noEmit

# Frontend production build
cd frontend-vike && npm run build
```

## Development

### Code Style

- **Linter:** Ruff with `line-length = 100`, targeting Python 3.11
- **Tests:** pytest with `asyncio_mode = "auto"`, 66% coverage minimum

```bash
make lint      # check for lint violations
make fix       # auto-fix lint violations
make format    # format code
make check     # lint + tests (full CI gate)
```

### Frontend

| Path | Status | Stack |
|---|---|---|
| `frontend-vike/` | **Active** | React 18 + TypeScript + Recoil + custom Socket.IO client |

### Key Design Principles

- **Chat = Control Plane** — The chat layer handles analysis, planning, confirmation, and monitoring. It never executes trades directly.
- **Financial Layer = Execution** — All order placement, modification, and cancellation goes through the financial layer API.
- **MCP = Context Bus** — A single orchestrator aggregates data from all providers, feeding agents a unified snapshot.
- **Persona-Based Agents** — Each agent persona has specialized rules, horizons, and risk parameters tuned to a trading style.
- **HTML Widget System** — All widgets render as styled HTML cards using the RX design system with CSS custom properties.
- **Multi-LLM Fallback** — Automatic provider selection: Claude → Qwen → Demo, ensuring the app always works regardless of API availability.
- **Zero External Chat Deps** — Custom FastAPI + Socket.IO backend and custom React chat client; no Chainlit or other chat framework dependencies.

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
