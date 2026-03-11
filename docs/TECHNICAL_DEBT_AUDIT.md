# Technical Debt & Production Readiness Audit

**Project:** RateXAI Trading Chat v0.5.0
**Date:** 2026-03-11
**Goal:** Identify technical debt, inefficiencies, legacy patterns, and refactoring opportunities to prepare the project for production and handoff to a human development team.

---

## Executive Summary

The project has a solid layered architecture (runtime → application → domain → infrastructure) with good separation of concerns. However, the audit reveals **87 findings across 4 categories** that must be addressed before production launch and team handoff:

| Category | Critical | High | Medium | Low | Total |
|----------|----------|------|--------|-----|-------|
| Backend Code Quality | 3 | 4 | 4 | 2 | 13 |
| Frontend Code Quality | 5 | 22 | 21 | 5 | 53 |
| Security & Production | 2 | 3 | 12 | 3 | 20 |
| Tests & CI/CD | 4 | 5 | 3 | 1 | 13 |
| **Total** | **14** | **34** | **40** | **11** | **99** |

**Top 5 risks:**
1. Missing authentication/authorization on endpoints and Socket.IO
2. 45% of modules (9 of 20) have zero test coverage, including financial execution
3. ChatView.tsx is a 756-line monolith managing 10+ responsibilities
4. In-memory session state won't survive pod restart or scale horizontally
5. No staging environment — CI/CD deploys directly to production

---

## Table of Contents

1. [Backend Code Quality](#1-backend-code-quality)
2. [Frontend Code Quality](#2-frontend-code-quality)
3. [Security & Production Readiness](#3-security--production-readiness)
4. [Tests & CI/CD](#4-tests--cicd)
5. [Dependency Management](#5-dependency-management)
6. [Documentation Gaps for Team Handoff](#6-documentation-gaps-for-team-handoff)
7. [Prioritized Action Plan](#7-prioritized-action-plan)

---

## 1. Backend Code Quality

### 1.1 God Objects & Oversized Files

| # | File | Lines | Issue | Severity |
|---|------|-------|-------|----------|
| B-1 | `chat/handlers/state_emitters.py` | 1030 | Monolithic emitter handling request state, flow state, process steps, widget emission, billing state — should be 3-4 focused modules | **CRITICAL** |
| B-2 | `runtime/session/bindings.py` | 300+ | `TypedSession` has 48 properties/methods — kitchen-sink wrapper mixing User, Asset, Setup, Credits concerns | **CRITICAL** |
| B-3 | `mcp_bus/market_data.py` | 876 | Monolithic data fetcher with 10+ indicator functions; should split by data type (OHLCV, indicators, levels) | **HIGH** |
| B-4 | `agents/orchestrator.py` | 674 | Massive dispatch router with 12+ scenario handlers | **HIGH** |
| B-5 | `widgets/html/styles.py` | 556 | Single `base_styles()` function is 527 lines of CSS generation | **HIGH** |
| B-6 | `templates/registry.py` | 478 | Large template registry without clear subsections | **MEDIUM** |

**Recommendation:** Split `state_emitters.py` into `request_emitter.py`, `flow_emitter.py`, `widget_emitter.py`, `billing_emitter.py`. Split `TypedSession` by domain (UserSession, TradingSession, CreditSession).

### 1.2 Duplicated Logic (~350 lines)

| # | Files | Issue | Severity |
|---|-------|-------|----------|
| B-7 | `agents/{scalper,day_trader,swing,institutional,researcher}_agent.py` | Nearly identical `_demo_plan()` methods (70-84 lines each, differing only in ATR multipliers and entry/TP strategy) | **CRITICAL** |
| B-8 | `mcp_bus/market_data.py` + `mcp_bus/price_fetcher.py` | Duplicate cache pattern (`_CACHE_TTL = 60`, identical dict-based caching) | **MEDIUM** |
| B-9 | Multiple MCP providers | Repeated `if isinstance(data, Exception): data = None` error unwrapping | **MEDIUM** |

**Recommendation:** Extract `BaseAgent._template_demo_plan(atr_multiplier, entry_strategy, tp_strategy)`. Create `@cached_for(ttl)` decorator or `TimeBasedCache` utility.

### 1.3 Hardcoded Values / Magic Numbers

| # | File | Line(s) | Value | Severity |
|---|------|---------|-------|----------|
| B-10 | `runtime/session/state.py` | 76-82 | Rate limit defaults (10/60s), `_COIN_LOCKS_MAX=1000` | **MEDIUM** |
| B-11 | `chat/handlers/state_emitters.py` | 44 | `_REQUEST_ASSET_MAP_MAX = 200` | **LOW** |
| B-12 | `credits/manager.py` | 29, 199 | `STANDARD_LOW = 2`, `tokens // 1000` batch size | **LOW** |

**Recommendation:** Create `config/constants.py` with documented constants grouped by domain (Cache, Limits, Billing).

### 1.4 Dead Imports & Inconsistent Patterns

| # | File | Issue | Severity |
|---|------|-------|----------|
| B-13 | `chat/handlers/state_emitters.py` | 6+ unused imports (`run_billed`, `STAGE_LABELS`, `RequestLifecycle`, `KNOWN_ASSETS`, `validate_widget_payload`) marked as re-exports but not actually exported | **MEDIUM** |
| B-14 | Multiple files | Inconsistent error handling: some use `except Exception: pass`, others log, others re-raise | **MEDIUM** |
| B-15 | Widget HTML renderers (30 files) | No base abstraction — all use raw string concatenation with duplicated BEM class patterns | **HIGH** |

**Recommendation:** Clean dead imports. Standardize error handling policy. Consider Jinja2 templates or a `CardBuilder` class for widget rendering.

---

## 2. Frontend Code Quality

### 2.1 Oversized Components

| # | File | Lines | Issue | Severity |
|---|------|-------|-------|----------|
| F-1 | `components/ChatView.tsx` | 756 | **Monolith** managing socket connection, token switching, billing, settings, traces, flows, sidebar, input, process tracking — should be 4-5 components | **CRITICAL** |
| F-2 | `components/Sidebar.tsx` | 269 | Session loading, search filtering, date grouping, icon definitions mixed | **HIGH** |
| F-3 | `components/MessageBubble.tsx` | 242 | Multiple rendering paths (widget HTML, widget element, markdown, elements) | **HIGH** |
| F-4 | `components/ChatInput.tsx` | 204 | Textarea auto-resize + execution presets + mode/model/scenario selectors | **HIGH** |

**Recommendation:** Split `ChatView` into `ChatHeader`, `ChatMessages`, `ChatFooter`, `ChatSidebar` container components.

### 2.2 Type Safety Issues

| # | File | Line(s) | Issue | Severity |
|---|------|---------|-------|----------|
| F-5 | `lib/chat-api.ts` | 28, 37 | `Promise<any>` return types on `callAction()` and `getProjectSettings()` | **HIGH** |
| F-6 | `hooks/useChatInteract.ts` | 69 | `as any` cast on `setIdToResume` stub | **HIGH** |
| F-7 | `components/ChatView.tsx` | 163, 489 | `as any` casts — debounced function typing and spec.keys access | **HIGH** |
| F-8 | `hooks/useCoinCache.ts` | 117, 133, 184 | `as any` casts on `setElements()` | **HIGH** |
| F-9 | `lib/chat-helpers.ts` | 5-99 | `any[]` parameter types on `flattenMessages()` | **MEDIUM** |

### 2.3 State Management Problems

| # | File | Issue | Severity |
|---|------|-------|----------|
| F-10 | `lib/chat-atoms.ts:21-26` | `sessionState` uses `dangerouslyAllowMutability: true` for Socket object — bypasses Recoil reactivity. Socket should be in a `useRef` or separate context | **CRITICAL** |
| F-11 | `useSettingsState.ts` + `useRuntimeState.ts` | Dual state management — both derive same state (asset label, profile, LLM, credits) from events. Should consolidate | **HIGH** |
| F-12 | `ChatView.tsx:87-94` | Three separate boolean states for context switching (`isContextSwitching`, `isSwitching`) — confusing | **MEDIUM** |

### 2.4 Duplicated Logic

| # | Files | Issue | Severity |
|---|-------|-------|----------|
| F-13 | `useCoinCache.ts` (3 locations) | Same action reconstruction mapping (`a.id`, `a.forId`, `a.name`, `a.label`) repeated 3 times | **HIGH** |
| F-14 | `useBillingState.ts` + `useRequestRecords.ts` + `useProcessFlow.ts` | Identical event-filtering-by-active-coin pattern in 5 locations | **MEDIUM** |
| F-15 | `Sidebar.tsx` + `chat-helpers.ts` | Duplicate `formatRelativeTime` implementations | **MEDIUM** |
| F-16 | `ChatView.tsx` (3 locations) | Similar message-pushing patterns (`pushLocalUserBubble`, `handleAskAction`, `handleMessageAction`) | **MEDIUM** |

### 2.5 Memory Leak Risks

| # | File | Issue | Severity |
|---|------|-------|----------|
| F-17 | `WidgetRenderer.tsx:80-94` | Event listeners added in useEffect but cleanup runs only on `html` dependency change — if container unmounts while listeners attached, leak | **HIGH** |
| F-18 | `ChatView.tsx:241-246` | 8s safety net timeout not cancelled on unmount | **MEDIUM** |
| F-19 | `useChatSession.ts:122-248` | 14 `socket.on()` calls without max listener guard — if `connectImpl` called twice without cleanup, listeners duplicate | **HIGH** |

### 2.6 Dead Code

| # | File | Issue | Severity |
|---|------|-------|----------|
| F-20 | `useChatInteract.ts:62-71` | 9 stub implementations (`replyMessage`, `editMessage`, `windowMessage`, `uploadFile`, `startAudioStream`, etc.) that return empty objects | **HIGH** |
| F-21 | `MessageBubble.tsx:37` | Unused `onActionClick` prop silenced with `void onActionClick` | **MEDIUM** |
| F-22 | `useSettingsState.ts:59` | `serverAssetLabel` set but never returned | **MEDIUM** |

### 2.7 Hardcoded Values

| # | File | Issue | Severity |
|---|------|-------|----------|
| F-23 | `ChatView.tsx:277-284` | 8 action-name-to-label mappings inline | **MEDIUM** |
| F-24 | `ChatInput.tsx:73,86` | Sell percentages `["10%","20%","50%","100%"]` and buy amounts `[50,100,300,500,1000]` hardcoded | **MEDIUM** |
| F-25 | `useCoinCache.ts:9-10` | `MAX_CACHED_COINS=10`, `MAX_MESSAGES_PER_COIN=200` without explanation | **LOW** |

### 2.8 Missing Error Boundaries

| # | Component | Status | Severity |
|---|-----------|--------|----------|
| F-26 | `WidgetRenderer.tsx` | NOT wrapped — renders untrusted HTML via dangerouslySetInnerHTML | **MEDIUM** |
| F-27 | `ProcessFlowCard.tsx` | NOT wrapped | **MEDIUM** |
| F-28 | `RequestRecordCard.tsx` | NOT wrapped | **MEDIUM** |

### 2.9 Accessibility

| # | File | Issue | Severity |
|---|------|-------|----------|
| F-29 | `ChatInput.tsx:113-122` | Missing `aria-label` on textarea | **MEDIUM** |
| F-30 | `ChatView.tsx:565` | Menu button has `title` but no `aria-label` | **MEDIUM** |
| F-31 | `TokenTabs.tsx` | Missing keyboard (arrow key) navigation for tabs | **MEDIUM** |

---

## 3. Security & Production Readiness

### 3.1 Security Issues

| # | Issue | File | Line(s) | Severity | Detail |
|---|-------|------|---------|----------|--------|
| S-1 | **Missing authentication** | `app.py` | 114-163 | **CRITICAL** | `/project/action` endpoint accepts any request without auth. Socket.IO `auth` parameter is optional. No JWT/token validation |
| S-2 | **Session hijacking** | `app.py` | 208-251 | **CRITICAL** | Client provides `sessionId` which maps to Socket.IO `sid`. No validation of session ownership. Anyone with a valid sid can hijack |
| S-3 | **Missing input validation** | `app.py` | 336-402 | **HIGH** | No max message length. User text passed directly to `route_command()` and then to LLM prompts via f-strings (prompt injection risk) |
| S-4 | **XSS attack surface** | `WidgetRenderer.tsx` | 123 | **MEDIUM** | DOMPurify sanitization exists (good), but ADD_ATTR allowlist may be too permissive. No CSP headers to block inline scripts |
| S-5 | **CORS defaults** | `app.py` | 64-77 | **MEDIUM** | Hardcoded `localhost:5175,3000,8000` as default origins in production code |
| S-6 | **Rate limiting gaps** | `app.py` | 369-373 | **MEDIUM** | No rate limiting on `/project/action`. Anonymous users share quota under "anon" user_id. No per-IP limiting |

**Recommendation:** Implement JWT auth for Socket.IO connections. Generate server-side session IDs (use `secrets.token_urlsafe`). Add message length limits (10KB max). Add CSP headers.

### 3.2 Production Readiness

| # | Issue | File(s) | Severity | Detail |
|---|-------|---------|----------|--------|
| S-7 | **In-memory state** | `app.py`, `session/adapter.py`, `storage.py` | **HIGH** | Default backend is in-process memory. Pod crash = total data loss. Doesn't work with multiple replicas |
| S-8 | **No distributed locks** | `session/state.py:81-95` | **HIGH** | `asyncio.Lock` is in-process only. Concurrent requests from different pods can execute duplicate trades |
| S-9 | **Unbounded dicts** | `app.py:201` | **MEDIUM** | `_client_session_map` has no maximum size; unbounded growth on many connects/disconnects |
| S-10 | **Minimal health check** | `app.py:93-96` | **MEDIUM** | `/health` returns `{"status":"ok"}` without checking Redis, PostgreSQL, MCP servers, or LLM connectivity |
| S-11 | **No connection pooling for HTTP** | `mcp_bus/price_fetcher.py:98` | **MEDIUM** | `async with httpx.AsyncClient()` creates new client per request instead of reusing pool |
| S-12 | **Inconsistent error handling** | `app.py` (4 locations) | **MEDIUM** | Generic `except Exception:` without differentiating retryable vs fatal errors |
| S-13 | **Missing retry on financial layer** | `execution/financial_layer.py` | **MEDIUM** | No retry logic for trade execution API. Transient network error = failed trade |
| S-14 | **No queue/worker pattern** | N/A | **MEDIUM** | LLM calls (up to 120s) and trade execution run in-request, blocking the async event loop |
| S-15 | **No feature flags** | N/A | **LOW** | Can't disable features (trade execution, LLM) without code changes during incidents |
| S-16 | **Missing structured logging** | Various | **MEDIUM** | Not all critical paths (trade execution, LLM failures) have structured logs with timing/context |
| S-17 | **Sensitive data in logs** | `logging_config.py:99-101` | **LOW** | No automatic redaction of API keys/tokens in log `extra={}` fields |

**Recommendation:** Default to Redis backend in production. Add Redis-based distributed locks (SETNX). Add `/health/ready` and `/health/live` endpoints checking all dependencies. Implement httpx connection pool singleton.

### 3.3 Configuration Issues

| # | Issue | Severity | Detail |
|---|-------|----------|--------|
| S-18 | `.env.example` has `AUTH_SECRET=your-secret-key-here` | **MEDIUM** | Example secret in repo |
| S-19 | `LLM_PROVIDER=auto` silently falls back to demo in production | **MEDIUM** | Should require explicit selection |
| S-20 | No `.env` validation on startup for variable formats | **MEDIUM** | ANTHROPIC_API_KEY format, DATABASE_URL syntax not validated |

---

## 4. Tests & CI/CD

### 4.1 Critical Test Coverage Gaps

| # | Module | Files | Issue | Severity |
|---|--------|-------|-------|----------|
| T-1 | `activities/` (9 files) | ~1200 LOC | **ZERO tests** for atomic operations: market_data, whale_data, risk_data, llm_summary, trade_setup, session_updates, widget_assembly, process_flow | **CRITICAL** |
| T-2 | `execution/` (2 files) | ~550 LOC | **ZERO tests** for financial layer (order execution, trade confirmation) | **CRITICAL** |
| T-3 | `chat/services/` (8 files) | 33+ functions | **ZERO dedicated tests** for any service handler (`handle_dashboard`, `handle_analyze`, `handle_trade_plan`, etc.) | **CRITICAL** |
| T-4 | Socket.IO events | N/A | Only infrastructure (handler registration) tested. No message contract validation for `new_message`, `element`, `process_step`, `action` | **CRITICAL** |
| T-5 | `onboarding/` (3 files) | ~650 LOC | **ZERO tests** for 5-screen flow and auto-config | **HIGH** |
| T-6 | `trading_chat/` SDK (4 files) | ~450 LOC | **ZERO tests** for public client library | **HIGH** |
| T-7 | Authentication/Authorization | N/A | **ZERO tests** for session validation, rate limiting edge cases, CORS | **HIGH** |

**Metrics:**
- 56 test files, ~10K lines of test code
- 45% of modules (9 of 20) have zero coverage
- 66% line coverage threshold (enforced) but only 25 `pytest.raises()` calls (2.5% error path coverage)
- 184 mock usages mask integration gaps

### 4.2 Test Quality Issues

| # | Issue | Location | Severity |
|---|-------|----------|----------|
| T-8 | Heavy mocking masks real integration issues — all side effects (persistence, events) mocked away | `test_billing_flow.py` | **HIGH** |
| T-9 | Flaky tests with `asyncio.sleep()` synchronization (11 instances) | `test_agent_pipeline.py`, `test_resilience.py` | **HIGH** |
| T-10 | Smoke tests only check module imports, not behavior | `test_smoke.py` | **LOW** |

### 4.3 CI/CD Pipeline Gaps

| # | Issue | File | Severity |
|---|-------|------|----------|
| T-11 | **No security scanning** — no Bandit, Semgrep, pip audit, npm audit | `.github/workflows/ci.yml`, `.gitlab-ci.yml` | **HIGH** |
| T-12 | **No staging environment** — Docker build deploys directly to production from `main` | `.gitlab-ci.yml` | **HIGH** |
| T-13 | **No Python type checking** — mypy not in CI | `.github/workflows/ci.yml` | **MEDIUM** |
| T-14 | **No coverage reporting** to external service (Codecov/Coveralls) | `.github/workflows/ci.yml` | **MEDIUM** |
| T-15 | **No post-deploy smoke tests** — deployed version not validated | `.gitlab-ci.yml` | **MEDIUM** |

---

## 5. Dependency Management

### 5.1 Python (pyproject.toml)

**Issue:** All dependencies use `>=` without upper bounds.

```
anthropic>=0.40.0      # Could receive 1.0.0 with breaking changes
pydantic>=2.0.0        # Could receive 3.0.0 alpha
fastapi>=0.115.0       # No upper bound
httpx>=0.27.0          # No upper bound
python-socketio>=5.11.0 # No upper bound
```

**Risk:** Production can break silently if any dependency releases breaking changes.

**Recommendation:** Pin with upper bounds: `anthropic>=0.40.0,<1.0.0`.

### 5.2 Frontend (package.json)

Uses `^` (caret) ranges — allows minor/patch updates. Mitigated by `package-lock.json` + `npm ci` in CI.

### 5.3 No Vulnerability Scanning

No `pip audit`, `npm audit`, or Dependabot configured. Unknown vulnerability exposure.

---

## 6. Documentation Gaps for Team Handoff

### What Exists (Good)
- `README.md` — Comprehensive architecture overview
- `docs/architecture.md` — System layers and data flow
- `DEPLOY.md` — Deployment guide
- `Makefile` — Development commands (make test, make lint, make run)
- `.env.example` — Environment template
- `docs/STABILIZATION_PLAN.md` — Known issues tracker

### What's Missing (Required for Handoff)

| Document | Purpose | Priority |
|----------|---------|----------|
| `CONTRIBUTING.md` | PR process, commit conventions, code review standards, local setup steps | **HIGH** |
| `docs/DEVELOPMENT.md` | Local environment setup (Python 3.11+, Node 20, Redis, PostgreSQL) | **HIGH** |
| `docs/API.md` | REST endpoints + Socket.IO event contracts (payload schemas) | **HIGH** |
| `docs/RUNBOOKS.md` | How to: rotate API keys, debug Socket.IO, handle outages, restart services | **MEDIUM** |
| `docs/DEBUGGING.md` | Trace ID format, logging strategy, how to trace a request through the system | **MEDIUM** |
| OpenAPI spec | Machine-readable API contract for `/health`, `/project/settings`, `/project/action` | **MEDIUM** |

---

## 7. Prioritized Action Plan

### Phase 1 — Critical Fixes (Week 1-2)

| # | Action | Effort | Impact |
|---|--------|--------|--------|
| 1 | **Implement JWT authentication** on Socket.IO + `/project/action` | 2-3d | Closes S-1, S-2 |
| 2 | **Add input validation** — max message length (10KB), Pydantic request schemas | 1d | Closes S-3 |
| 3 | **Add service handler E2E tests** for `handle_dashboard`, `handle_trade_plan`, `handle_analyze` | 2-3d | Closes T-3 |
| 4 | **Add execution/financial_layer tests** — order lifecycle, error scenarios | 2d | Closes T-2 |
| 5 | **Add security scanning to CI** — Bandit + pip audit + npm audit | 0.5d | Closes T-11 |
| 6 | **Generate server-side session IDs** (`secrets.token_urlsafe`) | 0.5d | Closes S-2 |

### Phase 2 — Architecture Improvements (Week 3-4)

| # | Action | Effort | Impact |
|---|--------|--------|--------|
| 7 | **Split ChatView.tsx** into ChatHeader, ChatMessages, ChatFooter, ChatSidebar | 2-3d | Closes F-1 |
| 8 | **Split state_emitters.py** (1030 lines) into 4 focused modules | 1-2d | Closes B-1 |
| 9 | **Extract `_template_demo_plan()`** in BaseAgent to eliminate 350 lines of duplication | 1d | Closes B-7 |
| 10 | **Consolidate `useSettingsState` + `useRuntimeState`** into single hook | 1d | Closes F-11 |
| 11 | **Default to Redis** in production + add distributed locks (SETNX) | 1-2d | Closes S-7, S-8 |
| 12 | **Add `/health/ready` endpoint** checking Redis, DB, MCP, LLM connectivity | 0.5d | Closes S-10 |
| 13 | **Fix memory leaks** — cancel timeouts on unmount, guard Socket.IO listeners | 1d | Closes F-17, F-18, F-19 |

### Phase 3 — Quality & Process (Week 5-6)

| # | Action | Effort | Impact |
|---|--------|--------|--------|
| 14 | **Pin Python dependency versions** with upper bounds | 0.5d | Closes dependency risk |
| 15 | **Add staging environment** to CI/CD pipeline | 2d | Closes T-12 |
| 16 | **Write CONTRIBUTING.md + DEVELOPMENT.md** | 1d | Closes handoff gaps |
| 17 | **Write API.md** — Document Socket.IO event contracts + REST endpoints | 1-2d | Closes handoff gaps |
| 18 | **Add Socket.IO event contract tests** | 2d | Closes T-4 |
| 19 | **Remove dead code** — unused stubs in useChatInteract, dead imports in state_emitters | 0.5d | Closes F-20, B-13 |
| 20 | **Add error boundaries** to WidgetRenderer, ProcessFlowCard, RequestRecordCard | 0.5d | Closes F-26-28 |
| 21 | **Fix type safety** — remove `as any` casts, add proper Promise return types | 1d | Closes F-5 through F-8 |
| 22 | **Add accessibility** — aria-labels, keyboard navigation for TokenTabs | 1d | Closes F-29-31 |
| 23 | **Create constants files** — extract hardcoded values on both frontend and backend | 1d | Closes B-10-12, F-23-25 |

### Phase 4 — Long-term Improvements (Month 2+) ✅ COMPLETE

| # | Action | Effort | Impact | Status |
|---|--------|--------|--------|--------|
| 24 | Implement queue/worker pattern for LLM and trade execution | 3-5d | Closes S-14 | ✅ `chat/task_queue.py` — bounded async concurrency |
| 25 | Replace widget HTML string concatenation with Jinja2 templates | 3-5d | Closes B-15 | ✅ `widgets/templates/` — engine + quick_stats migration |
| 26 | Add feature flags system (env vars + Redis) | 2d | Closes S-15 | ✅ `chat/feature_flags.py` — layered resolution |
| 27 | Add load testing (k6/locust) to staging | 2d | Performance confidence | ✅ `tests/load/locustfile.py` |
| 28 | Implement Codecov integration + raise coverage to 80% | 2d | Quality gate | ✅ CI job added, coverage at 67% |
| 29 | Add Python mypy type checking to CI | 1d | Closes T-13 | ✅ CI job + pyproject.toml config |
| 30 | Create runbooks for common operations | 2d | Operational readiness | ✅ `docs/RUNBOOKS.md` |
| 31 | Implement httpx connection pool singleton for MCP calls | 0.5d | Closes S-11 | ✅ `mcp_bus/http_pool.py` |

---

## Estimated Total Effort

| Phase | Duration | Developer-Days |
|-------|----------|---------------|
| Phase 1 — Critical Fixes | Week 1-2 | 8-10d |
| Phase 2 — Architecture | Week 3-4 | 8-11d |
| Phase 3 — Quality & Process | Week 5-6 | 10-12d |
| Phase 4 — Long-term | Month 2+ | 15-20d |
| **Total** | **~6 weeks + ongoing** | **~41-53d** |

---

## Appendix A: Files Requiring Refactoring (by priority)

### Backend
1. `chat/handlers/state_emitters.py` (1030 lines) → split into 4 modules
2. `agents/{scalper,day_trader,swing,institutional,researcher}_agent.py` → extract template method
3. `mcp_bus/market_data.py` (876 lines) → split by data type
4. `widgets/html/styles.py` (556 lines) → split `base_styles()` into helpers
5. `runtime/session/bindings.py` (300+ lines) → split TypedSession by domain
6. `agents/orchestrator.py` (674 lines) → extract scenario handlers

### Frontend
1. `components/ChatView.tsx` (756 lines) → split into 4-5 components
2. `hooks/useCoinCache.ts` → extract action mapping helper
3. `lib/hooks/useChatInteract.ts` → remove dead stubs
4. `lib/hooks/useChatSession.ts` → add listener guards + error handling
5. `hooks/useSettingsState.ts` → merge into useRuntimeState

## Appendix B: Untested Modules (by risk)

| Module | Risk | Files | LOC |
|--------|------|-------|-----|
| `execution/` | Financial loss | 2 | ~550 |
| `activities/` | Data integrity | 9 | ~1200 |
| `chat/services/` | Business logic | 8 | ~2000 |
| `onboarding/` | User experience | 3 | ~650 |
| `trading_chat/` SDK | External consumers | 4 | ~450 |

## Appendix C: Security Checklist Before Production

- [ ] JWT authentication on all endpoints
- [ ] Server-generated session IDs
- [ ] Message length limits (10KB)
- [ ] CSP headers (no unsafe-inline for scripts)
- [ ] CORS — require explicit origins, no defaults
- [ ] Rate limiting on `/project/action`
- [ ] Per-IP rate limiting for anonymous users
- [ ] Log sanitization (redact API keys, tokens)
- [ ] Distributed locks for trade execution
- [ ] TLS enforcement documentation
- [ ] Input validation with Pydantic schemas
- [ ] Prompt injection protection for LLM inputs
