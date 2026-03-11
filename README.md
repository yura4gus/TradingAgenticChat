# RateXAI Trading Chat

AI-powered trading control plane built on FastAPI + Socket.IO. Provides agentic crypto trading analysis, trade plan generation, and execution through a conversational chat interface with rich HTML widget cards.

**Version:** 0.6.0

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                          FRONTEND (React + TypeScript)                    │
│  frontend-vike/src/                                                      │
│  ┌──────────────┐  ┌──────────────┐  ┌───────────┐  ┌────────────────┐ │
│  │  Components   │  │    Hooks     │  │    Lib    │  │     Types      │ │
│  │  ChatView     │  │ useProcessFlow│ │chat-client│  │ runtime.ts     │ │
│  │  ProcessFlow  │  │ useRuntime   │  │chat-atoms │  │ process.ts     │ │
│  │  RecordCard   │  │ useWidget    │  │chat-api   │  │ record.ts      │ │
│  │  WidgetRender │  │ useBilling   │  │chat-helpers│ │ chat.ts        │ │
│  │  17+ more     │  │ 10+ hooks   │  │           │  │                │ │
│  └──────┬────────┘  └─────────────┘  └─────┬─────┘  └────────────────┘ │
│         │              Socket.IO           │                             │
└─────────┼──────────────────────────────────┼─────────────────────────────┘
          │           WebSocket              │
┌─────────┼──────────────────────────────────┼─────────────────────────────┐
│         ▼       BACKEND (Python)           ▼                             │
│  ┌──────────────────────────────────────────────┐                        │
│  │             app.py (entry point)              │                        │
│  │       FastAPI + Socket.IO bootstrap           │                        │
│  └────────────────────┬─────────────────────────┘                        │
│                       │                                                   │
│  ┌────────────────────▼─────────────────────────────────────────────┐    │
│  │                     APPLICATION LAYER (chat/)                     │    │
│  │  command_router → intent_router → services/* → handlers           │    │
│  │  message_bus │ billing │ actions/* │ setup_manager │ help         │    │
│  │  process_step │ source_tracker │ outcome_builder │ request_record │    │
│  └────────┬─────────────────┬───────────────────┬───────────────────┘    │
│           │                 │                   │                         │
│  ┌────────▼──────┐  ┌──────▼────────┐  ┌───────▼──────────┐            │
│  │  WORKFLOWS    │  │  ACTIVITIES   │  │    RUNTIME        │            │
│  │  dashboard    │  │  market_data  │  │  session/state    │            │
│  │  analysis     │  │  whale_data   │  │  session/adapter  │            │
│  │  trade_plan   │  │  risk_data    │  │  session/models   │            │
│  │  rebalance    │  │  llm_summary  │  │  requests/context │            │
│  │  compare      │  │  process_flow │  │  events/store     │            │
│  └────────┬──────┘  │  trade_setup  │  │  contracts/guards │            │
│           │         └───────┬───────┘  └───────┬───────────┘            │
│           │                 │                   │                         │
│  ┌────────▼─────────────────▼───────────────────▼───────────────────┐   │
│  │                        DOMAIN LAYER                               │   │
│  │  agents/       │  models/      │  widgets/    │  mcp_bus/         │   │
│  │  5 personas    │  Pydantic     │  contracts   │  orchestrator     │   │
│  │  planner       │  user_profile │  builders    │  8 providers      │   │
│  │  orchestrator  │  trade_plan   │  30 HTML     │                   │   │
│  │                │  position     │  renderers   │                   │   │
│  └────────────────┴──────────────┴──────────────┴────────────────────┘   │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │                    INFRASTRUCTURE LAYER                           │    │
│  │  llm/          │ credits/     │ execution/     │ integrations/   │    │
│  │  Claude/Qwen   │ CreditMgr   │ FinancialLayer │ Graphiti/MCP    │    │
│  │  Demo fallback │ Tiers        │ Orders API     │ KB/RLM          │    │
│  └──────────────────────────────────────────────────────────────────┘    │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐    │
│  │                    SDK / LIBRARY                                  │    │
│  │  trading_chat/                                                    │    │
│  │  TradingChatClient │ TradingChatConfig │ Public types             │    │
│  └──────────────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Key Process Flows

### Request Lifecycle (left → right)

Every user request follows the same pipeline — from input to widgets to process history:

```
 User Input        Intent           Route            Handler           Workflow
 ──────────►    ──────────►     ──────────►      ──────────►       ──────────►
│            │  │            │  │            │   │             │   │             │
│  "plan ETH"│  │ intent_    │  │ command_   │   │ handler_    │   │ workflow_   │
│  (text or  │──│ router     │──│ router     │───│ span()      │───│ span()      │
│  hot action│  │ resolve()  │  │ Route table│   │ request_id  │   │ trace_id    │
│  or widget │  │            │  │ billing    │   │ kind, asset │   │ steps       │
│  callback) │  │ "trade_    │  │ run_billed │   │             │   │             │
│            │  │  plan"     │  │ 5 credits  │   │             │   │             │
 ────────────    ────────────    ────────────     ─────────────     ─────────────
                                                                         │
 ◄──────────────────────────────────────────────────────────────────────-┘
                                                                         │
     Process Flow              Activities              Widgets           │
    ──────────►             ──────────►            ──────────►           │
   │             │         │             │        │             │        │
   │ process_    │         │ MCP fetch   │        │ HTML render │        │
   │ flow()      │◄────────│ LLM summary │◄───────│ send_widget │◄───────
   │ step()      │         │ store setup │        │ WidgetCard  │
   │ complete()  │         │ build confirm│       │ to frontend │
   │ finish()    │         │             │        │             │
   │             │         │             │        │             │
    ─────────────           ─────────────          ─────────────
         │
         ▼
    Completion
   ──────────►
  │             │
  │ emit done   │    Frontend renders:
  │ request_    │    1. Widget cards
  │   record    │    2. AI summary message
  │ outcome     │    3. Process history block (steps / sources / duration / cost)
  │ lifecycle   │    4. Done state (green checkmark, no live indicator)
  │   complete  │
  │             │
   ─────────────
```

### Process Flow State Machine (top → bottom)

```
                    ┌──────────────────────┐
                    │   process_flow()     │
                    │   context manager    │
                    └──────────┬───────────┘
                               │ creates FlowEmitter + SourceTracker
                               ▼
                    ┌──────────────────────┐
                    │   flow.step("id")    │──► emit process_step(active)
                    │   begin active step  │    → frontend shows "→ Fetching data"
                    └──────────┬───────────┘
                               │ work happens (MCP fetch, LLM call, etc.)
                               ▼
                    ┌──────────────────────┐
                    │  flow.complete("id") │──► emit process_step(completed)
                    │  + widget_type       │    → frontend shows "✓ Data fetched"
                    └──────────┬───────────┘    → SourceTracker records call
                               │
                    ┌──────────▼───────────┐
                    │  flow.step("next")   │──► next active step
                    │  ... repeat ...      │
                    └──────────┬───────────┘
                               │
                    ┌──────────▼───────────┐
                    │    flow.finish()     │
                    │                      │──► 1. emit process_step(done, isTerminal=true)
                    │  summary + outcome   │    2. emit request_record (persist history)
                    │                      │    3. complete_request_lifecycle (cleanup)
                    └──────────────────────┘
                               │
              ┌────────────────┼──────────────────┐
              ▼                ▼                   ▼
     ProcessFlowCard    RequestRecordCard    Lifecycle cleanup
     (done state)       (steps, sources,    (active_request=None,
                        duration, cost,      compact state events)
                        outcome)
```

### Frontend Rendering Pipeline (bottom → top)

```
                    ┌──────────────────────────────────────────┐
                    │              USER SEES                     │
                    │                                            │
                    │  ┌─────────────────────────────────────┐  │
                    │  │         Widget Cards                 │  │
                    │  │  SETUP_CARD  CONFIRM  MARKET_MOOD   │  │
                    │  └─────────────────────────────────────┘  │
                    │  ┌─────────────────────────────────────┐  │
                    │  │         AI Summary                   │  │
                    │  │  "ETH bullish setup: long at $3,200" │  │
                    │  └─────────────────────────────────────┘  │
                    │  ┌─────────────────────────────────────┐  │
                    │  │      Process History Block           │  │
                    │  │  ✓ Snapshot loaded                   │  │
                    │  │  ✓ Trade plan generated              │  │
                    │  │  ✓ Setup card built                  │  │
                    │  │  3 steps · 2 sources · 1.2s · 5 cr  │  │
                    │  └─────────────────────────────────────┘  │
                    └────────────────────┬─────────────────────┘
                                         │ renders
                    ┌────────────────────▼─────────────────────┐
                    │           COMPONENT TREE                  │
                    │                                            │
                    │  ChatView                                  │
                    │   ├─ MessageBubble (widget or text)       │
                    │   │   └─ WidgetRenderer (HTML injection)  │
                    │   ├─ ProcessFlowCard (active or done)     │
                    │   │   └─ OR RequestRecordCard (completed) │
                    │   └─ Action buttons (if pending)          │
                    └────────────────────┬─────────────────────┘
                                         │ derives from
                    ┌────────────────────▼─────────────────────┐
                    │           STATE HOOKS                      │
                    │                                            │
                    │  useProcessFlow   → ProcessFlowState       │
                    │  useRequestRecords → RequestRecordPayload  │
                    │  useRuntimeState  → RuntimeState            │
                    │  useBillingState  → CreditsState            │
                    └────────────────────┬─────────────────────┘
                                         │ folds from
                    ┌────────────────────▼─────────────────────┐
                    │        STATE EVENT EXTRACTION              │
                    │                                            │
                    │  collectStateEvents()                      │
                    │    parse __RX_STATE__ prefixed messages    │
                    │    → process_step, request_record,         │
                    │      credits_state, setup_state, etc.      │
                    │                                            │
                    │  flattenMessages()                         │
                    │    → FlatMessage[] (text + widgetHtml)     │
                    └────────────────────┬─────────────────────┘
                                         │ receives from
                    ┌────────────────────▼─────────────────────┐
                    │         RECOIL ATOMS                       │
                    │                                            │
                    │  messagesState ← new_message events        │
                    │  elementState  ← element events             │
                    │  actionState   ← action events              │
                    │  loadingState  ← task_start/task_end        │
                    └────────────────────┬─────────────────────┘
                                         │ populated by
                    ┌────────────────────▼─────────────────────┐
                    │       SOCKET.IO (WebSocket)                │
                    │                                            │
                    │  Backend emits:                             │
                    │  • new_message  (text, widgets, state)     │
                    │  • element      (HTML widget cards)         │
                    │  • action       (ask_action buttons)        │
                    │  • task_start / task_end                    │
                    └──────────────────────────────────────────┘
```

### Message Bus: Backend → Frontend Transport

```
 Handler / Workflow code                   MessageBus                    Frontend
 ─────────────────────                     ──────────                    ────────
                                                │
 bus.send_message("text")          ──►     emit("new_message")    ──►  MessageBubble (text)
                                                │
 bus.send_widget(html, type, asset)──►     emit("element")        ──►  WidgetRenderer (HTML)
                                                │
 bus.send_state(payload)           ──►     emit("new_message")    ──►  __RX_STATE__:JSON
                                           (prefixed output)            → collectStateEvents()
                                                │                       → useProcessFlow
                                                │                       → useRuntimeState
                                                │
 bus.ask_action("prompt", actions) ──►     emit("action")         ──►  Action buttons
                                                │
 emit_process_step_event(flow)     ──►     send_state({           ──►  ProcessFlowCard
                                           event:"process_step",        (live step indicator)
                                           requestId, steps,
                                           overallStatus, ...})
                                                │
 emit_request_record(flow, tracker)──►     send_state({           ──►  RequestRecordCard
                                           event:"request_record",      (completion summary)
                                           steps, sources,
                                           cost, outcome, ...})
```

### Billing Flow (left → right → back)

```
 User command        Can afford?          Run handler         Charge credits
 ──────────►       ──────────►          ──────────►         ──────────►
│            │    │             │       │             │     │             │
│ "plan ETH" │    │ensure_can_  │       │ operation() │     │charge_task()│
│            │───►│run(profile, │──yes──│             │────►│             │
│ route:     │    │ "trade_plan"│       │ handler runs│     │ deduct 5 cr │
│ is_free=   │    │)            │       │ widgets sent│     │ update_     │
│ False      │    │             │       │             │     │   profile   │
│            │    │ check       │       │             │     │ emit credits│
│            │    │ deposit +   │       │             │     │ write ledger│
│            │    │ credits     │       │             │     │             │
 ────────────      ─────────────         ─────────────       ─────────────
                        │ no
                        ▼
                 bus.send_message(
                   "Insufficient credits")
```

---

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
│   ├── billing.py                  #   Billing events, credit deduction, idempotency
│   ├── setup_manager.py            #   Trade setup lifecycle state machine
│   ├── action_registry.py          #   Action dispatch registry
│   ├── help.py                     #   COMMAND_CATALOG — single source of truth for commands
│   ├── process_step.py             #   ProcessStep/ProcessFlow — runtime step tracking
│   ├── source_tracker.py           #   SourceTracker — per-request data provenance
│   ├── outcome_builder.py          #   Deterministic outcome summaries (no LLM)
│   ├── request_record.py           #   RequestRecord — completion metadata
│   ├── request_lifecycle.py        #   Request state machine (accepted → done/failed)
│   ├── feature_flags.py            #   Feature flags (env vars + Redis layering)
│   ├── task_queue.py               #   Async task queue (bounded concurrency for LLM/exec)
│   ├── process_vocabulary.py       #   Human-readable step labels
│   ├── actions/                    #   Action handlers (navigation, setup, position, trace)
│   ├── handlers/
│   │   ├── state_emitters.py       #   emit_process_step, emit_request_record, send_widget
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
│   ├── dashboard_workflow.py       #   Progressive dashboard widget streaming (8 steps)
│   ├── analysis_workflow.py        #   Snapshot building + quick research
│   ├── trade_plan_workflow.py      #   Trade plan with agent + setup storage
│   ├── rebalance_workflow.py       #   Portfolio rebalance suggestions
│   └── compare_workflow.py         #   Side-by-side asset comparison
│
├── activities/                     # Atomic operations (fetch, transform, store)
│   ├── process_flow.py             #   FlowEmitter context manager (process UX V2)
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
│   ├── html/                       #   30 HTML renderers (RX design system)
│   │   ├── base.py                 #     Base card structure (CardHeader, WidgetCard)
│   │   ├── actions.py              #     WidgetAction button system (5 action types)
│   │   ├── tokens.py               #     Design tokens (colors, fonts)
│   │   ├── styles.py               #     Shared CSS generation
│   │   └── *.py                    #     market_mood, setup_card, snapshot, …
│   └── templates/                  #   Jinja2 template engine (replacing f-string HTML)
│       ├── __init__.py             #     Template env, filters (format_usd, format_pct)
│       ├── widget_card.html.j2     #     Base widget card layout
│       └── quick_stats.html.j2     #     Quick stats widget (migration example)
│
├── mcp_bus/                        # MCP Context Bus — market data aggregation
│   ├── orchestrator.py             #   MCPOrchestrator (unified data API)
│   ├── http_pool.py                #   Shared httpx connection pool singleton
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
│   └── research.py                 #   LLM research helpers + widget schemas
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
│   └── registry.py                 #   25 templates, NL trigger matching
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
│   │   ├── components/             #   17+ React components
│   │   │   ├── ChatView.tsx        #     Main chat UI orchestrator
│   │   │   ├── MessageBubble.tsx   #     Message rendering (text/widget)
│   │   │   ├── WidgetRenderer.tsx  #     HTML widget injection + action dispatch
│   │   │   ├── ProcessFlowCard.tsx #     V2 process flow (active/done/failed)
│   │   │   ├── RequestRecordCard.tsx#    Completed request history card
│   │   │   ├── WelcomeScreen.tsx   #     Quick-start suggestions
│   │   │   ├── HotCommands.tsx     #     Command bar above input
│   │   │   ├── TokenTabs.tsx       #     Multi-coin tab switcher
│   │   │   └── ...                 #     Sidebar, Settings, Billing, etc.
│   │   ├── hooks/                  #   10+ custom hooks
│   │   │   ├── useProcessFlow.ts   #     V2 process step reducer
│   │   │   ├── useRequestRecords.ts#     Completed request metadata
│   │   │   ├── useRuntimeState.ts  #     Unified backend state derivation
│   │   │   ├── useWidgetAction.ts  #     Widget button click handler
│   │   │   ├── useBillingState.ts  #     Credits & billing events
│   │   │   └── ...
│   │   ├── lib/                    #   Chat client infrastructure
│   │   │   ├── chat-client.ts      #     Socket.IO connection + event handling
│   │   │   ├── chat-api.ts         #     ChatAPI class
│   │   │   ├── chat-atoms.ts       #     Recoil atoms
│   │   │   ├── chat-helpers.ts     #     Message flattening + state extraction
│   │   │   └── hooks/              #     useChatSession, useChatMessages, …
│   │   ├── types/
│   │   │   ├── process.ts          #     ProcessFlowState, ProcessStepPayload
│   │   │   ├── record.ts           #     RequestRecordPayload, SourceRecord
│   │   │   ├── runtime.ts          #     RuntimeState, all state event types
│   │   │   └── chat.ts             #     IAction, IStep, IAsk, FlatMessage
│   │   ├── styles/                 #     SCSS: RateXAI design system tokens
│   │   └── pages/                  #     Vike page routes
│   └── vite.config.ts              #   Vite config (proxy, chunks, embed)
│
│   ╔══════════════════════════════════════════════════════════════╗
│   ║                     TESTS & CI                              ║
│   ╚══════════════════════════════════════════════════════════════╝
│
├── tests/
│   ├── unit/                       #   40+ unit test files
│   ├── integration/                #   16+ integration test files
│   └── load/                       #   Load testing (Locust + k6 config)
│
├── .github/workflows/ci.yml       # GitHub Actions (Python 3.11/3.12)
├── .gitlab-ci.yml                 # GitLab CI: lint, test, mypy, codecov, deploy, widget
└── docs/                           # Architecture, runbooks, development guides
```

## Layer Responsibilities

| Layer | Package | Role |
|---|---|---|
| **Runtime** | `runtime/` | Session, state, contracts, guards, events, observability — single source of truth |
| **Application** | `chat/` | Command routing, intent resolution, billing, message bus, process tracking — thin dispatch layer |
| **Workflows** | `workflows/` | Multi-step orchestration (dashboard, analysis, trade plan, rebalance, compare) |
| **Activities** | `activities/` | Atomic operations (fetch data, generate summary, process flow, store setup) |
| **Domain** | `agents/`, `models/`, `widgets/`, `mcp_bus/` | Business logic, data models, UI rendering, data aggregation |
| **Infra** | `llm/`, `credits/`, `execution/`, `integrations/` | External services, LLM providers, financial layer |
| **SDK** | `trading_chat/` | Embeddable library with public client + types |
| **Frontend** | `frontend-vike/` | React 18 + TypeScript + Socket.IO + Recoil |

---

## Chat Commands

| Command | Cost | Description |
|---|---|---|
| `dashboard` | Free | Auto-widget overview for selected token |
| `analyze` | 5 cr | Technical analysis with key levels and scenarios |
| `market mood` | 1 cr | Sentiment and momentum pulse |
| `plan` | 5 cr | AI trade plan with entry/SL/TP |
| `show whales` | 2 cr | Whale flows and notable transactions |
| `ideas` | 1 cr | AI-generated trade ideas |
| `orders` | Free | Active orders with fill status |
| `risk` | Free | Risk warnings and exposure checks |
| `today's alpha` | 2 cr | Curated trade setups for today |
| `compare` | 2 cr | Side-by-side asset comparison |
| `feed` | Free | Global market and on-chain events |
| `audit` | Free | Decision trace and reasoning factors |
| `status` | Free | Open positions and position state |
| `snapshot` | 5 cr | Raw full context snapshot |
| `is TOKEN safe` | 3 cr | On-chain safety deep dive |
| `help` | Free | Command catalog |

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

## Observability

All handlers and workflows emit structured traces via `handler_span` / `workflow_span`:

```
request_id → handler_span("trade_plan", asset, params)
  ├── trace_id, sid, asset_symbol, request_kind
  ├── entry log + exit log with elapsed_ms
  └── HandlerContext available inside span
```

Coverage: **44 handler_span** usages across 7 services, **16 workflow_span** across 5 workflows.

## Process UX V2

Every request generates a **ProcessFlow** with typed steps:

```
process_flow(request_id, kind, asset) → FlowEmitter
  ├── step("snapshot") → complete("snapshot", widget_type="QUICK_STATS")
  ├── step("analyzing") → complete("analyzing", widget_type="MARKET_MOOD")
  ├── finish(summary, outcome) → emit request_record + cleanup
  └── SourceTracker records all data calls (provider, latency, tokens)
```

Frontend renders:
- **Active**: live step indicator with `→` arrow and `✓` completed steps
- **Done**: collapsed history with steps / sources / duration / cost
- **RequestRecordCard**: expandable completion card with full audit trail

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
| `FF_*` | Feature flags (e.g. `FF_LIVE_EXECUTION=true`) | See `chat/feature_flags.py` |
| `TASK_QUEUE_LLM_CONCURRENCY` | Max concurrent LLM calls | `3` |
| `TASK_QUEUE_EXEC_CONCURRENCY` | Max concurrent trade executions | `2` |

All services have stub/demo implementations — the app runs fully without external services.

## Tech Stack

| Component | Technology |
|---|---|
| Runtime | Python 3.11+ |
| Backend | FastAPI + python-socketio (ASGI) |
| Frontend | React 18 + TypeScript 5 + Recoil + Socket.IO + SCSS |
| Design System | RateXAI v1.0 (Work Sans, `#901dea` accent, dark terminal) |
| LLM | Claude (production) / Qwen (free) / Demo (offline) |
| Data Models | Pydantic 2.0+ |
| Templates | Jinja2 (widget HTML rendering, replacing f-strings) |
| Linting | Ruff + mypy (gradual type checking) |
| Testing | pytest + pytest-asyncio (57 test files, 66% coverage min) |
| Load Testing | Locust (HTTP + action endpoints) |
| CI/CD | GitLab CI (lint, test, mypy, codecov, deploy staging/prod, widget) |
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

# Type checking
pip install mypy types-redis
mypy --config-file pyproject.toml chat/ agents/ models/

# Load testing
pip install locust
locust -f tests/load/locustfile.py --host http://localhost:8000
```
