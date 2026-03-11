# Architecture Overview

> RateXAI Trading Chat — v0.5.0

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
        │   │   └── compare             ├── trade_setup      │    │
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

## Data Flow: User Message → Widget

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
  Socket.IO → Frontend WidgetRenderer.tsx → User sees Setup Card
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
│   ├── ChatProvider.tsx           RecoilRoot + ChatContext wrapper
│   ├── hooks/
│   │   ├── useChatSession.ts     Connection lifecycle
│   │   ├── useChatMessages.ts    Message list + history
│   │   ├── useChatInteract.ts    Send message, handle actions
│   │   └── useChatData.ts        Widget data access
│   └── embed.tsx                 Web Component mount/unmount
│
├── hooks/                        ← Application Hooks
│   ├── useRuntimeState.ts        Backend state → typed RuntimeState
│   ├── useBillingState.ts        Credits & billing events
│   ├── useRequestTraces.ts       Request progress tracking
│   ├── useSettingsState.ts       Profile settings
│   ├── useCoinCache.ts           Per-coin localStorage cache
│   └── useWidgetAction.ts        Widget button handler
│
├── components/                   ← UI Components (17)
│   ├── ChatView.tsx              Main chat: messages + input + widgets
│   ├── Sidebar.tsx               Navigation drawer
│   ├── TokenTabs.tsx             Multi-coin tab bar (ETH, BTC, SOL…)
│   ├── MessageBubble.tsx         Message rendering + markdown
│   ├── WidgetRenderer.tsx        HTML widget injection (dangerouslySetInnerHTML)
│   ├── RequestTraceCard.tsx      Live request progress
│   ├── ExecutionRail.tsx         Execution status rail
│   ├── SetupTracker.tsx          Setup lifecycle tracker
│   ├── BillingPanel.tsx          Credits display
│   ├── PipelineSummary.tsx       Pipeline run summary
│   ├── ConnectionStatus.tsx      WebSocket status indicator
│   ├── HotCommands.tsx           Command palette
│   ├── ChatInput.tsx             Message input + submit
│   ├── WelcomeScreen.tsx         First-load welcome
│   ├── SettingsPanel.tsx         Profile settings
│   ├── ErrorBoundary.tsx         React error boundary
│   └── MenuIcon.tsx              Sidebar toggle
│
├── types/                        ← TypeScript Contracts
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
 chat/               35    Routing, dispatch, services, actions     Application
 workflows/           5    Multi-step orchestration                 Orchestration
 activities/          7    Atomic fetch/transform/store ops         Orchestration
 agents/             13    AI personas, planner, orchestrator       Domain
 models/              6    Pydantic data models                     Domain
 widgets/            36    Contracts, builders, 30 HTML renderers   Domain
 mcp_bus/             8    Market data aggregation                  Domain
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
 TOTAL              144    Python source files (excl. tests)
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
| `ProcessStateEvent` | `frontend-vike/src/types/runtime.ts` | Request progress tracking |
