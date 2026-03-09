# Аудит структуры и эффективности — TradingAgenticChat

Дата: 2026-03-09
Версия: 0.3.0

---

## 1) Обзор кодовой базы

| Метрика | Значение |
|---------|----------|
| Python файлов | 124 (74 production + 20 test + 30 support) |
| Python LOC | 16,338 |
| Frontend файлов | 40 (.tsx/.ts/.scss) |
| Frontend LOC | 4,949 |
| Тестов | 316 (311 passed, 5 skipped) |
| Lint ошибок | 0 |
| TypeScript ошибок | 0 |
| Frontend bundle | 776KB JS + 40KB CSS |

---

## 2) Архитектурная карта

```
app.py (289)  ─────────────────────── Entry point, Chainlit lifecycle
├── chat/
│   ├── session_state.py (380)  ──── Globals, singletons, per-coin context
│   ├── handlers.py (533)  ───────── 22 widget/template handlers
│   └── actions.py (359)  ────────── 15 @cl.action_callback handlers
├── agents/ (8 files)  ───────────── 5 personas + factory + base + helpers
├── models/ (5 files)  ───────────── Pydantic: Asset, Position, TradePlan, Profile, Widgets
├── widgets/html/ (25 files)  ────── V7.0 HTML widget renderers + tokens
├── mcp_bus/
│   └── orchestrator.py (1,227)  ─── ⚠️ GOD OBJECT: 12 widget builders
├── mock/scenarios.py  ───────────── Demo data for all widget types
├── llm/ (2 files)  ──────────────── Provider system: Claude/Qwen/Demo
├── context/providers/ (5 files)  ── Technical, onchain, news, portfolio, execution
├── credits/manager.py  ──────────── Credit economy: tiers, spending, access
├── templates/registry.py  ────────── NL trigger → widget flow routing
├── onboarding/ (2 files)  ────────── Smart onboarding + auto-config
├── integrations/ (5 files)  ──────── Phase 4: Graphiti, KB, MCP, RLM
├── execution/financial_layer.py  ── Execution interface (stubbed)
├── trading_chat/ (4 files)  ──────── Library package for embedding
└── logging_config.py  ────────────── Structured logging setup
```

---

## 3) Горячие точки (Code Hotspots)

### 3.1. `mcp_bus/orchestrator.py` — 1,227 строк (**CRITICAL**)

| Проблема | Деталь |
|----------|--------|
| God object | 12 async методов (122–206 строк каждый) |
| DRY violation | Идентичный паттерн `try MCP → except → fallback demo` × 12 |
| Inline demo data | ~1,000 строк захардкоженных dict literals |
| Bare exceptions | 6 экземпляров `except Exception: logger.debug(...)` |

**Рекомендация:** Извлечь `_try_mcp_or_fallback()` helper, вынести demo data в `mock/scenarios.py`, разбить на domain orchestrators.

### 3.2. `chat/session_state.py` — Global Mutable State

```python
credit_manager = CreditManager()        # module-level singleton
template_registry = TemplateRegistry()  # module-level singleton
mcp = MCPOrchestrator()                 # module-level singleton
_global_profile: UserProfile | None = None  # mutable global
_coin_contexts: dict[str, dict] = {}       # mutable global
```

**Проблемы:** Нет thread safety, нет session isolation, трудно тестировать.
**Рекомендация:** Dependency injection container.

### 3.3. `ChatView.tsx` — 528 строк

**Смешанная ответственность:**
- Session caching (coinCacheRef)
- Token switching (handleTokenSelect, 65 строк)
- Message flattening
- UI rendering
- localStorage persistence

**Рекомендация:** Извлечь `useTokenSwitch()` hook.

---

## 4) Качество кода по модулям

| Модуль | LOC | Type Hints | Error Handling | Tests | Score |
|--------|-----|-----------|----------------|-------|-------|
| models/ | 800+ | 95% ✅ | N/A | ✅ Complete | 9/10 |
| agents/ | 600+ | 85% | Good | ✅ Complete | 8/10 |
| widgets/html/ | 2,000+ | 30% ⚠️ | Minimal | ✅ Complete | 7/10 |
| llm/ | 305 | 90% | Good (specific) | ✅ Complete | 8/10 |
| credits/ | 185 | 80% | Good | ✅ Complete | 8/10 |
| chat/ | 1,272 | 60% ⚠️ | Mixed | ⚠️ Partial | 6/10 |
| mcp_bus/ | 1,227 | 50% ⚠️ | Bare exceptions | ⚠️ Indirect | 4/10 |
| context/ | 500+ | 40% ⚠️ | Stub only | ⚠️ Mock only | 5/10 |
| onboarding/ | 300+ | 70% | Good | ✅ Complete | 7/10 |
| integrations/ | 400+ | 60% | safe_call ✅ | ✅ Interface | 7/10 |
| frontend/ | 4,949 | Moderate | ErrorBoundary ✅ | N/A | 7/10 |

---

## 5) Design System Compliance

### Sync Status

| Слой | Файл | Токены | Sync |
|------|------|--------|------|
| TypeScript | `design-system.ts` | 104 цвета, типография, breakpoints | ✅ Source of truth |
| SCSS | `_colors.scss` + `_vars.scss` + `_text-size.scss` | Полный набор | ✅ 85% compliant |
| Python | `widgets/html/tokens.py` | CSS custom properties | ✅ Aligned |

### Несоответствия

| Проблема | Файлы | Кол-во |
|----------|-------|--------|
| Hardcoded `#fff` вместо `$base-weak` | chat.scss, widgets.scss | ~7 |
| Hardcoded `rgba(...)` | _mixins.scss, sidebar.scss | ~15 |
| Z-index не из токенов | sidebar.scss, global.scss | ~3 |
| Syntax highlighting colors | chat.scss:576–598 | 23 |

**Compliance: 85%** — ожидается 95%+ после cleanup.

---

## 6) Тестовое покрытие

### По модулям

| Модуль | Тест файл(ы) | Тестов | Покрытие |
|--------|-------------|--------|----------|
| Agents (5 persona) | test_agents.py | 15 | ✅ Complete |
| Models (all) | test_position.py, test_trade_plan.py, test_snapshot.py | 54 | ✅ Complete |
| Widgets (22 HTML) | test_html_widgets.py, test_v7_widgets.py, test_widget_rendering.py | 71 | ✅ Complete |
| Credits | test_credits.py | 12 | ✅ Complete |
| Onboarding | test_auto_config.py | 18 | ✅ Complete |
| Templates | test_templates.py | 11 | ✅ Complete |
| LLM providers | test_llm_provider.py | 6 | ✅ Complete |
| Integrations | test_integrations.py | 9 | ✅ Interface |
| Session lifecycle | test_session_lifecycle.py | 24 | ✅ Mocked |
| Legacy widgets | test_widgets.py | 87 | ✅ Maintained |
| Mock scenarios | test_mock_scenarios.py | 4 | ✅ |
| Library | test_library.py | 5 | ✅ |

### Непокрытые модули

| Модуль | Причина | Приоритет |
|--------|---------|-----------|
| app.py (entry point) | Chainlit runtime dependency | HIGH |
| chat/handlers.py | Partial (via mocks) | HIGH |
| chat/actions.py | Partial (via mocks) | MEDIUM |
| execution/financial_layer.py | All methods stubbed | MEDIUM |
| logging_config.py | Trivial setup | LOW |

---

## 7) Инфраструктура

### CI/CD Pipeline

```
Push/PR → GitHub Actions → Python 3.11/3.12 Matrix
  → pip install → ruff check → ruff format → pytest
```

**Отсутствует:**
- Frontend build validation
- Docker image build
- Dependency vulnerability scanning
- Coverage tracking

### Docker

```dockerfile
Stage 1: python:3.11-slim → install deps
Stage 2: copy packages + app → non-root user → healthcheck → CMD
```

Estimated image size: ~450–500MB.

### Deploy

| Компонент | Платформа | Конфиг |
|-----------|-----------|--------|
| Backend | Railway | railway.toml + Dockerfile |
| Frontend | Vercel | vercel.json + Vike SSR |

---

## 8) Приоритетный backlog

### 🔴 Critical

1. CORS production configuration
2. Frontend build в CI
3. Рефакторинг orchestrator.py (1,227 → 4 модуля)

### 🟡 High

4. DI container вместо global state
5. E2E тесты (app.py flow)
6. Coverage reporting
7. Dependency scanning (Dependabot)

### 🟢 Medium

8. Database persistence (PostgreSQL/Redis)
9. SCSS hardcoded values cleanup (40+ → 0)
10. TypeScript strict mode + remove `any`
11. ChatView.tsx decomposition

### ℹ️ Nice-to-have

12. Frontend code splitting (776KB bundle)
13. API documentation (OpenAPI)
14. Monitoring/APM integration
15. Legacy markdown widget cleanup (87 tests)

---

## 9) Прогресс с предыдущего аудита

| Что изменилось | Было | Стало |
|---------------|------|-------|
| Тесты | 232 pass, 64 fail | 311 pass, 5 skip |
| Lint | 12 ошибок E501 | 0 ошибок |
| CI/CD | Отсутствует | GitHub Actions ✅ |
| Docker | Отсутствует | Multi-stage ✅ |
| Logging | 16 вызовов logger | Structured JSON ✅ |
| Design System | Partial (Inter, #8f59f9) | v1.0 (Work Sans, #901dea) ✅ |
| Frontend | CSS → SCSS migration | + onboarding SCSS ✅ |
| Per-coin data | Hardcoded ETH/SOL | Dynamic per-asset ✅ |
| Audit score | 52/100 | 73/100 (+21) |

---

*Аудит выполнен автоматически. Codebase snapshot: commit `7e04aad`.*
