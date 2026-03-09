# Agent Pipeline Architecture (Post-Widget Standardization)

Этот документ фиксирует следующий этап после UI/Widget-стандартизации: архитектурный рефакторинг полного AI pipeline от user prompt до финального набора виджетов.

## 1) Что есть сейчас (as-is)

Текущее состояние кода:

- Роутинг интентов: `app.py` (`_route_command`) + `templates/registry.py`.
- Исполнение шаблонов: `chat/actions.py::_execute_template` → `chat/handlers.py::TEMPLATE_HANDLERS`.
- Виджеты: HTML-рендереры в `widgets/html/*.py` с типизированными моделями `models/widgets.py`.
- Данные: `mcp_bus/orchestrator.py` (market/on-chain/social/trading), плюс fallback/demo.
- LLM-агент реально участвует в основном в `handle_trade_plan()` через `trade_agent.generate_plan()`.

Главные ограничения текущей версии:

1. Нет явного multi-agent orchestration слоя (router/planner/coordinator).
2. Нет формального контракта "какой агент заполняет какой виджет".
3. Большая часть виджетов заполняется MCP/mock, а не агентным reasoning-пайплайном.
4. Request stages есть, но они не отражают реальный DAG выполнения агентов.
5. E2E тестов на живой модели почти нет (в основном unit/smoke).

## 2) Target pipeline (to-be)

Целевой путь обработки запроса:

`User Query -> Intent Router -> Plan Builder -> Agent Orchestrator -> Widget Assembler -> Final Chat Response`

### 2.1 Этапы

1. **Intent Router**
   - Классифицирует запрос в сценарий (`dashboard`, `pre_trade`, `risk_overview`, `quick_research`, ...).
   - Определяет `asset scope`, `timeframe scope`, `urgency`, `execution intent`.

2. **Plan Builder (Planner)**
   - Строит execution plan как DAG (какие агенты, параллельно/последовательно).
   - Подбирает список обязательных/опциональных виджетов.
   - Фиксирует budget (credits, latency budget, token budget).

3. **Agent Orchestrator**
   - Запускает агентов по DAG.
   - Собирает артефакты в общий `AnalysisContext`.
   - Делает retries/fallback (например, на MCP-only режим).

4. **Widget Assembler**
   - Для каждого виджета запускает `widget prompt` + structured output validation.
   - Валидирует payload по `models/widgets.py` (или отдельным pydantic output models).
   - Рендерит HTML через `widgets/html/*`.

5. **Response Composer**
   - Собирает 1 assistant message (WidgetBatch).
   - Добавляет краткий итог + action buttons.
   - Публикует request state timeline, соответствующий фактическому plan execution.

## 3) Роли агентов (зоны ответственности)

Рекомендуемый baseline набор:

1. **Technical Analysis Agent**
   - Сигналы: trend, levels, indicators, momentum, volatility.
   - Отдает: `LevelsCard`, `IndicatorsCard`, technical части snapshot/setup.

2. **Onchain & Flow Agent**
   - Сигналы: whales, flow pressure, holder distribution, token safety flags.
   - Отдает: `FlowPressureCard`, `WhaleTrackerCard`, `TokenOnchainCard`.

3. **Sentiment & News Agent**
   - Сигналы: social mood, narratives, catalysts, macro/news impact.
   - Отдает: `MarketMoodCard`, `NarrativePulseCard`, `NewsCard`.

4. **Execution/Decision Agent**
   - Формирует trade setup, risk blocks, invalidation, actionability.
   - Отдает: `Setup`, `Confirm`, `DecisionTrace`, `RiskWarning`, `TradeReceipt`.

5. **Coordinator Agent (Router+Planner)**
   - Не делает глубокий анализ рынка, а управляет pipeline.
   - Отвечает за маршрутизацию, DAG, merge, приоритизацию виджетов.

## 4) Orchestration логика

### 4.1 Порядок выполнения (пример для `pre_trade`)

1. Router -> `pre_trade`.
2. Planner строит DAG:
   - Параллельно: `Technical Agent`, `Onchain Agent`, `Sentiment Agent`.
   - Последовательно после merge: `Execution Agent`.
3. Widget Assembler собирает:
   - `QUICK_STATS`, `LEVELS`, `INDICATORS`, `MARKET_MOOD`, `FLOW_PRESSURE`.
   - Затем `SETUP`, `CONFIRM`.
4. Response Composer отправляет единый батч.

### 4.2 Где parallel, где sequential

- **Parallel**: data-heavy независимые ветки (technical/onchain/sentiment).
- **Sequential**: когда есть dependency chain (`setup` зависит от merged context).
- **Direct call без orchestration**: простые быстрые команды (`orders`, `status`) с минимальным reasoning.

## 5) Data contracts: что приходит извне vs генерируется агентами

### 5.1 Внешние источники (MCP/API/backend)

- Рыночные данные (цена, объем, OHLCV, индикаторы-сырье).
- On-chain события/flows.
- News/social feed.
- Portfolio/orders/positions/execution state.

### 5.2 Генерация агентами (reasoning)

- Интеграция сигналов в выводы (thesis, scenarios, confidence).
- Trade decision logic (entry/SL/TP/invalidations/risk notes).
- Narrative synthesis и explainability.

### 5.3 Post-processing системой

- Нормализация чисел/форматов.
- Валидация schema.
- Confidence gating (например, если confidence < threshold, ограничить action widgets).

## 6) Карта widget prompts (v1)

Ниже карта "виджет -> ответственный агент -> prompt id -> input -> output schema":

| Widget | Agent Owner | Prompt ID | Input | Output |
|---|---|---|---|---|
| `QUICK_STATS` | Onchain & Flow Agent | `widget.quick_stats.v1` | market snapshot + asset | `QuickStatsCard` |
| `FLOW_PRESSURE` | Onchain & Flow Agent | `widget.flow_pressure.v1` | cex+dex flow aggregates | `FlowPressureCard` |
| `MARKET_MOOD` | Sentiment & News Agent | `widget.market_mood.v1` | social/news/funding | `MarketMoodCard` |
| `LEVELS` | Technical Agent | `widget.levels.v1` | OHLCV + TA features | `LevelsCard` |
| `INDICATORS` | Technical Agent | `widget.indicators.v1` | indicator set by timeframe | `IndicatorsCard` |
| `WHALE_TRACKER` | Onchain & Flow Agent | `widget.whale_tracker.v1` | onchain tx aggregates | `WhaleTrackerCard` |
| `TOKEN_ONCHAIN` | Onchain & Flow Agent | `widget.token_onchain.v1` | token contract + holders | `TokenOnchainCard` |
| `NARRATIVE_PULSE` | Sentiment & News Agent | `widget.narrative_pulse.v1` | topic/news clusters | `NarrativePulseCard` |
| `PORTFOLIO_ANALYSIS` | Execution/Decision Agent | `widget.portfolio_analysis.v1` | portfolio positions + pnl | `PortfolioAnalysisCard` |
| `BTC_ANALYSIS` | Coordinator (composite) | `widget.btc_analysis.v1` | merged context (TA+onchain+sentiment) | `BtcAnalysisCard` |
| `IDEA_CARD` | Execution/Decision Agent | `widget.idea_card.v1` | merged context + user profile | `SetupCard`-like model |
| `COMPARE` | Coordinator (composite) | `widget.compare.v1` | contexts for token A/B | compare schema |
| `RISK_WARNING` | Execution/Decision Agent | `widget.risk_warning.v1` | positions + risk limits | risk warning schema |
| `DECISION_TRACE` | Execution/Decision Agent | `widget.decision_trace.v1` | decision graph + factors | decision trace schema |
| `SETUP` / `CONFIRM` | Execution/Decision Agent | `widget.setup_confirm.v1` | merged context + profile + constraints | `TradePlan` + confirm schema |

Принцип: каждый `Prompt ID` должен иметь versioning и deterministic JSON schema validation.

## 7) Технический дизайн оркестратора

Рекомендуемые новые модули:

- `agents/router.py` — intent classification + scenario selection.
- `agents/planner.py` — build execution DAG.
- `agents/orchestrator.py` — run DAG, retries, fallback, tracing.
- `agents/contracts.py` — `AnalysisContext`, `AgentResult`, `WidgetJob`.
- `agents/widget_prompts.py` — registry prompt templates + schema bindings.
- `chat/pipeline.py` — единая точка запуска для `on_message`/`hot_command`.

Минимальный контракт:

```python
class AgentResult(BaseModel):
    agent: str
    status: Literal["ok", "partial", "failed"]
    confidence: float
    data: dict[str, Any]
    latency_ms: int

class WidgetJob(BaseModel):
    widget_type: str
    prompt_id: str
    owner_agent: str
    required_inputs: list[str]
    optional: bool = False
```

## 8) E2E тестирование агентного pipeline

### 8.1 Тесты уровня

1. **Contract tests**: каждый widget prompt -> валидный JSON schema.
2. **Scenario tests**: ключевые user journeys (`dashboard`, `pre_trade`, `risk_overview`, `quick_research`).
3. **Live model tests**: тот же сценарий, но с реальным provider (Sonnet).
4. **Resilience tests**: частичный отказ MCP, degraded mode.
5. **Performance tests**: p50/p95 latency по pipeline стадиям.

### 8.2 Live model контур (Sonnet)

- Env:
  - `LLM_PROVIDER=claude`
  - `ANTHROPIC_API_KEY=<real_key>`
  - `CLAUDE_MODEL=claude-sonnet-4-20250514` (или актуальная Sonnet версия)
- Прогонять отдельным marker (например, `pytest -m live_model`).
- Для каждого сценария фиксировать:
  - полноту заполнения всех полей виджетов,
  - валидность schema,
  - latency/usage,
  - стабильность answer quality (не менее N повторов).

## 9) Performance flow и SLA

Рекомендуемые KPI:

- `router_latency_ms` (p95 < 150 ms)
- `planning_latency_ms` (p95 < 200 ms)
- `agent_parallel_stage_ms` (p95 < 2.5 s)
- `widget_assembly_ms` (p95 < 800 ms)
- `time_to_first_trace` (p95 < 700 ms)
- `time_to_first_widget` (p95 < 2.5 s)
- `time_to_final_response` (p95 < 6-8 s для стандартных сценариев)

Логировать в trace:

- `request_id`, `scenario`, `agent_name`, `status`, `latency_ms`, `fallback_used`, `model`, `token_usage`, `widget_count`.

## 10) План внедрения (roadmap)

### Phase 0 — Done
- Стандартизация UI и widget rendering.

### Phase 1 — Prompt/Agent audit (1-2 недели)
- Зафиксировать текущие шаблоны, пробелы, источники данных.
- Описать `widget prompt map` (как в секции 6) в коде/конфиге.

### Phase 2 — Orchestration foundation (2 недели)
- Ввести router/planner/orchestrator/contracts.
- Перевести минимум 3 сценария на новый pipeline (`dashboard`, `pre_trade`, `quick_research`).

### Phase 3 — Live-model E2E (1-2 недели)
- Поднять live Sonnet тест-контур.
- Добавить scenario e2e + schema contract tests.

### Phase 4 — Performance tuning (1 неделя)
- Параллелизация, кэширование, timeout policy, retry policy.
- Оптимизация p95 latency.

### Phase 5 — Production hardening (1-2 недели)
- Failover/degraded modes, circuit breakers, budget guards.
- Наблюдаемость: метрики, алерты, error budgets.

## 11) First implementation slice (рекомендуемый)

Чтобы не делать big-bang, начать с вертикального среза:

1. Новый pipeline только для `dashboard`.
2. 3 агента в параллели: Technical + Onchain + Sentiment.
3. Widget assembly: `QUICK_STATS`, `FLOW_PRESSURE`, `MARKET_MOOD`, `LEVELS`, `INDICATORS`.
4. Contract validation + trace metrics + live Sonnet smoke test.

После стабилизации этого среза переносить `pre_trade` и `risk_overview`.
