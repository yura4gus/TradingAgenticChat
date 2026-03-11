# RateXAI Trading Chat

AI-powered trading control plane built on FastAPI + Socket.IO. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational chat interface with rich HTML widget cards.

**Version:** 0.5.0

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        FRONTEND (React)                             │
│  frontend-vike/src/                                                 │
│  ┌───────────┐ ┌──────────┐ ┌──────────┐ ┌───────────┐            │
│  │ Components │ │  Hooks   │ │   Lib    │ │  Types    │            │
│  │ ChatView   │ │ useRuntime│ │ chat-    │ │ runtime.ts│            │
│  │ Sidebar    │ │ useBilling│ │ client.ts│ │ chat.ts   │            │
│  │ TokenTabs  │ │ useWidget │ │ chat-api │ │           │            │
│  │ 15+ more   │ │ 6 hooks  │ │ atoms    │ │           │            │
│  └─────┬──────┘ └──────────┘ └────┬─────┘ └───────────┘            │
│        │            Socket.IO     │                                  │
└────────┼──────────────────────────┼──────────────────────────────────┘
         │         WebSocket        │
┌────────┼──────────────────────────┼──────────────────────────────────┐
│        ▼     BACKEND (Python)     ▼                                  │
│  ┌──────────────────────────────────────┐                            │
│  │           app.py (entry point)       │                            │
│  │     FastAPI + Socket.IO bootstrap    │                            │
│  └──────────────┬───────────────────────┘                            │
│                 │                                                     │
│  ┌──────────────▼───────────────────────────────────────────────┐    │
│  │                    CHAT LAYER (chat/)                         │    │
│  │  command_router → intent_router → services/* → handlers      │    │
│  │  message_bus │ billing │ actions/* │ setup_manager            │    │
│  └──────┬───────────────────┬───────────────────┬───────────────┘    │
│         │                   │                   │                     │
│  ┌──────▼──────┐  ┌────────▼────────┐  ┌───────▼──────────┐         │
│  │  WORKFLOWS  │  │   ACTIVITIES    │  │    RUNTIME       │         │
│  │ dashboard   │  │ market_data     │  │ session/state    │         │
│  │ analysis    │  │ whale_data      │  │ session/adapter  │         │
│  │ trade_plan  │  │ risk_data       │  │ session/models   │         │
│  │ rebalance   │  │ llm_summary     │  │ requests/context │         │
│  │ compare     │  │ trade_setup     │  │ events/store     │         │
│  └──────┬──────┘  │ widget_assembly │  │ contracts/guards │         │
│         │         └────────┬────────┘  └───────┬──────────┘         │
│         │                  │                   │                     │
│  ┌──────▼──────────────────▼───────────────────▼──────────────┐     │
│  │                   DOMAIN LAYER                              │     │
│  │  agents/    │  models/     │  widgets/   │  mcp_bus/        │     │
│  │  5 personas │  Pydantic    │  contracts  │  orchestrator    │     │
│  │  planner    │  user_profile│  builders   │  8 providers     │     │
│  │  orchestrator│ trade_plan  │  30 HTML    │                  │     │
│  │             │  position    │  renderers  │                  │     │
│  └─────────────┴─────────────┴─────────────┴──────────────────┘     │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────┐      │
│  │                   INFRA & INTEGRATIONS                      │     │
│  │  llm/         │ credits/    │ execution/    │ integrations/ │     │
│  │  Claude/Qwen  │ CreditMgr  │ FinancialLayer│ Graphiti/MCP  │     │
│  │  Demo fallback│ Tiers      │ Orders API    │ KB/RLM        │     │
│  └────────────────────────────────────────────────────────────┘      │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────┐      │
│  │                   SDK / LIBRARY                             │     │
│  │  trading_chat/                                              │     │
│  │  TradingChatClient │ TradingChatConfig │ Public types       │     │
│  └────────────────────────────────────────────────────────────┘      │
└──────────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
TradingAgenticChat/
│
├── app.py                          # Entry point — FastAPI + Socket.IO bootstrap
├── logging_config.py               # Structured JSON/text logging
├── pyproject.toml                  # Project config, deps, coverage
├── Makefile                        # Dev commands: lint, test, run, dev-all
├── Dockerfile                      # Multi-stage production build
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                     RUNTIME LAYER                           ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── runtime/                        # Core runtime — single source of truth
│   ├── contracts.py                #   EventEnvelope, CommandEnvelope, RequestMeta
│   ├── guards.py                   #   Binding/terminal/idempotency invariants
│   ├── types.py                    #   Public type re-exports
│   ├── session/
│   │   ├── adapter.py              #   SessionAdapter ABC, InMemorySessionAdapter
│   │   ├── state.py                #   State management, profile CRUD, coin context
│   │   ├── models.py               #   CoinSession, ContextSession dataclasses
│   │   └── bindings.py             #   TypedSession — 40+ typed properties
│   ├── requests/
│   │   └── context.py              #   handler_span, workflow_span, HandlerContext
│   └── events/
│       ├── event_store.py          #   EventStore ABC, MemoryEventStore
│       ├── read_models.py          #   ContextReadModel, ReadModelStore
│       └── gateway.py              #   FastAPI V2 REST API gateway
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                   APPLICATION LAYER                         ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── chat/                           # Chat orchestration (thin application layer)
│   ├── command_router.py           #   Declarative Route table → handler dispatch
│   ├── command_dispatchers.py      #   Inline dispatchers (help, settings, credits)
│   ├── intent_router.py            #   NLP intent resolution (explicit + context)
│   ├── message_bus.py              #   Socket.IO emit layer
│   ├── billing.py                  #   Billing events, credit deduction
│   ├── setup_manager.py            #   Trade setup lifecycle state machine
│   ├── action_registry.py          #   Action dispatch registry
│   ├── actions/                    #   Action handlers (navigation, setup, position)
│   ├── handlers/
│   │   ├── state_emitters.py       #   send_widget, send_request_state, send_flow_state
│   │   ├── hydration.py            #   Pipeline hydration + restore
│   │   ├── domain.py               #   Re-export shim + TEMPLATE_HANDLERS registry
│   │   └── constants.py            #   Stage labels, progress maps
│   └── services/                   #   Business-logic handlers (7 service files)
│       ├── dashboard_service.py    #     handle_dashboard
│       ├── analysis_service.py     #     handle_analyze, handle_compare, handle_snapshot
│       ├── trade_service.py        #     handle_trade_plan, handle_trade_ideas, handle_daily_alpha
│       ├── market_service.py       #     handle_sentiment, handle_whale_tracker, handle_btc_analysis
│       ├── portfolio_service.py    #     handle_portfolio_analysis, handle_rebalance, handle_risk
│       ├── orders_service.py       #     handle_orders_status, handle_decision_trace
│       └── summary_service.py      #     handle_natural_language, handle_status, handle_global_feed
│
├── workflows/                      # Multi-step orchestration
│   ├── dashboard_workflow.py       #   Progressive dashboard widget streaming
│   ├── analysis_workflow.py        #   Snapshot building + quick research
│   ├── trade_plan_workflow.py      #   Trade plan with agent + setup storage
│   ├── rebalance_workflow.py       #   Portfolio rebalance suggestions
│   └── compare_workflow.py         #   Side-by-side asset comparison
│
├── activities/                     # Atomic operations (fetch, transform, store)
│   ├── market_data.py              #   7 fetch functions (mood, indicators, levels…)
│   ├── whale_data.py               #   fetch_whale_tracker, fetch_token_onchain
│   ├── risk_data.py                #   fetch_risk_warning
│   ├── llm_summary.py              #   LLM fallback + summary generation
│   ├── trade_setup.py              #   build_confirm_data, store_trade_setup
│   ├── session_updates.py          #   store_snapshot, ensure_snapshot
│   └── widget_assembly.py          #   Pipeline widget assembly + finalize
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                     DOMAIN LAYER                            ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── agents/                         # AI agent personas
│   ├── base.py                     #   BaseAgent ABC with LLM integration
│   ├── factory.py                  #   Agent factory (style → persona)
│   ├── contracts.py                #   AgentResult, PipelineRun, WidgetJob
│   ├── planner.py                  #   Pipeline planner
│   ├── orchestrator.py             #   Multi-agent pipeline orchestrator
│   ├── scalper_agent.py            #   Scalper (2h–24h)
│   ├── day_trader_agent.py         #   Day Trader (1–7d)
│   ├── swing_agent.py              #   Swing (1–4w)
│   ├── researcher_agent.py         #   Researcher (analysis-only)
│   ├── institutional_agent.py      #   Institutional (3–12mo)
│   ├── trade_plan_agent.py         #   Trade plan generation helpers
│   └── position_agent.py           #   Live position evaluation
│
├── models/                         # Pydantic data models
│   ├── user_profile.py             #   UserProfile, RiskConfig, AnalysisConfig
│   ├── trade_plan.py               #   TradePlan, EntryOrder, TakeProfitLevel
│   ├── position.py                 #   Position, OrderState, ExecutionStatus
│   ├── asset.py                    #   Asset (symbol, chain, pair)
│   ├── widgets.py                  #   All widget card models (20+ types)
│   └── context.py                  #   ContextSnapshot
│
├── widgets/                        # Widget system
│   ├── contracts/registry.py       #   WidgetSpec registry (30 types)
│   ├── builders/widget_builder.py  #   build_widget, build_widget_batch
│   ├── renderers/                  #   Renderer exports
│   └── html/                       #   30 HTML renderers (RX design system)
│       ├── base.py                 #     Base card + CSS custom properties
│       ├── actions.py              #     WidgetAction button system
│       ├── tokens.py               #     Design tokens (colors, fonts)
│       ├── styles.py               #     Shared CSS
│       └── *.py                    #     market_mood, setup_card, snapshot, …
│
├── mcp_bus/                        # MCP Context Bus — market data aggregation
│   ├── orchestrator.py             #   MCPOrchestrator (unified data API)
│   ├── market_data.py              #   Market data provider
│   ├── technical_provider.py       #   TA indicators
│   ├── onchain_provider.py         #   On-chain data
│   ├── sentiment_provider.py       #   Sentiment data
│   ├── composite_provider.py       #   Multi-source aggregator
│   └── price_fetcher.py            #   Price API client
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                 INFRASTRUCTURE LAYER                        ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── llm/                            # LLM provider system
│   ├── provider.py                 #   BaseLLMProvider ABC
│   ├── factory.py                  #   Provider factory (auto/claude/qwen/demo)
│   └── research.py                 #   LLM research helpers
│
├── credits/                        # Credit economy
│   └── manager.py                  #   CreditManager, costs, tiers, access
│
├── execution/                      # Financial layer interface
│   └── financial_layer.py          #   Order execution client
│
├── integrations/                   # External service integrations
│   ├── graphiti.py                 #   Graphiti episodic memory
│   ├── knowledge_base.py           #   Knowledge base service
│   ├── mcp_servers.py              #   5 MCP server types
│   ├── rlm.py                      #   RLM integration
│   └── resilience.py               #   Retry/circuit breaker helpers
│
├── context/                        # Context snapshot system
│   └── snapshot.py                 #   ContextSnapshot builder + providers
│
├── onboarding/                     # Smart onboarding
│   ├── flow.py                     #   5-screen interactive onboarding
│   └── auto_config.py              #   Auto-config from user inputs
│
├── templates/                      # Use case template system
│   └── registry.py                 #   Template matching & registry
│
├── mock/                           # Demo data
│   └── scenarios.py                #   Mock data for all widget types
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                   SDK / LIBRARY                             ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── trading_chat/                   # Embeddable library package
│   ├── __init__.py                 #   Public API (TradingChatClient + all types)
│   ├── client.py                   #   TradingChatClient
│   ├── config.py                   #   TradingChatConfig
│   └── types.py                    #   Public type re-exports
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                     FRONTEND                                ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── frontend-vike/                  # React + TypeScript + Socket.IO
│   ├── src/
│   │   ├── components/             #   17 React components
│   │   │   ├── ChatView.tsx        #     Main chat UI with message list
│   │   │   ├── Sidebar.tsx         #     Navigation sidebar
│   │   │   ├── TokenTabs.tsx       #     Multi-coin tab switcher
│   │   │   ├── MessageBubble.tsx   #     Message rendering
│   │   │   ├── WidgetRenderer.tsx  #     HTML widget injector
│   │   │   ├── RequestTraceCard.tsx#     Request progress tracker
│   │   │   └── ...                 #     14 more components
│   │   ├── hooks/                  #   6 custom hooks
│   │   │   ├── useRuntimeState.ts  #     Backend state → RuntimeState
│   │   │   ├── useBillingState.ts  #     Credits & billing
│   │   │   └── ...
│   │   ├── lib/                    #   Chat client infrastructure
│   │   │   ├── chat-client.ts      #     Socket.IO connection + event handling
│   │   │   ├── chat-api.ts         #     ChatAPI class
│   │   │   ├── chat-atoms.ts       #     Recoil atoms
│   │   │   ├── ChatProvider.tsx    #     RecoilRoot + ChatContext
│   │   │   ├── embed.tsx           #     Embeddable widget mount/unmount
│   │   │   └── hooks/              #     useChatSession, useChatMessages, …
│   │   ├── types/
│   │   │   ├── runtime.ts          #     RuntimeState, ProcessStateEvent (227 lines)
│   │   │   └── chat.ts             #     IAction, IStep, IAsk, IMessage
│   │   ├── styles/                 #     SCSS: design system tokens
│   │   ├── pages/                  #     Vike page routes
│   │   └── widget/                 #     Web Component embed
│   └── vite.config.ts              #   Vite config (proxy, chunks, embed)
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                     TESTS & CI                              ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── tests/
│   ├── unit/                       #   40 unit test files
│   │   ├── test_smoke.py           #     Module import + singleton tests
│   │   ├── test_agents.py          #     Agent persona tests
│   │   ├── test_widget_rendering.py#     All widget HTML rendering
│   │   └── ...
│   └── integration/                #   16 integration test files
│       ├── test_gateway.py         #     V2 REST API tests
│       ├── test_session_lifecycle.py#    Session save/restore
│       └── ...
│
├── .github/workflows/ci.yml       # GitHub Actions (Python 3.11/3.12)
├── .gitlab-ci.yml                  # GitLab CI config
└── docs/                           # Architecture & operations docs
    ├── agent-pipeline-architecture.ru.md
    ├── production-operations-baseline.ru.md
    ├── routing-thinking-acceptance.ru.md
    └── ui-regression-checklist.ru.md
```

## Layer Responsibilities

| Layer | Package | Role |
|---|---|---|
| **Runtime** | `runtime/` | Session, state, contracts, guards, events, observability — single source of truth |
| **Application** | `chat/` | Command routing, intent resolution, billing, message bus — thin dispatch layer |
| **Workflows** | `workflows/` | Multi-step orchestration (dashboard, analysis, trade plan, rebalance, compare) |
| **Activities** | `activities/` | Atomic data operations (fetch, transform, store) |
| **Domain** | `agents/`, `models/`, `widgets/`, `mcp_bus/` | Business logic, data models, UI rendering, data aggregation |
| **Infra** | `llm/`, `credits/`, `execution/`, `integrations/` | External services, LLM providers, financial layer |
| **SDK** | `trading_chat/` | Embeddable library with public client + types |
| **Frontend** | `frontend-vike/` | React 18 + TypeScript + Socket.IO + Recoil |

## Observability

All handlers and workflows emit structured traces via `handler_span` / `workflow_span`:

```
request_id → handler_span("trade_plan", asset, params)
  ├── trace_id, sid, asset_symbol, request_kind
  ├── entry log + exit log with elapsed_ms
  └── HandlerContext available inside span
```

Coverage: **44 handler_span** usages across 7 services, **16 workflow_span** across 5 workflows.

## Core Flow

```
User Input → Intent Router → Command Router → Service → Workflow → Activities → Widget
                                                  │
                                         handler_span (observability)
                                                  │
                                            MCP Orchestrator → Market Data / LLM / Mock
```

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Backend | FastAPI + python-socketio (ASGI) |
| Frontend | React 18 + TypeScript 5 + Recoil + Socket.IO + SCSS |
| Design System | RateXAI v1.0 (Work Sans, `#901dea` accent, dark terminal) |
| LLM | Claude (production) / Qwen (free) / Demo (offline) |
| Data Models | Pydantic 2.0+ |
| Linting | Ruff |
| Testing | pytest + pytest-asyncio (56 test files, 66% coverage min) |
| CI/CD | GitHub Actions (Python 3.11 + 3.12 matrix) |
| Container | Docker multi-stage (python:3.11-slim, non-root) |
| Deploy | Railway (backend) + Vercel (frontend) |

## Quick Start

```bash
# Install with dev dependencies
make dev           # or: pip install -e ".[dev]"

# Configure environment
cp .env.example .env
# Edit .env with your API keys

# Run quality checks
make check         # lint + tests

# Run the application
make run           # backend at http://localhost:8000

# Run frontend (separate terminal)
make frontend-dev  # frontend at http://localhost:5175

# Or both together
make dev-all
```

## Chat Commands

| Command | Aliases | Cost | Description |
|---|---|---|---|
| `dashboard` | `dash`, `widgets` | Free | Auto-widget dashboard for selected token |
| `analyze` | `analysis`, `snapshot` | 5 cr | Full context snapshot |
| `plan` | `trade`, `setup` | 5 cr | AI trade plan with setup card |
| `status` | `position`, `positions` | Free | Active position statuses |
| `orders` | `order status` | Free | Active orders with fill status |
| `ideas` | `trade ideas` | 1 cr | AI-generated trade ideas |
| `compare` | `vs` | 2 cr | Side-by-side asset comparison |
| `market mood` | `sentiment` | 2 cr | Market sentiment analysis |
| `whale` | `whale tracker` | 2 cr | Whale activity monitoring |
| `daily alpha` | `alpha`, `brief` | 5 cr | Daily alpha briefing + setup |
| `token safety` | `safety` | 2 cr | On-chain token safety check |
| `risk` | `risk warning` | Free | Position risk warnings |
| `audit` | `trace`, `decision` | Free | Agent decision audit trace |
| `settings` | `profile`, `config` | Free | Profile summary |
| `credits` | `balance` | Free | Credit balance |
| `help` | `commands` | Free | Command catalog |
| `model` | `llm`, `provider` | Free | Current LLM info |
| `feed` | `global feed` | Free | Live events feed |
| `reset profile` | `re-onboard` | Free | Re-run onboarding |

## Agent Personas

| Persona | Horizon | Timeframes | Style |
|---|---|---|---|
| **Scalper** | 2h–24h | 1m, 5m, 15m | Tight stops (1 ATR) |
| **Day Trader** | 1–7 days | 15m, 1h, 4h | Intraday structure |
| **Swing** | 1–4 weeks | 4h, 1d, 1w | Trend following |
| **Researcher** | Analysis-only | 1d, 1w, 1M | Deep research |
| **Institutional** | 3–12 months | 1d, 1w, 1M | Macro thesis |

## Widget System

30 HTML widget types rendered via RX design system. Key categories:

- **Dashboard**: QUICK_STATS, FLOW_PRESSURE, MARKET_MOOD, LEVELS, INDICATORS, WHALE_TRACKER
- **Analysis**: TOKEN_ONCHAIN, NARRATIVE_PULSE, PORTFOLIO_ANALYSIS, BTC_ANALYSIS, COMPARE, NEWS_EVENT
- **Trade**: SETUP_CARD, CONFIRM, TRADE_RECEIPT, POSITION_STATUS, ORDERS_STATUS, RISK_WARNING, DECISION_TRACE, IDEA_CARD

## Environment Variables

| Variable | Description | Default |
|---|---|---|
| `LLM_PROVIDER` | Provider: `auto`/`claude`/`qwen`/`demo` | `auto` |
| `ANTHROPIC_API_KEY` | Claude API key | — |
| `QWEN_BASE_URL` | Qwen endpoint | `http://localhost:11434/v1` |
| `LOG_LEVEL` | Logging level | `INFO` |
| `LOG_FORMAT` | `text` or `json` | `text` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated origins | `localhost:5175,3000,8000` |
| `REDIS_URL` | Redis for session persistence | — (in-memory) |
| `DATABASE_URL` | PostgreSQL for profiles | — (in-memory) |

All services have stub/demo implementations — the app runs fully without external services.

## Docker

```bash
docker build -t ratexai-chat .
docker run -p 8000:8000 --env-file .env ratexai-chat
```

## Development

```bash
make lint      # Ruff linter
make fix       # Auto-fix lint violations
make test      # pytest (unit + integration)
make check     # lint + tests (CI gate)
```
