/**
 * Recoil atoms for chat state.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { atom } from "recoil";
import type {
  IAction,
  IAsk,
  IMessageElement,
  ISession,
  ITasklistElement,
} from "./chat-types";

export const sessionIdState = atom<string>({
  key: "rx-sessionId",
  default: "",
});

export const sessionState = atom<ISession | undefined>({
  key: "rx-session",
  default: undefined,
  // Socket is not serializable — allow mutable refs
  dangerouslyAllowMutability: true,
});

export const chatProfileState = atom<string | undefined>({
  key: "rx-chatProfile",
  default: undefined,
});

export const messagesState = atom<import("./chat-types").IStep[]>({
  key: "rx-messages",
  default: [],
});

export const elementState = atom<IMessageElement[]>({
  key: "rx-elements",
  default: [],
});

export const actionState = atom<IAction[]>({
  key: "rx-actions",
  default: [],
});

export const tokenCountState = atom<number>({
  key: "rx-tokenCount",
  default: 0,
});

export const loadingState = atom<boolean>({
  key: "rx-loading",
  default: false,
});

export const askUserState = atom<IAsk | undefined>({
  key: "rx-askUser",
  default: undefined,
});

export const firstUserInteraction = atom<string | undefined>({
  key: "rx-firstUserInteraction",
  default: undefined,
});

export const sideViewState = atom<
  { title: string; elements: IMessageElement[]; key?: string } | undefined
>({
  key: "rx-sideView",
  default: undefined,
});

export const tasklistState = atom<ITasklistElement[]>({
  key: "rx-tasklist",
  default: [],
});

// Connected status atom (separate from session)
export const connectedState = atom<boolean | undefined>({
  key: "rx-connected",
  default: undefined,
});

// Chat ID for URL-based routing (/chat/:chatId)
export const chatIdState = atom<string>({
  key: "rx-chatId",
  default: "",
});
