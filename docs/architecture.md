# Architecture Overview

> RateXAI Trading Chat — v0.6.0

## System Layers

```
                    ┌─────────────────────────────────┐
                    │           USER / BROWSER         │
                    └───────────────┬─────────────────┘
                                    │ WebSocket (Socket.IO)
                    ┌───────────────▼─────────────────┐
                    │          FRONTEND                │
                    │     React + TypeScript + Recoil  │
                    │     frontend-vike/src/           │
                    └───────────────┬─────────────────┘
                                    │ events / commands
        ┌───────────────────────────▼───────────────────────────┐
        │                      BACKEND (Python)                  │
        │                                                        │
        │   ┌──────────────────────────────────────────────┐    │
        │   │              APPLICATION LAYER                │    │
        │   │                                               │    │
        │   │   app.py ──► chat/command_router              │    │
        │   │                    │                          │    │
        │   │              intent_router                    │    │
        │   │                    │                          │    │
        │   │   ┌────────────────▼────────────────────┐    │    │
        │   │   │         chat/services/*              │    │    │
        │   │   │   dashboard │ analysis │ trade       │    │    │
        │   │   │   market    │ portfolio│ orders      │    │    │
        │   │   │   summary                            │    │    │
        │   │   └────────────────┬────────────────────┘    │    │
        │   │                    │                          │    │
        │   │   message_bus  billing  actions/*  setup_mgr  │    │
        │   │   process_step  source_tracker  outcome_builder│   │
        │   │   request_record  request_lifecycle           │    │
        │   └────────────────────┼──────────────────────────┘    │
        │                        │                                │
        │   ┌────────────────────▼──────────────────────────┐    │
        │   │            ORCHESTRATION LAYER                 │    │
        │   │                                                │    │
        │   │   workflows/              activities/          │    │
        │   │   ├── dashboard           ├── market_data      │    │
        │   │   ├── analysis            ├── whale_data       │    │
        │   │   ├── trade_plan          ├── risk_data        │    │
        │   │   ├── rebalance           ├── llm_summary      │    │
        │   │   └── compare             ├── process_flow     │    │
        │   │                           ├── trade_setup      │    │
        │   │                           ├── session_updates  │    │
        │   │                           └── widget_assembly  │    │
        │   └────────────────────┬──────────────────────────┘    │
        │                        │                                │
        │   ┌────────────────────▼──────────────────────────┐    │
        │   │               RUNTIME LAYER                    │    │
        │   │          (single source of truth)              │    │
        │   │                                                │    │
        │   │   session/         requests/       events/     │    │
        │   │   ├── adapter      ├── context     ├── store   │    │
        │   │   ├── state        │   (handler_   ├── read_   │    │
        │   │   ├── models       │    span,      │   models  │    │
        │   │   └── bindings     │    workflow_   └── gateway │    │
        │   │                    │    span)                   │    │
        │   │   contracts.py   guards.py   types.py          │    │
        │   └────────────────────┬──────────────────────────┘    │
        │                        │                                │
        │   ┌────────────────────▼──────────────────────────┐    │
        │   │               DOMAIN LAYER                     │    │
        │   │                                                │    │
        │   │   agents/     models/     widgets/   mcp_bus/  │    │
        │   │   5 personas  Pydantic    30 HTML    8 data    │    │
        │   │   planner     6 models    renderers  providers │    │
        │   │   orchestrator            contracts             │    │
        │   │                           builders              │    │
        │   └────────────────────┬──────────────────────────┘    │
        │                        │                                │
        │   ┌────────────────────▼──────────────────────────┐    │
        │   │          INFRASTRUCTURE LAYER                  │    │
        │   │                                                │    │
        │   │   llm/          credits/      execution/       │    │
        │   │   Claude/Qwen   CreditMgr    FinancialLayer    │    │
        │   │   Demo mode     Tiers        Orders API        │    │
        │   │                                                │    │
        │   │   integrations/   context/    onboarding/      │    │
        │   │   Graphiti/MCP    Snapshot    5-screen flow     │    │
        │   │   KB/RLM          Providers   Auto-config      │    │
        │   └────────────────────────────────────────────────┘    │
        │                                                        │
        └────────────────────────────────────────────────────────┘

                    ┌─────────────────────────────────┐
                    │           SDK / LIBRARY          │
                    │         trading_chat/            │
                    │   TradingChatClient + types      │
                    │   (embeddable, pip-installable)  │
                    └─────────────────────────────────┘
```

---

## Key Process Flows

### 1. Request Lifecycle (left → right)

Every user request follows the same pipeline — from input to widgets to completion:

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

### 2. Process Flow State Machine (top → bottom)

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

### 3. Frontend Rendering Pipeline (bottom → top)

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

### 4. Message Bus: Backend → Frontend Transport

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

### 5. Billing Flow (left → right → back)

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

### 6. Widget Card Rendering (left → right)

```
 Data Source         Build Model        Render HTML          Emit to Frontend
 ──────────►       ──────────►        ──────────►          ──────────►
│            │    │             │     │              │     │              │
│ MCP fetch  │    │ Pydantic    │     │ widgets/html/│     │ send_widget  │
│ agent call │───►│ validate    │────►│ *_card.py    │────►│ (html, type, │
│ session    │    │ WidgetModel │     │              │     │  asset)      │
│ state      │    │             │     │ WidgetCard() │     │              │
│            │    │ CardHeader  │     │ + CardHeader │     │ bus.emit     │
│            │    │ + sections  │     │ + sections   │     │ ("element")  │
│            │    │ + actions   │     │ + CSS tokens │     │              │
 ────────────      ─────────────       ──────────────       ──────────────
                                                                  │
                                                                  ▼
                                                           Frontend
                                                          ──────────►
                                                         │              │
                                                         │ WidgetRender │
                                                         │ dangerously  │
                                                         │ SetInnerHTML │
                                                         │ + action     │
                                                         │   dispatch   │
                                                          ──────────────
```

---

## Data Flow: User Message → Widget (detailed)

```
User: "plan ETH"
       │
       ▼
  app.py on_message()
       │
       ▼
  command_router.route_command()
       │ resolve_explicit_intent("plan eth") → "trade_plan"
       │ EXPLICIT_ROUTES["trade_plan"] → Route(billing="trade_plan", kind="trade_setup")
       │
       ▼
  run_billed(profile, "trade_plan", operation=...)
       │ credit check → deduct 5 credits
       │
       ▼
  handle_trade_plan(asset, profile, params)          ← chat/services/trade_service.py
       │ async with handler_span("trade_plan", asset, params):
       │     ctx.request_id, ctx.request_kind, ctx.trace_id
       │
       ▼
  run_trade_plan(asset, profile, request_id, kind)   ← workflows/trade_plan_workflow.py
       │ async with workflow_span("trade_plan", ...):
       │     agent = session.get("trade_agent")
       │     plan = await agent.generate_plan(snapshot, profile)
       │     await store_trade_setup(plan, asset.symbol)
       │
       ▼
  send_widget(html, "SETUP", asset.symbol)           ← chat/handlers/state_emitters.py
       │ bus.emit("element", {html, widget_type, asset})
       │
       ▼
  generate_and_send_summary(mcp, "SETUP", symbol)    ← activities/llm_summary.py
       │ LLM-powered summary of the trade plan
       │
       ▼
  Socket.IO → Frontend WidgetRenderer.tsx → User sees Setup Card + AI Summary
```

---

## Frontend Architecture

```
frontend-vike/src/
│
├── lib/                          ← Chat Client Infrastructure
│   ├── chat-client.ts            Socket.IO connection manager
│   ├── chat-api.ts               ChatAPI class (send, action, connect)
│   ├── chat-atoms.ts             Recoil atoms (messages, session, loading)
│   ├── chat-types.ts             IAction, IStep, IAsk, IMessage
│   ├── chat-helpers.ts           Message flattening + state extraction
│   ├── ChatProvider.tsx           RecoilRoot + ChatContext wrapper
│   ├── hooks/
│   │   ├── useChatSession.ts     Connection lifecycle
│   │   ├── useChatMessages.ts    Message list + history
│   │   ├── useChatInteract.ts    Send message, handle actions
│   │   └── useChatData.ts        Widget data access
│   └── embed.tsx                 Web Component mount/unmount
│
├── hooks/                        ← Application Hooks
│   ├── useProcessFlow.ts         V2 process step reducer (isTerminal filtering)
│   ├── useRequestRecords.ts      Completed request metadata
│   ├── useRuntimeState.ts        Backend state → typed RuntimeState
│   ├── useBillingState.ts        Credits & billing events
│   ├── useRequestTraces.ts       Request progress tracking
│   ├── useSettingsState.ts       Profile settings
│   ├── useCoinCache.ts           Per-coin localStorage cache
│   └── useWidgetAction.ts        Widget button handler
│
├── components/                   ← UI Components (17+)
│   ├── ChatView.tsx              Main chat: messages + input + widgets
│   ├── Sidebar.tsx               Navigation drawer
│   ├── TokenTabs.tsx             Multi-coin tab bar (ETH, BTC, SOL…)
│   ├── MessageBubble.tsx         Message rendering + markdown
│   ├── WidgetRenderer.tsx        HTML widget injection (dangerouslySetInnerHTML)
│   ├── ProcessFlowCard.tsx       V2 process flow (active/done/failed states)
│   ├── RequestRecordCard.tsx     Completed request history card
│   ├── ExecutionRail.tsx         Execution status rail
│   ├── SetupTracker.tsx          Setup lifecycle tracker
│   ├── BillingPanel.tsx          Credits display
│   ├── PipelineSummary.tsx       Pipeline run summary
│   ├── ConnectionStatus.tsx      WebSocket status indicator
│   ├── HotCommands.tsx           Command palette
│   ├── ChatInput.tsx             Message input + submit
│   ├── WelcomeScreen.tsx         First-load welcome + quick-start
│   ├── SettingsPanel.tsx         Profile settings
│   ├── ErrorBoundary.tsx         React error boundary
│   └── MenuIcon.tsx              Sidebar toggle
│
├── types/                        ← TypeScript Contracts
│   ├── process.ts                ProcessFlowState, ProcessStepPayload
│   ├── record.ts                 RequestRecordPayload, SourceRecord
│   ├── runtime.ts                RuntimeState, ProcessStateEvent, FlowStateEvent…
│   └── chat.ts                   Chat protocol types
│
├── styles/                       ← RateXAI Design System (SCSS)
│   ├── _colors.scss              Color tokens (#901dea accent)
│   ├── _vars.scss                Spacing, radius, z-index
│   ├── _text-size.scss           Typography scale
│   ├── _media-queries.scss       Breakpoints
│   └── _mixins.scss              Reusable mixins
│
└── pages/                        ← Vike Routes
    ├── chat/+Page.tsx            /chat route
    └── index/+Page.tsx           / route
```

---

## Backend Package Map

```
 PACKAGE           FILES   ROLE                                    LAYER
─────────────────────────────────────────────────────────────────────────
 runtime/            15    Session, state, contracts, events        Runtime
 chat/               37    Routing, dispatch, services, flags, queue Application
 workflows/           5    Multi-step orchestration                 Orchestration
 activities/          8    Atomic fetch/transform/store ops         Orchestration
 agents/             13    AI personas, planner, orchestrator       Domain
 models/              6    Pydantic data models                     Domain
 widgets/            39    Contracts, builders, 30 HTML, Jinja2     Domain
 mcp_bus/             9    Market data aggregation, HTTP pool       Domain
 llm/                 3    LLM providers (Claude/Qwen/Demo)        Infrastructure
 credits/             1    Credit economy                           Infrastructure
 execution/           1    Financial layer client                   Infrastructure
 integrations/        5    Graphiti, KB, MCP servers, RLM           Infrastructure
 context/             1    Snapshot builder                         Infrastructure
 onboarding/          2    5-screen onboarding flow                 Infrastructure
 templates/           1    Use case template registry               Infrastructure
 mock/                1    Demo data for all widgets                Infrastructure
 trading_chat/        4    SDK: client + config + types             SDK
─────────────────────────────────────────────────────────────────────────
 TOTAL              151    Python source files (excl. tests)

 New in v0.7.0:
   chat/feature_flags.py    — Feature flags (env + Redis layering)
   chat/task_queue.py        — Bounded async concurrency for LLM/execution
   mcp_bus/http_pool.py      — Shared httpx connection pool singleton
   widgets/templates/        — Jinja2 template engine for widget HTML
```

---

## Observability Model

```
  ┌─────────────────────────────────────────────────────────┐
  │                    HandlerContext                         │
  │                                                          │
  │  handler: "trade_plan"                                   │
  │  request_id: "req_abc123"                                │
  │  request_kind: "trade_setup"                             │
  │  asset_symbol: "ETH"                                     │
  │  trace_id: "tr_xyz789"                                   │
  │  sid: "socketio_session_id"                              │
  │                                                          │
  │  Available inside:                                       │
  │    handler_span()  → services (44 usages)                │
  │    workflow_span() → workflows (16 usages)               │
  │                                                          │
  │  Emits:                                                  │
  │    handler.enter / handler.exit  (with elapsed_ms)       │
  │    workflow.enter / workflow.exit (with elapsed_ms)       │
  └─────────────────────────────────────────────────────────┘

  JSON log line example:
  {
    "time": "2026-03-11T12:00:00Z",
    "level": "INFO",
    "logger": "chat.services.trade_service",
    "trace_id": "tr_xyz789",
    "event": "handler.enter",
    "handler": "trade_plan",
    "request_id": "req_abc123",
    "request_kind": "trade_setup",
    "asset": "ETH",
    "sid": "abc..."
  }
```

---

## Process UX V2

Every request generates a **ProcessFlow** with typed steps and provenance tracking:

```
process_flow(request_id, kind, asset) → FlowEmitter
  ├── step("snapshot") → complete("snapshot", widget_type="QUICK_STATS")
  ├── step("analyzing") → complete("analyzing", widget_type="MARKET_MOOD")
  ├── finish(summary, outcome) → emit request_record + cleanup
  └── SourceTracker records all data calls (provider, latency, tokens)
```

**Frontend rendering states:**

| State | Indicator | Component |
|---|---|---|
| `active` | `→` arrow + pulsing dot | `ProcessFlowCard` (ActiveFlowCard) |
| `done` | `✓` checkmarks + green dot | `ProcessFlowCard` (DoneFlowCard) |
| `failed` | Red dot + error label | `ProcessFlowCard` (FailedFlowCard) |
| `stopped` | Grey dot + stopped label | `ProcessFlowCard` (FailedFlowCard) |

**Terminal state detection:** The `isTerminal` flag in `process_step` events allows the frontend `useProcessFlow` reducer to immediately clear stale active flows when a request reaches `done`/`failed`/`stopped` status, preventing race conditions with late-arriving step events.

---

## Key Contracts

| Contract | Location | Purpose |
|---|---|---|
| `EventEnvelope` | `runtime/contracts.py` | Backend → Frontend state event |
| `CommandEnvelope` | `runtime/contracts.py` | Frontend → Backend user command |
| `RequestMeta` | `runtime/contracts.py` | `__request_id`, `__request_kind`, `__asset_symbol` |
| `HandlerContext` | `runtime/requests/context.py` | Observability context inside spans |
| `WidgetSpec` | `widgets/contracts/registry.py` | Widget type → model + validator mapping |
| `WidgetOutput` | `widgets/html/contract.py` | Rendered widget with metadata |
| `AgentResult` | `agents/contracts.py` | Normalized agent output |
| `PipelineRun` | `agents/contracts.py` | Complete orchestration result |
| `RuntimeState` | `frontend-vike/src/types/runtime.ts` | Frontend state model (TypeScript) |
| `ProcessFlowState` | `frontend-vike/src/types/process.ts` | Process step tracking (TypeScript) |
| `RequestRecordPayload` | `frontend-vike/src/types/record.ts` | Completed request metadata (TypeScript) |

---

## Command Surface

15 user-facing commands defined in `chat/help.py` (`COMMAND_CATALOG`):

| # | Command | Intent | Cost | Billing Key |
|---|---|---|---|---|
| 1 | Dashboard | `dashboard` | Free | `dashboard` |
| 2 | Analyze | `analyze` | 5 cr | `analyze` |
| 3 | Market Mood | `market_mood` | 1 cr | `sentiment` |
| 4 | Plan | `trade_plan` | 5 cr | `trade_plan` |
| 5 | Token Check | `token_safety` | 3 cr | `TOKEN_ONCHAIN` |
| 6 | Whales | `whale_tracker` | 2 cr | `WHALE_TRACKER` |
| 7 | Ideas | `ideas` | 1 cr | `ideas` |
| 8 | Orders | `orders` | Free | `orders` |
| 9 | Risk | `risk` | Free | `risk` |
| 10 | Daily Alpha | `daily_alpha` | 2 cr | `SETUP` |
| 11 | Compare | `compare` | 2 cr | `compare` |
| 12 | Feed | `feed` | Free | `feed` |
| 13 | Audit | `audit` | Free | `audit` |
| 14 | Status | `status` | Free | `status` |
| 15 | Snapshot | `snapshot` | 5 cr | `analyze` |

Commands are surfaced through: **help widget** (full catalog), **hot commands** (above input bar), **welcome screen** (6 quick-start suggestions), and **natural language fallback** (keyword matching in `handle_natural_language`).
