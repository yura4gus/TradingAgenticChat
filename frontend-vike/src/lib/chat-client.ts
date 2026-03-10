/**
 * RateXAI Chat Client — replaces @chainlit/react-client.
 *
 * Provides Socket.IO connection management, Recoil state atoms,
 * React hooks, API client, and TypeScript types for the chat UI.
 *
 * Protocol: matches the Socket.IO events emitted by the FastAPI backend
 * (app.py + chat/message_bus.py).
 */

import { atom, useRecoilState, useRecoilValue, useSetRecoilState } from "recoil";
import { useCallback, useContext, useEffect, useMemo, useRef, createContext } from "react";
import { io, type Socket } from "socket.io-client";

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

// ─── Recoil Atoms ─────────────────────────────────────────────────────────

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

export const messagesState = atom<IStep[]>({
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
const connectedState = atom<boolean | undefined>({
  key: "rx-connected",
  default: undefined,
});

// ─── API Client ───────────────────────────────────────────────────────────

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

  async callAction(action: IAction, sessionId: string): Promise<any> {
    const res = await fetch(this.buildUrl("/project/action"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, sessionId }),
    });
    return res.json();
  }

  async getProjectSettings(): Promise<any> {
    const res = await fetch(this.buildUrl("/project/settings"));
    return res.json();
  }
}

// ─── React Context ────────────────────────────────────────────────────────

export const ChatContext = createContext<ChatAPI>(undefined as any);

// ─── Hooks ────────────────────────────────────────────────────────────────

/**
 * useChatSession — manages Socket.IO connection lifecycle.
 *
 * Provides debounced connect(), disconnect(), sessionId, chatProfile.
 */
export function useChatSession() {
  const apiClient = useContext(ChatContext);
  const [session, setSession] = useRecoilState(sessionState);
  const [sessionId, setSessionId] = useRecoilState(sessionIdState);
  const [chatProfile, setChatProfile] = useRecoilState(chatProfileState);
  const setMessages = useSetRecoilState(messagesState);
  const setElements = useSetRecoilState(elementState);
  const setActions = useSetRecoilState(actionState);
  const setLoading = useSetRecoilState(loadingState);
  const setConnected = useSetRecoilState(connectedState);
  const setAskUser = useSetRecoilState(askUserState);
  const setTokenCount = useSetRecoilState(tokenCountState);

  const socketRef = useRef<Socket | null>(null);
  const connectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Cleanup pending connect timers
  useEffect(() => {
    return () => {
      if (connectTimerRef.current) {
        clearTimeout(connectTimerRef.current);
      }
    };
  }, []);

  const disconnect = useCallback(() => {
    if (socketRef.current) {
      socketRef.current.removeAllListeners();
      socketRef.current.disconnect();
      socketRef.current = null;
    }
    setSession(undefined);
    setConnected(false);
  }, [setSession, setConnected]);

  const connectImpl = useCallback(
    ({ transports, userEnv }: { transports?: string[]; userEnv: Record<string, string> }) => {
      // Disconnect existing connection
      if (socketRef.current) {
        socketRef.current.removeAllListeners();
        socketRef.current.disconnect();
        socketRef.current = null;
      }

      const sid = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setSessionId(sid);

      // Determine Socket.IO server URL
      const serverUrl = apiClient?.httpEndpoint || window.location.origin;
      // Strip trailing slash
      const baseUrl = serverUrl.replace(/\/$/, "");

      const socket = io(baseUrl, {
        path: "/ws/socket.io",
        transports: transports || ["websocket"],
        auth: {
          sessionId: sid,
          chatProfile: chatProfile || "",
          userEnv: JSON.stringify(userEnv || {}),
        },
        reconnection: true,
        reconnectionAttempts: 5,
        reconnectionDelay: 1000,
      });

      socketRef.current = socket;

      socket.on("connect", () => {
        setConnected(true);
        setSession({ socket, error: false });
        // Signal connection_successful (same as @chainlit/react-client)
        socket.emit("connection_successful");
      });

      socket.on("disconnect", () => {
        setConnected(false);
      });

      socket.on("connect_error", () => {
        setConnected(false);
        setSession({ socket, error: true });
      });

      // ── Message events ──

      socket.on("new_message", (msg: any) => {
        if (!msg || !msg.id) return;

        // Normalize: backend sends "content", frontend uses "output"
        const step: IStep = {
          id: msg.id,
          name: msg.author || msg.name || "assistant",
          type: msg.type || "assistant_message",
          output: msg.content || msg.output || "",
          createdAt: msg.createdAt || new Date().toISOString(),
          streaming: msg.streaming,
          parentId: msg.parentId,
          steps: msg.steps,
          elements: msg.elements,
          metadata: msg.metadata,
        };

        setMessages((prev) => {
          const idx = prev.findIndex((m) => m.id === step.id);
          if (idx >= 0) {
            // Update existing message (streaming update)
            const updated = [...prev];
            updated[idx] = { ...updated[idx], ...step };
            return updated;
          }
          return [...prev, step];
        });

        // If message has inline elements, add them to element state
        if (msg.elements && Array.isArray(msg.elements)) {
          setElements((prev) => {
            const newEls: IMessageElement[] = [];
            for (const el of msg.elements) {
              if (!prev.some((e) => e.id === el.id)) {
                newEls.push({ ...el, forId: el.forId || msg.id });
              }
            }
            return newEls.length > 0 ? [...prev, ...newEls] : prev;
          });
        }
      });

      socket.on("element", (el: any) => {
        if (!el || !el.id) return;
        setElements((prev) => {
          const idx = prev.findIndex((e) => e.id === el.id);
          if (idx >= 0) {
            const updated = [...prev];
            updated[idx] = { ...updated[idx], ...el };
            return updated;
          }
          return [...prev, el];
        });
      });

      socket.on("action", (action: any) => {
        if (!action || !action.id) return;
        const newAction: IAction = {
          id: action.id,
          name: action.name || "action",
          label: action.label || "",
          forId: action.forId || "",
          payload: action.payload || {},
          tooltip: action.tooltip || "",
          onClick: () => {},
          icon: action.icon,
        };
        setActions((prev) => {
          if (prev.some((a) => a.id === newAction.id)) return prev;
          return [...prev, newAction];
        });
      });

      socket.on("ask", (ask: any) => {
        if (!ask) return;
        setAskUser({
          callback: (payload) => {
            socket.emit("client_reply", payload);
            setAskUser(undefined);
          },
          spec: ask.spec || { type: "text", step_id: "", timeout: 120 },
          parentId: ask.parentId,
        });
      });

      socket.on("ask_timeout", () => {
        setAskUser(undefined);
      });

      socket.on("task_start", () => {
        setLoading(true);
      });

      socket.on("task_end", () => {
        setLoading(false);
      });

      socket.on("token_count", (count: number) => {
        setTokenCount(count);
      });

      socket.on("clear", () => {
        setMessages([]);
        setElements([]);
        setActions([]);
        setTokenCount(0);
        setAskUser(undefined);
      });
    },
    [
      apiClient,
      chatProfile,
      setSessionId,
      setSession,
      setConnected,
      setMessages,
      setElements,
      setActions,
      setLoading,
      setAskUser,
      setTokenCount,
    ],
  );

  // Debounced connect — prevents rapid reconnections on tab switching
  const connectDebounced = useMemo(() => {
    let timer: ReturnType<typeof setTimeout> | null = null;
    const fn = (args: { transports?: string[]; userEnv: Record<string, string> }) => {
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => {
        connectImpl(args);
      }, 200);
    };
    fn.cancel = () => {
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
    };
    return fn;
  }, [connectImpl]);

  return {
    connect: connectDebounced,
    disconnect,
    session,
    sessionId,
    chatProfile,
    setChatProfile,
    idToResume: undefined as string | undefined,
  };
}

/**
 * useChatMessages — read messages from Recoil state.
 */
export function useChatMessages() {
  const messages = useRecoilValue(messagesState);
  const fi = useRecoilValue(firstUserInteraction);
  const [sessionId] = useRecoilState(sessionIdState);

  return {
    messages,
    firstInteraction: fi,
    threadId: sessionId || undefined,
  };
}

/**
 * useChatInteract — send messages, stop tasks.
 */
export function useChatInteract() {
  const session = useRecoilValue(sessionState);
  const setMessages = useSetRecoilState(messagesState);

  const sendMessage = useCallback(
    (message: Partial<IStep> & { output: string }, _fileReferences?: IFileRef[]) => {
      if (!session?.socket?.connected) return;

      // Add to local messages
      const step: IStep = {
        id: message.id || crypto.randomUUID?.() || `${Date.now()}`,
        name: message.name || "User",
        type: (message.type as StepType) || "user_message",
        output: message.output,
        createdAt: message.createdAt || new Date().toISOString(),
      };
      setMessages((prev) => [...prev, step]);

      // Send to backend via Socket.IO
      session.socket.emit("client_message", {
        message: {
          content: message.output,
          id: step.id,
          name: step.name,
          type: step.type,
          createdAt: step.createdAt,
        },
      });
    },
    [session, setMessages],
  );

  const stopTask = useCallback(() => {
    if (session?.socket?.connected) {
      session.socket.emit("stop");
    }
  }, [session]);

  const clear = useCallback(() => {
    if (session?.socket?.connected) {
      session.socket.emit("clear_session");
    }
  }, [session]);

  return {
    sendMessage,
    stopTask,
    clear,
    replyMessage: sendMessage,
    editMessage: () => {},
    windowMessage: () => {},
    uploadFile: () => ({ xhr: new XMLHttpRequest(), promise: Promise.resolve({ id: "" }) }),
    startAudioStream: () => {},
    sendAudioChunk: () => {},
    endAudioStream: () => {},
    setIdToResume: (() => {}) as any,
    updateChatSettings: () => {},
  };
}

/**
 * useChatData — composite hook returning UI state from Recoil.
 */
export function useChatData() {
  const actions = useRecoilValue(actionState);
  const askUser = useRecoilValue(askUserState);
  const connected = useRecoilValue(connectedState);
  const loading = useRecoilValue(loadingState);
  const elements = useRecoilValue(elementState);

  return {
    actions,
    askUser,
    callFn: undefined,
    chatSettingsDefaultValue: {},
    chatSettingsInputs: undefined,
    chatSettingsValue: {},
    connected,
    disabled: !connected,
    elements,
    error: connected === false ? true : undefined,
    loading,
    tasklists: [] as ITasklistElement[],
  };
}
