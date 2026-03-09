# UI Regression Checklist (Widget + Thinking)

Цель: быстро проверять, что custom frontend ведет себя консистентно с Chainlit frontend.

## A. Widget parity (Chainlit vs custom)

Проверить визуально на одинаковом активе (`ETH`):

1. `dashboard`
   - `QUICK_STATS`, `MARKET_MOOD`, `FLOW_PRESSURE`, `LEVELS`, `INDICATORS`, `WHALE_TRACKER`
   - совпадают: шрифты, таблицы, цвета, отступы, badge, footer meta
2. `show whales`
   - читаемость `Supply Distribution`, `24h Flow`, `Notable Transactions`
3. `analyze`
   - analysis card без деградации таблиц и label alignment
4. `snapshot`
   - raw snapshot рендерится корректно и не ломает общий layout
5. `what can you do`
   - `COMMAND_CATALOG` рендерится как полноценный widget card (без serif/fallback font)

## B. Thinking behavior

### B1. Single-widget flow

Команда: `risk` / `model`

- пока идет сборка, есть активный thinking;
- после готового ответа thinking исчезает;
- нет перекрытия с quick actions/input.

### B2. Multi-widget flow

Команда: `dashboard`, `quick_research`, `risk_overview`, `pre_trade`

- до первого assistant widget thinking в message flow (inline);
- после первого widget thinking docked над quick actions;
- текущая стадия обновляется (Building ...);
- по завершению thinking исчезает;
- не обрезается снизу.

## C. Routing sanity

1. `What can you do?` -> мгновенный `COMMAND_CATALOG`, без snapshot.
2. `что ты умеешь` -> мгновенный `COMMAND_CATALOG`.
3. `analyze` -> analysis card.
4. `snapshot` -> raw snapshot.

## D. Mobile sanity (tablet breakpoint)

Проверить на узком viewport:

- таблицы не ломают сетку;
- проценты/числа влезают в ячейки;
- quick actions в одну строку с горизонтальным скроллом;
- thinking не перекрывается input.

## Exit criteria

- Критичных визуальных расхождений между двумя фронтами: 0.
- Критичных overlap/cutoff по thinking: 0.
- Misroute по help/analyze/snapshot: 0 на smoke-наборе.
