# LibreChat Message Protocol — Deep Dive & Comparison with RateXAI

> **Date:** 2026-03-14 | **Status:** Research complete
> **Purpose:** Детальный разбор протокола сообщений LibreChat для адаптации в нашей платформе

---

## 1. Обзор архитектуры сообщений LibreChat

LibreChat использует **entity-based message model** с четким разделением ответственности:

```
Conversation (контейнер)
  └── Message (сообщение)
       ├── content[] (массив частей: текст, tool_call, tool_result, artifact)
       ├── files[] (вложения)
       ├── attachments[] (медиа)
       └── feedback (пользовательская оценка)
```

### Ключевые сущности

| Сущность | Хранилище | Назначение |
|----------|-----------|------------|
| Conversation | MongoDB | Контейнер чата с настройками endpoint/model |
| Message | MongoDB | Отдельное сообщение с полным lifecycle |
| Transaction | MongoDB | Учет токенов и стоимости каждого LLM-вызова |
| Preset | MongoDB | Шаблон настроек для conversation |

---

## 2. Полная схема Message (LibreChat)

```
Message {
  // === Идентификаторы ===
  messageId:          String (unique, indexed)      — UUID, idempotency key
  conversationId:     String (required, indexed)     — FK на Conversation
  parentMessageId:    String                         — для branching/edit/regenerate
  user:               String (required, indexed)     — владелец

  // === Endpoint / Model ===
  model:              String                         — "gpt-4", "claude-sonnet-4-20250514"
  endpoint:           String                         — "openAI", "anthropic", "agents", "assistants"
  sender:             String (indexed)               — "user", "assistant", "system"

  // === Контент ===
  text:               String (indexed for search)    — плоский текст (основной)
  summary:            String                         — summarized version
  content:            Array<Mixed> (indexed)          — структурированные части (ContentPart[])
  files:              Array<Mixed>                   — вложения
  attachments:        Array<Mixed>                   — медиа

  // === API-specific (legacy) ===
  conversationSignature: String                      — Bing-specific
  clientId:           String                         — Bing-specific
  invocationId:       Number                         — Bing-specific
  thread_id:          String                         — OpenAI Assistants thread

  // === Token tracking ===
  tokenCount:         Number                         — суммарные токены
  summaryTokenCount:  Number                         — токены summarization

  // === Lifecycle ===
  isCreatedByUser:    Boolean (required, default: false)
  unfinished:         Boolean (default: false)       — true пока streaming
  error:              Boolean (default: false)       — ошибка при генерации
  finish_reason:      String                         — "stop", "max_tokens", "incomplete"

  // === Feedback ===
  feedback: {
    rating:           "thumbsUp" | "thumbsDown"
    tag:              Mixed
    text:             String
  }

  // === Metadata ===
  metadata:           Mixed                          — произвольные данные
  iconURL:            String                         — иконка агента
  addedConvo:         Boolean                        — multi-agent marker
  _meiliIndex:        Boolean                        — синхронизация с поиском

  // === TTL ===
  expiredAt:          Date                           — TTL index для автоочистки

  // === Timestamps ===
  createdAt:          Date (auto)
  updatedAt:          Date (auto)
}
```

### Content Parts (структурированный контент)

LibreChat v0.7+ использует массив `content[]` вместо плоского `text`:

```javascript
content: [
  { type: "output_text", text: "...", annotations: [] },
  { type: "tool_call", name: "search", arguments: {...}, call_id: "..." },
  { type: "tool_result", call_id: "...", output: "...", is_error: false },
  { type: "image_file", file_id: "...", url: "..." },
  { type: "thinking", text: "..." }
]
```

Это позволяет в одном сообщении хранить и текст, и tool calls, и результаты — без потери структуры.

---

## 3. Полная схема Conversation (LibreChat)

```
Conversation {
  // === Идентификаторы ===
  conversationId:     String (unique, required, indexed)
  user:               String (indexed)
  title:              String (default: "New Chat")

  // === Участники ===
  messages:           Array<ObjectId> → Message      — refs на сообщения
  agent_id:           String                         — привязанный агент
  tags:               Array<String>                  — теги

  // === Endpoint config (preset) ===
  endpoint:           String                         — "openAI", "anthropic", "agents"
  model:              String                         — текущая модель
  // + все поля из conversationPreset:
  //   chatGptLabel, promptPrefix, temperature,
  //   top_p, frequency_penalty, presence_penalty,
  //   maxOutputTokens, resendFiles, imageDetail,
  //   maxContextTokens, spec, iconURL, greeting,
  //   instructions, additional_instructions...

  // === Files ===
  files:              Array<String>                  — attached files

  // === TTL ===
  expiredAt:          Date                           — auto-delete

  // === Timestamps ===
  createdAt:          Date (auto)
  updatedAt:          Date (auto)
}

// Indexes:
// TTL index on expiredAt
// Compound: createdAt + updatedAt
// Unique compound: conversationId + user
```

---

## 4. Transaction (LLM usage tracking)

```
Transaction {
  user:               ObjectId → User
  conversationId:     String
  messageId:          String
  model:              String
  endpoint:           String

  tokenUsage: {
    prompt:           Number
    completion:       Number
    total:            Number
  }

  rawAmount:          Number        — raw token cost
  rate:               Number        — $/token
  context:            String        — "message" | "title_generation" | "summary"

  createdAt:          Date
}
```

**Каждый LLM-вызов = отдельная Transaction.** Включая внутренние: генерация заголовка, summarization, tool augmentation.

---

## 5. Полный lifecycle сообщения (от клика до ответа)

### 5.1 Frontend → Backend (отправка)

```
ЭТАП 1: User Input
═══════════════════════════════════════════════════════
User печатает текст → нажимает Send
  │
  ├── Frontend генерирует messageId (UUID)
  ├── Frontend генерирует conversationId (UUID) если новый чат
  ├── Frontend добавляет оптимистичное сообщение в UI
  └── Frontend отправляет POST запрос

ЭТАП 2: HTTP Request
═══════════════════════════════════════════════════════
POST /api/agents/chat  (или /api/assistants/v2/chat)

Request Body:
{
  "text": "Analyze BTC price",
  "messageId": "uuid-msg-123",
  "conversationId": "uuid-conv-456" | "new",
  "parentMessageId": "uuid-parent-789",
  "endpoint": "agents",
  "model": "claude-sonnet-4-20250514",
  "agent_id": "agent-abc",
  // + endpoint-specific params
}
```

### 5.2 Middleware Pipeline (до обработки)

```
ЭТАП 3: Server Middleware Chain
═══════════════════════════════════════════════════════

Request
  │
  ├─① requireJwtAuth()
  │    └── JWT validation, user extraction
  │
  ├─② moderateText()
  │    └── Content moderation filter
  │
  ├─③ checkAgentAccess()
  │    └── RBAC: user has AGENTS:USE permission?
  │
  ├─④ checkAgentResourceAccess()
  │    └── RBAC: user can VIEW this specific agent?
  │
  ├─⑤ validateConvoAccess()
  │    └── Conversation exists AND belongs to user?
  │    └── conversationId == "new" → skip (auto-create)
  │
  ├─⑥ validateMessageReq()
  │    └── conversationId exists in DB?
  │    └── conversation.user === req.user.id?
  │    └── "new" → pass through
  │
  ├─⑦ checkConcurrentLimit()
  │    └── User not exceeding max pending requests?
  │    └── 429 Too Many Requests if exceeded
  │
  └─⑧ buildEndpointOption()
       └── Prepare endpoint-specific configuration
       └── Resolve model parameters, tools, presets
```

### 5.3 Controller: Immediate Response + Background Generation

```
ЭТАП 4: Controller Entry (AgentController)
═══════════════════════════════════════════════════════

controller(req, res):
  │
  ├── Parse request body: text, conversationId, messageId, parentMessageId
  │
  ├── checkAndIncrementPendingRequest(userId)
  │    └── Atomic counter check → 429 if exceeded
  │
  ├── Generate conversationId if "new"
  │    └── streamId = conversationId (always equal)
  │
  ├── ★ IMMEDIATE JSON RESPONSE ★
  │    res.json({
  │      streamId: "uuid-conv-456",
  │      conversationId: "uuid-conv-456",
  │      status: "started"
  │    })
  │    └── HTTP connection CLOSES here
  │    └── Client now connects to SSE stream by streamId
  │
  └── ★ BACKGROUND GENERATION ★ (async, fire-and-forget)
       └── startGeneration() → see Этап 5
```

**Критически важный паттерн: REQUEST ≠ STREAM**

LibreChat разделяет:
1. **POST request** — возвращает `{streamId}` мгновенно
2. **SSE connection** — клиент подключается по `streamId` для получения данных
3. **Background generation** — сервер генерирует ответ независимо от HTTP

Это позволяет:
- Клиенту переподключиться к stream без потери данных
- Серверу продолжить генерацию даже если клиент отключился
- Resume capability — подключение к уже идущей генерации

### 5.4 Client Initialization

```
ЭТАП 5: Client Init + Message Building
═══════════════════════════════════════════════════════

startGeneration():
  │
  ├── initializeClient(req)
  │    ├── Load agent config from DB
  │    ├── Resolve model parameters
  │    ├── Initialize AgentClient (extends BaseClient)
  │    ├── Setup MCP tool connections
  │    └── Return { client, mcpAuthMappings }
  │
  ├── Wait for subscriber (SSE client connected)
  │    └── GenerationJobManager.waitForSubscriber(streamId)
  │    └── Timeout if no subscriber connects
  │
  └── client.sendMessage(text, messageOptions)
       │
       ├── handleStartMethods():
       │    ├── Create/retrieve user message object
       │    ├── Set conversationId, messageId, parentMessageId
       │    ├── loadHistory() → fetch all conversation messages from DB
       │    └── Add user message to currentMessages[]
       │
       ├── buildMessages():
       │    ├── Order messages with multi-agent mapping
       │    ├── Extract agent instructions + additional_instructions
       │    ├── Process file attachments (encode images)
       │    ├── Build shared run context:
       │    │    ├── File context from latest message
       │    │    ├── RAG-augmented prompt (context handlers)
       │    │    └── User memory/preferences (useMemory())
       │    ├── Apply context strategy (summarize or discard)
       │    └── Calculate token estimates per message
       │
       ├── ★ SAVE USER MESSAGE TO DB ★
       │    └── saveMessage(userMessage)  ← BEFORE sending to LLM
       │
       ├── Check user balance (if billing enabled)
       │    └── balanceConfig.enabled → check credits
       │
       └── sendCompletion(payload, opts)
            └── chatCompletion() → see Этап 6
```

### 5.5 LLM Execution + Streaming

```
ЭТАП 6: LLM Call + Stream Processing
═══════════════════════════════════════════════════════

chatCompletion(payload, opts):
  │
  ├── Initialize AbortController (for cancellation)
  │
  ├── Build GraphRunnableConfig:
  │    ├── thread_id, user context
  │    ├── recursion_limit
  │    ├── tool sets (buildToolSet from agent config)
  │    └── MCP tool instructions
  │
  ├── formatAgentMessages(messages):
  │    └── Attach tool sets to each agent message
  │
  ├── createRun():
  │    ├── Initialize ResponseTracker (for streaming)
  │    ├── Setup event handlers:
  │    │    ├── on_message_delta    → text content chunks
  │    │    ├── on_reasoning_delta  → thinking/reasoning chunks
  │    │    ├── on_run_step         → step start events
  │    │    ├── on_run_step_delta   → step progress events
  │    │    ├── on_chat_model_end   → usage metadata collection
  │    │    └── on_tool_end         → tool execution results
  │    │
  │    ├── Execute agent pipeline:
  │    │    ├── Format messages → LLM API call
  │    │    ├── Process tool calls (if any):
  │    │    │    ├── Execute tool → collect result
  │    │    │    ├── Feed result back to LLM
  │    │    │    └── Repeat until no more tool calls
  │    │    │
  │    │    └── runAgents() for multi-agent scenarios:
  │    │         ├── Execute additional agents in parallel
  │    │         └── Merge content parts
  │    │
  │    └── Emit SSE events to client:
  │         ├── "response.created"      — stream started
  │         ├── "response.in_progress"  — generating
  │         ├── message_delta events    — content chunks
  │         ├── tool_call events        — tool invocations
  │         ├── "librechat:attachment"  — file/artifact events
  │         └── Stream completion
  │
  └── Return { completion, contentParts[], usage }
```

### 5.6 Response Persistence + Finalization

```
ЭТАП 7: Save Response + Finalize
═══════════════════════════════════════════════════════

After sendCompletion returns:
  │
  ├── filterMalformedContentParts(contentParts)
  │    └── Clean up broken/empty content parts
  │
  ├── Build responseMessage:
  │    ├── messageId (server-generated for response)
  │    ├── conversationId
  │    ├── parentMessageId = user's messageId
  │    ├── model, endpoint
  │    ├── text = final completion text
  │    ├── content = contentParts[] (structured)
  │    ├── tokenCount (from stream usage or estimated)
  │    ├── finish_reason
  │    ├── isCreatedByUser = false
  │    ├── unfinished = false
  │    └── error = false
  │
  ├── ★ SAVE RESPONSE MESSAGE TO DB ★
  │    └── saveMessageToDatabase(responseMessage)
  │         ├── Save message document
  │         ├── Create/update conversation document
  │         └── Remove deprecated fields from conversation
  │
  ├── ★ RECORD TOKEN USAGE ★
  │    └── recordCollectedUsage()
  │         ├── Aggregate usage from ALL agents
  │         ├── Apply pricing multipliers (getMultiplier)
  │         ├── Apply cache multipliers (getCacheMultiplier)
  │         └── Persist Transaction documents
  │
  ├── ★ EMIT FINAL SSE EVENT ★
  │    └── GenerationJobManager.emitDone(streamId, {
  │           requestMessage: sanitized user message,
  │           responseMessage: sanitized response message,
  │           conversation: { conversationId, title, ... }
  │         })
  │
  ├── Cleanup:
  │    ├── clearPendingReq(userId)
  │    ├── client.dispose()
  │    └── Detach memory collectors
  │
  └── ★ TITLE GENERATION ★ (async, non-blocking)
       └── addTitle(req, { text, response, conversationId })
            ├── Call LLM to generate conversation title
            ├── Update conversation.title in DB
            └── Record title generation token usage
```

### 5.7 SSE Event Format (что получает клиент)

```
ЭТАП 8: SSE Events (server → client)
═══════════════════════════════════════════════════════

Клиент подключается:
  GET /api/stream/{streamId}
  Accept: text/event-stream

Поток событий:

data: {"type":"response.created","response":{"id":"...","status":"in_progress"}}

data: {"type":"response.in_progress"}

data: {"type":"message.delta","delta":{"type":"output_text","text":"Ana"}}

data: {"type":"message.delta","delta":{"type":"output_text","text":"lyzing"}}

data: {"type":"message.delta","delta":{"type":"output_text","text":" BTC..."}}

data: {"type":"run_step","step":{"type":"tool_call","name":"get_price"}}

data: {"type":"tool.end","result":{"name":"get_price","output":"$97,500"}}

data: {"type":"message.delta","delta":{"type":"output_text","text":"Price is $97,500"}}

data: {"type":"librechat:attachment","attachment":{"type":"artifact","data":{...}}}

data: {"type":"response.completed","response":{
  "requestMessage": {...},
  "responseMessage": {...},
  "conversation": {"conversationId":"...","title":"BTC Analysis"}
}}

— Stream closes —
```

---

## 6. Abort / Cancellation Flow

```
ABORT FLOW
═══════════════════════════════════════════════════════

User clicks "Stop generating"
  │
  ├── Client sends: POST /api/abort
  │    Body: { abortKey: conversationId }
  │
  ├── Server: abortMiddleware.abortMessage()
  │    ├── Retrieve job from GenerationJobManager
  │    ├── Signal AbortController → LLM call stops
  │    │
  │    ├── Token accounting (CRITICAL):
  │    │    ├── Process collectedUsage from ALL agents
  │    │    ├── ★ Clear collectedUsage array ★
  │    │    │    └── Prevents double-spending in both
  │    │    │        abort handler AND normal completion
  │    │    └── Record partial token usage
  │    │
  │    ├── Save partial message:
  │    │    └── saveMessage({
  │    │         ...partialResponse,
  │    │         finish_reason: "incomplete",
  │    │         unfinished: true
  │    │    })
  │    │    └── Partial content PRESERVED (not lost)
  │    │
  │    ├── Emit final event:
  │    │    └── { type: "aborted", requestMessage, responseMessage }
  │    │
  │    └── Cleanup:
  │         └── clearPendingReq(userId)
  │
  └── Client: receives "aborted" event
       └── Shows partial response with "Stopped" indicator
```

---

## 7. Branching Model (Edit / Regenerate)

```
BRANCHING
═══════════════════════════════════════════════════════

LibreChat message tree — НЕ линейный список, а ДЕРЕВО:

                    ┌─ msg_3a (branch A)
       ┌─ msg_2 ───┤
msg_1 ─┤           └─ msg_3b (branch B — regenerate)
       │
       └─ msg_2_edit (edit branch)
            └─ msg_3c (new response to edit)

Каждое сообщение имеет:
  messageId:        собственный UUID
  parentMessageId:  UUID родителя (для дерева)

Операции:
  EDIT:       Создает новое сообщение с тем же parentMessageId
              что и оригинальное сообщение
  REGENERATE: Удаляет текущий ответ, создает новый с
              parentMessageId = тот же user message
  BRANCH:     POST /api/messages/branch
              Извлекает контент конкретного агента
              из multi-agent ответа

Frontend хранит "active path" — какую ветку показывать.
Все ветки сохраняются в DB, ничего не удаляется.
```

---

## 8. GenerationJobManager (Resume / Reconnect)

```
JOB MANAGER
═══════════════════════════════════════════════════════

GenerationJobManager — central orchestrator для streaming:

Job lifecycle:
  1. createJob(streamId)     — controller создает job
  2. waitForSubscriber()     — ждет SSE подключения клиента
  3. emit(event)             — отправляет SSE events
  4. emitDone(finalData)     — завершает stream

Subscriber model:
  - Client подключается: GET /api/stream/{streamId}
  - Manager привязывает SSE response к job
  - Если client отключится — job НЕ прерывается
  - Client может переподключиться к тому же streamId
  - Пропущенные events буферизуются (ограниченно)

Resume capability:
  - streamId === conversationId (всегда равны)
  - При reconnect клиент получает:
    1. Буферизованные events
    2. Или final event если генерация завершилась
  - User message ID и response message ID трекаются
    для корректного resume

Это решает:
  ✅ Mobile disconnect / reconnect
  ✅ Page navigation and back
  ✅ Network flap
  ✅ Client-side error recovery
```

---

## 9. Multi-Endpoint Architecture

```
ENDPOINT ABSTRACTION
═══════════════════════════════════════════════════════

LibreChat абстрагирует провайдеров через "endpoints":

Endpoints:
  openAI       → OpenAI API (GPT-4, etc.)
  anthropic    → Anthropic API (Claude)
  google       → Google AI (Gemini)
  agents       → LibreChat Agents (custom tools, multi-agent)
  assistants   → OpenAI Assistants API
  gptPlugins   → GPT with plugins (deprecated)
  bedrock      → AWS Bedrock
  custom       → User-defined endpoints

Каждый endpoint имеет:
  - Свой route handler
  - Свой client class (extends BaseClient)
  - Свои model parameters
  - Свою token counting логику
  - Свою streaming реализацию
  - Свои tool/function calling форматы

Conversation привязана к endpoint:
  conversation.endpoint = "agents"
  conversation.model = "claude-sonnet-4-20250514"

При смене endpoint/model — conversation settings обновляются,
но история сообщений сохраняется.
```

---

## 10. Memory System

```
AGENT MEMORY
═══════════════════════════════════════════════════════

AgentClient.useMemory():
  │
  ├── Load memory agent configuration
  ├── Initialize MemoryProcessor with token limits
  ├── Feed recent message window (N messages)
  ├── Extract:
  │    ├── User preferences
  │    ├── Key facts
  │    ├── Conversation patterns
  │    └── Persistent context
  │
  └── Inject into shared run context
       └── Available to all agents in run

awaitMemoryWithTimeout():
  └── 3-second timeout — memory is enhancement, not blocker
  └── If timeout → proceed without memory (graceful degradation)

Memory is SEPARATE from chat messages.
Memory is INJECTED into context, not stored in message history.
```

---

## 11. Artifact System

```
ARTIFACTS
═══════════════════════════════════════════════════════

POST /api/messages/artifact/:messageId

Artifacts = editable code/content blocks WITHIN a message.

Request:
{
  "index": 0,              — which content part
  "original": "old code",  — original text to find
  "updated": "new code"    — replacement text
}

Response:
{
  "conversationId": "...",
  "content": [...],        — updated content array
  "text": "..."           — updated text field
}

Это позволяет:
  - Inline code editing внутри чат-ответа
  - Version tracking через content array
  - Без создания нового сообщения
```

---

## 12. Comparison: LibreChat vs RateXAI (Current)

### 12.1 Message Protocol

| Аспект | LibreChat | RateXAI (текущий) | RateXAI (спроектировано) |
|--------|-----------|-------------------|--------------------------|
| **Persistence** | MongoDB — every message saved | In-memory only (broken) | PostgreSQL chat_messages |
| **Message ID** | UUID, client-generated | crypto.randomUUID() (frontend only) | UUID, client-generated |
| **Parent message** | parentMessageId (tree) | Нет (flat list) | parent_message_id (tree) |
| **Content model** | text + content[] array | Flat text + HTML widgets | text_content + message_parts[] |
| **Lifecycle states** | created → streaming → complete/error | Нет lifecycle | created → streaming → complete/error/cancelled |
| **Token tracking** | Per-message tokenCount | Нет | Per-message + per-LLM-call |
| **Streaming** | SSE via GenerationJobManager | Socket.IO fire-and-forget | Designed for SSE |
| **Resume** | streamId-based reconnect | Нет (messages lost) | Thread-based reconnect |
| **Branching** | Full tree (edit/regen) | Нет | parent_message_id support |
| **Search** | MeiliSearch + MongoDB text | Нет | PostgreSQL FTS planned |
| **Multi-endpoint** | Full abstraction layer | Anthropic + Qwen hardcoded | Provider-agnostic design |

### 12.2 Request Processing

| Аспект | LibreChat | RateXAI (текущий) | RateXAI (спроектировано) |
|--------|-----------|-------------------|--------------------------|
| **Request tracking** | Implicit (message lifecycle) | RequestRecord (in-memory) | request_records table |
| **Process steps** | Run steps via events | ProcessStep (in-memory) | request_process_steps table |
| **Tool calls** | content[] with tool_call/tool_result | Нет explicit tracking | tool_calls table |
| **LLM logging** | Transaction model | Нет | llm_transactions table |
| **Cost tracking** | Per-transaction cost | credit_ledger only | llm_transactions + credit_ledger |
| **Concurrent limits** | checkAndIncrementPendingRequest | Нет | Planned |

### 12.3 Streaming Architecture

| Аспект | LibreChat | RateXAI (текущий) |
|--------|-----------|-------------------|
| **Transport** | SSE (Server-Sent Events) | Socket.IO (WebSocket) |
| **Connection model** | POST returns streamId → GET /stream/{id} | Persistent WebSocket connection |
| **Reconnect** | Reconnect to same streamId | New session, history lost |
| **Generation decoupling** | Background generation, independent of HTTP | Coupled to socket connection |
| **Job management** | GenerationJobManager | Нет (fire-and-forget) |
| **Event types** | Typed: response.created, message.delta, tool.end | Generic: "new_message", "task_start" |
| **Abort** | POST /api/abort → partial save | Нет (no abort support) |

### 12.4 Database Design

| Аспект | LibreChat | RateXAI (спроектировано) |
|--------|-----------|--------------------------|
| **DB Engine** | MongoDB (document) | PostgreSQL (relational) |
| **Schema** | Mongoose schemas, flexible | Strict DDL + JSONB flexibility |
| **Messages** | Single collection, content[] | chat_messages + message_parts (normalized) |
| **Conversations** | Single collection + preset fields | chat_threads (normalized) |
| **Token tracking** | Transaction collection | llm_transactions table |
| **Widgets** | Part of message content[] | Separate widgets table |
| **Attachments** | Part of message | Separate attachments table |
| **Participants** | Implicit (user field) | thread_participants table |
| **Context snapshots** | Нет | context_snapshots table |

---

## 13. Что перенять из LibreChat

### 13.1 MUST HAVE (критично)

1. **Двухфазная персистенция** — save user message BEFORE LLM call, save response AFTER.
   Сейчас у нас нет ни одной фазы.

2. **Immediate response + background generation** — POST возвращает streamId мгновенно, генерация идет в background. Клиент подключается к stream отдельно.

3. **Message lifecycle states** — created/streaming/complete/error/cancelled. С partial content preservation при abort.

4. **Token accounting per LLM call** — каждый вызов = Transaction. Не только aggregate per request.

5. **Content parts model** — content[] массив вместо flat text. Позволяет смешивать text + tool_calls + artifacts в одном сообщении.

6. **Conversation as source of truth** — при переключении чата всегда загрузка из DB, не из memory.

### 13.2 SHOULD HAVE (важно)

7. **GenerationJobManager pattern** — decoupling generation от HTTP connection. Resume capability.

8. **Branching / parentMessageId** — дерево сообщений для edit/regenerate.

9. **Typed SSE events** — response.created, message.delta, tool.end — вместо generic "new_message".

10. **Abort with partial save** — остановка генерации с сохранением partial content.

11. **Auto title generation** — async LLM call для генерации заголовка conversation.

12. **Middleware pipeline** — validate → moderate → check access → check resource → validate convo → check limits → build options.

### 13.3 NICE TO HAVE (полезно)

13. **MeiliSearch integration** — full-text search по сообщениям.

14. **Artifact editing** — inline edit of code blocks in responses.

15. **Multi-agent content branching** — extract specific agent's output from parallel response.

---

## 14. Архитектурные решения для адаптации

### 14.1 Streaming: SSE vs Socket.IO

LibreChat использует SSE. У нас Socket.IO.

**Рекомендация:** оставить Socket.IO как transport, но перенять паттерны:
- Typed events вместо generic "new_message"
- Background generation decoupled от socket connection
- Resume по thread_id/stream_id
- Partial save при disconnect

### 14.2 DB: MongoDB vs PostgreSQL

LibreChat = MongoDB (schema-flexible documents).
Наш дизайн = PostgreSQL (strict schema + JSONB).

**Наш подход лучше** для нашего случая:
- Больше связей между сущностями (agents, wallets, permissions)
- Больше audit/ledger requirements
- Строгие ACL и hierarchy
- JSONB дает достаточную гибкость

### 14.3 Content Model: content[] vs message_parts

LibreChat хранит content[] как массив в документе (MongoDB natural).
Наш дизайн = отдельная таблица message_parts (PostgreSQL natural).

**Наш подход правильнее:**
- Отдельные индексы по widget_id, attachment_id
- Возможность query по part_type
- Normalized refs на widgets, attachments, audio
- Лучше для analytics и reporting

### 14.4 Agent Model: LibreChat vs наш дизайн

LibreChat agents = config + model params + tools.
Наш дизайн = entity-based agents с identity, rank, score, memory, economics.

**Наш дизайн значительно шире:**

| LibreChat Agent | Наш Agent Entity |
|----------------|------------------|
| agent_id | agent_id + slug + title |
| name, description | name + persona + system_prompt + additional_instructions |
| model, provider | model_config + routing_config |
| tools[] | tool_config + tool access permissions |
| instructions | identity + role + rank + authority_level |
| — | score (20+ metrics) |
| — | performance history |
| — | memory (working + persistent + derived) |
| — | hierarchy (parent/boss/team) |
| — | versioning (config_hash, prompt_version) |
| — | marketplace profile |
| — | social stats (likes, stars, forks) |
| — | economics (rewards, commissions, budget) |
| — | schedule + task management |

---

## 15. Implementation Priority (для нашей платформы)

```
PHASE 1: Message Persistence + Loading (CRITICAL)
══════════════════════════════════════════════════
- Wire up message saving in pipeline (user + assistant)
- Implement GET /api/messages/{threadId} endpoint
- Frontend loads from DB on conversation switch
- Message lifecycle states (created/streaming/complete/error)
- Partial save on error/abort

PHASE 2: LLM Transaction Logging
══════════════════════════════════════════════════
- Log every LLM call to llm_transactions
- Per-message token counting
- Cost tracking with pricing snapshots

PHASE 3: Streaming Upgrade
══════════════════════════════════════════════════
- Typed Socket.IO events (message.delta, tool.start, etc.)
- Background generation decoupled from socket
- Resume capability on reconnect
- Abort with partial save

PHASE 4: Branching + Edit
══════════════════════════════════════════════════
- parentMessageId tree structure
- Edit / regenerate operations
- Branch navigation in frontend

PHASE 5: Agent Entity System
══════════════════════════════════════════════════
- Full agent identity + hierarchy
- Score system (20+ metrics)
- Performance history + snapshots
- Memory system (working + persistent)
- Versioning + lineage

PHASE 6: Marketplace + Social
══════════════════════════════════════════════════
- Agent marketplace profiles
- Social layer (likes, stars, forks)
- Economics (rewards, commissions)
- Template/copy/fork system
```

---

## 16. Финальный вывод

LibreChat — зрелая реализация chat protocol для multi-LLM приложения. Ключевые инсайты:

1. **Message = first-class entity с lifecycle** — не просто текст, а документ со статусом, токенами, метаданными.

2. **Persistence = обязательна на каждом шаге** — save before LLM, save after LLM, save on error, save on abort.

3. **Streaming отвязан от HTTP** — POST возвращает handle, данные идут через отдельный канал (SSE).

4. **Token accounting = per-call, not per-request** — каждый LLM-вызов (включая внутренние) записывается отдельно.

5. **Conversation = tree, not list** — parentMessageId позволяет branching, editing, regeneration без потери истории.

Наш спроектированный дизайн (database-schema-final.md) уже учитывает большинство этих паттернов и **превосходит LibreChat** в:
- Строгости schema (PostgreSQL vs MongoDB)
- Agent model (entity-based vs config-based)
- Widget system (normalized vs embedded)
- Context snapshots (financial state at message time)
- Multi-actor model (user/agent/system participants)
- Process step tracking (request_process_steps)

**Главный блокер: ничего из этого не wired up.** Код persistence существует (`database.py`), но не вызывается. Фикс pipeline = Phase 1.
