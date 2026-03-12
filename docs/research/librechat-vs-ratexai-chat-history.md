# LibreChat vs RateXAI: Chat History & LLM Logging Architecture

> **Date:** 2026-03-12 | **Status:** Research complete

---

## Executive Summary

**Главная проблема RateXAI: `Database.append_message()` НИКОГДА не вызывается.**

Метод существует в `chat/database.py:205`, но ни один модуль не импортирует и не вызывает его. Сообщения пользователя и ответы ассистента **не сохраняются в PostgreSQL**. Функция `get_session_history()` тоже нигде не вызывается. Вся "персистенция" чата — это in-memory Recoil atoms на фронте и ephemeral Redis/memory coin contexts на бэке.

---

## 1. LibreChat Architecture (Reference Model)

### 1.1 Message Persistence Pipeline

LibreChat использует **двухфазный write** — сообщение сохраняется ДО и ПОСЛЕ обработки LLM:

```
User sends message
  → POST /api/ask/{provider}
    → Controller validates & creates Message doc (MongoDB) [status: "created"]
    → Controller calls LLM client
      → Streaming chunks sent via SSE/Socket
      → Each chunk appended to response buffer
    → On stream complete:
      → Message doc updated [status: "complete", content: full_response]
      → Conversation doc updated (lastMessage, updatedAt)
      → Token usage saved to Transaction collection
    → On stream error:
      → Message doc updated [status: "error", error: error_message]
      → Partial content preserved
```

**Key files (LibreChat):**
- `api/models/Message.js` — Mongoose model with full lifecycle fields
- `api/models/Conversation.js` — Conversation container with metadata
- `api/models/Transaction.js` — Token usage & cost tracking per message
- `api/server/services/Messages/` — CRUD + lifecycle management
- `api/app/clients/BaseClient.js` — Base LLM client with save hooks

### 1.2 Message Schema (LibreChat — MongoDB)

```javascript
Message {
  messageId: UUID,           // unique per message
  conversationId: UUID,      // parent conversation
  parentMessageId: UUID,     // for branching/threading
  sender: "user" | "assistant" | "system",
  text: String,              // final content
  isCreatedByUser: Boolean,
  error: Boolean,

  // LLM metadata
  model: String,             // "gpt-4", "claude-3", etc.
  endpoint: String,          // "openAI", "anthropic", etc.
  tokenCount: Number,        // total tokens for this message

  // Streaming state
  unfinished: Boolean,       // true during streaming
  cancelled: Boolean,        // user cancelled mid-stream

  // Timestamps
  createdAt: Date,
  updatedAt: Date,
}
```

### 1.3 Conversation Schema (LibreChat)

```javascript
Conversation {
  conversationId: UUID,
  user: ObjectId,            // ref to User
  title: String,             // auto-generated or user-set
  endpoint: String,
  model: String,

  // Message tree
  messages: [MessageId],     // ordered message refs

  // Branch support
  branches: [{
    parentMessageId: UUID,
    children: [MessageId],
  }],

  createdAt: Date,
  updatedAt: Date,
}
```

### 1.4 LLM Interaction Logging (LibreChat)

**Transaction model** — every LLM call gets a transaction record:

```javascript
Transaction {
  user: ObjectId,
  conversationId: UUID,
  messageId: UUID,
  model: String,
  endpoint: String,

  tokenUsage: {
    prompt: Number,
    completion: Number,
    total: Number,
  },

  // Cost tracking
  rawAmount: Number,         // raw token cost
  rate: Number,              // $/token rate

  context: String,           // "message" | "title_generation" | "summary"
  createdAt: Date,
}
```

**Каждый LLM вызов (включая внутренние — генерация заголовка, summarization) логируется с полным token usage.**

### 1.5 Frontend Syncing (LibreChat)

```
Page Load / Reconnect
  → GET /api/convos?page=1&limit=25     // conversation list
  → GET /api/messages/{conversationId}   // full message history
  → Messages rendered from DB, not memory

During Chat
  → SSE stream delivers chunks (server → client)
  → Client accumulates chunks in local state
  → On stream_end: client state already has full message
  → Server has already persisted to DB

Conversation Switch
  → GET /api/messages/{newConversationId}
  → Client replaces message list with DB response
  → No in-memory replay needed — DB is source of truth
```

**Ключевое отличие: LibreChat загружает историю из БД при каждом переключении. RateXAI пытается реплаить из in-memory.**

### 1.6 Error Recovery (LibreChat)

- **Mid-stream failure**: Message saved with `unfinished: true`, partial content preserved
- **Reconnection**: Client fetches messages from DB — no data loss
- **Duplicate prevention**: `messageId` used as idempotency key in DB upsert
- **Stale state**: Frontend always fetches from DB on conversation switch

---

## 2. RateXAI Current Architecture

### 2.1 Message Flow (Current)

```
User sends message (Socket.IO "client_message")
  → app.py:on_client_message validates input
  → route_command() dispatches to handler
    → Handler calls LLM (agents/*, llm/*)
    → Results emitted via bus.send_message() / bus.send_widget()
      → Socket.IO emit("new_message", {...}) to client SID
  → sio.emit("task_end") to client

⚠️ NO DATABASE WRITE HAPPENS AT ANY POINT
```

### 2.2 What Gets Persisted (Current State)

| Data | Storage | Survives Restart? | Survives Reconnect? |
|------|---------|-------------------|---------------------|
| User messages | Recoil atom (frontend only) | ❌ | ❌ |
| Assistant responses | Recoil atom (frontend only) | ❌ | ❌ |
| Widget HTML | CoinSession.widget_stack (Redis/memory) | Partial (Redis TTL 24h) | ✅ via hydration |
| State events | CoinSession.state_events (Redis/memory) | Partial | ✅ via hydration |
| Request records | CoinSession.request_records (Redis/memory) | Partial | ✅ via hydration |
| LLM token usage | Never saved | ❌ | ❌ |
| LLM request/response | Never saved | ❌ | ❌ |
| Credit charges | PostgreSQL (chat_credit_ledger) | ✅ | ✅ |
| User profiles | PostgreSQL + Redis | ✅ | ✅ |
| Coin context (positions) | Redis (24h TTL) | Partial | ✅ |

### 2.3 The "Dead Code" Problem

`chat/database.py` has these methods that are **NEVER CALLED**:

```python
# DEFINED but NEVER IMPORTED or CALLED anywhere:
async def append_message(self, session_id, user_id, asset, role, content, metadata)
async def get_session_history(self, session_id, limit=100)
```

The `chat_history` table gets **created** (DDL runs on connect) but **never populated**.

### 2.4 Frontend State Management

```
messagesState = atom<IStep[]>([])    // Pure in-memory, no persistence

On "new_message" Socket.IO event:
  → Append to messagesState array
  → No deduplication beyond ID check
  → No sequence numbers
  → No persistence to localStorage or DB

On page refresh:
  → messagesState resets to []
  → ALL chat messages LOST
  → Only widgets/state events get hydrated from CoinSession

On reconnect:
  → New Socket.IO connection created
  → New session ID generated (crypto.randomUUID())
  → Old messages remain in Recoil state (if same React tree)
  → But backend creates new session — no history link
```

### 2.5 Hydration System (What Works)

The hydration in `chat/handlers/hydration.py` replays:
1. Widget HTML from `CoinSession.widget_stack`
2. Terminal state events (done/stopped only)
3. Request records

**But it does NOT replay:**
- User messages
- Assistant text responses
- Intermediate process states
- LLM interaction logs

### 2.6 DualWriteMessageBus (Partially Implemented)

`chat/message_bus.py:199` has `DualWriteMessageBus` that writes to an `EventStore` — but:
- Only enabled if `DUAL_WRITE_EVENTS=true` env var is set
- `EventStore` is `MemoryEventStore` — in-process only, lost on restart
- No `RedisEventStore` or `PostgresEventStore` implemented yet
- Even when enabled, it records events but nothing reads them back for history

---

## 3. Gap Analysis

### 3.1 CRITICAL GAPS (причина текущих багов)

| # | Gap | LibreChat | RateXAI | Impact |
|---|-----|-----------|---------|--------|
| G1 | **Message persistence** | Every message saved to MongoDB before + after LLM | `append_message()` never called | History lost on refresh |
| G2 | **History loading API** | `GET /api/messages/{id}` loads from DB | No endpoint, `get_session_history()` never called | Can't restore chat |
| G3 | **LLM call logging** | Transaction model records every call | No logging of LLM requests/responses | Can't debug LLM issues |
| G4 | **Conversation model** | Conversation → Messages tree in DB | No conversation concept, only ephemeral session | No multi-session history |
| G5 | **Message lifecycle states** | created → streaming → complete/error | No lifecycle — fire-and-forget emit | Lost messages invisible |

### 3.2 HIGH-PRIORITY GAPS

| # | Gap | LibreChat | RateXAI | Impact |
|---|-----|-----------|---------|--------|
| G6 | **Streaming state tracking** | `unfinished: true` flag during stream | No tracking of in-flight messages | Partial responses lost silently |
| G7 | **Message branching** | `parentMessageId` for edit/regenerate | Flat message list, no parent refs | Can't implement edit/retry |
| G8 | **Frontend history fetch** | Always loads from DB on conversation switch | Relies on in-memory Recoil + hydration replay | Stale/missing data |
| G9 | **Token usage tracking** | Per-message token counts in Transaction | Only aggregate in RequestRecord (not per-message) | Can't track costs per message |
| G10 | **Duplicate message handling** | DB upsert with messageId | In-memory `_seen_message_ids` dict (per-SID, lost on reconnect) | Duplicates after reconnect |

### 3.3 MEDIUM-PRIORITY GAPS

| # | Gap | LibreChat | RateXAI |
|---|-----|-----------|---------|
| G11 | Session resume on reconnect | Loads conversation from DB | New session created, old messages orphaned |
| G12 | Message search | Full-text search via MongoDB | No search capability |
| G13 | Conversation titles | Auto-generated via LLM | No conversation concept |
| G14 | Message editing | Creates branch with new parentMessageId | Not supported |
| G15 | Export/import | Export conversation as JSON/markdown | Not supported |

---

## 4. Root Cause of Current Bugs

### Bug: "Не доходит история, не сохраняется история логов LLM"

**Root cause chain:**

```
1. on_client_message() receives user text
   → NEVER calls database.append_message(role="user", content=text)

2. route_command() → agent processes → LLM called
   → LLM response NOT logged (no token tracking, no request/response record)

3. bus.send_message(response) → Socket.IO emit to frontend
   → NEVER calls database.append_message(role="assistant", content=response)

4. Frontend receives "new_message" → appends to Recoil messagesState
   → Pure in-memory, lost on page refresh

5. On page refresh:
   → Frontend: messagesState = [] (empty)
   → Backend: _on_chat_start() called, hydrates widgets/state but NOT messages
   → Result: User sees widgets but NO chat messages
```

### Bug: "LLM logs не сохраняются"

The LLM layer (`llm/provider.py`, `llm/factory.py`) has **no logging hooks**:

```python
# llm/provider.py — no token usage saved anywhere
# There is RequestRecord with cost_breakdown.total_tokens,
# but this is aggregate per-request, not per-LLM-call.
# And it's only in CoinSession memory, not in PostgreSQL.
```

---

## 5. Recommended Fix Plan

### Phase 1: Message Persistence (fixes the core bug)

**5.1 Wire up `database.append_message()` in the message pipeline:**

```
app.py: on_client_message()
  ├─ AFTER validation, BEFORE route_command():
  │   await db.append_message(session_id, user_id, asset, "user", text)
  │
  └─ In bus.send_message() / bus.send_widget() wrapper:
      await db.append_message(session_id, user_id, asset, "assistant", content)
```

**Where to add (3 changes):**

1. `app.py:468` — after "Message received" log, before `sio.emit("task_start")`:
   ```python
   db = await get_database()
   if db:
       await db.append_message(server_session_id, user_id, asset.symbol, "user", text)
   ```

2. `chat/message_bus.py:90-99` — in `SocketIOMessageBus.send_message()`:
   ```python
   # After emit, persist
   from chat.database import get_database
   db = await get_database()
   if db:
       # need session context
       await db.append_message(session_id, user_id, asset, "assistant", content)
   ```

3. Add history loading endpoint and call it from frontend on connect.

### Phase 2: History Loading API

Add `/api/history/{session_id}` endpoint that calls `get_session_history()` and returns messages. Frontend calls this on connect/reconnect to restore chat.

### Phase 3: LLM Call Logging

Add a `chat_llm_log` table:

```sql
CREATE TABLE IF NOT EXISTS chat_llm_log (
    id              BIGSERIAL PRIMARY KEY,
    session_id      TEXT NOT NULL,
    user_id         TEXT NOT NULL,
    request_id      TEXT NOT NULL,
    provider        TEXT NOT NULL,      -- "anthropic", "qwen"
    model           TEXT NOT NULL,      -- "claude-sonnet-4-20250514"
    prompt_tokens   INTEGER DEFAULT 0,
    completion_tokens INTEGER DEFAULT 0,
    total_tokens    INTEGER DEFAULT 0,
    latency_ms      INTEGER DEFAULT 0,
    status          TEXT DEFAULT 'ok',  -- "ok", "error", "timeout"
    error_message   TEXT DEFAULT '',
    request_hash    TEXT DEFAULT '',     -- hash of prompt for dedup
    metadata        JSONB DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

Hook into `llm/provider.py` to log every call.

### Phase 4: Conversation Model

Add `chat_conversations` table linking sessions to persistent conversation IDs. This enables multi-session history and conversation switching.

---

## 6. Quick Comparison Table

| Feature | LibreChat | RateXAI | Status |
|---------|-----------|---------|--------|
| Message saved to DB | ✅ Always | ❌ Never | **BROKEN** |
| History loads from DB | ✅ On every switch | ❌ No endpoint | **BROKEN** |
| LLM calls logged | ✅ Transaction model | ❌ Not at all | **MISSING** |
| Streaming state | ✅ unfinished flag | ❌ Fire-and-forget | MISSING |
| Conversation model | ✅ Full CRUD | ❌ No concept | MISSING |
| Message branching | ✅ parentMessageId | ❌ Flat list | MISSING |
| Token tracking per msg | ✅ tokenCount field | ❌ Only aggregate | MISSING |
| Widget persistence | ✅ Via message elements | ⚠️ In-memory only | PARTIAL |
| Reconnect recovery | ✅ Full from DB | ⚠️ Widgets only | PARTIAL |
| Search | ✅ MongoDB text search | ❌ None | MISSING |
| Export | ✅ JSON/Markdown | ❌ None | MISSING |
| Duplicate prevention | ✅ DB upsert | ⚠️ In-memory set | FRAGILE |
| Cost tracking | ✅ Per-message | ⚠️ Per-request only | PARTIAL |
| Multi-user isolation | ✅ Full | ⚠️ Session-based only | PARTIAL |
