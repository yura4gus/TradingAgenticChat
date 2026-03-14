/**
 * useChatSession — manages Socket.IO connection lifecycle.
 *
 * Phase 5: Extracted from chat-client.ts.
 * Stabilization: FE-1 + FE-4 — stable callback refs prevent stale closures
 * and duplicate listener registration on reconnect.
 */

import { useCallback, useContext, useEffect, useMemo, useRef } from "react";
import { useRecoilState, useSetRecoilState } from "recoil";
import { io, type Socket } from "socket.io-client";

import { initRemoteLog, remoteLog } from "../remote-log";
import { ChatContext } from "../chat-api";
import {
  actionState,
  askUserState,
  chatIdState,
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

function clearSocketCookies(): void {
  if (typeof document === "undefined") return;
  const candidates = ["io", "socket.io"];
  for (const name of candidates) {
    document.cookie = `${name}=; Path=/; Max-Age=0`;
    document.cookie = `${name}=; Path=/ws; Max-Age=0`;
    document.cookie = `${name}=; Path=/ws/socket.io; Max-Age=0`;
  }
}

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
  const setChatId = useSetRecoilState(chatIdState);

  const socketRef = useRef<Socket | null>(null);
  const connectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // FE-4: Stable callback refs — socket handlers always use latest state
  // without requiring listener re-registration.
  const handlersRef = useRef({
    setSession,
    setConnected,
    setMessages,
    setElements,
    setActions,
    setLoading,
    setAskUser,
    setTokenCount,
    setChatId,
  });
  useEffect(() => {
    handlersRef.current = {
      setSession,
      setConnected,
      setMessages,
      setElements,
      setActions,
      setLoading,
      setAskUser,
      setTokenCount,
      setChatId,
    };
  });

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

  // FE-1: connectImpl has minimal dependencies — all state mutations go
  // through handlersRef so socket listeners never become stale.
  const connectImpl = useCallback(
    ({ transports, userEnv }: { transports?: string[]; userEnv: Record<string, string> }) => {
      // Disconnect existing connection
      if (socketRef.current) {
        socketRef.current.removeAllListeners();
        socketRef.current.disconnect();
        socketRef.current = null;
      }

      // Manual QA finding: stale Socket.IO cookies can lock client into
      // repeated connecting state after refresh. Clear known cookie names
      // before every fresh connect attempt.
      clearSocketCookies();

      const sid = crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      setSessionId(sid);

      // Determine Socket.IO server URL
      const serverUrl = apiClient?.httpEndpoint || window.location.origin;
      const baseUrl = serverUrl.replace(/\/$/, "");

      const socket = io(baseUrl, {
        path: "/ws/socket.io",
        transports: transports || ["websocket", "polling"],
        auth: {
          sessionId: sid,
          chatProfile: chatProfile || "",
          userEnv: JSON.stringify(userEnv || {}),
        },
        timeout: 10000,
        reconnection: true,
        reconnectionAttempts: 5,
        reconnectionDelay: 1000,
      });

      console.info("[socket] connect_attempt", {
        baseUrl,
        transports: transports || ["websocket", "polling"],
        path: window.location.pathname,
      });
      remoteLog("socket_connect_attempt", {
        baseUrl,
        transports: transports || ["websocket", "polling"],
        path: window.location.pathname,
      });

      socketRef.current = socket;

      const withCurrent = <T extends any[]>(handler: (...args: T) => void) => {
        return (...args: T) => {
          if (socketRef.current !== socket) return;
          handler(...args);
        };
      };

      // F-19: Set max listeners to prevent EventEmitter warnings (14 listeners registered)
      (socket as any).setMaxListeners?.(20);

      let connectWatchdog: ReturnType<typeof setTimeout> | null = setTimeout(() => {
        if (!socket.connected) {
          handlersRef.current.setConnected(false);
          handlersRef.current.setSession({ socket, error: true });
          socket.disconnect();
          socket.connect();
        }
      }, 12000);

      const clearWatchdog = () => {
        if (connectWatchdog) {
          clearTimeout(connectWatchdog);
          connectWatchdog = null;
        }
      };

      // All handlers delegate to handlersRef.current for latest state
      socket.on("connect", withCurrent(() => {
        clearWatchdog();
        initRemoteLog(socket);
        console.info("[socket] connected", { id: socket.id, transport: socket.io.engine.transport.name });
        remoteLog("socket_connected", {
          id: socket.id,
          transport: socket.io.engine.transport.name,
          path: window.location.pathname,
        });
        handlersRef.current.setConnected(true);
        handlersRef.current.setSession({ socket, error: false });
        socket.emit("connection_successful");
      }));

      socket.on("disconnect", withCurrent(() => {
        clearWatchdog();
        console.warn("[socket] disconnected", { connected: socket.connected });
        remoteLog.warn("socket_disconnected", {
          connected: socket.connected,
          path: window.location.pathname,
        });
        handlersRef.current.setConnected(false);
      }));

      socket.on("connect_error", withCurrent((err: any) => {
        clearWatchdog();
        handlersRef.current.setConnected(false);
        handlersRef.current.setSession({ socket, error: true });
        // Explicit retry helps recover from transient refresh races
        // where websocket upgrade fails before reconnection loop stabilizes.
        setTimeout(() => {
          if (!socket.connected) socket.connect();
        }, 1500);
        try {
          const reason = String(err?.message || err || "connect_error");
          console.warn("socket connect_error", reason);
          remoteLog.error("socket_connect_error", {
            reason,
            path: window.location.pathname,
          });
        } catch {
          // ignore logging failures
        }
      }));

      // ── Message events ──

      socket.on("new_message", withCurrent((msg: any) => {
        if (!msg || !msg.id) return;

        // Defensive fallback: if connect lifecycle events are missed due to
        // browser/socket race, inbound traffic still proves the session is live.
        handlersRef.current.setConnected(true);

        // Extract state events from __RX_STATE__ transport
        const rawOutput = msg.content || msg.output || "";
        if (typeof rawOutput === "string" && rawOutput.startsWith("__RX_STATE__:")) {
          try {
            const statePayload = JSON.parse(rawOutput.slice("__RX_STATE__:".length));

            // P1.2: Update chatId and push to URL on chat_state events
            if (statePayload.event === "chat_state" && statePayload.chatId) {
              handlersRef.current.setChatId(statePayload.chatId);
              const chatId = statePayload.chatId;
              const currentPath = window.location.pathname;
              const targetPath = `/chat/${chatId}`;
              if (currentPath !== targetPath) {
                window.history.replaceState(null, "", targetPath);
              }
            }

            // P1.1: On hydration_start, clear messages/elements from the previous coin.
            // The frontend coin cache already saved them — this prevents interleaving.
            if (statePayload.event === "hydration_start") {
              handlersRef.current.setMessages([]);
              handlersRef.current.setElements([]);
              handlersRef.current.setActions([]);
            }
          } catch {
            // ignore parse errors
          }
        }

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
          // P0.3: Carry asset context from wire protocol for per-coin filtering
          assetSymbol: msg.assetSymbol || "",
          chatId: msg.chatId || "",
        };

        handlersRef.current.setMessages((prev) => {
          const idx = prev.findIndex((m) => m.id === step.id);
          if (idx >= 0) {
            const updated = [...prev];
            updated[idx] = { ...updated[idx], ...step };
            return updated;
          }
          return [...prev, step];
        });

        if (msg.elements && Array.isArray(msg.elements)) {
          handlersRef.current.setElements((prev) => {
            const newEls: IMessageElement[] = [];
            for (const el of msg.elements) {
              if (!prev.some((e) => e.id === el.id)) {
                newEls.push({ ...el, forId: el.forId || msg.id });
              }
            }
            return newEls.length > 0 ? [...prev, ...newEls] : prev;
          });
        }
      }));

      socket.on("element", withCurrent((el: any) => {
        if (!el || !el.id) return;
        handlersRef.current.setElements((prev) => {
          const idx = prev.findIndex((e) => e.id === el.id);
          if (idx >= 0) {
            const updated = [...prev];
            updated[idx] = { ...updated[idx], ...el };
            return updated;
          }
          return [...prev, el];
        });
      }));

      socket.on("action", withCurrent((action: any) => {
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
        handlersRef.current.setActions((prev) => {
          if (prev.some((a) => a.id === newAction.id)) return prev;
          return [...prev, newAction];
        });
      }));

      // FE-6: askUser callback uses socketRef instead of capturing socket
      // at creation time — survives reconnection.
      socket.on("ask", withCurrent((ask: any) => {
        if (!ask) return;
        handlersRef.current.setAskUser({
          callback: (payload) => {
            const activeSocket = socketRef.current;
            if (activeSocket?.connected) {
              activeSocket.emit("client_reply", payload);
            }
            handlersRef.current.setAskUser(undefined);
          },
          spec: ask.spec || { type: "text", step_id: "", timeout: 120 },
          parentId: ask.parentId,
        });
      }));

      socket.on("ask_timeout", withCurrent(() => {
        handlersRef.current.setAskUser(undefined);
      }));

      socket.on("task_start", withCurrent(() => {
        handlersRef.current.setLoading(true);
      }));

      socket.on("task_end", withCurrent(() => {
        handlersRef.current.setLoading(false);
      }));

      socket.on("token_count", withCurrent((count: number) => {
        handlersRef.current.setTokenCount(count);
      }));

      socket.on("clear", withCurrent(() => {
        handlersRef.current.setMessages([]);
        handlersRef.current.setElements([]);
        handlersRef.current.setActions([]);
        handlersRef.current.setTokenCount(0);
        handlersRef.current.setAskUser(undefined);
      }));
    },
    // FE-1: Minimal deps — state setters go through handlersRef
    [apiClient, chatProfile, setSessionId],
  );

  // Connect wrapper. Keep `cancel` for call sites that expect it,
  // but connect immediately to avoid mount-time cancellation races.
  const connectDebounced = useMemo(() => {
    const fn = (args: { transports?: string[]; userEnv: Record<string, string> }) => {
      connectImpl(args);
    };
    fn.cancel = () => {
      // no-op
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
  } as const;
}
