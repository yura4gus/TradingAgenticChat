# RateXAI Trading Chat — Custom React Frontend

Полностью кастомный React-фронтенд чата на базе **Vite** + собственного **Socket.IO клиента** (`chat-client.ts`). Шаблон для встраивания в легаси-фронтенд RateXAI.

## Архитектура

```
frontend-vike/
├── src/
│   ├── pages/                  # Vike file-system routing
│   │   ├── +config.ts          # SPA mode (ssr: false)
│   │   ├── +Layout.tsx         # Root layout (ChatProvider)
│   │   ├── +Head.tsx           # <head> meta + fonts
│   │   ├── index/+Page.tsx     # / → redirect to /chat
│   │   └── chat/+Page.tsx      # /chat → ChatView
│   ├── components/
│   │   ├── ChatView.tsx        # Main chat interface (session, messages, input)
│   │   ├── ChatInput.tsx       # Message composer with auto-resize
│   │   ├── MessageBubble.tsx   # Single message renderer (text or HTML widget)
│   │   ├── WidgetRenderer.tsx  # Server-generated HTML widget injector
│   │   ├── ConnectionStatus.tsx# WS connection indicator
│   │   └── WelcomeScreen.tsx   # Empty-state with suggestion chips
│   ├── hooks/
│   │   └── useWidgetAction.ts  # data-action click handler
│   ├── lib/
│   │   ├── chat-client.ts      # Socket.IO client, Recoil atoms, hooks, ChatAPI
│   │   ├── ChatProvider.tsx    # RecoilRoot + ChatContext setup
│   │   └── embed.tsx           # Embeddable mount() for legacy apps
│   └── styles/
│       ├── global.scss         # CSS tokens + reset
│       ├── chat.scss           # Chat layout styles
│       └── widgets.scss        # Widget-specific styles
├── vite.config.ts              # Vite config (dev proxy, chunk splitting, embed build)
├── tsconfig.json
├── package.json
└── index.html
```

### Chat Client (`chat-client.ts`)

Собственная реализация, заменяющая `@chainlit/react-client`:

- **Socket.IO подключение** — `socket.io-client` с WebSocket транспортом
- **Recoil атомы** — `messagesState`, `elementState`, `actionState`, `loadingState`, etc.
- **React хуки** — `useChatSession`, `useChatMessages`, `useChatInteract`, `useChatData`
- **ChatAPI** — HTTP клиент для REST-эндпоинтов (`/project/action`, `/project/settings`)
- **Типы** — `IAction`, `IStep`, `IAsk`, `IMessageElement`, `ISession`

## Быстрый старт (dev)

```bash
# 1. Запустить FastAPI backend
cd /path/to/TradingAgenticChat
uvicorn app:sio_app --host 0.0.0.0 --port 8000 --reload

# 2. Запустить Vite frontend
cd frontend-vike
npm install
npm run dev
# → http://localhost:5175/chat
```

> Быстрая альтернатива из корня репозитория:
>
> ```bash
> make dev-all    # запускает backend + frontend одной командой
> ```

Vite dev-сервер проксирует `/ws` и `/api` на `localhost:8000` (FastAPI).

## Сборка

### SPA (для деплоя рядом с бэкендом или standalone)

```bash
npm run build
# → dist/  (статика)
```

### Embed-бандл (для встраивания в легаси RateXAI)

```bash
npm run build:embed
# → dist/embed/ratexai-chat.umd.js   (UMD, глобал RateXAIChat)
# → dist/embed/ratexai-chat.es.js    (ESM import)
```

## Интеграция в легаси-фронт

### Вариант 1: `<script>` тег (UMD)

```html
<!-- React уже есть на странице? Используйте его. Если нет: -->
<script src="https://unpkg.com/react@18/umd/react.production.min.js"></script>
<script src="https://unpkg.com/react-dom@18/umd/react-dom.production.min.js"></script>

<div id="ratexai-chat" style="height: 700px"></div>
<script src="/static/ratexai-chat.umd.js"></script>
<script>
  const unmount = RateXAIChat.mount('#ratexai-chat', {
    serverUrl: 'https://api.ratexai.com',
    height: '100%',
    theme: {
      '--rx-color-primary': '#ff6600',
      '--rx-color-bg': '#1a1a2e',
    },
    onExecute: (payload) => {
      console.log('Trade execute:', payload);
    },
    onNavigate: (payload) => {
      console.log('Navigate:', payload);
    },
  });

  // Позже: unmount() для удаления
</script>
```

### Вариант 2: ESM import (React host)

```tsx
import { RateXAIChatWidget } from '@ratexai/trading-chat-ui/embed';

function TradingPage() {
  return (
    <RateXAIChatWidget
      serverUrl="https://api.ratexai.com"
      height="calc(100vh - 64px)"
      onExecute={(payload) => executeTrade(payload)}
      onNavigate={(payload) => router.push(`/asset/${payload.asset}`)}
    />
  );
}
```

## Кастомизация

### Тема (CSS-переменные)

Все цвета, шрифты и отступы определены как CSS custom properties в `global.scss`.
Полный список переменных соответствует `widgets/html/tokens.py` в бэкенде.

```css
:root {
  --rx-color-bg: #0d1117;
  --rx-color-primary: #58a6ff;
  --rx-color-buy: #3fb950;
  --rx-color-sell: #f85149;
  /* ... см. src/styles/global.scss */
}
```

### Widget Actions

Виджеты из Python-бэкенда содержат кнопки с `data-action="..."`. Типы:

| Action     | Описание                        | Payload                |
|------------|---------------------------------|------------------------|
| `navigate` | Переход к активу/view           | `{ asset, view }`      |
| `execute`  | Исполнение сделки               | `{ planId }`           |
| `callback` | Отправить сообщение агенту      | `{ message }`          |
| `toggle`   | Развернуть/свернуть секцию      | `{ target }`           |
| `external` | Открыть внешнюю ссылку          | `{ url }`              |

## Деплой

### Vercel (frontend)

```bash
cd frontend-vike
vercel
```

**Environment Variables:**

| Variable | Value | Описание |
|---|---|---|
| `VITE_SERVER_URL` | `https://your-backend.example.com` | URL бэкенда (WebSocket + REST) |

### WebSocket подключение

Vercel rewrites не поддерживают WebSocket. Фронтенд подключается напрямую к `VITE_SERVER_URL` для WebSocket.

На FastAPI-бэкенде должен быть разрешён CORS:

```bash
export CORS_ALLOWED_ORIGINS="https://your-app.vercel.app"
```

## Зависимости

| Пакет                      | Назначение                              |
|----------------------------|-----------------------------------------|
| `socket.io-client`         | WebSocket-подключение к бэкенду         |
| `react` / `react-dom`      | UI-фреймворк                            |
| `recoil`                   | State management (Recoil atoms)         |
| `react-markdown`           | Markdown-рендеринг в чате               |
| `dompurify`                | HTML-санитизация виджетов               |
| `vite`                     | Bundler                                 |

## Socket.IO протокол

### Backend → Frontend events

| Event | Payload | Описание |
|---|---|---|
| `new_message` | `{ id, content, author, type, createdAt, elements }` | Новое сообщение |
| `element` | `{ id, type, name, display, props }` | Элемент (виджет) |
| `action` | `{ id, name, label, forId, payload }` | Кнопка действия |
| `task_start` | — | Начало обработки (показать loader) |
| `task_end` | — | Конец обработки (скрыть loader) |

### Frontend → Backend events

| Event | Payload | Описание |
|---|---|---|
| `connection_successful` | — | Подтверждение подключения (триггерит `on_chat_start`) |
| `client_message` | `{ message: { content, id, name, type } }` | Сообщение пользователя |
| `stop` | — | Остановить текущую задачу |
| `clear_session` | — | Сбросить сессию |
