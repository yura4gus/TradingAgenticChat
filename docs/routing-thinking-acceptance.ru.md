# Routing + Thinking Acceptance Checklist

Цель: зафиксировать текущее соответствие требованиям по роутингу, fallback-поведению и lifecycle thinking.

## Чеклист (15 пунктов)

1. `help/commands` обрабатываются приоритетно и мгновенно, без запуска тяжелого анализа.  
   Статус: **OK** (`app.py`, guard в `on_message`).

2. Явные интенты (`dashboard/analyze/snapshot/plan/...`) маршрутизируются отдельно от шаблонов.  
   Статус: **OK** (`chat/intent_router.py`, `app.py:_route_command`).

3. `analyze` и `snapshot` разведены в разные handler-path.  
   Статус: **OK** (`handle_btc_analysis` vs `handle_analyze`).

4. Контекстные команды в активном flow (`modify/cancel/confirm/close/orders`) работают даже без полного текста команды.  
   Статус: **OK** (`resolve_context_intent`).

5. В unknown/ambiguous кейсах нет возврата к legacy command dump по умолчанию.  
   Статус: **OK** (fallback идет в `handle_natural_language`, не в catalog).

6. Natural-language fallback сохраняет flow-контекст и дает короткую подсказку следующего шага.  
   Статус: **OK** (`chat/handlers.py:1201`).

7. Для hot commands есть единый routing-state (`Routing action` -> `Action routed`) и deterministic finish.  
   Статус: **OK** (`chat/actions.py`, `try/finally`).

8. Для quick actions аналогично закрывается routing-state даже при раннем `return`.  
   Статус: **OK** (`chat/actions.py`, `try/finally`).

9. `intent_decision` логируется структурировано (query/route/handler/source).  
   Статус: **OK** (`app.py`, `chat/actions.py`).

10. Pipeline имеет run-id и stage metrics (router/planner/orchestrator/widget_assembly).  
    Статус: **OK** (`chat/pipeline.py`, `chat/handlers.py`).

11. Summary pipeline сохраняется и восстанавливается per-coin при switch.  
    Статус: **OK** (`chat/session_state.py`, `chat/actions.py:on_set_asset_context`).

12. Flow state также сохраняется/восстанавливается per-coin и эмитится в UI.  
    Статус: **OK** (`chat/session_state.py`, `send_flow_state`).

13. Контракты payload виджетов валидируются перед рендером.  
    Статус: **OK** (`chat/widget_contracts.py`, handler/action integration).

14. Live smoke/e2e тесты не ломают CI на Python <3.11 (корректно skip).  
    Статус: **OK** (`tests/test_live_e2e_scenarios.py`, `tests/test_live_model_smoke.py`).

15. Frontend сборка и типизация после последних изменений проходят без ошибок.  
    Статус: **OK** (`frontend-vike`: `npm run lint`, `npm run build`).

## Авто-проверки, которые уже есть

- `tests/test_intent_router.py`
- `tests/test_agent_pipeline.py`
- `tests/test_widget_contracts.py`
- `tests/test_app_routing.py`

## Что еще проверить вручную (UI)

- Длинный multi-widget сценарий: active one-line thinking не пропадает до последнего виджета.
- Мобильный layout: status line + execution rail не конфликтуют по высоте.
- Переключение coin во время in-progress: корректный stop/rehydrate state в UI.
