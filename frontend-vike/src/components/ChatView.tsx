import React, { useEffect, useRef, useState, useCallback, useContext, useMemo } from "react";
import {
  useChatSession,
  useChatMessages,
  useChatInteract,
  useChatData,
  tokenCountState,
  messagesState,
  elementState,
  actionState,
  firstUserInteraction,
  loadingState,
  sideViewState,
  tasklistState,
  IAction,
  ChainlitContext,
} from "@chainlit/react-client";
import { useRecoilValue, useSetRecoilState } from "recoil";
import { MessageBubble } from "./MessageBubble";
import { ErrorBoundary } from "./ErrorBoundary";
import { ChatInput } from "./ChatInput";
import { ConnectionStatus } from "./ConnectionStatus";
import { TokenTabs } from "./TokenTabs";
import { Sidebar } from "./Sidebar";

const SESSIONS_KEY = "rx-chat-sessions";

interface SavedSession {
  id: string;
  asset: string;
  title: string;
  lastMessage: string;
  timestamp: string;
}

/**
 * ChatView — full-screen chat interface with sidebar.
 *
 * Each token tab (BTC/ETH/SOL) maps to a Chainlit "chat profile".
 * Switching tokens resets the client-side state and calls connect()
 * which creates a fresh socket with the new chatProfile.
 *
 * We do NOT use clear() because it emits "clear_session" to the
 * backend which can prevent on_chat_start from firing on reconnect.
 * Instead we reset the Recoil atoms directly and let connect()
 * handle socket lifecycle.
 */
export function ChatView() {
  const apiClient = useContext(ChainlitContext);
  const { connect, disconnect, sessionId, chatProfile, setChatProfile } = useChatSession();
  const { messages, firstInteraction } = useChatMessages();
  const { sendMessage, stopTask } = useChatInteract();
  const { loading, connected, disabled, askUser, elements, actions } = useChatData();
  const tokenCount = useRecoilValue(tokenCountState);

  // Direct Recoil setters for manual state reset (avoids clear() side effects)
  const setMessages = useSetRecoilState(messagesState);
  const setElements = useSetRecoilState(elementState);
  const setActions = useSetRecoilState(actionState);
  const setTokenCount = useSetRecoilState(tokenCountState);
  const setFirstInteraction = useSetRecoilState(firstUserInteraction);
  const setLoading = useSetRecoilState(loadingState);
  const setSideView = useSetRecoilState(sideViewState);
  const setTasklist = useSetRecoilState(tasklistState);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Per-coin message cache — survives tab switches, stores full message
  // state for each coin so switching back restores the conversation.
  const coinCacheRef = useRef<Map<string, { messages: any[]; elements: any[]; actions: IAction[] }>>(new Map());

  // Active token derived from chatProfile
  const activeToken = chatProfile || undefined;

  // Reset only client-side UI state (messages, elements, actions, etc.)
  // Does NOT touch the socket or emit anything to the backend.
  const resetClientState = useCallback(() => {
    setMessages([]);
    setElements([]);
    setActions([]);
    setTokenCount(0);
    setFirstInteraction(undefined);
    setLoading(false);
    setSideView(undefined);
    setTasklist([]);
  }, [setMessages, setElements, setActions, setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist]);

  // Connect on mount, disconnect on unmount.
  // Merged into one effect so React 18 StrictMode re-mount works correctly:
  // mount → connect, cleanup → disconnect, re-mount → connect again.
  useEffect(() => {
    connect({ transports: ["websocket"], userEnv: {} });
    return () => { disconnect(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, actions, askUser]);

  // Handle askUser action button click
  const handleAskAction = useCallback(
    (action: IAction) => {
      if (askUser?.callback) {
        askUser.callback(action);
      }
    },
    [askUser],
  );

  // Handle regular message-attached action click (via API callAction)
  const handleMessageAction = useCallback(
    (action: IAction) => {
      if (apiClient && sessionId) {
        apiClient.callAction(action, sessionId);
      }
    },
    [apiClient, sessionId],
  );

  // Flatten nested steps into a linear message list for display.
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements),
    [messages, elements],
  );

  // Save current session to localStorage before switching away
  const saveCurrentSession = useCallback(() => {
    if (flatMessages.length === 0) return;
    const firstUser = flatMessages.find((m) => m.type === "user_message");
    const lastMsg = [...flatMessages].reverse().find((m) => m.output?.trim());
    const asset = chatProfile || "ETH";
    const session: SavedSession = {
      id: sessionId || `session-${Date.now()}`,
      asset,
      title: firstUser ? truncate(firstUser.output, 40) : `${asset} Chat`,
      lastMessage: lastMsg ? truncate(lastMsg.output, 60) : "",
      timestamp: flatMessages[flatMessages.length - 1]?.createdAt ?? new Date().toISOString(),
    };

    try {
      const saved: SavedSession[] = JSON.parse(localStorage.getItem(SESSIONS_KEY) || "[]");
      const rest = saved.filter((s) => s.id !== session.id);
      const updated = [session, ...rest].slice(0, 50);
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(updated));
    } catch {
      // ignore
    }
  }, [flatMessages, chatProfile, sessionId]);

  // Switch to a different token = cache current messages, restore target's, reconnect
  const handleTokenSelect = useCallback(
    (symbol: string) => {
      if (symbol === chatProfile) return;

      // Save current session to sidebar history
      saveCurrentSession();

      // Cache current coin's full message state
      const currentCoin = chatProfile || "ETH";
      coinCacheRef.current.set(currentCoin, {
        messages: [...messages],
        elements: [...elements],
        actions: [...actions],
      });

      // 1. Set new profile (updates Recoil atom read by connect())
      setChatProfile(symbol);

      // 2. Check if we have cached messages for the target coin
      const cached = coinCacheRef.current.get(symbol);
      if (cached && cached.messages.length > 0) {
        // Restore cached state into Recoil atoms
        setMessages(cached.messages);
        setElements(cached.elements as any);
        setActions(cached.actions);
        setTokenCount(0);
        setFirstInteraction(undefined);
        setLoading(false);
        setSideView(undefined);
        setTasklist([]);
      } else {
        // No cached session — start fresh
        resetClientState();
      }

      // 3. Reconnect with new profile after Recoil propagates
      const resuming = cached && cached.messages.length > 0;
      setTimeout(() => {
        connect({
          transports: ["websocket"],
          userEnv: resuming ? { resuming_coin: "true" } : {},
        });
      }, 50);
    },
    [chatProfile, setChatProfile, resetClientState, saveCurrentSession, connect,
     messages, elements, actions, setMessages, setElements, setActions,
     setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist],
  );

  // New chat = reset + reconnect (same profile)
  const handleNewChat = useCallback(() => {
    saveCurrentSession();
    resetClientState();
    setTimeout(() => {
      connect({ transports: ["websocket"], userEnv: {} });
    }, 50);
  }, [saveCurrentSession, resetClientState, connect]);

  // Send a user message (also handles text-type ask responses)
  const handleSend = useCallback(
    (content: string) => {
      if (!content.trim()) return;

      if (askUser && askUser.spec.type === "text") {
        askUser.callback({
          id: crypto.randomUUID(),
          name: "User",
          type: "user_message" as const,
          output: content.trim(),
          createdAt: new Date().toISOString(),
        });
        return;
      }

      if (disabled) return;
      const message = {
        id: crypto.randomUUID(),
        name: "User",
        type: "user_message" as const,
        output: content.trim(),
        createdAt: new Date().toISOString(),
      };
      sendMessage(message, []);
    },
    [sendMessage, disabled, askUser],
  );

  const handleStop = useCallback(() => { stopTask(); }, [stopTask]);

  // Classify actions into ask-related (onboarding buttons etc.) vs quick actions.
  //
  // IAction.forId is a required (non-optional) string in @chainlit/react-client,
  // so the old `!action.forId` filter never matched.  Instead we match actions
  // to the active ask by comparing forId to askUser.spec.step_id.
  const { quickActions, askActionButtons } = useMemo(() => {
    const askStepId = askUser?.spec?.type === "action" ? askUser.spec.step_id : undefined;

    const quick: IAction[] = [];
    const askBtns: IAction[] = [];

    const askKeys = (askUser?.spec as any)?.keys as string[] | undefined;

    for (const action of actions) {
      if (askStepId && (action.forId === askStepId || askKeys?.includes(action.name))) {
        askBtns.push(action);
      } else if (action.forId) {
        quick.push(action);
      }
    }

    // Deduplicate quick actions by id — keep unique instances
    const seen = new Map<string, IAction>();
    for (const a of quick) {
      seen.set(a.id, a);
    }
    return { quickActions: Array.from(seen.values()), askActionButtons: askBtns };
  }, [actions, askUser]);

  const inputDisabled = askUser?.spec.type === "text" ? false : disabled;

  return (
    <div className="rx-layout">
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(!sidebarOpen)}
        onNewChat={handleNewChat}
        onSelectSession={() => {}}
        currentSessionId={sessionId}
        messages={flatMessages}
        activeAsset={chatProfile}
        filterByAsset={true}
      />

      <div className="rx-chat">
        <header className="rx-chat__header">
          <div className="rx-chat__header-left">
            <button
              className="rx-chat__menu-btn"
              onClick={() => setSidebarOpen(!sidebarOpen)}
              title="Toggle sidebar"
            >
              <MenuIcon />
            </button>
            <h1 className="rx-chat__title">RateXAI</h1>
            <ConnectionStatus connected={!!connected} />
          </div>

          <TokenTabs activeToken={activeToken} onSelect={handleTokenSelect} />

          {tokenCount > 0 && (
            <span className="rx-chat__tokens">{tokenCount} tokens</span>
          )}
        </header>

        <main className="rx-chat__messages">
          {flatMessages.length === 0 && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">
                {connected ? "Waiting for agent..." : "Connecting..."}
              </span>
            </div>
          )}

          {flatMessages.map((msg) => (
            <ErrorBoundary key={msg.id}>
              <MessageBubble
                message={msg}
                elements={elements}
                onActionClick={handleMessageAction}
              />
            </ErrorBoundary>
          ))}

          {loading && flatMessages.length > 0 && !flatMessages.some((m) => m.streaming) && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Thinking...</span>
            </div>
          )}

          {askUser && askUser.spec.type === "action" && askActionButtons.length > 0 && (
            <div className="rx-chat__actions">
              {askActionButtons.map((action) => (
                <button
                  key={action.id}
                  className="rx-chat__action-btn"
                  title={action.tooltip}
                  onClick={() => handleAskAction(action)}
                >
                  {action.label}
                </button>
              ))}
            </div>
          )}

          <div ref={messagesEndRef} />
        </main>

        {/* Sticky Quick Actions bar */}
        {quickActions.length > 0 && (
          <div className="rx-quick-actions">
            {quickActions.map((action) => (
              <button
                key={action.id}
                className="rx-quick-actions__btn"
                title={action.tooltip}
                onClick={() => handleMessageAction(action)}
              >
                {action.label}
              </button>
            ))}
          </div>
        )}

        <ChatInput
          onSend={handleSend}
          onStop={handleStop}
          disabled={inputDisabled}
          loading={loading}
        />
      </div>
    </div>
  );
}

// ─── Helpers ──────────────────────────────────────────────────────────────

export interface FlatMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
  streaming?: boolean;
  widgetHtml?: string;
}

function truncate(text: string, max: number): string {
  if (!text) return "";
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? clean.slice(0, max) + "..." : clean;
}

function flattenMessages(steps: any[], elements: any[]): FlatMessage[] {
  const result: FlatMessage[] = [];

  const widgetHtmlByStepId = new Map<string, string>();
  for (const el of elements) {
    if (el.type === "custom" && el.name === "WidgetCard" && el.forId) {
      const html = (el as any).props?.html;
      if (html) {
        const existing = widgetHtmlByStepId.get(el.forId) ?? "";
        widgetHtmlByStepId.set(el.forId, existing + html);
      }
    }
  }

  for (const step of steps) {
    const output = step.output ?? "";
    const hasContent = output.trim().length > 0;
    const widgetHtml = widgetHtmlByStepId.get(step.id);
    const hasWidget = !!widgetHtml;

    if (step.type === "user_message") {
      result.push({
        id: step.id,
        name: step.name || "You",
        type: step.type,
        output,
        createdAt: step.createdAt ?? new Date().toISOString(),
        streaming: step.streaming,
      });
    } else if (hasContent || hasWidget) {
      result.push({
        id: step.id,
        name: step.name || "AI",
        type: step.type,
        output,
        createdAt: step.createdAt ?? new Date().toISOString(),
        streaming: step.streaming,
        widgetHtml,
      });
    }

    if (step.steps?.length) {
      result.push(...flattenMessages(step.steps, elements));
    }
  }

  return result;
}

function MenuIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </svg>
  );
}
