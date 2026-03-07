import React from "react";
import { RecoilRoot } from "recoil";
import { ChainlitAPI, ChainlitContext } from "@chainlit/react-client";

/**
 * Resolve the Chainlit HTTP endpoint.
 *
 * In dev mode (Vite proxy), requests go to the same origin.
 * In production / embed mode, read VITE_CHAINLIT_URL from env
 * or fall back to the current origin.
 */
function getServerUrl(): string {
  if (typeof window === "undefined") return "http://localhost:8000";
  return (
    (import.meta as any).env?.VITE_CHAINLIT_URL ??
    window.location.origin
  );
}

const apiClient = new ChainlitAPI(getServerUrl(), "webapp");

// Local/dev compatibility: some Chainlit backends do not expose
// /set-session-cookie. The upstream client logs a noisy 404.
// We keep sticky cookie as a no-op in custom frontend mode.
apiClient.stickyCookie = async () => ({ ok: true });

/**
 * ChainlitProvider — wraps the app with:
 *   1. RecoilRoot (state management required by @chainlit/react-client)
 *   2. ChainlitContext.Provider (API client instance)
 *
 * Every component below this can use useChatSession, useChatMessages, etc.
 */
export function ChainlitProvider({ children }: { children: React.ReactNode }) {
  return (
    <RecoilRoot>
      <ChainlitContext.Provider value={apiClient}>
        {children}
      </ChainlitContext.Provider>
    </RecoilRoot>
  );
}
