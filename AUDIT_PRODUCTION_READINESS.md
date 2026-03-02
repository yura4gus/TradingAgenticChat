# Аудит готовности к Production — TradingAgenticChat

Дата: 2026-03-02
Версия: 0.2.0 | Python LOC: 14 772 | Файлов: 122 (.py) + 19 (.tsx/.ts)

---

## 1) Executive Summary

Проект прошёл значительный путь от монолитного прототипа до модульной системы с 13 фокусированными пакетами, 47 Pydantic-моделями, полноценной HTML-widget системой и кастомным React-фронтендом на Vike/Vercel. Центральный `app.py` декомпозирован (264 строк — тонкий bootstrap), бизнес-логика вынесена в `chat/`, рендеринг — в `widgets/html/`, доменная модель — в `models/`.

Однако проект остаётся на уровне **продвинутого демо / early staging**:

- **Состояние** хранится в module-level globals (без Redis/PostgreSQL)
- **Execution layer** полностью заглушён (mock-ответы)
- **CI/CD инфраструктура** отсутствует (нет Docker, нет GitHub Actions)
- **Legacy-слои** не вычищены (25 markdown-виджетов, legacy frontend)
- **Логирование** минимальное (16 вызовов logger.* на весь проект)

**Общий скоринг: 52/100** — готовность к внутреннему стейджингу, не к production.

---

## 2) Методология скоринга

Каждое измерение оценивается по 10-балльной шкале:

| Балл | Уровень | Описание |
|------|---------|----------|
| 9–10 | Production | Готово к боевой нагрузке |
| 7–8 | Staging | Работает, требует доработки |
| 5–6 | Demo+ | Функционально, но не надёжно |
| 3–4 | Prototype | Требует значительной работы |
| 1–2 | Stub | Заглушка / не реализовано |

---

## 3) Скоринг по измерениям

### 3.1. Архитектура и модульность — **8/10** ✅

| Метрика | Значение |
|---------|----------|
| app.py | 264 строк (тонкий bootstrap) |
| Модулей | 13 фокусированных пакетов |
| Макс. файл | orchestrator.py — 689 строк |
| Coupling | Низкий (чёткие границы модулей) |

**Декомпозиция по модулям:**

| Модуль | Файлов | LOC | Назначение |
|--------|--------|-----|------------|
| widgets/html | 25 | 3 022 | HTML-рендеринг карточек |
| widgets (legacy) | 25 | 1 288 | Markdown-рендеринг (deprecated) |
| agents | 10 | 1 118 | Торговые агенты-персоны |
| chat | 4 | 1 030 | Роутинг, хэндлеры, actions |
| mcp_bus | 2 | 692 | Контекстная шина данных |
| models | 6 | 662 | Pydantic-модели (47 классов) |
| onboarding | 3 | 599 | 5-шаговый онбординг |
| integrations | 6 | 561 | MCP-серверы, Graphiti, KB, RLM |
| templates | 2 | 505 | Реестр use-case шаблонов |
| trading_chat | 4 | 473 | Клиентская библиотека |
| context | 8 | 454 | Snapshot + 5 провайдеров данных |
| llm | 3 | 326 | Фабрика LLM (Claude/Qwen/Demo) |
| credits | 2 | 182 | Кредитная экономика |
| execution | 2 | 115 | Финансовый слой (клиент) |

**Сильные стороны:**
- Каждый модуль — одна ответственность
- Чёткое разделение: routing → handlers → widgets → models
- MCP-шина абстрагирует источники данных
- LLM-фабрика с graceful degradation (Claude → Qwen → Demo)

**Проблемы:**
- Дублирование widget-слоёв (legacy + HTML)
- Два фронтенд-каталога (`frontend/` legacy, `frontend-vike/` active)

---

### 3.2. Качество кода — **6/10** ⚠️

| Метрика | Значение |
|---------|----------|
| Ruff violations | 202 (99 auto-fixable) |
| Bare except | 0 |
| Broad `except Exception` | 12 |
| Print statements | 0 |
| Logger calls | 16 (крайне мало) |
| Type hints | ~51% покрытие |
| Функций/методов | 592 |

**Нарушения ruff по категориям:**
- F-строки без подстановок (f"literal") — ~40
- Неиспользуемые импорты — ~30
- Длинные строки — ~25
- Прочие стилистические — ~107

**Оценка:**
- ✅ Нет bare except, нет print-отладки
- ✅ Pydantic-модели обеспечивают runtime-валидацию
- ⚠️ 202 lint-нарушения (99 авто-фиксируемых)
- ⚠️ Логирование практически отсутствует — 16 вызовов на 14 772 строк
- ⚠️ Type hints неполные (~51%)

---

### 3.3. Тестирование — **7/10** ✅

| Метрика | Значение |
|---------|----------|
| Тестовых файлов | 17 |
| Тестовый LOC | 3 108 |
| Результат | 292 passed, 5 skipped |
| Покрытие | Не настроено (нет coverage) |
| Test/Code ratio | 21% (3 108 / 14 772) |

**Покрытие по модулям:**

| Модуль | Тесты | Статус |
|--------|-------|--------|
| agents | test_agents.py | ✅ Полное |
| models | test_widgets.py, test_positions.py | ✅ Полное |
| widgets/html | test_html_widgets.py | ✅ Полное (25 карточек) |
| widgets (legacy) | test_widgets.py | ✅ Полное |
| templates | test_templates.py | ✅ Полное (29 шаблонов) |
| credits | test_credits.py | ✅ Полное |
| llm | test_llm.py | ✅ Полное |
| integrations | test_integrations.py | ✅ Базовое |
| config | test_config.py | ✅ Полное |
| onboarding | (внутри smoke) | ⚠️ Косвенное |
| chat/handlers | test_mock_scenarios.py | ⚠️ Частичное |
| execution | — | ❌ Нет |
| context providers | — | ❌ Нет |

**Оценка:**
- ✅ 98.3% pass rate (292/297)
- ✅ HTML-виджеты протестированы поштучно
- ⚠️ Нет code coverage (pytest-cov не настроен)
- ⚠️ Нет integration/e2e тестов
- ❌ Execution layer и context providers не тестируются

---

### 3.4. Доменная модель — **9/10** ✅

| Метрика | Значение |
|---------|----------|
| Pydantic-моделей | 47 |
| Базовых моделей | 6 (Asset, Position, TradePlan, UserProfile, OrderState, ContextSnapshot) |
| Widget-моделей | 41 (типизированные карточки) |
| Валидация | Runtime via Pydantic V2 |

**Ключевые модели:**
- `UserProfile` — 8 вложенных конфигов (risk, analysis, widgets, hotkeys)
- `TradePlan` — EntryOrder + TakeProfitLevel[] + StopLoss
- `MarketMoodCard`, `WhaleTrackerCard`, `BtcAnalysisCard` — полная типизация виджетов
- `ContextSnapshot` — агрегация всех данных для LLM-промпта

**Оценка:**
- ✅ Полная типизация через Pydantic BaseModel
- ✅ Nested models с валидацией
- ✅ Чёткое разделение доменных и UI-моделей
- Минимум: добавить `created_at` / `updated_at` для аудит-трейла

---

### 3.5. Агенты и LLM-интеграция — **8/10** ✅

| Метрика | Значение |
|---------|----------|
| Агентов-персон | 5 (Scalper, Swing, Position, Conservative, Analyst) |
| LLM-провайдеров | 3 (Claude, Qwen/Ollama, Demo) |
| Fallback-цепочка | auto: Claude → Qwen → Demo |
| Шаблонов | 29 (use-case templates) |

**Архитектура:**
```
UserProfile.persona → BaseAgent subclass → LLM Provider
                                         ↓
                    system_prompt() + ContextSnapshot → LLM.call()
```

**Оценка:**
- ✅ Каждый агент имеет уникальный промпт, горизонт, risk-profile
- ✅ Template registry с fuzzy-matching и параметрами
- ✅ Graceful degradation: если Claude недоступен — Qwen → Demo
- ⚠️ Demo-провайдер возвращает шаблонные ответы (не LLM)

---

### 3.6. Хранение состояния — **2/10** ❌

| Метрика | Значение |
|---------|----------|
| Бэкенд | Module-level globals |
| Персистентность | Нет |
| Multi-instance | Не поддерживается |
| Frontend cache | localStorage + useRef Map |

**Текущая реализация (`chat/session_state.py`):**
```python
_global_profile: UserProfile | None = None    # Теряется при рестарте
_coin_contexts: dict[str, dict] = {}          # Теряется при рестарте
```

**Проблемы:**
- ❌ Рестарт сервера = потеря всех данных
- ❌ Горизонтальное масштабирование невозможно
- ❌ Нет аудит-трейла (история действий)
- ❌ Credits не персистятся (сброс при рестарте)

**Необходимо для production:**
1. Redis — сессионный кэш, real-time состояние
2. PostgreSQL — профили, история, кредиты
3. Миграции (alembic)
4. Connection pooling (asyncpg/sqlalchemy)

---

### 3.7. Безопасность — **5/10** ⚠️

| Метрика | Значение |
|---------|----------|
| XSS-защита | Частичная (DOMPurify отсутствует) |
| SQL injection | N/A (нет БД) |
| Secrets в коде | Нет |
| .env в .gitignore | Да (4 паттерна) |
| Auth | CHAINLIT_AUTH_SECRET (базовый) |
| CORS | Не настроен |
| Rate limiting | Нет |

**Анализ:**
- ✅ Секреты через .env, не в коде
- ✅ .env в .gitignore
- ✅ Нет hardcoded API-ключей
- ⚠️ `dangerouslySetInnerHTML` используется в 2 местах (виджеты) — HTML генерируется сервером, но нет DOMPurify-санитизации
- ⚠️ Нет rate limiting на WebSocket-сообщения
- ⚠️ CHAINLIT_AUTH_SECRET — единственный механизм авторизации
- ❌ Нет RBAC / JWT / OAuth
- ❌ Нет CORS-политики для production

---

### 3.8. Execution Layer (торговля) — **1/10** ❌

| Метрика | Значение |
|---------|----------|
| Реализация | Полностью mock |
| TODO-маркеров | 5 (в execution/financial_layer.py) |
| Реальные API-вызовы | 0 |

**Текущее состояние (`execution/financial_layer.py`):**
```python
async def execute_trade(self, plan: TradePlan) -> dict:
    # TODO: Replace with real API call to financial layer.
    return {"status": "simulated", "message": "Trade executed (mock)"}
```

Все 4 метода (execute_trade, get_positions, cancel_order, get_balance) возвращают hardcoded mock. Это **критический блокер** для торгового приложения.

---

### 3.9. Провайдеры данных и MCP-интеграция — **4/10** ⚠️

| Метрика | Значение |
|---------|----------|
| MCP-клиент | Реализован (JSON-RPC 2.0 over HTTP) |
| Fallback | Demo-данные при недоступности сервисов |
| Endpoint-ы | 3 (market:8002, onchain:8003, news:8004) |
| Provider-стабов | 5 (technical, onchain, news, portfolio, execution) |
| TODO-маркеров | 5 (в context/providers/) |

**Архитектура:**
```
MCPOrchestrator → MCPServerClient.call() → RateXAI Service (localhost:800X)
                         ↓ (если недоступен)
                    Demo-данные (per-asset)
```

**Оценка:**
- ✅ MCP-клиент реализован (httpx, JSON-RPC 2.0)
- ✅ Graceful fallback на demo-данные для всех виджетов
- ✅ Per-asset demo-данные (BTC, ETH, SOL, BNB, ARB)
- ⚠️ Context providers всё ещё используют `_DEMO_DATA` напрямую
- ⚠️ Нет retry/circuit-breaker для MCP-вызовов
- ❌ Реальные MCP-сервисы не развёрнуты в данный момент

---

### 3.10. CI/CD и инфраструктура — **2/10** ❌

| Метрика | Значение |
|---------|----------|
| Makefile | Есть (lint, test, check, fix, run) |
| Dockerfile | Нет |
| docker-compose | Нет |
| GitHub Actions | Нет |
| Pre-commit hooks | Нет |
| Coverage reporting | Нет |

**Makefile-цели:**
```makefile
lint    → ruff check .
fix     → ruff --fix
test    → pytest -q
check   → lint + test
run     → chainlit run app.py -w
```

**Оценка:**
- ✅ Makefile с базовыми целями
- ✅ `run-local.sh` для локального запуска
- ❌ Нет Docker — невозможен контейнерный деплой
- ❌ Нет CI — качество не проверяется автоматически
- ❌ Нет pre-commit — lint-нарушения попадают в репозиторий
- ❌ Нет staging/production environment конфигов

---

## 4) Сводная таблица скоринга

| # | Измерение | Балл | Уровень | Критичность |
|---|-----------|------|---------|-------------|
| 1 | Архитектура и модульность | **8/10** | Staging | — |
| 2 | Качество кода | **6/10** | Demo+ | Средняя |
| 3 | Тестирование | **7/10** | Staging | Средняя |
| 4 | Доменная модель | **9/10** | Production | — |
| 5 | Агенты и LLM | **8/10** | Staging | — |
| 6 | Хранение состояния | **2/10** | Stub | **Критическая** |
| 7 | Безопасность | **5/10** | Demo+ | Высокая |
| 8 | Execution Layer | **1/10** | Stub | **Критическая** |
| 9 | Данные и MCP | **4/10** | Prototype | Высокая |
| 10 | CI/CD и инфраструктура | **2/10** | Stub | **Критическая** |

### **Итоговый скоринг: 52/100**

```
Production-ready     ███████████████████████████████████████████████░░░░░░░  52%

Архитектура       ████████░░  8/10
Качество кода     ██████░░░░  6/10
Тестирование      ███████░░░  7/10
Доменная модель   █████████░  9/10
Агенты/LLM        ████████░░  8/10
Состояние         ██░░░░░░░░  2/10  ← КРИТИЧНО
Безопасность      █████░░░░░  5/10
Execution         █░░░░░░░░░  1/10  ← КРИТИЧНО
Данные/MCP        ████░░░░░░  4/10
CI/CD             ██░░░░░░░░  2/10  ← КРИТИЧНО
```

---

## 5) Матрица рисков

| Риск | Вероятность | Импакт | Приоритет |
|------|------------|--------|-----------|
| Потеря данных при рестарте (in-memory state) | Высокая | Критический | **P0** |
| Невозможность реального трейдинга (mock execution) | 100% | Критический | **P0** |
| Отсутствие CI → регрессии в production | Высокая | Высокий | **P0** |
| XSS через виджеты (dangerouslySetInnerHTML) | Средняя | Высокий | **P1** |
| Нет rate limiting → DDoS через WebSocket | Средняя | Высокий | **P1** |
| MCP-сервисы недоступны → только demo-данные | Высокая | Средний | **P1** |
| 202 lint-нарушения → код деградирует | Средняя | Средний | **P2** |
| Legacy widget/frontend код → путаница | Низкая | Средний | **P2** |
| Нет coverage → невидимые дыры в тестах | Средняя | Средний | **P2** |

---

## 6) Неэффективности и технический долг

### 6.1. Дублирование presentation-слоя

25 legacy markdown-виджетов (`widgets/*.py`, 1 288 LOC) дублируют 25 HTML-виджетов (`widgets/html/*.py`, 3 022 LOC). Legacy-слой **нигде не используется** в текущих хэндлерах — весь `chat/handlers.py` импортирует только `widgets.html.*`.

**Действие:** Удалить `widgets/*_widget.py` (25 файлов, 1 288 LOC), обновить `widgets/__init__.py`.

### 6.2. Два фронтенд-каталога

- `frontend/` — legacy React-обёртка (не используется в деплое)
- `frontend-vike/` — активный Vike/Vercel фронтенд

**Действие:** Архивировать `frontend/` → `_archive/frontend-legacy/` или удалить.

### 6.3. Логирование

16 вызовов `logger.*` на 14 772 строки Python — критически мало. Нет структурированного логирования, нет correlation ID для отслеживания запросов.

**Действие:** Добавить `structlog` или аналог, логировать все MCP-вызовы, LLM-запросы, action callbacks, ошибки.

### 6.4. Context providers напрямую возвращают demo-данные

Файлы `context/providers/{technical,onchain,news,portfolio,execution}.py` читают `_DEMO_DATA` напрямую, минуя MCP-orchestrator. Orchestrator реализует fallback-паттерн, но providers его не используют.

**Действие:** Переключить providers на вызовы через MCPOrchestrator.

### 6.5. Credits не персистятся

`CreditManager` хранит баланс в `UserProfile` в памяти. При рестарте все кредиты сбрасываются на defaults.

**Действие:** Персистить credit state в PostgreSQL (или Redis для fast path).

---

## 7) Roadmap к Production

### Phase 1: Infrastructure Foundation (P0)

| # | Задача | Effort | Блокер для |
|---|--------|--------|------------|
| 1.1 | Dockerfile + docker-compose (backend + Redis + Postgres) | 1–2 дня | Деплой |
| 1.2 | GitHub Actions CI (lint + test + type-check) | 0.5 дня | Качество |
| 1.3 | Pre-commit hooks (ruff + pytest smoke) | 0.5 дня | Качество |
| 1.4 | Исправить 99 auto-fixable ruff violations | 0.5 дня | CI gate |
| 1.5 | Настроить pytest-cov (target ≥ 70%) | 0.5 дня | Мониторинг |

### Phase 2: State & Persistence (P0)

| # | Задача | Effort | Блокер для |
|---|--------|--------|------------|
| 2.1 | Redis session store (profile cache, coin contexts) | 2 дня | Масштабирование |
| 2.2 | PostgreSQL schema (profiles, credits, trade history) | 2 дня | Персистентность |
| 2.3 | Alembic миграции | 1 день | Деплой |
| 2.4 | Credit persistence (Redis write-through → Postgres) | 1 день | Кредиты |

### Phase 3: Security & Auth (P1)

| # | Задача | Effort | Блокер для |
|---|--------|--------|------------|
| 3.1 | JWT / OAuth2 аутентификация | 2 дня | Multi-user |
| 3.2 | CORS-политика для production домена | 0.5 дня | Деплой |
| 3.3 | Rate limiting (WebSocket + API) | 1 день | Защита |
| 3.4 | DOMPurify для HTML-виджетов | 0.5 дня | XSS |
| 3.5 | Secrets management (Vault / AWS Secrets) | 1 день | Security |

### Phase 4: Real Trading & Data (P1)

| # | Задача | Effort | Блокер для |
|---|--------|--------|------------|
| 4.1 | Подключить execution layer к реальному API | 3–5 дней | Трейдинг |
| 4.2 | Развернуть MCP-сервисы (market, onchain, news) | 2 дня | Реальные данные |
| 4.3 | Переключить context providers на MCPOrchestrator | 1 день | Консистентность |
| 4.4 | Retry/circuit-breaker для MCP-вызовов | 1 день | Устойчивость |

### Phase 5: Cleanup & Polish (P2)

| # | Задача | Effort | Блокер для |
|---|--------|--------|------------|
| 5.1 | Удалить legacy markdown-виджеты (25 файлов) | 0.5 дня | Чистота |
| 5.2 | Архивировать legacy `frontend/` | 0.5 дня | Чистота |
| 5.3 | Структурированное логирование (structlog) | 1 день | Observability |
| 5.4 | DEPLOYMENT.md + CONTRIBUTING.md | 1 день | Onboarding |
| 5.5 | Оставшиеся 103 ruff violations (manual fix) | 1 день | Код-стиль |

---

## 8) Сравнение с предыдущим аудитом

| Измерение | AUDIT_STRUCTURE (28.02) | Сейчас (02.03) | Изменение |
|-----------|------------------------|----------------|-----------|
| app.py | 1 149 строк (монолит) | 264 строк (bootstrap) | ✅ **Декомпозирован** |
| Модулей | Не оценено | 13 фокусированных | ✅ Хорошо |
| Ruff violations | Не указано | 202 (99 fixable) | ⚠️ Базовый уровень |
| Тесты | pytest не запускался | 292 passed, 5 skipped | ✅ Работают |
| Widget-дублирование | Выявлено | Сохраняется | ⚠️ Не исправлено |
| Два фронтенда | Выявлено | Сохраняется | ⚠️ Не исправлено |
| MCP-интеграция | Заглушки | JSON-RPC клиент готов | ✅ Улучшено |
| Per-asset данные | Только ETH | BTC/ETH/SOL/BNB/ARB | ✅ Улучшено |
| Per-coin сессии | Не было | Реализовано (frontend) | ✅ Новое |

---

## 9) Итоговая оценка

```
┌─────────────────────────────────────────────────────┐
│         PRODUCTION READINESS: 52/100                │
│         ████████████████████████████░░░░░░░░░░░░░░  │
│                                                     │
│  Уровень: EARLY STAGING                            │
│                                                     │
│  Готово к:                                          │
│    ✅ Внутренние демо и презентации                 │
│    ✅ Девелоперское тестирование                    │
│    ✅ POC для инвесторов/партнёров                  │
│                                                     │
│  Не готово к:                                       │
│    ❌ Публичный production-деплой                   │
│    ❌ Реальная торговля                             │
│    ❌ Multi-user production нагрузка                │
│                                                     │
│  Критические блокеры:                               │
│    1. Персистентное хранение (Redis + PostgreSQL)   │
│    2. Реальный execution layer                      │
│    3. CI/CD pipeline + Docker                       │
└─────────────────────────────────────────────────────┘
```

**Прогноз:** при реализации Phase 1–3 (≈2–3 недели) скоринг вырастет до **75–80/100** (production-ready для MVP). Phase 4 доведёт до **85–90/100** (полноценный production).
