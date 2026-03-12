/**
 * Shared TypeScript types for the RateXAI chat client.
 *
 * Phase 5: Extracted from chat-client.ts for reuse across
 * atoms, hooks, and socket modules.
 */

import type { Socket } from "socket.io-client";

// ─── Types ────────────────────────────────────────────────────────────────

export type StepType =
  | "assistant_message"
  | "user_message"
  | "system_message"
  | "run"
  | "tool"
  | "llm"
  | "embedding"
  | "retrieval"
  | "rerank"
  | "undefined";

export interface IStep {
  id: string;
  name: string;
  type: StepType;
  threadId?: string;
  parentId?: string;
  isError?: boolean;
  showInput?: boolean | string;
  waitForAnswer?: boolean;
  input?: string;
  output: string;
  createdAt: number | string;
  start?: number | string;
  end?: number | string;
  language?: string;
  streaming?: boolean;
  steps?: IStep[];
  metadata?: Record<string, any>;
  indent?: number;
  // Content field — backend sends content, frontend uses output
  content?: string;
  author?: string;
  elements?: any[];
  // P0.3: Asset context from wire protocol — enables per-coin filtering
  assetSymbol?: string;
  // P1.2: Chat ID from wire protocol
  chatId?: string;
}

export interface IAction {
  label: string;
  forId: string;
  id: string;
  payload: Record<string, unknown>;
  name: string;
  onClick: () => void;
  tooltip: string;
  icon?: string;
}

export interface IFileRef {
  id: string;
}

export interface IAsk {
  callback: (payload: IStep | IFileRef[] | IAction | Record<string, unknown>) => void;
  spec: {
    type: "text" | "file" | "action" | "element";
    step_id: string;
    timeout: number;
    element_id?: string;
    keys?: string[];
  };
  parentId?: string;
}

export interface IMessageElement {
  id: string;
  type: string;
  name?: string;
  display?: "inline" | "side" | "page";
  forId?: string;
  mime?: string;
  url?: string;
  props?: Record<string, unknown>;
  content?: string;
}

export interface ITasklistElement {
  id: string;
  type: "tasklist";
  forId?: string;
}

export interface ISession {
  socket: Socket;
  error?: boolean;
}
