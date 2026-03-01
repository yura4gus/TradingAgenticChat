import React, { useEffect, useRef, useState, useCallback, useContext, useMemo } from "react";
import {
  useChatSession,
  useChatMessages,
  useChatInteract,
  useChatData,
  tokenCountState,
  IAction,
  ChainlitContext,
} from "@chainlit/react-client";
import { useRecoilValue } from "recoil";
import { MessageBubble } from "./MessageBubble";
import { ErrorBoundary } from "./ErrorBoundary";
import { ChatInput } from "./ChatInput";
import { ConnectionStatus } from "./ConnectionStatus";
import { TokenTabs } from "./TokenTabs";
import { Sidebar } from "./Sidebar";

/**
 * ChatView — full-screen chat interface with sidebar.
 *
 * Connects to Chainlit via WebSocket, renders messages (including
 * streamed HTML widgets), and provides a message input.
 *
 * Each token tab (BTC/ETH/SOL) maps to a Chainlit "chat profile",
 * which starts a separate session with a different asset context.
 */
export function ChatView() {
  const apiClient = useContext(ChainlitContext);
  const { connect, disconnect, sessionId, chatProfile, setChatProfile } = useChatSession();
  const { messages, firstInteraction } = useChatMessages();
  const { sendMessage, stopTask } = useChatInteract();
  const { loading, connected, disabled, askUser, elements, actions } = useChatData();
  const tokenCount = useRecoilValue(tokenCountState);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [hasConnected, setHasConnected] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  // Track the active token from chatProfile (or default to undefined until first message)
  const activeToken = chatProfile || undefined;

  // Connect on mount
  useEffect(() => {
    if (hasConnected) return;
    setHasConnected(true);
    connect({ userEnv: {} });
    return () => { disconnect(); };
  }, [connect, disconnect, hasConnected]);

  // Auto-scroll to bottom when new messages or actions arrive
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

  // Switch to a different token = switch Chainlit chat profile = new session
  const handleTokenSelect = useCallback(
    (symbol: string) => {
      if (symbol === chatProfile) return; // already on this token
      setChatProfile(symbol);
      disconnect();
      // Reconnect after Recoil state update
      setTimeout(() => {
        setHasConnected(false);
      }, 50);
    },
    [chatProfile, setChatProfile, disconnect],
  );

  // Send a user message (also handles text-type ask responses)
  const handleSend = useCallback(
    (content: string) => {
      if (!content.trim()) return;

      // If the agent is waiting for text input, respond via askUser callback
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

      // Normal message send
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

  // Stop streaming
  const handleStop = useCallback(() => {
    stopTask();
  }, [stopTask]);

  // Flatten nested steps into a linear message list for display.
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements),
    [messages, elements],
  );

  // Separate actions into two groups:
  // 1. Quick Actions (attached to a message, with forId) — shown in sticky bar
  // 2. AskUser actions (no forId, part of ask flow) — shown at bottom of chat
  const { quickActions, askActions } = useMemo(() => {
    const quick: IAction[] = [];
    const ask: IAction[] = [];
    for (const action of actions) {
      if (action.forId) {
        quick.push(action);
      } else {
        ask.push(action);
      }
    }
    return { quickActions: quick, askActions: ask };
  }, [actions]);

  // Allow typing when agent is waiting for text input
  const inputDisabled = askUser?.spec.type === "text" ? false : disabled;

  return (
    <div className="rx-layout">
      {/* Sidebar */}
      <Sidebar
        isOpen={sidebarOpen}
        onToggle={() => setSidebarOpen(!sidebarOpen)}
        onNewChat={() => window.location.reload()}
        onSelectSession={() => {}}
        currentSessionId={sessionId}
        messages={flatMessages}
      />

      {/* Main chat area */}
      <div className="rx-chat">
        {/* Header */}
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

          {/* Token tabs — each tab = separate chat session */}
          <TokenTabs activeToken={activeToken} onSelect={handleTokenSelect} />

          {tokenCount > 0 && (
            <span className="rx-chat__tokens">{tokenCount} tokens</span>
          )}
        </header>

        {/* Message area */}
        <main className="rx-chat__messages">
          {flatMessages.length === 0 && loading && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Connecting...</span>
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

          {/* Thinking indicator — shown when AI is processing */}
          {loading && flatMessages.length > 0 && !flatMessages.some((m) => m.streaming) && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Thinking...</span>
            </div>
          )}

          {/* AskUser action buttons — shown when agent awaits user choice */}
          {askUser && askUser.spec.type === "action" && askActions.length > 0 && (
            <div className="rx-chat__actions">
              {askActions.map((action) => (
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

        {/* Sticky Quick Actions bar — always visible above input */}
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

        {/* Input bar */}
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
  /** HTML extracted from WidgetCard CustomElement (if any) */
  widgetHtml?: string;
}

/**
 * Recursively flatten the Chainlit step tree into a display-ready list.
 *
 * Widget messages arrive with content="" and their HTML in a CustomElement
 * (name="WidgetCard", props.html). We detect these via the elements array
 * and carry the widget HTML in `widgetHtml` so MessageBubble can render it.
 */
function flattenMessages(steps: any[], elements: any[]): FlatMessage[] {
  const result: FlatMessage[] = [];

  // Build a set of step IDs that have WidgetCard elements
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

// ─── Icons ────────────────────────────────────────────────────────────────

function MenuIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </svg>
  );
}
