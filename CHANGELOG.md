# Changelog

All notable changes to TradingAgenticChat are documented in this file.

## [0.7.0] — 2026-03-11

### Infrastructure (Technical Debt Phase 4)

- **httpx connection pool** — `mcp_bus/http_pool.py`: shared `AsyncClient` singleton replaces per-request client creation in `market_data.py` and `price_fetcher.py`; eliminates TCP connection churn, closed on app shutdown
- **Jinja2 template engine** — `widgets/templates/`: auto-escaped Jinja2 environment with `format_usd`, `format_pct`, `signal_color` filters; base `widget_card.html.j2` layout; `quick_stats.html.j2` as migration example
- **Feature flags** — `chat/feature_flags.py`: env var (`FF_*`) + Redis layered resolution; sync/async API; 7 predefined flags
- **Task queue** — `chat/task_queue.py`: in-process async bounded concurrency for LLM (3 slots), execution (2 slots); stats tracking
- **mypy type checking** — `pyproject.toml` config + GitLab CI job
- **Codecov integration** — GitLab CI job with coverage XML artifact
- **Load testing** — `tests/load/locustfile.py` with Locust
- **Operational runbooks** — `docs/RUNBOOKS.md`: 8 sections (deployment, monitoring, Redis, feature flags, troubleshooting)

### Dependencies

- Added `Jinja2>=3.1.0,<4.0.0` to core dependencies

### Tests

- 25 new tests for Phase 4 modules; 842 total, 66.78% coverage

### Documentation

- Updated README, CHANGELOG, architecture, development guide, API reference, technical debt audit

---

## [0.6.0] — 2026-03-11

### UX Polish

- **AI Summaries** — added `generate_and_send_summary()` calls to all major handlers (trade plan, analysis, status, global feed, pre-trade, level monitoring) for post-run LLM-powered summaries
- **Widget source footers disabled** — `CardMeta.to_html()` returns empty string; provenance info moved exclusively to process history / RequestRecordCard
- **Confidence removed from widget cards** — idea_card shows timeframe instead of confidence %, decision_trace shows decision badge instead of confidence %
- **Live marker race condition fixed** — `useProcessFlow` reducer now filters stale active flows using `isTerminal` flag from `process_step` events, preventing ghost active indicators
- **`isTerminal` flag** — `process_step.to_event_payload()` now includes `isTerminal: true` for done/failed/stopped states
- **Post-run structure** — every handler emits: widget cards → AI summary → process history block (steps/sources/duration/cost) → done state

### Command Surface

- **COMMAND_CATALOG reordered** — 8 primary commands first (Dashboard, Analyze, Market Mood, Plan, Whales, Ideas, Orders, Risk), then 6 secondary
- **Labels shortened** — "Show Whales" → "Whales", "Today's Alpha" → "Daily Alpha", "Is {token} Safe?" → "Token Check: {token}"
- **Hot commands trimmed** — removed `model` and `reset profile` from navigation hot actions (still accessible via help catalog and template routing)
- **WelcomeScreen updated** — 6 quick-start suggestions with shorter labels, added "Trade Ideas"

### Documentation

- **README.md rewritten (v0.6.0)** — 5 ASCII process flow diagrams (Request Lifecycle left→right, Process Flow State Machine top→bottom, Frontend Rendering Pipeline bottom→top, Message Bus Transport, Billing Flow), updated command table, full project structure
- **docs/architecture.md updated (v0.6.0)** — 6 process flow diagrams including Widget Card Rendering flow, updated package map, Process UX V2 section with terminal state detection, command surface table with all 15 commands

---

## [0.5.0] — 2026-03-11

### Architecture

- **Unified `runtime/` layer** — single source of truth for session, state, contracts, guards, events
  - `runtime/session/` — adapter, state, models, bindings (TypedSession with 40+ properties)
  - `runtime/requests/` — handler_span, workflow_span, HandlerContext observability
  - `runtime/events/` — EventStore, ReadModelStore, V2 REST gateway
  - `runtime/contracts.py` — EventEnvelope, CommandEnvelope, RequestMeta
  - `runtime/guards.py` — binding, terminal, idempotency invariants
- **`chat/` thinned to application layer** — pure dispatch, no runtime logic
  - `command_router.py` — declarative Route table (269 lines, down from 503)
  - `command_dispatchers.py` — extracted inline dispatchers (help, settings, credits)
  - `chat/services/` — 7 service files with all handler business logic
- **Workflow layer** — 5 workflow modules (dashboard, analysis, trade_plan, rebalance, compare)
- **Activity layer** — 7 activity modules (market_data, whale_data, risk_data, llm_summary, trade_setup, session_updates, widget_assembly)

### Observability

- **handler_span** — 44 usages across 7 services; structured entry/exit logging with trace_id, sid, request_id, elapsed_ms
- **workflow_span** — 16 usages across 5 workflows; same correlation context

### Cleanup

- Removed 52 duplicate root-level test files (identical copies of unit/integration tests)
- Removed 11 dead backward-compatible re-export shims (chat/ and trading_chat/)
- Removed 11 stale audit/planning documents (4 root + 7 docs/)
- Updated all test imports to use canonical `runtime.session.state`
- Cleaned 30 `__pycache__` directories, `.pytest_cache`, `egg-info`
- Added `runtime`, `workflows`, `activities` to pyproject.toml coverage + packages
- Net reduction: **~12,900 lines** across cleanup + migration

### Documentation

- README.md fully rewritten: layer architecture diagram, accurate project structure, current tech stack
- CHANGELOG.md updated with v0.5.0
- DEPLOY.md updated: removed stale references
- Created `docs/architecture.md` — backend/frontend/infra/SDK layer diagrams

---

## [0.4.0] — 2026-03-10

### Added
- **Custom chat client** (`frontend-vike/src/lib/chat-client.ts`) — replaces `@chainlit/react-client` with a self-contained implementation: Socket.IO connection, Recoil atoms, hooks (`useChatSession`, `useChatMessages`, `useChatInteract`, `useChatData`), `ChatAPI` class, TypeScript types (`IAction`, `IStep`, `IAsk`, etc.)
- **FastAPI + Socket.IO backend** (`app.py`) — replaces Chainlit with custom server: Socket.IO event handlers, REST endpoints, command routing
- **Socket.IO message bus** (`chat/message_bus.py`) — emits `new_message`, `element`, `action`, `task_start`/`task_end` events
- **Per-SID session adapter** (`chat/session_adapter.py`) — context-variable-based session storage
- **V2 REST API gateway** (`trading_chat/gateway.py`) — event-sourcing, idempotency, guards
- **Event contracts and store** (`trading_chat/contracts.py`, `trading_chat/event_store.py`)
- **Intent router** (`chat/intent_router.py`) — NLP-based explicit + contextual intent resolution
- **Session race-condition tests** — concurrent access testing
- **662 tests** at 66% coverage (up from 311)

### Removed
- **`@chainlit/react-client`** npm dependency — fully replaced by custom `chat-client.ts`
- **Chainlit Python dependency** — fully replaced by FastAPI + python-socketio
- **`.chainlit/` config directory** and `chainlit.md` — no longer needed
- All Chainlit-specific code, decorators, and imports

### Changed
- **Backend runtime** — Chainlit → FastAPI + python-socketio (ASGI via uvicorn)
- **Frontend chat client** — `@chainlit/react-client` → custom `chat-client.ts` using `socket.io-client` directly
- **`ChatProvider.tsx`** — `ChainlitAPI`/`ChainlitContext` → `ChatAPI`/`ChatContext`
- **`embed.tsx`** — updated to use `ChatAPI`/`ChatContext`
- **`vite.config.ts`** — chunk splitting updated for `socket.io-client` instead of `@chainlit/react-client`
- **`logging_config.py`** — replaced chainlit logger with socketio/engineio loggers
- **Startup command** — `chainlit run app.py` → `uvicorn app:sio_app`
- Version bumped to 0.4.0

### Documentation
- README.md fully rewritten: architecture diagram, tech stack, project structure updated for FastAPI + Socket.IO
- frontend-vike/README.md rewritten: chat-client.ts architecture, Socket.IO protocol docs
- DEPLOY.md updated: removed Chainlit references, updated env vars and startup commands
- CHANGELOG.md updated with 0.4.0

---

## [0.3.0] — 2026-03-09

### Added
- **RateXAI Design System v1.0** — unified visual tokens synced across TypeScript (`design-system.ts`), SCSS (`_colors.scss`, `_vars.scss`, `_text-size.scss`, `_media-queries.scss`, `_mixins.scss`), and Python (`widgets/html/tokens.py`)
- **Structured logging** — `logging_config.py` with JSON/text format, configurable via `LOG_LEVEL` and `LOG_FORMAT` env vars
- **GitHub Actions CI** — `.github/workflows/ci.yml` with Python 3.11/3.12 matrix, ruff lint + format check + pytest
- **Production Dockerfile** — multi-stage build with `python:3.11-slim`, non-root `ratexai` user, health check
- **Legacy onboarding SCSS** — 5 partial files integrated from production dashboard-master (`_onboarding-chat`, `_onboarding-steps`, `_onboarding-footer`, `_onboarding-status-protocol`, `_onboarding-transition`)
- **Per-coin compare data** — `compare_data()` uses dynamic peer selection per asset (BTC↔ETH, SOL→ETH, etc.)
- `make dev-all` — run backend + frontend together
- `make widget` — build @ratexai/chat-widget npm package
- `LOG_LEVEL` and `LOG_FORMAT` environment variables

### Changed
- **Font** — Inter → Work Sans (per production dashboard spec)
- **Accent color** — `#8f59f9` → `#901dea` (complement purple from design system v1.0)
- **Base background** — `#0d1117` → `#11161b`
- **Text color** — `#e6edf3` → `#ffffff`
- **Typography scale** — all sizes updated (xs=12, s=14, m=16, l=18, xl=22, xxl=24)
- **Breakpoints** — updated to 450/600/834/900/1040/1200/1440/1920
- **Border radius** — standardized hardcoded 6px/3px to `$radius` (8px) and 4px for small elements
- **`handle_compare()`** — now receives and passes `asset` parameter for correct per-coin data
- `.chainlit/config.toml` — merged with smart-onboarding config, updated colors to design system v1.0
- `widgets/html/tokens.py` — all CSS custom properties aligned with design system v1.0
- Version bumped to 0.3.0

### Fixed
- **Coin switching bug** — SOL tab no longer shows ETH data; all mock data is per-coin
- **Border-radius** — removed inconsistent 6px/3px values on buttons across chat, sidebar, widgets
- **E501 lint errors** — 12 remaining line-too-long violations fixed
- **E402 import order** — `setup_logging()` moved after all imports in app.py
- **Test `test_compare_data`** — updated assertion to match dynamic peer selection (ETH→BTC instead of hardcoded SOL)

### Documentation
- README.md updated: version 0.3.0, 311 tests, new tech stack entries, design system section, Docker section, CI section
- AUDIT_PRODUCTION_READINESS.md regenerated: score 52→73/100
- AUDIT_STRUCTURE_EFFICIENCY.md regenerated with current metrics
- CHANGELOG.md created

---

## [0.2.0] — 2026-03-02

### Added
- CSS → SCSS migration with RateXAI design tokens
- Chat decomposition: `app.py` monolith split into `chat/` package (`session_state.py`, `handlers.py`, `actions.py`)
- Makefile with dev commands (lint, test, check, fix, run, frontend)
- Per-coin sessions — positions, snapshots, trade plans stored per asset
- Widget deduplication fix (unique action names)
- WebSocket transport fix (polling → websocket)
- React 18 StrictMode compatibility
- Embeddable `@ratexai/chat-widget` Web Component
- Production readiness audit (52/100)
- Deployment configs: Dockerfile, Railway, deploy guide

### Changed
- Chainlit Actions API: `value` → `payload` dict, `description` → `tooltip`
- Token switching: `clear()` for full session reset
- LLM fallback: Claude → Qwen → Demo with graceful degradation

---

## [0.1.0] — 2026-02-27

### Added
- Initial project structure with Chainlit backend
- 5 agent personas (Scalper, Day Trader, Swing, Researcher, Institutional)
- 20+ HTML widget types (V7.0 card system)
- Multi-LLM provider system (Claude, Qwen, Demo)
- Credit economy with tiered access
- Smart onboarding (5-screen flow)
- Use case template system
- Mock scenario data for all widget types
- Library package (`trading_chat/`)
- Phase 4 integrations (Graphiti, KB, MCP, RLM)
- Context snapshot system with 5 data providers
- 232 tests
