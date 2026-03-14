# Sprint 1 - Backend Task List (Chat Persistence First)

Date: 2026-03-13
Duration: 10 working days
Primary objective: make chat fully persistent and recoverable after refresh/reconnect/restart.
Reference schema: `docs/research/database-schema-final v2.md`
Reference migration packaging: `docs/research/database-schema-v2-alembic-packaging.md`
Reference data contracts: `docs/DATA_CONTRACTS_AVRO_PLAN.md`

## Sprint outcome (must be true at end)

- A user message and assistant response are persisted in PostgreSQL and restored on reconnect.
- Request lifecycle (`request`, `steps`, `record`) is persisted and visible in hydration.
- `/project/threads` returns real thread data from DB.
- `/api/chat/{chat_id}` resolves conversation from DB (not by scanning ephemeral contexts).
- New users are bootstrapped in DB on first authenticated connect (greenfield, no legacy migration).
- Message lifecycle persisted: `created` -> `streaming` -> `complete|error`.

## Sprint 1 table scope (all tables created in this sprint)

From revisions `001`..`005`:

1) `users`
- Purpose: canonical app identity (`id UUID`), auth binding via `external_id`.
- Critical columns: `id`, `external_id`, `username` (nick/handle), `display_name`, optional `email`, `status`, timestamps.

2) `workspaces`
- Purpose: tenant boundary for all chat data.
- Critical columns: `id`, `owner_id`, `slug`, `plan`, `settings`, `quotas`.

3) `workspace_members`
- Purpose: user membership and role in tenant.
- Critical columns: `workspace_id`, `user_id`, `role`, `permissions`.

4) `user_linked_accounts`
- Purpose: optional user-bound social/account links (Telegram, X, etc.).
- Critical columns: `user_id`, `provider`, `provider_account_id`, `username`, `status`, `credentials_ref`.

5) `conversations`
- Purpose: chat thread root.
- Critical columns: `workspace_id`, `created_by`, `type`, `status`, `last_message_at`, `message_count`.

6) `chat_participants`
- Purpose: thread participants (`user`/`agent`).
- Critical columns: `conversation_id`, `participant_type`, `user_id`, `agent_id`, `role`, `left_at`.

7) `messages`
- Purpose: persisted message envelope.
- Critical columns: `conversation_id`, `request_id`, `role`, `sender_user_id`, `sender_agent_id`, `status`, `text_preview`.

8) `message_parts`
- Purpose: structured message content blocks and references.
- Critical columns: `message_id`, `ordinal`, `type`, `body`, `payload`, `tool_call_id`, `widget_id`, `attachment_id`.

9) `requests`
- Purpose: one user turn -> one processing cycle.
- Critical columns: `conversation_id`, `workspace_id`, `user_id`, `status`, token/cost aggregates, timing.

10) `request_steps`
- Purpose: per-request execution graph.
- Critical columns: `request_id`, `conversation_id`, `ordinal`, `type`, `status`, `agent_id`, `duration_ms`, `cost_usd`.

11) `request_records`
- Purpose: immutable request audit/replay entries.
- Critical columns: `request_id`, `workspace_id`, `conversation_id`, `record_type`, `ordinal`, `body`, `payload_ref`, `idempotency_key`.

12) `widgets`
- Purpose: persist widget metadata and payload refs for replay.
- Critical columns: `conversation_id`, `request_id`, `message_id`, `type`, `data`, `payload_ref`, lifecycle flags.

13) `attachments`
- Purpose: metadata for uploaded/generated artifacts (binary in object storage).
- Critical columns: `workspace_id`, `conversation_id`, `message_id`, `storage_key`, `mime_type`, `size_bytes`.

## Alembic revisions included in Sprint 1

- `001_core_enums_extensions`
- `002_identity_workspace`
- `003_conversation_message_core`
- `004_requests_processing`
- `005_widgets_attachments`

Notes:
- `006+` revisions are explicitly out of sprint scope.
- Deferred FKs from `message_parts` to `tool_calls/widgets/attachments` remain partially deferred until later revisions; `widgets/attachments` links can be added if deploy order permits.

## Detailed tasks (execution order)

## Epic S1-E1: Migration foundation

- [x] S1-E1-T01: Create Alembic revision `001_core_enums_extensions` with all required ENUMs and extensions.
- [x] S1-E1-T02: Create revision `002_identity_workspace` with `users/workspaces/workspace_members` and indexes.
- [x] S1-E1-T03: Create revision `003_conversation_message_core` with `conversations/chat_participants/messages/message_parts` and checks.
- [x] S1-E1-T04: Create revision `004_requests_processing` with `requests/request_steps/request_records` and `messages.request_id` FK.
- [x] S1-E1-T05: Create revision `005_widgets_attachments` with `widgets/attachments`.
- [ ] S1-E1-T06: Add downgrade paths for `001..005` and test local upgrade->downgrade->upgrade cycle.
- [x] S1-E1-T07: Add migration smoke command in CI (apply migrations to empty PostgreSQL instance).

Acceptance criteria:
- `alembic upgrade head` succeeds from clean DB.
- `alembic downgrade -1` succeeds for each of `005..001` in local test DB.

## Epic S1-E2: Identity bootstrap (greenfield)

- [x] S1-E2-T01: Implement `IdentityRepository.get_or_create_user_by_external_id(sub, claims)`.
- [x] S1-E2-T02: Implement `WorkspaceRepository.get_or_create_personal_workspace(user_id)`.
- [x] S1-E2-T03: Implement `WorkspaceRepository.ensure_membership(owner role)`.
- [x] S1-E2-T04: Implement username bootstrap policy:
  - prefer `preferred_username` or `nickname` from claims,
  - fallback to `display_name` slug,
  - final fallback `user_<8-char-id>`,
  - enforce uniqueness with deterministic suffix retry (`_2`, `_3`, ...).
- [x] S1-E2-T05: In Socket.IO connect flow, bootstrap user/workspace and store `user_id` + `workspace_id` UUID in session context.
- [x] S1-E2-T06: Add structured logs: `identity_bootstrap_started/succeeded/failed`.
- [x] S1-E2-T07: Add tests for first connect and repeated connect idempotency.
- [x] S1-E2-T08: Add tests for username generation and collision handling.
- [x] S1-E2-T09: Implement `LinkedAccountRepository.upsert_link(user_id, provider, provider_account_id, claims)`.
- [x] S1-E2-T10: On connect/auth refresh, upsert `telegram`/`x` linked accounts when claims include them.
- [x] S1-E2-T11: Add tests for linked-account upsert idempotency and provider uniqueness.

Acceptance criteria:
- First authenticated connect creates exactly one user, one workspace, one membership.
- Reconnect does not create duplicates.
- `username` is always present and unique after bootstrap.
- Telegram/X linked account can be attached (and re-attached idempotently) per user.

## Epic S1-E3: Write path persistence (critical)

- [ ] S1-E3-T01: Introduce repositories:
  - `ConversationRepository`
  - `MessageRepository`
  - `RequestRepository`
  - `RequestRecordRepository`
- [x] S1-E3-T02: On new user message (`client_message`), create or resolve active conversation row.
- [x] S1-E3-T03: Persist user message into `messages` + `message_parts` (`type=text`).
- [x] S1-E3-T04: At request start, persist `requests` row with status `running`.
- [x] S1-E3-T05: Persist step transitions to `request_steps` (`pending/running/completed/failed`).
- [x] S1-E3-T06: On emitted `request_record`, persist as `request_records` with idempotency.
- [x] S1-E3-T07: Persist assistant/system/tool output messages and parts.
- [x] S1-E3-T08: Update conversation denormalized fields (`last_message_at`, `message_count`) transactionally.
- [x] S1-E3-T09: Keep old `chat_history` write optional behind feature flag, default OFF.

- [x] S1-E3-T10: Persist streaming lifecycle for assistant messages (`created` -> `streaming` -> `complete|error`).
- [x] S1-E3-T11: Expose reconnect endpoint `GET /api/messages/{conversation_id}` from v2 tables.
- [x] S1-E3-T12: Attempt LLM transaction persistence (`llm_transactions`) when phase-2 table exists.

Acceptance criteria:
- One roundtrip (user -> assistant) produces rows in `conversations/messages/message_parts/requests/request_steps/request_records`.
- Retry of same idempotency key does not duplicate request record rows.

## Epic S1-E4: Read path and hydration

- [x] S1-E4-T01: Implement `GET /project/threads` from `conversations` with pagination.
- [x] S1-E4-T02: Implement `GET /api/chat/{chat_id}` directly from `conversations` lookup.
- [x] S1-E4-T03: Implement `GET /api/chat/{chat_id}/messages?cursor=` (cursor by `created_at,id`).
- [x] S1-E4-T04: Add DTO mapping for message envelope + parts + request linkage.
- [x] S1-E4-T05: Refactor hydration path to load persisted messages and request records from DB.
- [x] S1-E4-T06: Preserve existing runtime event replay behavior but source history from DB first.
- [x] S1-E4-T07: Add endpoint-level auth checks for workspace ownership/membership.

Acceptance criteria:
- Refresh restores the exact last persisted conversation.
- Hydration no longer depends on Redis-only state for historical messages.

## Epic S1-E5: Reliability and quality gates

- [x] S1-E5-T01: Add integration test: create conversation -> send message -> receive response -> reconnect -> fetch history.
- [x] S1-E5-T02: Add integration test: two users in different workspaces cannot read each other's conversations.
- [x] S1-E5-T03: Add load smoke test for write path (N concurrent messages, no duplicate request records).
- [x] S1-E5-T04: Add metrics counters:
  - `db_write_message_ok/fail`
  - `db_write_request_ok/fail`
  - `db_read_history_ms`
- [x] S1-E5-T05: Add runbook entry for DB outage behavior (graceful degradation policy).
- [x] S1-E5-T06: Bootstrap Avro v1 event contracts for Kafka/Spark/Iceberg handoff (`schemas/avro/*.avsc`).
- [x] S1-E5-T07: Add Avro publisher abstraction with runtime backends (`noop`/`stdout`/`kafka`) and env config.
- [x] S1-E5-T08: Emit Avro events from persistence hooks (`message`, `request_state`, `request_record`, `llm_transaction`).
- [x] S1-E5-T09: Add Schema Registry compatibility checker script and CI step.
- [x] S1-E5-T10: Add Spark/Iceberg ingestion starter templates for Avro topics.
- [x] S1-E5-T11: Add production hardening for Avro publisher (Kafka/Registry auth+TLS, retry policy, DLQ).
- [x] S1-E5-T12: Upgrade Spark ingestion template to Confluent Avro decode by schema-id.
- [x] S1-E5-T13: Add Spark watermark + late-arrival split policy (`chat_events_raw` vs `chat_events_late`).
- [x] S1-E5-T14: Add DLQ replay utility script for operational recovery.
- [x] S1-E5-T15: Add Prometheus-style streaming counters (`/metrics`) and decode-failure metric output.
- [x] S1-E5-T16: Add copy-paste PromQL alert rules pack for streaming reliability incidents.
- [x] S1-E5-T17: Add dashboard query pack for freshness/lag/replay SLO monitoring.
- [x] S1-E5-T18: Add final release-readiness checklist for streaming stack rollout.

Acceptance criteria:
- CI has green unit + integration + migration smoke suites.
- P95 history fetch latency target met in staging (target <= 250ms for small threads).

## Epic S1-E6: Post-UAT stabilization and debug (Sprint 1 extension)

- [x] S1-E6-T01: Fix FK ordering bug in write path: guarantee `requests` row exists before any write to `messages.request_id` and `request_records.request_id`.
  - Current error: `fk_messages_request` and `request_records_request_id_fkey` violations in runtime logs.
  - Implementation target: add explicit request bootstrap call (`persist_request_state`/upsert) at message start before `persist_user_message`.
- [x] S1-E6-T02: Make request bootstrap atomic and idempotent per request.
  - Same normalized request UUID must be reused across message/step/record writes.
  - Add integration test for strict ordering: `request created -> message inserted -> request_record inserted`.
- [~] S1-E6-T03: Fix reconnect "Connecting..." infinite state after page refresh.
  - Verify Socket.IO handshake + `connection_successful` flow always triggers `_on_chat_start`.
  - Add timeout/fallback path to force hydration and emit terminal connection state when handshake is partial.
  - Add browser-level integration test: refresh during active/just-finished request must recover to ready state.
- [~] S1-E6-T04: Fix asset race warnings and stale widget replay on fast asset switching.
  - Current warning: `Asset mismatch in send_widget` for `widget != active` asset.
  - Ensure widget/request emissions are filtered by active chat context at emit/hydration time.
- [~] S1-E6-T05: Validate hydration consistency after reconnect.
  - No duplicate or unanchored `request_record` on reload (`anchoredRecords == requestRecords`).
  - Add regression tests for multi-asset navigation + reconnect.
- [x] S1-E6-T06: Improve observability for stabilization incidents.
  - Add counters for FK write failures by table/constraint.
  - Add explicit metric for reconnect handshake timeout/fallback activation.
- [~] S1-E6-T07: Update runbook/debug checklist for manual QA.
  - Include exact commands/log patterns for: FK violation, stuck Connecting state, asset mismatch warnings.

Legend: `[x]` done, `[~]` in progress/partially done.

## Epic S1-E7: Unified chat event protocol (single standard for all artifacts)

- [ ] S1-E7-T01: Define and document `ChatEventV1` envelope used by all emitted artifacts.
  - Required fields: `event_id`, `seq`, `chat_id`, `request_id`, `artifact_type`, `source`, `ts`, `payload`.
  - `chat_id` is mandatory for every event type (messages, widgets, process logs, records, states).
- [ ] S1-E7-T02: Implement backend single emit path (`emit_event`) and remove ad-hoc event branches.
  - `send_message`, `send_widget`, `send_state`, `request_record` must all map to one contract.
- [ ] S1-E7-T03: Enforce contract validation at emit-time and log/drop invalid events.
  - Add metric `event_drop_invalid_contract_total`.
- [ ] S1-E7-T04: Make reconnect/switch hydration DB-first and protocol-first.
  - Snapshot from DB by `chat_id`, then live events after last `seq`.
  - No history replay from mixed runtime caches.
- [ ] S1-E7-T05: Implement strict chat isolation for live tails.
  - On chat switch, late events from previous chat are discarded (not just warned).
  - `Asset mismatch` warnings should converge to zero.
- [ ] S1-E7-T06: Frontend single reducer by protocol key (`chat_id`,`seq`,`event_id`).
  - Remove asset-based routing heuristics from rendering pipeline.
  - Any artifact without matching `chat_id` is ignored.
- [ ] S1-E7-T07: Add end-to-end browser tests for protocol correctness.
  - `refresh without cookie cleanup` retains full user+LLM+widget+process history.
  - `switch during active request` does not leak artifacts across chats.
  - 30-cycle stress scenario passes without divergence.

Acceptance criteria:
- For a given `chat_id`, frontend visible timeline equals DB timeline for latest N events.
- User messages, LLM responses, widgets, and process logs all survive refresh/reconnect.
- No cross-chat artifact leakage in logs or UI.

Acceptance criteria:
- No FK violations in backend logs during 30+ manual message rounds with refreshes.
- Refresh/reconnect never stays in "Connecting..." longer than configured timeout.
- Widget stream remains asset-consistent after fast symbol switching.
- `health/ready` stays `ready` under local Postgres + Redis setup.

## Sprint 1 deliverables

- Alembic revisions `001..005` committed and documented.
- New repositories and service wiring merged.
- REST read endpoints for threads/messages active.
- Connect-time identity/workspace bootstrap active.
- Updated docs:
  - `docs/API.md` (new/updated endpoints)
  - `docs/RUNBOOKS.md` (DB persistence operational notes)
  - `docs/DATA_CONTRACTS_AVRO_PLAN.md` (event contract plan)

## Out of scope for Sprint 1

- `tool_calls`, `llm_transactions`, `billing_ledger` runtime integration.
- RLS enablement in production (`016`) and append-only triggers (`015`).
- Agent marketplace / wallet / execution domains.
- Schema Registry production rollout and ops hardening in staging/prod environments.

## Risks and mitigations

- Risk: write amplification and latency on hot path.
  - Mitigation: narrow transactions, async-safe pooling, minimal sync updates in request loop.
- Risk: duplicate writes during reconnect/retry.
  - Mitigation: idempotency keys on request records and deterministic request IDs.
- Risk: partial persistence if process fails mid-flight.
  - Mitigation: request status transitions with terminal failure states and replay-safe readers.
