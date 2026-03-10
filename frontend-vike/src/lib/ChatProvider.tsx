import React from "react";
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
  return (
    (import.meta as any).env?.VITE_SERVER_URL ??
    window.location.origin
  );
}

const apiClient = new ChatAPI(getServerUrl(), "webapp");

/**
 * ChatProvider — wraps the app with:
 *   1. RecoilRoot (state management)
 *   2. ChatContext.Provider (API client instance)
 *
 * Every component below this can use useChatSession, useChatMessages, etc.
 */
export function ChatProvider({ children }: { children: React.ReactNode }) {
  return (
    <RecoilRoot>
      <ChatContext.Provider value={apiClient}>
        {children}
      </ChatContext.Provider>
    </RecoilRoot>
  );
}
