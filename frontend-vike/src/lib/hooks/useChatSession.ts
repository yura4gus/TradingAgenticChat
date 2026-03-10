/**
 * useChatSession — manages Socket.IO connection lifecycle.
 *
 * Phase 5: Extracted from chat-client.ts.
 */

import { useCallback, useContext, useEffect, useMemo, useRef } from "react";
import { useRecoilState, useSetRecoilState } from "recoil";
import { io, type Socket } from "socket.io-client";

import { ChatContext } from "../chat-api";
import {
  actionState,
  askUserState,
  chatProfileState,
  connectedState,
  elementState,
  loadingState,
  messagesState,
  sessionIdState,
  sessionState,
  tokenCountState,
} from "../chat-atoms";
import type { IAction, IMessageElement, IStep } from "../chat-types";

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
