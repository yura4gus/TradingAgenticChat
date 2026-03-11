# Документ на внедрение: LangGraph + Temporal + LangSmith + Deterministic Backend Layer

**Дата:** 2026-03-11
**Версия проекта:** v0.5.0
**Статус:** Аудит завершён, план готов к обсуждению

---

## 1. Резюме текущей архитектуры

### Что есть сейчас

| Слой | Реализация | Файлы |
|------|-----------|-------|
| **Orchestration** | `AgentOrchestrator` — ручной dispatch по scenario name, `_safe_call` + `_parallel_fetch` с retry | `agents/orchestrator.py` (675 строк) |
| **Workflows** | Отдельные модули (dashboard, analysis, trade_plan, rebalance, compare) — линейная последовательность вызовов | `workflows/*.py` (5 файлов) |
| **Activities** | Атомарные операции (LLM summary, market data, risk, whale, widget assembly, process flow) | `activities/*.py` (8 файлов) |
| **Routing** | Declarative route table → intent resolution → handler dispatch | `chat/command_router.py`, `chat/intent_router.py` |
| **State** | In-memory `CoinSession` + `StorageBackend` (Memory/Redis) + PostgreSQL fallback | `runtime/session/state.py`, `chat/storage.py` |
| **Billing** | Deterministic credit lifecycle: authorize → execute → charge → emit → ledger | `chat/billing.py`, `credits/manager.py` |
| **Tracing** | `handler_span` (44 usages), `workflow_span` (16 usages), `PipelineTrace` + `StageTrace` | `runtime/guards.py`, `agents/contracts.py` |
| **LLM** | Multi-provider: Claude → Qwen → Demo с auto-fallback | `llm/factory.py`, `llm/provider.py` |
| **Data** | MCP Bus (8 провайдеров) — composite, technical, sentiment, onchain, price, market data | `mcp_bus/*.py` |
| **Frontend** | React 18 + Socket.IO + Recoil, 30+ виджетов | `frontend-vike/` |

### Ключевые контракты

```
PipelinePlan → AgentOrchestrator.execute() → PipelineRun
  ├── AgentResult (per-agent normalized output)
  ├── WidgetJob (assembly instruction)
  ├── PipelineTrace / StageTrace (observability)
  └── RetryPolicy (max_retries, backoff, fallback_to_demo)
```

---

## 2. GAP-анализ: текущие проблемы → технологии

### 2.1 LangGraph — Orchestration Layer

**Текущая боль:**

| # | Проблема | Где в коде | Как проявляется |
|---|----------|-----------|-----------------|
| G1 | **Хардкод сценариев** — 12 `_exec_*` методов в `AgentOrchestrator` с ручным dispatch dict | `agents/orchestrator.py:47-61` | Добавление нового сценария = новый метод + запись в dict + новый workflow. Нет композиции, нет переиспользования шагов |
| G2 | **Нет conditional branching** — все пути линейные или parallel, нет "если X то пропускаем Y" | `workflows/*.py` | Невозможно сделать: "если sentiment negative → пропустить trade plan и показать risk warning" |
| G3 | **Нет human-in-the-loop как первого класса** — confirm/cancel обрабатывается через отдельные context routes | `chat/command_router.py:CONTEXT_ROUTES` | `confirm_setup`, `cancel_order` — это отдельные intent'ы, не часть графа выполнения |
| G4 | **Нет streaming промежуточных шагов** — прогресс эмулируется через `process_step.py`, не из runtime | `chat/process_step.py`, `activities/process_flow.py` | Frontend получает pre-defined steps, а не реальные stage transitions |
| G5 | **State management между шагами — ручной** — `AnalysisContext` передаётся вручную, нет persistence между шагами | `agents/contracts.py:97-111` | Если процесс упал на stage 3, нельзя возобновить с stage 3 — только restart |
| G6 | **Нет версионирования графов** — изменение pipeline ломает in-flight сессии | Весь `agents/orchestrator.py` | При деплое новой версии все текущие пайплайны инвалидируются |

**Что закрывает LangGraph:**

| Проблема | LangGraph решение |
|----------|------------------|
| G1 | **StateGraph** — каждый сценарий описывается как граф узлов. Добавление шага = новый node + edge. Композиция через subgraphs |
| G2 | **Conditional edges** — `add_conditional_edges(node, routing_function)`. Динамический роутинг на основе текущего state |
| G3 | **Interrupt / human-in-the-loop** — `interrupt_before` / `interrupt_after` на любом node. Пользователь подтверждает → граф продолжает |
| G4 | **Streaming** — нативный `stream()` / `astream()` с событиями по каждому node transition |
| G5 | **Checkpointer** — `MemorySaver` / `PostgresSaver` / `RedisSaver`. State сохраняется после каждого шага, можно resume |
| G6 | **Graph versioning** — через thread_id + checkpoint_id. Старые графы завершаются по своей версии |

**Конкретная имплементация:**

```python
# Вместо 675-строчного AgentOrchestrator:
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

class DashboardState(TypedDict):
    asset: str
    price_context: str
    quick_stats: dict | None
    market_mood: dict | None
    flow_pressure: dict | None
    levels: dict | None
    indicators: dict | None
    whale_tracker: dict | None
    trace: PipelineTrace

dashboard_graph = StateGraph(DashboardState)
dashboard_graph.add_node("fetch_price", fetch_quick_stats)
dashboard_graph.add_node("parallel_data", fetch_parallel_data)
dashboard_graph.add_node("assemble_widgets", build_widget_payloads)
dashboard_graph.add_edge("fetch_price", "parallel_data")
dashboard_graph.add_edge("parallel_data", "assemble_widgets")
dashboard_graph.add_edge("assemble_widgets", END)

# Trade plan с human-in-the-loop:
trade_graph = StateGraph(TradeState)
trade_graph.add_node("snapshot", build_snapshot)
trade_graph.add_node("generate_plan", generate_trade_plan)
trade_graph.add_node("confirm", present_for_confirmation)  # interrupt_before
trade_graph.add_node("execute", execute_trade)
trade_graph.add_conditional_edges("generate_plan", check_risk_level, {
    "high_risk": "risk_warning",
    "acceptable": "confirm",
})
```

**Файлы, которые заменяются/рефакторятся:**

| Текущий файл | Действие |
|-------------|----------|
| `agents/orchestrator.py` | Заменяется на набор LangGraph StateGraph'ов |
| `agents/contracts.py` | `PipelinePlan` → LangGraph State schemas. `PipelineTrace` остаётся |
| `agents/planner.py` | Рефакторится — plan → graph selection |
| `workflows/*.py` | Каждый workflow → один StateGraph |
| `activities/*.py` | Становятся node functions в графах |
| `chat/process_step.py` | Заменяется на LangGraph streaming events |

---

### 2.2 Temporal — Durable Execution Layer

**Текущая боль:**

| # | Проблема | Где в коде | Как проявляется |
|---|----------|-----------|-----------------|
| T1 | **Нет durability** — если сервер упал во время пайплайна, вся работа потеряна | `agents/orchestrator.py:_safe_call` | Retry только внутри процесса. Kill процесса = потеря state |
| T2 | **In-memory sessions теряются** — даже с Redis, нет гарантии atomicity длинных операций | `runtime/session/state.py:_backend` | Redis хранит state, но не execution progress. Restart = повторный запуск с нуля |
| T3 | **Background jobs отсутствуют** — нет способа запустить "portfolio rebalance check каждый час" | Нигде | Всё реактивное — только по команде пользователя |
| T4 | **Parallel sessions не изолированы** — один пользователь может запустить dashboard + trade plan, и они разделяют state | `runtime/session/state.py:coin_locks` | Async locks предотвращают race condition, но не обеспечивают execution isolation |
| T5 | **Нет scheduled workflows** — нет cron-like execution для alerts, periodic analysis | Нигде | Price alerts, daily summary, position monitoring — всё вручную |
| T6 | **Retry policy примитивный** — простой exponential backoff, нет dead letter queue, нет visibility в failed tasks | `agents/contracts.py:RetryPolicy` | `max_retries=1, backoff=0.5s` — hardcoded. Нет escalation, нет DLQ |

**Что закрывает Temporal:**

| Проблема | Temporal решение |
|----------|-----------------|
| T1 | **Durable execution** — workflow state персистится в Temporal server. Crash → automatic resume с точки прерывания |
| T2 | **Workflow-as-unit-of-work** — каждый запрос пользователя = один workflow run. State гарантированно consistent |
| T3 | **Scheduled workflows** — `client.start_workflow(schedule=...)`. Portfolio check, price alerts, daily alpha — как cron |
| T4 | **Workflow isolation** — каждый workflow run изолирован. Parallel sessions = parallel workflow runs с разными workflow IDs |
| T5 | **Temporal schedules + signals** — периодические проверки + ability to send signals to running workflows |
| T6 | **Advanced retry + visibility** — настраиваемые retry policies, Temporal Web UI для monitoring failed activities, automatic DLQ |

**Конкретная имплементация:**

```python
# Temporal workflow для trade plan
from temporalio import workflow, activity
from temporalio.common import RetryPolicy
from datetime import timedelta

@activity.defn
async def build_snapshot(asset: str, user_id: str) -> dict:
    """Activity: build context snapshot from MCP providers."""
    mcp = MCPOrchestrator()
    return await build_snapshot(asset=asset, user_id=user_id, mcp=mcp)

@activity.defn
async def generate_plan(snapshot: dict, profile: dict) -> dict:
    """Activity: generate trade plan via LLM agent."""
    agent = create_agent(profile)
    return await agent.generate_plan(snapshot)

@workflow.defn
class TradePlanWorkflow:
    @workflow.run
    async def run(self, input: TradePlanInput) -> TradePlanOutput:
        # Step 1: Build snapshot (retry up to 3 times)
        snapshot = await workflow.execute_activity(
            build_snapshot,
            args=[input.asset, input.user_id],
            start_to_close_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(maximum_attempts=3),
        )

        # Step 2: Generate plan
        plan = await workflow.execute_activity(
            generate_plan,
            args=[snapshot, input.profile],
            start_to_close_timeout=timedelta(seconds=60),
            retry_policy=RetryPolicy(maximum_attempts=2),
        )

        # Step 3: Wait for user confirmation (human-in-the-loop via signal)
        confirmed = await workflow.wait_condition(
            lambda: self._user_confirmed is not None,
            timeout=timedelta(minutes=10),
        )

        if not confirmed or not self._user_confirmed:
            return TradePlanOutput(status="cancelled")

        # Step 4: Execute trade
        result = await workflow.execute_activity(
            execute_trade,
            args=[plan, input.user_id],
            start_to_close_timeout=timedelta(seconds=15),
        )
        return TradePlanOutput(status="executed", result=result)

    @workflow.signal
    async def confirm(self, confirmed: bool):
        self._user_confirmed = confirmed

# Scheduled workflow для daily alpha
@workflow.defn
class DailyAlphaWorkflow:
    @workflow.run
    async def run(self, input: DailyAlphaInput) -> None:
        # Runs on schedule, e.g., every day at 08:00 UTC
        for asset in input.watchlist:
            alpha = await workflow.execute_activity(
                compute_daily_alpha, args=[asset],
                start_to_close_timeout=timedelta(seconds=120),
            )
            await workflow.execute_activity(
                send_alpha_notification, args=[input.user_id, alpha],
                start_to_close_timeout=timedelta(seconds=10),
            )
```

**Файлы, которые рефакторятся:**

| Текущий файл | Действие |
|-------------|----------|
| `activities/*.py` | Оборачиваются в `@activity.defn` — становятся Temporal activities |
| `workflows/*.py` | Оборачиваются в `@workflow.defn` — становятся Temporal workflows |
| `agents/orchestrator.py` | `_safe_call` → заменяется Temporal retry policy |
| `runtime/session/state.py` | Session state → Temporal workflow state (для execution). User profile остаётся в Redis/PG |
| `chat/billing.py` | Billing → Temporal activity с idempotency через workflow ID |

---

### 2.3 LangSmith — Observability & Evaluation

**Текущая боль:**

| # | Проблема | Где в коде | Как проявляется |
|---|----------|-----------|-----------------|
| O1 | **Tracing — homebrew** — `handler_span` и `workflow_span` это обёртки вокруг structured logging | `runtime/guards.py` | Нет unified trace view. Нельзя увидеть полный путь request → intent → workflow → activities → LLM calls → response |
| O2 | **LLM calls не трейсятся** — нет visibility в prompt, tokens, latency, cost per LLM call | `llm/provider.py` | При проблемах с LLM ответами — нельзя посмотреть что отправлялось и что вернулось |
| O3 | **Нет evaluation pipeline** — нет способа сравнить качество ответов между версиями agent промптов | `agents/*.py` | Изменение промпта агента → нет regression testing на качество |
| O4 | **Нет cost tracking per request** — `StageTrace.latency_ms` есть, а token count / cost нет | `agents/contracts.py:StageTrace` | Нельзя ответить: "сколько стоит один dashboard request в API calls?" |
| O5 | **PipelineTrace — не persistent** — trace живёт в памяти, не экспортируется | `agents/contracts.py:PipelineTrace` | После завершения request — trace теряется. Нельзя проанализировать patterns позже |
| O6 | **Нет A/B testing** — нельзя сравнить два промпта агента на одних данных | Нигде | Каждое изменение промпта = blind deployment |

**Что закрывает LangSmith:**

| Проблема | LangSmith решение |
|----------|------------------|
| O1 | **End-to-end tracing** — автоматический trace от request до response, включая все nested calls |
| O2 | **LLM call tracing** — каждый вызов LLM автоматически логируется: prompt, completion, tokens, latency, cost |
| O3 | **Evaluation datasets + evaluators** — создание golden datasets, automated evaluation, regression tests |
| O4 | **Cost tracking** — per-run token usage и cost calculation из коробки |
| O5 | **Persistent traces** — все traces хранятся в LangSmith cloud/self-hosted, queryable, searchable |
| O6 | **Experiments** — A/B comparison runs на одном dataset с разными prompt versions |

**Конкретная имплементация:**

```python
# Минимальная интеграция — обёртка LLM provider
import langsmith
from langsmith import traceable

# Оборачиваем существующий LLM provider
class TracedLLMProvider(LLMProvider):
    def __init__(self, inner: LLMProvider):
        self._inner = inner

    @traceable(run_type="llm", name="trading_chat_llm")
    async def generate(self, messages, **kwargs):
        return await self._inner.generate(messages, **kwargs)

# Оборачиваем orchestrator
@traceable(run_type="chain", name="agent_pipeline")
async def execute_pipeline(scenario: str, asset: str, **kwargs):
    orchestrator = AgentOrchestrator()
    plan = create_plan(scenario)
    return await orchestrator.execute(plan, asset_symbol=asset, **kwargs)

# Оборачиваем MCP providers
@traceable(run_type="tool", name="mcp_fetch")
async def traced_mcp_call(provider: str, method: str, **kwargs):
    return await mcp.call(provider, method, **kwargs)

# Evaluation: автоматическая оценка качества trade plans
from langsmith.evaluation import evaluate

def plan_quality_evaluator(run, example):
    """Оценивает качество trade plan по набору критериев."""
    output = run.outputs
    score = 0
    if output.get("entry_price"): score += 1
    if output.get("stop_loss"): score += 1
    if output.get("take_profit"): score += 1
    if output.get("risk_reward_ratio", 0) >= 2: score += 1
    if output.get("confidence", 0) >= 0.7: score += 1
    return {"score": score / 5}

# Запуск evaluation
results = evaluate(
    execute_pipeline,
    data="trade_plan_golden_set",
    evaluators=[plan_quality_evaluator],
    experiment_prefix="v0.5.1_new_prompts",
)
```

**Файлы, которые дополняются:**

| Текущий файл | Действие |
|-------------|----------|
| `llm/provider.py` | Добавляется `@traceable` wrapper |
| `llm/factory.py` | `create_llm_provider()` оборачивает в `TracedLLMProvider` |
| `agents/orchestrator.py` | `execute()` и `_safe_call()` получают `@traceable` |
| `mcp_bus/orchestrator.py` | Каждый MCP call трейсится |
| `runtime/guards.py` | `handler_span` / `workflow_span` → заменяются на LangSmith traces |
| `agents/contracts.py` | `PipelineTrace` → экспортируется в LangSmith как custom metadata |

---

### 2.4 Deterministic Backend Data Layer

**Текущая боль:**

| # | Проблема | Где в коде | Как проявляется |
|---|----------|-----------|-----------------|
| D1 | **Demo data без маркировки** — `DemoLLMProvider` и mock providers возвращают fake prices без warning | `mock/scenarios.py`, `llm/demo.py` | Пользователь может получить fake price и принять торговое решение на его основе |
| D2 | **Prices не кэшируются** — каждый MCP call идёт на endpoint, нет shared price cache | `mcp_bus/price_fetcher.py` | Dashboard + Trade Plan запрошенные одновременно = два независимых price fetch |
| D3 | **Session state — mixed concerns** — `CoinSession` хранит и UI state, и business state, и execution state | `runtime/session/models.py` | `positions`, `trade_setups`, `pending_plan`, `flow_state`, `pipeline_summary` — всё в одном dict |
| D4 | **Credits в session** — `credits_balance` живёт в `UserProfile` в session, sync to PG через `update_profile` | `chat/billing.py`, `runtime/session/state.py` | Race condition при параллельных charge — lock помогает, но архитектурно неверно |
| D5 | **Orders/positions — нет single source of truth** — позиции берутся из financial layer, но кэшируются в session | `execution/financial_layer.py`, `runtime/session/models.py` | Stale position data если financial layer обновился, а session cache — нет |
| D6 | **Нет event sourcing** — billing ledger есть, но всё остальное (orders, positions, setups) — mutable state | `chat/billing.py:_append_session_ledger` | Нельзя ответить: "какие были setup'ы час назад?" — только текущий snapshot |
| D7 | **KNOWN_ASSETS — hardcoded** — список активов захардкожен в `state.py` | `runtime/session/state.py:47-53` | Добавление нового актива = code change + deploy |

**Что закрывается нормальным backend truth layer:**

| Проблема | Решение |
|----------|---------|
| D1 | **Data mode indicator** — каждый response содержит `data_mode: "live" | "demo" | "cached"`. Frontend показывает badge |
| D2 | **Price cache service** — Redis-backed TTL cache для prices. Все MCP calls идут через cache. TTL = 5-15 секунд для live prices |
| D3 | **State separation** — `UIState` (flow_state, pipeline_summary) vs `BusinessState` (positions, setups, balances) vs `ExecutionState` (pending orders, confirmations) |
| D4 | **Credits → PostgreSQL as primary** — балансы читаются/пишутся в PG. Session хранит readonly cache. Charge = PG transaction |
| D5 | **Financial layer → authoritative** — positions/orders ВСЕГДА из financial layer API. Session хранит cached copy с TTL |
| D6 | **Event log** — каждое бизнес-событие (setup created, plan generated, order placed, position opened) логируется как immutable event |
| D7 | **Asset registry → backend service** — список активов из API endpoint, кэшируется с TTL |

**Конкретная имплементация:**

```python
# 1. Price Cache Service
class PriceCacheService:
    """Deterministic price layer — single source of truth for all components."""

    def __init__(self, redis: Redis, mcp: MCPOrchestrator, default_ttl: int = 10):
        self._redis = redis
        self._mcp = mcp
        self._ttl = default_ttl

    async def get_price(self, asset: str) -> PriceSnapshot:
        cache_key = f"price:{asset.upper()}"
        cached = await self._redis.get(cache_key)
        if cached:
            return PriceSnapshot.from_json(cached, source="cache")

        live = await self._mcp.get_quick_stats(asset)
        if live:
            snapshot = PriceSnapshot.from_mcp(live, source="live")
            await self._redis.setex(cache_key, self._ttl, snapshot.to_json())
            return snapshot

        return PriceSnapshot.demo(asset, source="demo")  # Явно помечен как demo

# 2. State Separation
@dataclass
class BusinessState:
    """Deterministic business state — backed by PostgreSQL."""
    positions: dict[str, Position]
    trade_setups: dict[str, TradeSetup]
    credits_balance: int
    subscription_tier: str

@dataclass
class UIState:
    """Ephemeral UI state — in-memory or Redis."""
    flow_state: str
    pipeline_summary: str
    active_widgets: list[str]
    process_steps: list[ProcessStep]

@dataclass
class ExecutionState:
    """Pending operations — Temporal workflow state."""
    pending_orders: list[PendingOrder]
    awaiting_confirmation: list[str]  # workflow IDs

# 3. Credits → PG Primary
class CreditService:
    """Credits managed in PostgreSQL — session is readonly cache."""

    async def charge(self, user_id: str, task_type: str, idempotency_key: str) -> ChargeResult:
        async with self._pg.transaction():
            balance = await self._pg.fetchval(
                "SELECT credits_balance FROM users WHERE id = $1 FOR UPDATE",
                user_id,
            )
            cost = TASK_COSTS[task_type]
            if balance < cost:
                return ChargeResult(success=False, reason="insufficient_credits")
            await self._pg.execute(
                "UPDATE users SET credits_balance = credits_balance - $1 WHERE id = $2",
                cost, user_id,
            )
            await self._pg.execute(
                "INSERT INTO credit_ledger (user_id, task_type, amount, balance_after, idempotency_key) "
                "VALUES ($1, $2, $3, $4, $5)",
                user_id, task_type, -cost, balance - cost, idempotency_key,
            )
            return ChargeResult(success=True, balance_after=balance - cost)
```

**Файлы, которые рефакторятся:**

| Текущий файл | Действие |
|-------------|----------|
| `mcp_bus/price_fetcher.py` | Оборачивается в `PriceCacheService` |
| `runtime/session/models.py` | `CoinSession` → разделяется на `BusinessState` + `UIState` |
| `chat/billing.py` | `charge_task()` → PG-backed `CreditService.charge()` |
| `credits/manager.py` | Логика стоимости остаётся, но deduction → через PG |
| `execution/financial_layer.py` | Positions/orders → всегда authoritative, session = cache with TTL |
| `runtime/session/state.py` | `KNOWN_ASSETS` → asset registry service |
| `chat/database.py` | Расширяется: event log table, asset registry, credit transactions |

---

## 3. Архитектура после внедрения

```
┌─────────────────────────────────────────────────────────┐
│                    Frontend (React 18)                   │
│          Socket.IO ←→ Streaming Events + Widgets        │
└────────────────────────┬────────────────────────────────┘
                         │
┌────────────────────────▼────────────────────────────────┐
│               FastAPI + Socket.IO Gateway               │
│         Intent Router → Command Router → Dispatch       │
└────────────────────────┬────────────────────────────────┘
                         │
          ┌──────────────┼──────────────┐
          │              │              │
          ▼              ▼              ▼
┌─────────────┐ ┌──────────────┐ ┌─────────────┐
│  LangGraph  │ │   Temporal   │ │  LangSmith  │
│ State Graphs│ │  Workflows   │ │   Tracing   │
│             │ │              │ │             │
│ • Dashboard │ │ • Trade exec │ │ • LLM calls │
│ • Analysis  │ │ • Background │ │ • Pipelines │
│ • Trade plan│ │ • Scheduled  │ │ • MCP calls │
│ • Rebalance │ │ • Retry/DLQ  │ │ • Eval runs │
│ • Compare   │ │ • Signals    │ │ • Cost calc │
│             │ │              │ │             │
│ Checkpoints │ │ Durable State│ │ Persistent  │
│ (Redis/PG)  │ │ (Temporal DB)│ │ Traces      │
└──────┬──────┘ └──────┬───────┘ └─────────────┘
       │               │
       └───────┬───────┘
               │
┌──────────────▼──────────────────────────────────────────┐
│            Deterministic Backend Data Layer              │
│                                                         │
│  ┌──────────┐  ┌──────────┐  ┌────────────┐            │
│  │PostgreSQL│  │  Redis    │  │ MCP Bus    │            │
│  │          │  │          │  │ (8 provs)  │            │
│  │• Credits │  │• Price   │  │            │            │
│  │• Profiles│  │  cache   │  │• Technical │            │
│  │• Events  │  │• Sessions│  │• Sentiment │            │
│  │• Ledger  │  │• Rate    │  │• Onchain   │            │
│  │• Assets  │  │  limits  │  │• Price     │            │
│  │• History │  │• UI state│  │• Composite │            │
│  └──────────┘  └──────────┘  └────────────┘            │
│                                                         │
│  Rule: LLM interprets & explains. Backend owns truth.   │
└─────────────────────────────────────────────────────────┘
```

### Разделение ответственности: LangGraph vs Temporal

| Аспект | LangGraph | Temporal |
|--------|-----------|---------|
| **Что делает** | Orchestration логики агентов внутри одного request | Durable execution долгих / фоновых / scheduled процессов |
| **State** | In-request state graph (checkpointed for resume) | Cross-request workflow state (durable across restarts) |
| **Пример** | Dashboard pipeline: fetch → parallel → assemble → respond | Trade execution: plan → confirm → execute → monitor position |
| **Lifetime** | Секунды — минуты | Минуты — дни — недели |
| **Failure** | Retry внутри графа, conditional fallback | Automatic retry с persistence, dead letter queue |
| **Human-in-the-loop** | `interrupt_before` для inline confirmation | `workflow.signal` для async confirmation (user может уйти и вернуться) |

**Правило:** Если процесс нужно пережить restart сервера → Temporal. Если процесс интерактивный и живёт внутри одного request → LangGraph.

---

## 4. План внедрения по фазам

### Phase 1: LangSmith (1-2 недели) — ПЕРВЫМ

**Почему первым:** Даёт visibility в текущую систему ДО начала рефакторинга. Все последующие изменения будут observable.

**Шаги:**

1. `pip install langsmith` + env vars (`LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`)
2. Обернуть `LLMProvider.generate()` в `@traceable`
3. Обернуть `AgentOrchestrator.execute()` в `@traceable`
4. Обернуть MCP bus calls в `@traceable`
5. Заменить `handler_span` / `workflow_span` на LangSmith traces
6. Создать первый evaluation dataset (10-20 golden examples для dashboard + trade plan)
7. Настроить LangSmith project, dashboards, alerts

**Риск:** Минимальный. Additive change, не ломает существующий код.

**Метрика успеха:** Видим полный trace от user message до response в LangSmith UI.

---

### Phase 2: Deterministic Backend Layer (2-3 недели)

**Почему вторым:** Фиксирует data layer ДО переноса orchestration. Все последующие графы будут работать с правильными данными.

**Шаги:**

1. **Price Cache Service** — Redis-backed, TTL=10s для live, маркировка `data_mode`
2. **Credits → PG primary** — refactor `charge_task()` на PG transactions, session = read cache
3. **State separation** — split `CoinSession` на `BusinessState` (PG) + `UIState` (Redis/memory)
4. **Asset registry** — `KNOWN_ASSETS` → API endpoint с кэшированием
5. **Event log table** — immutable event log для audit trail (setup created, plan generated, order placed)
6. **Data mode badge** — frontend показывает "LIVE" / "DEMO" / "CACHED" на каждом виджете

**Миграция:** PostgreSQL schema migration (новые таблицы: `events`, `asset_registry`, `price_cache_log`).

**Метрика успеха:** Ноль случаев "пользователь принял решение на demo данных не зная об этом".

---

### Phase 3: LangGraph (3-4 недели)

**Почему третьим:** Самый большой рефакторинг. К этому моменту есть observability (Phase 1) и правильный data layer (Phase 2).

**Шаги:**

1. **Prototype** — один сценарий (dashboard) как StateGraph
2. **Validate** — сравнить latency/quality с текущей реализацией через LangSmith
3. **Migrate scenarios** — по одному: dashboard → analysis → trade_plan → rebalance → compare
4. **Add conditional edges** — risk-based routing (high risk → warning, low → direct execute)
5. **Add human-in-the-loop** — trade plan confirmation через `interrupt_before`
6. **Add streaming** — replace `process_step.py` на LangGraph stream events
7. **Checkpointer** — PostgresSaver для resume after failure

**Миграция:** Постепенная. Каждый сценарий мигрирует независимо. `AgentOrchestrator` dispatch dict уменьшается с каждым перенесённым сценарием.

**Метрика успеха:** `agents/orchestrator.py` удалён. Все сценарии — StateGraphs.

---

### Phase 4: Temporal (3-4 недели, параллельно с Phase 3)

**Почему параллельно:** Temporal решает другой слой (durable execution), не зависит от LangGraph напрямую.

**Шаги:**

1. **Setup Temporal** — self-hosted или Temporal Cloud. Docker-compose для dev
2. **First workflow** — Trade execution (plan → confirm → execute → monitor)
3. **Background jobs** — Price alerts, position monitoring, daily alpha
4. **Scheduled workflows** — Cron-like: daily summary, portfolio health check
5. **Billing as activity** — `charge_task()` → Temporal activity с automatic retry
6. **Signal integration** — frontend confirm/cancel → Temporal signal to workflow
7. **Temporal Web UI** — monitoring, failed workflow visibility, manual retry

**Миграция:** Новый сервис (Temporal Worker). Existing code вызывает `client.start_workflow()` вместо прямого `await workflow.run()`.

**Метрика успеха:** Trade plan flow переживает server restart. Daily alpha работает по расписанию.

---

## 5. Зависимости и порядок

```
Phase 1 (LangSmith)          Phase 2 (Backend Layer)
    │                              │
    │  ┌───────────────────────────┘
    │  │
    ▼  ▼
Phase 3 (LangGraph) ←──────── Phase 4 (Temporal)
                                    │
                                    ▼
                    Phase 5 (Neo4j — будущее)
```

- Phase 1 и Phase 2 — **параллельно** (разные люди/области)
- Phase 3 — **после** Phase 1 + Phase 2 (нужен observability + правильный data layer)
- Phase 4 — **параллельно** с Phase 3 (разные слои)
- Phase 5 — **после** Phase 3 + Phase 4 (graph memory поверх stable orchestration)

---

## 6. Инфраструктурные требования

### Новые сервисы

| Сервис | Для чего | Deployment |
|--------|---------|------------|
| **Temporal Server** | Workflow execution engine | Docker / K8s (self-hosted) или Temporal Cloud |
| **Temporal Worker** | Executes activities | Python процесс рядом с основным сервисом |
| **LangSmith** | Tracing & evaluation | Cloud (langsmith.com) или self-hosted |
| **PostgreSQL** | Уже есть (optional → required) | Существующий, расширить schema |
| **Redis** | Уже есть (optional → required) | Существующий, использовать для price cache |

### Новые зависимости (Python)

```toml
# pyproject.toml additions
[project.dependencies]
langgraph = ">=0.2.0"
langsmith = ">=0.1.0"
temporalio = ">=1.7.0"

[project.optional-dependencies]
temporal = ["temporalio>=1.7.0"]
langgraph = ["langgraph>=0.2.0", "langgraph-checkpoint-postgres>=0.1.0"]
langsmith = ["langsmith>=0.1.0"]
```

### Новые env vars

```bash
# LangSmith
LANGSMITH_API_KEY=ls-...
LANGSMITH_PROJECT=ratexai-trading-chat
LANGSMITH_TRACING_V2=true

# Temporal
TEMPORAL_HOST=localhost:7233
TEMPORAL_NAMESPACE=ratexai
TEMPORAL_TASK_QUEUE=trading-chat

# Backend layer (existing vars become required)
REDIS_URL=redis://localhost:6379/0          # required (was optional)
DATABASE_URL=postgresql://...               # required (was optional)
```

---

## 7. Риски и митигация

| Риск | Вероятность | Импакт | Митигация |
|------|------------|--------|-----------|
| LangGraph breaking changes (pre-1.0) | Средняя | Высокий | Pinned versions, abstraction layer, integration tests |
| Temporal operational complexity | Средняя | Средний | Start with Temporal Cloud, migrate to self-hosted later |
| LangSmith vendor lock-in | Низкая | Средний | `@traceable` wrapper → can swap to OpenTelemetry later |
| Migration regression (orchestrator rewrite) | Высокая | Высокий | Phase 1 (LangSmith) даёт baseline metrics. A/B comparison per scenario |
| Latency increase (new hops) | Средняя | Средний | LangGraph — in-process, minimal overhead. Temporal — async, не на hot path |
| Redis/PG now required | Низкая | Низкий | Docker-compose for dev, already optional in prod |

---

## 8. Метрики успеха (KPI)

### Phase 1 — LangSmith

- [ ] 100% LLM calls visible в LangSmith traces
- [ ] End-to-end trace от user message до response
- [ ] Первый evaluation dataset (20+ examples)
- [ ] Cost per request visible в dashboard

### Phase 2 — Backend Layer

- [ ] Zero demo-data-without-warning incidents
- [ ] Credits — PG-backed, atomic transactions
- [ ] Price cache hit rate > 80%
- [ ] Event log для всех business events

### Phase 3 — LangGraph

- [ ] `agents/orchestrator.py` удалён
- [ ] Все 12 сценариев = StateGraphs
- [ ] Human-in-the-loop для trade plan confirmation
- [ ] Conditional routing (risk level → different path)
- [ ] Latency не хуже текущей (±10%)

### Phase 4 — Temporal

- [ ] Trade plan flow переживает server restart
- [ ] Daily alpha workflow на schedule
- [ ] Price alerts как background workflow
- [ ] Failed workflows visible в Temporal Web UI
- [ ] Billing idempotency через workflow ID

---

## 9. Будущее: Neo4j (Phase 5)

**Не делаем сейчас.** Делаем когда:

1. Orchestration stable (Phase 3 done)
2. Durable execution works (Phase 4 done)
3. Есть конкретный use case для graph memory

**Потенциальные use cases:**

| Use case | Описание |
|----------|---------|
| **Asset relationships** | BTC↔ETH correlation, SOL ecosystem tokens, cross-chain bridges |
| **Influencer → narrative → price** | Graph: @trader → publishes narrative → affects sentiment → price moves |
| **Portfolio intelligence** | "Почему мой портфель упал?" → graph traversal: positions → assets → events → root cause |
| **Explainable reasoning** | Agent decision trace как граф: data sources → analysis → conclusion |
| **GraphRAG** | Retrieval через graph traversal вместо vector similarity |

**Когда тянуть:**

```
IF (users ask "why did X happen?" frequently)
  AND (linear trace не даёт достаточного explanation)
  AND (есть cross-entity relationships: asset↔news↔influencer↔wallet)
THEN → Neo4j + GraphRAG
```

---

## 10. Appendix: Маппинг текущих файлов → новая архитектура

| Текущий файл | Phase | Действие | Новое расположение |
|-------------|-------|----------|-------------------|
| `agents/orchestrator.py` | 3 | **Удаляется** | `graphs/*.py` (LangGraph StateGraphs) |
| `agents/contracts.py` | 3 | **Рефакторится** | State schemas для LangGraph |
| `agents/planner.py` | 3 | **Рефакторится** | Graph selection logic |
| `workflows/*.py` | 3+4 | **Заменяются** | LangGraph graphs + Temporal workflows |
| `activities/*.py` | 3+4 | **Рефакторятся** | LangGraph nodes + Temporal activities |
| `runtime/guards.py` | 1 | **Рефакторится** | LangSmith `@traceable` |
| `runtime/session/state.py` | 2 | **Разделяется** | `BusinessState` (PG) + `UIState` (Redis) |
| `runtime/session/models.py` | 2 | **Разделяется** | `business/models.py` + `ui/models.py` |
| `chat/billing.py` | 2+4 | **Рефакторится** | PG-backed `CreditService` + Temporal activity |
| `chat/process_step.py` | 3 | **Удаляется** | LangGraph streaming events |
| `mcp_bus/price_fetcher.py` | 2 | **Оборачивается** | `PriceCacheService` |
| `llm/provider.py` | 1 | **Дополняется** | `@traceable` wrapper |
| `llm/factory.py` | 1 | **Дополняется** | `TracedLLMProvider` |
| `chat/database.py` | 2 | **Расширяется** | Event log, asset registry, credit transactions |
| `mock/scenarios.py` | 2 | **Дополняется** | `data_mode: "demo"` маркировка |
