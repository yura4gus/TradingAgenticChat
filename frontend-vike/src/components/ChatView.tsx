import React, { useEffect, useRef, useState, useCallback } from "react";
import {
  useChatSession,
  useChatMessages,
  useChatInteract,
  useChatData,
  tokenCountState,
} from "@chainlit/react-client";
import { useRecoilValue } from "recoil";
import { MessageBubble } from "./MessageBubble";
import { ChatInput } from "./ChatInput";
import { ConnectionStatus } from "./ConnectionStatus";
import { WelcomeScreen } from "./WelcomeScreen";

/**
 * ChatView — full-screen chat interface.
 *
 * Connects to Chainlit via WebSocket, renders messages (including
 * streamed HTML widgets), and provides a message input.
 */
export function ChatView() {
  const { connect, disconnect, session } = useChatSession();
  const { messages, firstInteraction } = useChatMessages();
  const { sendMessage, stopTask } = useChatInteract();
  const { loading, connected, disabled, askUser, elements, actions } = useChatData();
  const tokenCount = useRecoilValue(tokenCountState);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [hasConnected, setHasConnected] = useState(false);

  // Connect on mount
  useEffect(() => {
    if (hasConnected) return;
    setHasConnected(true);

    connect({
      // Pass empty user env; auth can be added by the integrating app
      userEnv: {},
    });

    return () => {
      disconnect();
    };
  }, [connect, disconnect, hasConnected]);

  // Auto-scroll to bottom when new messages arrive
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Send a user message
  const handleSend = useCallback(
    (content: string) => {
      if (!content.trim() || disabled) return;
      const message = {
        id: crypto.randomUUID(),
        name: "User",
        type: "user_message" as const,
        output: content.trim(),
        createdAt: new Date().toISOString(),
      };
      sendMessage(message, []);
    },
    [sendMessage, disabled],
  );

  // Stop streaming
  const handleStop = useCallback(() => {
    stopTask();
  }, [stopTask]);

  // Flatten nested steps into a linear message list for display
  const flatMessages = flattenMessages(messages);

  return (
    <div className="rx-chat">
      {/* Header */}
      <header className="rx-chat__header">
        <div className="rx-chat__header-left">
          <h1 className="rx-chat__title">RateXAI Trading Chat</h1>
          <ConnectionStatus connected={connected} />
        </div>
        {tokenCount > 0 && (
          <span className="rx-chat__tokens">{tokenCount} tokens</span>
        )}
      </header>

      {/* Message area */}
      <main className="rx-chat__messages">
        {flatMessages.length === 0 && !loading ? (
          <WelcomeScreen onSuggestion={handleSend} />
        ) : (
          flatMessages.map((msg) => (
            <MessageBubble
              key={msg.id}
              message={msg}
              elements={elements}
            />
          ))
        )}

        {/* Streaming indicator */}
        {loading && (
          <div className="rx-chat__typing">
            <span className="rx-chat__typing-dot" />
            <span className="rx-chat__typing-dot" />
            <span className="rx-chat__typing-dot" />
          </div>
        )}

        <div ref={messagesEndRef} />
      </main>

      {/* Action buttons (when the agent requests user choice via cl.AskActionMessage) */}
      {askUser && askUser.spec.type === "action" && actions.length > 0 && (
        <div className="rx-chat__actions">
          {actions.map((action) => (
            <button
              key={action.id}
              className="rx-chat__action-btn"
              title={action.tooltip}
              onClick={() => action.onClick()}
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
        disabled={disabled}
        loading={loading}
      />
    </div>
  );
}

// ─── Helpers ──────────────────────────────────────────────────────────────

interface FlatMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
  streaming?: boolean;
}

/**
 * Recursively flatten the Chainlit step tree into a display-ready list.
 * Keeps only message-type steps (user_message, assistant_message, tool responses, etc.)
 */
function flattenMessages(steps: any[]): FlatMessage[] {
  const result: FlatMessage[] = [];

  for (const step of steps) {
    if (
      step.type === "user_message" ||
      step.type === "assistant_message" ||
      step.type === "tool" ||
      step.output
    ) {
      result.push({
        id: step.id,
        name: step.name || (step.type === "user_message" ? "You" : "AI"),
        type: step.type,
        output: step.output ?? "",
        createdAt: step.createdAt ?? new Date().toISOString(),
        streaming: step.streaming,
      });
    }

    // Recurse into nested steps
    if (step.steps?.length) {
      result.push(...flattenMessages(step.steps));
    }
  }

  return result;
}
