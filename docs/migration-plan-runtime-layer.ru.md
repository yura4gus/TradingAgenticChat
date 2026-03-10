# Финальный скорректированный Migration Plan

> Создан: 2026-03-10
> Статус: В работе

## Контекст — что уже сделано

- `chat/actions.py` уже разрезан в `chat/actions/*`
- фронт уже разложен на `types / hooks / lib / components / styles`
- `ChatView.tsx` уже сильно уменьшен, но все еще крупный
- `widgets/html/*` уже модульные, `base.py` уже похудел
- тесты уже частично разложены, есть `tests/integration/*`
- главный проблемный backend-файл теперь не `chat/handlers.py`, а `chat/handlers/domain.py`
- `app.py` уже сильно меньше, но routing layer все еще жирный
- `runtime/` как единый слой еще не собран
- `session/state` логика все еще размазана между `chat/*` и `trading_chat/*`

---

## Порядок приоритетов

| Priority | Фаза | Статус |
|----------|-------|--------|
| 1 | `runtime/` как единый source of truth | **Готово** |
| 2 | Дочистка `chat/` до application layer | **Готово** |
| 3 | Разрезание `chat/handlers/domain.py` на services + thin handlers | **Готово** |
| 4 | Workflow layer для dashboard / analyze / trade_plan | **Готово** |
| 5 | Widget contracts/builders/renderers | **Готово** |
| 6 | Frontend на runtime contracts | **Готово** |
| 7 | Observability + contracts hardening | Ожидает |

---

## Phase 1. Собрать единый runtime layer ← ТЕКУЩАЯ

### Почему

Сейчас core runtime логика размазана между:

**Из `chat/`:**
- `session_adapter.py` — SessionAdapter ABC, InMemorySessionAdapter, context binding
- `session_state.py` — State management, storage backend, LLM/agent init
- `coin_session.py` — CoinSession dataclass (per-coin state)
- `context_session.py` — ContextSession dataclass (generalized CoinSession)
- `typed_session.py` — TypedSession typed facade over session dict
- `handler_context.py` — HandlerContext, handler_span context manager

**Из `trading_chat/`:**
- `contracts.py` — EventType, CommandType, TerminalStatus, EventEnvelope, CommandEnvelope
- `types.py` — Public type re-exports
- `guards.py` — Guards для invariants: bindings, terminal states, idempotency
- `event_store.py` — EventStore ABC, MemoryEventStore
- `read_models.py` — ContextReadModel, ReadModelStore
- `gateway.py` — FastAPI REST endpoints для v2 API

### Пока это не собрано — будут:
- дубли логов
- bleed между BTC / ETH / BNB
- автозапуски чужих монет
- плохой restore
- кривой hydration
- висящие process states

### Целевая структура

```
runtime/
  __init__.py
  contracts.py          ← из trading_chat/contracts.py
  types.py              ← из trading_chat/types.py
  guards.py             ← из trading_chat/guards.py

  session/
    __init__.py
    adapter.py           ← из chat/session_adapter.py
    state.py             ← из chat/session_state.py
    models.py            ← из chat/coin_session.py + chat/context_session.py
    bindings.py          ← из chat/typed_session.py

  requests/
    __init__.py
    context.py           ← из chat/handler_context.py
    lifecycle.py         ← (будущее: из chat/request_lifecycle.py)

  events/
    __init__.py
    event_store.py       ← из trading_chat/event_store.py
    read_models.py       ← из trading_chat/read_models.py
    gateway.py           ← из trading_chat/gateway.py
```

### Стратегия миграции

1. Создаем `runtime/` с новой структурой
2. Переносим код файлов в runtime/
3. Оставляем backward-compatible re-exports в старых файлах (chat/, trading_chat/)
4. Все существующие импорты продолжают работать
5. Постепенно обновляем импорты на новые пути

### Результат

После этого весь runtime/state живет только в `runtime/`.

---

## Phase 2. Дочистить chat/ до application layer

### Что уже есть

`chat/` уже неплохо разложен:
- `command_router.py`
- `intent_router.py`
- `help.py`, `billing.py`
- `message_bus.py`
- `setup_manager.py`
- `widget_contracts.py`
- `handlers/*`, `actions/*`

### Что делаем

1. Все обращения к session/state/context внутри `chat/*` переводим на `runtime/*`
2. `command_router.py` оставляем только как dispatch
3. `intent_router.py` только resolve intent
4. `chat/process/*` оставляем только как UI-facing process emission layer
5. Убираем любые локальные дубли runtime логики

### Результат

`chat/` становится тонким application layer, а не вторым runtime.

---

## Phase 3. Разрезать chat/handlers/domain.py

**Факт:** `domain.py` сейчас ~2071 строка — старый `handlers.py` просто переехал.

### Целевая структура

```
chat/services/
  dashboard_service.py
  analysis_service.py
  trade_service.py
  market_service.py
  portfolio_service.py
  orders_service.py
  summary_service.py
```

### Что уходит из domain.py

- data assembly
- widget payload preparation
- summary generation
- scenario orchestration
- повторяющиеся lifecycle куски

### Что остается в handlers

- принять запрос
- получить asset/profile/context
- вызвать service / workflow
- отправить результат

---

## Phase 4. Вынести тяжелые сценарии в workflow layer

### Целевая структура

```
workflows/
  dashboard_workflow.py
  analysis_workflow.py
  trade_plan_workflow.py
  rebalance_workflow.py
  compare_workflow.py

activities/
  market_data.py
  whale_data.py
  risk_data.py
  llm_summary.py
  widget_builders.py
  session_updates.py
```

### Что переводим первым

1. dashboard
2. analyze
3. trade_plan

---

## Phase 5. Довести widget architecture

### Целевая структура

```
widgets/
  contracts/
  builders/
  renderers/
```

Один widget type = один contract + один builder + один renderer.

---

## Phase 6. Frontend на runtime contracts

### Что делаем

1. Один source of truth для: active coin, active session, active request, widget stack, process state, completion state
2. Левую историю завязываем на runtime restore
3. Request trace / process UI делаем зависимыми от runtime process state
4. Убираем дубли логов и повторные statuses на уровне state model

---

## Phase 7. Contracts как обязательный слой

### Что описываем

- command routing contract
- handler contract
- session contract
- request lifecycle contract
- process state contract
- widget contract
- hydration/restore contract

### Где хранить

- `runtime/contracts.py`
- `chat/widget_contracts.py`
- `agents/contracts.py`

---

## Phase 8. Observability

### Что добавить

- `request_id`, `session_id`, `coin_context`
- `handler/service/workflow`, `stage`
- `completion`, `hydration`

### Куда

- routing, handlers, services, workflows
- widget builders, restore, background tasks
