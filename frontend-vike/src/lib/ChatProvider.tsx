import React, { useMemo } from "react";
import { RecoilRoot } from "recoil";
import { ChatAPI, ChatContext } from "@/lib/chat-client";

/**
 * Resolve the backend HTTP endpoint.
 *
 * In dev mode (Vite proxy), requests go to the same origin.
 * In production / embed mode, read VITE_SERVER_URL from env
 * or fall back to the current origin.
 */
function getServerUrl(): string {
  if (typeof window === "undefined") return "http://localhost:8000";
  const explicit = (import.meta as any).env?.VITE_SERVER_URL;
  if (explicit) return explicit;

  // Dev default: frontend runs on Vite (:5175), backend on :8000.
  // Using backend origin directly avoids proxy/cookie edge cases that
  // can cause intermittent reconnect loops after refresh.
  const { protocol, hostname, port, origin } = window.location;
  if ((hostname === "localhost" || hostname === "127.0.0.1") && port === "5175") {
    return `${protocol}//${hostname}:8000`;
  }
  return origin;
}

/**
 * ChatProvider — wraps the app with:
 *   1. RecoilRoot (state management)
 *   2. ChatContext.Provider (API client instance)
 *
 * FE-8: API client is created per-instance (via useMemo) to avoid shared
 * state conflicts in multi-instance embed scenarios.
 *
 * Every component below this can use useChatSession, useChatMessages, etc.
 */
export function ChatProvider({ children }: { children: React.ReactNode }) {
  // FE-8: Per-instance API client — stable for the lifetime of this provider
  const apiClient = useMemo(() => new ChatAPI(getServerUrl(), "webapp"), []);

  return (
    <RecoilRoot>
      <ChatContext.Provider value={apiClient}>
        {children}
      </ChatContext.Provider>
    </RecoilRoot>
  );
}
