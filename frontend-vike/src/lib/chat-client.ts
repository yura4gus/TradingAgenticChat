/**
 * RateXAI Chat Client — barrel re-export.
 *
 * Phase 5: Split into focused modules:
 *   - chat-types.ts    — TypeScript interfaces
 *   - chat-atoms.ts    — Recoil atoms
 *   - chat-api.ts      — ChatAPI class + ChatContext
 *   - hooks/useChatSession.ts
 *   - hooks/useChatMessages.ts
 *   - hooks/useChatInteract.ts
 *   - hooks/useChatData.ts
 *
 * All existing ``import { X } from "@/lib/chat-client"`` continue to work.
 */

// ─── Types ────────────────────────────────────────────────────────────────
export type {
  StepType,
  IStep,
  IAction,
  IFileRef,
  IAsk,
  IMessageElement,
  ITasklistElement,
  ISession,
} from "./chat-types";

// ─── Recoil Atoms ─────────────────────────────────────────────────────────
export {
  sessionIdState,
  sessionState,
  chatProfileState,
  messagesState,
  elementState,
  actionState,
  tokenCountState,
  loadingState,
  askUserState,
  firstUserInteraction,
  sideViewState,
  tasklistState,
  connectedState,
  chatIdState,
} from "./chat-atoms";

// ─── API Client & Context ─────────────────────────────────────────────────
export { ChatAPI, ChatContext } from "./chat-api";

// ─── Hooks ────────────────────────────────────────────────────────────────
export { useChatSession } from "./hooks/useChatSession";
export { useChatMessages } from "./hooks/useChatMessages";
export { useChatInteract } from "./hooks/useChatInteract";
export { useChatData } from "./hooks/useChatData";
