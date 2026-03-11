/**
 * ChatAPI class and React context.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { createContext } from "react";
import type { IAction } from "./chat-types";

export class ChatAPI {
  httpEndpoint: string;
  type: string;

  constructor(httpEndpoint: string, type: string = "webapp") {
    this.httpEndpoint = httpEndpoint;
    this.type = type;
  }

  /** Stub for compatibility — no-op. */
  async stickyCookie(): Promise<{ ok: boolean }> {
    return { ok: true };
  }

  private buildUrl(path: string): string {
    return `${this.httpEndpoint}${path}`;
  }

  async callAction(action: IAction, sessionId: string): Promise<{ ok: boolean; error?: string }> {
    const res = await fetch(this.buildUrl("/project/action"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, sessionId }),
    });
    return res.json();
  }

  async getProjectSettings(): Promise<{
    chatProfiles: { name: string; markdown_description: string }[];
    markdown?: string;
    allowHtml?: boolean;
  }> {
    const res = await fetch(this.buildUrl("/project/settings"));
    return res.json();
  }
}

export const ChatContext = createContext<ChatAPI | null>(null);
