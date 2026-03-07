import React, { useEffect, useRef, useState, useCallback, useContext, useMemo } from "react";
import { uuid } from "@/lib/uuid";
import { truncate } from "@/lib/utils";
import {
  useChatSession,
  useChatMessages,
  useChatInteract,
  useChatData,
  tokenCountState,
  messagesState,
  elementState,
  actionState,
  firstUserInteraction,
  loadingState,
  sideViewState,
  tasklistState,
  IAction,
  ChainlitContext,
} from "@chainlit/react-client";
import { useRecoilValue, useSetRecoilState } from "recoil";
import { MessageBubble } from "./MessageBubble";
import { ErrorBoundary } from "./ErrorBoundary";
import { ChatInput } from "./ChatInput";
import { ConnectionStatus } from "./ConnectionStatus";
import { TokenTabs } from "./TokenTabs";
import { Sidebar } from "./Sidebar";
import { WelcomeScreen } from "./WelcomeScreen";

/** localStorage key — uses a unique prefix to avoid collisions with host apps. */
const SESSIONS_KEY = "ratexai-chat-sessions";

/** Coin cache limits to prevent unbounded memory growth. */
const MAX_CACHED_COINS = 10;
const MAX_MESSAGES_PER_COIN = 200;

interface SavedSession {
  id: string;
  asset: string;
  title: string;
  lastMessage: string;
  timestamp: string;
}

interface RequestProgressState {
  stage: string;
  progress: number;
  status: string;
  requestKind: string;
}

interface RequestTraceCard {
  requestId: string;
  requestKind: string;
  status: string;
  progress: number;
  stages: string[];
  createdAt: string;
  updatedAt: string;
}

/**
 * ChatView — full-screen chat interface with sidebar.
 *
 * Each token tab (BTC/ETH/SOL) maps to a Chainlit "chat profile".
 * Switching tokens disconnects immediately, caches/restores per-coin
 * messages locally, and reconnects with the new chatProfile.
 *
 * Key design decisions to prevent message duplication:
 *   1. disconnect() is called IMMEDIATELY on tab switch to prevent
 *      stale messages from the old socket arriving during the gap.
 *   2. connect() is called via a ref (connectFnRef) to always use the
 *      latest debounced instance, preventing stale closure captures.
 *   3. A switchCountRef guards against outdated setTimeout callbacks
 *      that might fire after the user has already switched again.
 *   4. Previous debounced connect calls are cancelled when the connect
 *      function changes (new Recoil render), preventing double-connect.
 *   5. Backend sends NO messages when resuming_coin=true — the frontend
 *      cache already has the full conversation.
 *
 * We do NOT use clear() because it emits "clear_session" to the
 * backend which can prevent on_chat_start from firing on reconnect.
 */
interface ChatViewProps {
  /** Compact mode — hides sidebar, simplifies header. Used in drawer/embed. */
  compact?: boolean;
}

export function ChatView({ compact = false }: ChatViewProps = {}) {
  const apiClient = useContext(ChainlitContext);
  const { connect, disconnect, sessionId, chatProfile, setChatProfile } = useChatSession();
  const { messages, firstInteraction } = useChatMessages();
  const { sendMessage, stopTask } = useChatInteract();
  const { loading, connected, disabled, askUser, elements, actions } = useChatData();
  const tokenCount = useRecoilValue(tokenCountState);

  // Direct Recoil setters for manual state reset (avoids clear() side effects)
  const setMessages = useSetRecoilState(messagesState);
  const setElements = useSetRecoilState(elementState);
  const setActions = useSetRecoilState(actionState);
  const setTokenCount = useSetRecoilState(tokenCountState);
  const setFirstInteraction = useSetRecoilState(firstUserInteraction);
  const setLoading = useSetRecoilState(loadingState);
  const setSideView = useSetRecoilState(sideViewState);
  const setTasklist = useSetRecoilState(tasklistState);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [progressStep, setProgressStep] = useState(0);
  const [pendingRequest, setPendingRequest] = useState<{ label: string; startedAt: number } | null>(null);
  const [creditsLabel, setCreditsLabel] = useState("--");
  const [backendProgress, setBackendProgress] = useState<RequestProgressState | null>(null);
  const [serverAssetLabel, setServerAssetLabel] = useState("--");

  // Per-coin message cache — survives tab switches, stores full message
  // state for each coin so switching back restores the conversation.
  const coinCacheRef = useRef<Map<string, { messages: any[]; elements: any[]; actions: IAction[] }>>(new Map());

  // --- Switch lifecycle refs ---
  // Cancel pending setTimeout from a previous tab switch
  const connectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Monotonic counter: guards against stale setTimeout callbacks
  const switchCountRef = useRef(0);
  // Always holds the latest `connect` function (avoids stale closure captures)
  const connectFnRef = useRef(connect);

  // Active token derived from chatProfile
  const activeToken = chatProfile || undefined;

  // Keep connectFnRef in sync with the latest connect function.
  // Also cancel any pending debounce from the PREVIOUS connect instance
  // to prevent a stale connect from firing after the user has already
  // switched to a different coin.
  useEffect(() => {
    const prev = connectFnRef.current;
    connectFnRef.current = connect;
    if (prev !== connect) {
      (prev as any).cancel?.();
    }
  }, [connect]);

  // Reset only client-side UI state (messages, elements, actions, etc.)
  // Does NOT touch the socket or emit anything to the backend.
  const resetClientState = useCallback(() => {
    setMessages([]);
    setElements([]);
    setActions([]);
    setTokenCount(0);
    setFirstInteraction(undefined);
    setLoading(false);
    setSideView(undefined);
    setTasklist([]);
  }, [setMessages, setElements, setActions, setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist]);

  // Connect on mount, disconnect on unmount.
  // Merged into one effect so React 18 StrictMode re-mount works correctly:
  // mount → connect, cleanup → disconnect, re-mount → connect again.
  useEffect(() => {
    connect({ transports: ["websocket"], userEnv: {} });
    return () => {
      disconnect();
      if (connectTimeoutRef.current) {
        clearTimeout(connectTimeoutRef.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Auto-scroll to bottom
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, actions, askUser]);

  const pushLocalUserBubble = useCallback((text: string) => {
    setMessages((prev: any[]) => [
      ...prev,
      {
        id: uuid(),
        name: "You",
        type: "user_message",
        output: text,
        createdAt: new Date().toISOString(),
      },
    ]);
  }, [setMessages]);

  const actionLabel = useCallback((action: IAction) => {
    const byName: Record<string, string> = {
      show_dashboard: "Dashboard",
      qa_daily_alpha: "Trade Setup",
      generate_setup: "Trade Setup",
      qa_sentiment: "Market Mood",
      qa_whale_tracker: "Whale Moves",
      qa_btc_analysis: "Full Analysis",
      qa_trade_ideas: "Trade Ideas",
      qa_compare: "Compare",
    };
    return byName[action.name] || action.label || "Action";
  }, []);

  // Handle askUser action button click
  const handleAskAction = useCallback(
    (action: IAction) => {
      const label = actionLabel(action);
      pushLocalUserBubble(label);
      setPendingRequest({ label, startedAt: Date.now() });
      if (askUser?.callback) {
        askUser.callback(action);
      }
    },
    [actionLabel, askUser, pushLocalUserBubble],
  );

  // Handle regular message-attached action click (via API callAction)
  const handleMessageAction = useCallback(
    (action: IAction) => {
      const label = actionLabel(action);
      pushLocalUserBubble(label);
      setPendingRequest({ label, startedAt: Date.now() });
      if (apiClient && sessionId) {
        apiClient.callAction(action, sessionId);
      }
    },
    [actionLabel, apiClient, pushLocalUserBubble, sessionId],
  );

  // Flatten nested steps into a linear message list for display.
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements),
    [messages, elements],
  );

  const requestCards = useMemo(() => {
    const traces = new Map<string, RequestTraceCard>();

    for (let idx = 0; idx < (elements ?? []).length; idx += 1) {
      const el = elements[idx];
      if (el?.type !== "custom" || el.name !== "RequestState") continue;
      const props = (el as any).props ?? {};
      const requestId = String(props.requestId || `request-${idx}`);
      const stage = String(props.stage || "Processing request");
      const createdAt = String(el.createdAt || new Date().toISOString());

      const prev = traces.get(requestId);
      if (!prev) {
        traces.set(requestId, {
          requestId,
          requestKind: String(props.requestKind || "request"),
          status: String(props.status || "in_progress"),
          progress: Number(props.progress || 0),
          stages: [stage],
          createdAt,
          updatedAt: createdAt,
        });
        continue;
      }

      const nextStages = prev.stages.includes(stage) ? prev.stages : [...prev.stages, stage];
      traces.set(requestId, {
        ...prev,
        requestKind: String(props.requestKind || prev.requestKind),
        status: String(props.status || prev.status),
        progress: Number(props.progress || prev.progress),
        stages: nextStages,
        updatedAt: createdAt,
      });
    }

    return Array.from(traces.values()).sort(
      (a, b) => Date.parse(a.createdAt || "") - Date.parse(b.createdAt || ""),
    );
  }, [elements]);

  const timelineItems = useMemo(() => {
    const messageItems = flatMessages.map((msg) => ({
      id: `msg-${msg.id}`,
      kind: "message" as const,
      createdAt: msg.createdAt,
      message: msg,
    }));

    const requestItems = requestCards.map((trace) => ({
      id: `request-${trace.requestId}`,
      kind: "request" as const,
      createdAt: trace.createdAt,
      trace,
    }));

    return [...messageItems, ...requestItems].sort(
      (a, b) => Date.parse(a.createdAt || "") - Date.parse(b.createdAt || ""),
    );
  }, [flatMessages, requestCards]);

  const latestUserPrompt = useMemo(() => {
    const msg = [...flatMessages].reverse().find((m) => m.type === "user_message");
    return msg?.output?.toLowerCase() || "";
  }, [flatMessages]);

  useEffect(() => {
    let latestCredits: string | null = null;
    let latestProgress: RequestProgressState | null = null;
    let latestAssetLabel: string | null = null;

    for (const el of elements ?? []) {
      if (el?.type !== "custom") continue;
      if (el.name === "CreditsState") {
        const status = (el as any).props?.status;
        if (typeof status === "string" && status.trim()) {
          latestCredits = status.trim();
        }
      }
      if (el.name === "RequestState") {
        const props = (el as any).props ?? {};
        latestProgress = {
          stage: String(props.stage || "Analyzing request"),
          progress: Number(props.progress || 0),
          status: String(props.status || "in_progress"),
          requestKind: String(props.requestKind || ""),
        };
      }
      if (el.name === "AssetState") {
        const props = (el as any).props ?? {};
        const symbol = String(props.symbol || "").toUpperCase();
        const pair = String(props.pair || "").toUpperCase();
        latestAssetLabel = symbol && pair ? `${symbol} (${pair})` : symbol || null;
      }
    }

    if (latestCredits) {
      setCreditsLabel(latestCredits);
    }
    if (latestProgress) {
      setBackendProgress(latestProgress);
      if (latestProgress.status === "done") {
        setPendingRequest(null);
      }
    }
    if (latestAssetLabel) {
      setServerAssetLabel(latestAssetLabel);
    }
  }, [elements]);

  const progressStages = useMemo(() => {
    if (backendProgress?.requestKind === "dashboard") {
      return ["AI analyzing market", "Collecting signals", "Building dashboard", "Preparing widgets"];
    }
    if (backendProgress?.requestKind === "trade_setup") {
      return ["Request accepted", "Building context snapshot", "Running AI trade analysis", "Preparing setup widgets"];
    }
    if (backendProgress?.requestKind === "analyze") {
      return ["Collecting context", "Preparing widgets", "Analysis ready"];
    }

    const prompt = pendingRequest?.label.toLowerCase() || latestUserPrompt;
    if (prompt.includes("dashboard") || prompt.includes("widgets")) {
      return ["Syncing market feeds", "Building dashboard cards", "Composing compact layout"];
    }
    if (prompt.includes("plan") || prompt.includes("setup") || prompt.includes("trade")) {
      return ["Collecting context snapshot", "Running AI trade analysis", "Building execution widgets"];
    }
    if (prompt.includes("analy") || prompt.includes("snapshot")) {
      return ["Fetching context sources", "Calculating indicators", "Rendering final report"];
    }
    return ["Analyzing request", "Generating answer", "Rendering widgets"];
  }, [backendProgress, latestUserPrompt, pendingRequest]);

  useEffect(() => {
    if (!loading && !pendingRequest) {
      setProgressStep(0);
      return;
    }
    setProgressStep(0);
    const timer = setInterval(() => {
      setProgressStep((prev) => {
        if (prev >= progressStages.length - 1) return prev;
        return prev + 1;
      });
    }, 900);
    return () => clearInterval(timer);
  }, [loading, pendingRequest, progressStages]);

  useEffect(() => {
    if (!pendingRequest) return;
    const pendingTs = pendingRequest.startedAt;
    const hasAssistantAfterPending = flatMessages.some(
      (m) => m.type !== "user_message" && Date.parse(m.createdAt || "") >= pendingTs,
    );
    if (hasAssistantAfterPending && !loading) {
      setPendingRequest(null);
    }
  }, [flatMessages, loading, pendingRequest]);

  // Save current session to localStorage before switching away
  const saveCurrentSession = useCallback(() => {
    if (flatMessages.length === 0) return;
    const firstUser = flatMessages.find((m) => m.type === "user_message");
    const lastMsg = [...flatMessages].reverse().find((m) => m.output?.trim());
    const asset = chatProfile || "ETH";
    const session: SavedSession = {
      id: sessionId || `session-${Date.now()}`,
      asset,
      title: firstUser ? truncate(firstUser.output, 40) : `${asset} Chat`,
      lastMessage: lastMsg ? truncate(lastMsg.output, 60) : "",
      timestamp: flatMessages[flatMessages.length - 1]?.createdAt ?? new Date().toISOString(),
    };

    try {
      if (typeof localStorage === "undefined") return;
      const saved: SavedSession[] = JSON.parse(localStorage.getItem(SESSIONS_KEY) || "[]");
      const rest = saved.filter((s) => s.id !== session.id);
      const updated = [session, ...rest].slice(0, 50);
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(updated));
    } catch {
      // ignore
    }
  }, [flatMessages, chatProfile, sessionId]);

  // Switch to a different token = cache current messages, restore target's, reconnect.
  //
  // The flow is carefully ordered to prevent message duplication:
  //   1. Cancel any pending connect from a previous switch
  //   2. Disconnect old socket IMMEDIATELY (prevents stale messages)
  //   3. Cache current coin's messages & restore target coin's
  //   4. Reconnect after a short delay (lets Recoil propagate chatProfile)
  //   5. Backend sends NO messages when resuming (frontend has cache)
  const handleTokenSelect = useCallback(
    (symbol: string) => {
      if (symbol === chatProfile) return;

      // Cancel pending connect from a previous switch
      if (connectTimeoutRef.current) {
        clearTimeout(connectTimeoutRef.current);
        connectTimeoutRef.current = null;
      }
      const currentSwitch = ++switchCountRef.current;

      // Save current session to sidebar history
      saveCurrentSession();

      // Cache current coin's full message state (with eviction limits)
      const currentCoin = chatProfile || "ETH";
      const cachedMessages = messages.length > MAX_MESSAGES_PER_COIN
        ? messages.slice(-MAX_MESSAGES_PER_COIN)
        : [...messages];
      coinCacheRef.current.set(currentCoin, {
        messages: cachedMessages,
        elements: [...elements],
        actions: [...actions],
      });

      // Evict oldest cached coins if we exceed the limit
      if (coinCacheRef.current.size > MAX_CACHED_COINS) {
        const keys = Array.from(coinCacheRef.current.keys());
        // Remove the first (oldest) entries that aren't the current or target coin
        for (const key of keys) {
          if (coinCacheRef.current.size <= MAX_CACHED_COINS) break;
          if (key !== currentCoin && key !== symbol) {
            coinCacheRef.current.delete(key);
          }
        }
      }

      // Disconnect old socket IMMEDIATELY to prevent stale messages
      // from being appended to Recoil state during the switch gap.
      // The Chainlit session (by sessionId) persists server-side, so
      // on_chat_start will still have access to the previous coin's data.
      disconnect();

      // 1. Set new profile (updates Recoil atom read by connect())
      setChatProfile(symbol);

      // 2. Check if we have cached messages for the target coin
      const cached = coinCacheRef.current.get(symbol);
      if (cached && cached.messages.length > 0) {
        // Restore cached state into Recoil atoms
        setMessages(cached.messages);
        setElements(cached.elements as any);
        setActions(cached.actions);
        setTokenCount(0);
        setFirstInteraction(undefined);
        setLoading(false);
        setSideView(undefined);
        setTasklist([]);
      } else {
        // No cached session — start fresh
        resetClientState();
      }

      // 3. Reconnect with new profile after Recoil propagates.
      // Uses connectFnRef to always call the latest debounced connect
      // (avoids stale closure captures from old renders).
      // switchCountRef guard drops the call if the user switched again.
      const resuming = cached && cached.messages.length > 0;
      connectTimeoutRef.current = setTimeout(() => {
        if (switchCountRef.current !== currentSwitch) return;
        connectFnRef.current({
          transports: ["websocket"],
          userEnv: {
            selected_asset: symbol,
            switching_coin: "true",
            // Suppress welcome auto-message on any token switch.
            resuming_coin: "true",
            has_cached_messages: resuming ? "true" : "false",
          },
        });
      }, 100);
    },
    [chatProfile, setChatProfile, resetClientState, saveCurrentSession, disconnect,
     messages, elements, actions, setMessages, setElements, setActions,
     setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist],
  );

  // New chat = reset + reconnect (same profile)
  const handleNewChat = useCallback(() => {
    if (connectTimeoutRef.current) {
      clearTimeout(connectTimeoutRef.current);
      connectTimeoutRef.current = null;
    }
    ++switchCountRef.current;
    saveCurrentSession();
    // Clear cache for current coin so next visit starts fresh
    const currentCoin = chatProfile || "ETH";
    coinCacheRef.current.delete(currentCoin);
    disconnect();
    resetClientState();
    connectTimeoutRef.current = setTimeout(() => {
      connectFnRef.current({ transports: ["websocket"], userEnv: {} });
    }, 100);
  }, [saveCurrentSession, resetClientState, disconnect, chatProfile]);

  // Send a user message (also handles text-type ask responses)
  const handleSend = useCallback(
    (content: string) => {
      if (!content.trim()) return;

      if (askUser && askUser.spec.type === "text") {
        setPendingRequest({ label: content.trim(), startedAt: Date.now() });
        askUser.callback({
          id: uuid(),
          name: "User",
          type: "user_message" as const,
          output: content.trim(),
          createdAt: new Date().toISOString(),
        });
        return;
      }

      if (disabled) return;
      setPendingRequest({ label: content.trim(), startedAt: Date.now() });
      const message = {
        id: uuid(),
        name: "User",
        type: "user_message" as const,
        output: content.trim(),
        createdAt: new Date().toISOString(),
      };
      sendMessage(message, []);
    },
    [sendMessage, disabled, askUser],
  );

  const handleStop = useCallback(() => { stopTask(); }, [stopTask]);

  // Handle clicking a saved session in the sidebar.
  // Sessions only store metadata (not full messages), so we can't
  // restore the conversation verbatim.  Instead we:
  //   1. Switch to the session's asset tab (which restores coinCacheRef if available)
  //   2. If the session IS the current one, just close the sidebar.
  const handleSelectSession = useCallback(
    (sessionId: string) => {
      // Already viewing this session — do nothing
      if (sessionId === (sessionId ?? "current")) {
        setSidebarOpen(false);
        return;
      }

      // Look up the saved session to find its asset
      try {
        if (typeof localStorage === "undefined") return;
        const saved: SavedSession[] = JSON.parse(
          localStorage.getItem(SESSIONS_KEY) || "[]",
        );
        const target = saved.find((s) => s.id === sessionId);
        if (target && target.asset !== chatProfile) {
          handleTokenSelect(target.asset);
        }
      } catch {
        // ignore localStorage errors
      }

      setSidebarOpen(false);
    },
    [chatProfile, handleTokenSelect],
  );

  // Classify actions into ask-related (onboarding buttons etc.) vs quick actions.
  //
  // IAction.forId is a required (non-optional) string in @chainlit/react-client,
  // so the old `!action.forId` filter never matched.  Instead we match actions
  // to the active ask by comparing forId to askUser.spec.step_id.
  const { quickActions, askActionButtons } = useMemo(() => {
    const askStepId = askUser?.spec?.type === "action" ? askUser.spec.step_id : undefined;

    const quick: IAction[] = [];
    const askBtns: IAction[] = [];

    const askKeys = (askUser?.spec as any)?.keys as string[] | undefined;

    for (const action of actions) {
      if (askStepId && (action.forId === askStepId || askKeys?.includes(action.name))) {
        askBtns.push(action);
      } else if (action.forId) {
        quick.push(action);
      }
    }

    // Deduplicate quick actions by name — keep the most recent instance.
    // Different socket sessions generate different action IDs for the same
    // logical button, so deduplicating by name prevents duplicate buttons
    // after cache restore + reconnect.
    const seen = new Map<string, IAction>();
    for (const a of quick) {
      seen.set(a.name, a);
    }
    return { quickActions: Array.from(seen.values()), askActionButtons: askBtns };
  }, [actions, askUser]);

  const inputDisabled = askUser?.spec.type === "text" ? false : disabled;

  const layoutClasses = compact ? "rx-layout rx-layout--compact" : "rx-layout";

  return (
    <div className={layoutClasses}>
      {!compact && (
        <Sidebar
          isOpen={sidebarOpen}
          onToggle={() => setSidebarOpen(!sidebarOpen)}
          onNewChat={handleNewChat}
          onSelectSession={handleSelectSession}
          currentSessionId={sessionId}
          messages={flatMessages}
          activeAsset={chatProfile}
          filterByAsset={true}
        />
      )}

      <div className="rx-chat">
        <header className={compact ? "rx-chat__header rx-chat__header--compact" : "rx-chat__header"}>
          {!compact && (
            <div className="rx-chat__header-left">
              <button
                className="rx-chat__menu-btn"
                onClick={() => setSidebarOpen(!sidebarOpen)}
                title="Toggle sidebar"
              >
                <MenuIcon />
              </button>
              <h1 className="rx-chat__title">RateXAI</h1>
              <ConnectionStatus connected={!!connected} />
            </div>
          )}

          {compact && (
            <div className="rx-chat__header-left">
              <h1 className="rx-chat__title">RateXAI</h1>
              <ConnectionStatus connected={!!connected} />
            </div>
          )}

          <TokenTabs activeToken={activeToken} onSelect={handleTokenSelect} />

          {!compact && tokenCount > 0 && (
            <span className="rx-chat__tokens">{tokenCount} tokens</span>
          )}
          <span className="rx-chat__server-asset" title="Server-side asset context">
            Server: {serverAssetLabel}
          </span>
          <span className="rx-chat__credits" title="Credit balance">
            Credits: {creditsLabel}
          </span>
        </header>

        <main className="rx-chat__messages">
          {flatMessages.length === 0 && connected && (
            <WelcomeScreen onSuggestion={handleSend} />
          )}

          {flatMessages.length === 0 && !connected && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Connecting...</span>
            </div>
          )}

          {timelineItems.map((item) => {
            if (item.kind === "request") {
              const title = requestKindTitle(item.trace.requestKind);
              return (
                <div key={item.id} className="rx-request-trace" role="status" aria-live="polite">
                  <div className="rx-request-trace__head">
                    <span className="rx-request-trace__title">{title}</span>
                    <span className={`rx-request-trace__status rx-request-trace__status--${item.trace.status}`}>
                      {item.trace.status === "done" ? "Done" : "In progress"}
                    </span>
                  </div>
                  <div className="rx-request-trace__bar">
                    <span
                      className="rx-request-trace__fill"
                      style={{ width: `${Math.max(0, Math.min(100, item.trace.progress))}%` }}
                    />
                  </div>
                  <ul className="rx-request-trace__stages">
                    {item.trace.stages.map((stage) => (
                      <li key={`${item.trace.requestId}-${stage}`}>{stage}</li>
                    ))}
                  </ul>
                </div>
              );
            }

            return (
              <ErrorBoundary key={item.id}>
                <MessageBubble
                  message={item.message}
                  elements={elements}
                  onActionClick={handleMessageAction}
                />
              </ErrorBoundary>
            );
          })}

          {(loading || !!pendingRequest || backendProgress?.status === "in_progress") &&
            flatMessages.length > 0 && !flatMessages.some((m) => m.streaming) && (
            <div className="rx-chat__progress" aria-live="polite">
              <div className="rx-chat__progress-head">
                <span className="rx-chat__thinking-icon" />
                <span className="rx-chat__thinking-text">
                  {backendProgress?.stage || "AI is working on your request"}
                </span>
              </div>
              <div className="rx-chat__progress-bar">
                <span
                  className="rx-chat__progress-fill"
                  style={{
                    width: `${backendProgress?.progress || ((progressStep + 1) / progressStages.length) * 100}%`,
                  }}
                />
              </div>
              <ul className="rx-chat__progress-list">
                {progressStages.map((stage, idx) => (
                  <li
                    key={stage}
                    className={idx <= progressStep ? "is-active" : ""}
                  >
                    {stage}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {askUser && askUser.spec.type === "action" && askActionButtons.length > 0 && (
            <div className="rx-chat__actions">
              {askActionButtons.map((action) => (
                <button
                  key={action.id}
                  className="rx-chat__action-btn"
                  title={action.tooltip}
                  onClick={() => handleAskAction(action)}
                >
                  {action.label}
                </button>
              ))}
            </div>
          )}

          <div ref={messagesEndRef} />
        </main>

        {/* Sticky Quick Actions bar */}
        {quickActions.length > 0 && (
          <div className="rx-quick-actions">
            {quickActions.map((action) => (
              <button
                key={action.id}
                className="rx-quick-actions__btn"
                title={action.tooltip}
                onClick={() => handleMessageAction(action)}
              >
                {action.label}
              </button>
            ))}
          </div>
        )}

        <ChatInput
          onSend={handleSend}
          onStop={handleStop}
          disabled={inputDisabled}
          loading={loading}
        />
      </div>
    </div>
  );
}

// ─── Helpers ──────────────────────────────────────────────────────────────

export interface FlatMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
  streaming?: boolean;
  widgetHtml?: string;
}

function flattenMessages(steps: any[], elements: any[]): FlatMessage[] {
  const result: FlatMessage[] = [];

  const widgetHtmlByStepId = new Map<string, string>();
  for (const el of elements) {
    if (el.type === "custom" && el.name === "WidgetCard" && el.forId) {
      const html = (el as any).props?.html;
      if (html) {
        const existing = widgetHtmlByStepId.get(el.forId) ?? "";
        widgetHtmlByStepId.set(el.forId, existing + html);
      }
    }
  }

  for (const step of steps) {
    const output = step.output ?? "";
    const hasContent = output.trim().length > 0;
    const widgetHtml = widgetHtmlByStepId.get(step.id);
    const hasWidget = !!widgetHtml;

    if (step.type === "user_message") {
      result.push({
        id: step.id,
        name: step.name || "You",
        type: step.type,
        output,
        createdAt: step.createdAt ?? new Date().toISOString(),
        streaming: step.streaming,
      });
    } else if ((hasContent || hasWidget) && step.type !== "tool" && step.type !== "llm") {
      result.push({
        id: step.id,
        name: step.name || "AI",
        type: step.type,
        output,
        createdAt: step.createdAt ?? new Date().toISOString(),
        streaming: step.streaming,
        widgetHtml,
      });
    }

    if (step.steps?.length) {
      result.push(...flattenMessages(step.steps, elements));
    }
  }

  return result;
}

function MenuIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </svg>
  );
}

function requestKindTitle(kind: string): string {
  const map: Record<string, string> = {
    dashboard: "Dashboard",
    trade_setup: "Trade Setup",
    analyze: "Analysis",
  };
  return map[kind] || "Request";
}
