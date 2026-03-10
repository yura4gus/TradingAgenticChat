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
const SNAPSHOTS_KEY = "ratexai-chat-snapshots";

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

interface SavedSnapshot {
  sessionId: string;
  asset: string;
  messages: any[];
  elements: any[];
  actions: any[];
  updatedAt: string;
}

interface RequestTraceCard {
  requestId: string;
  anchorMessageId?: string;
  requestKind: string;
  status: string;
  progress: number;
  stages: string[];
  taskHeader: string;
  compactStatus: string;
  contextLine: string;
  expandedSteps?: string[];
  widgetAssemblyStates?: string[];
  finalCompletion?: string[];
  createdAt: string;
  updatedAt: string;
}

interface StateEvent {
  event: string;
  createdAt: string;
  [key: string]: unknown;
}

interface SetupStateItem {
  planId: string;
  asset: string;
  status: "draft" | "active" | "confirmed" | "cancelled" | "executed" | "expired";
  side?: string;
  timeframe?: string;
  entry?: number;
  target?: number;
  stop?: number;
  riskPct?: number;
  expectedRr?: number;
  executionStatus?: string;
  confirmed?: boolean;
  executed?: boolean;
  positionId?: string;
  createdAt?: string;
  updatedAt?: string;
}

interface PipelineSummaryState {
  runId: string;
  scenario: string;
  assetSymbol: string;
  status: string;
  stageMetricsMs?: Record<string, number>;
  widgetCompleteness?: Record<string, number>;
  error?: string;
  updatedAt?: string;
}

interface HotCommand {
  id: string;
  label: string;
  value: string;
  costHint?: string;
}

interface BillingLedgerItem {
  created_at?: string;
  source?: string;
  command?: string;
  amount?: number;
  balance_after?: number;
  task_type?: string;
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
  const { messages } = useChatMessages();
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
  const [pendingRequest, setPendingRequest] = useState<{ label: string; startedAt: number } | null>(null);
  const [expandedTraceIds, setExpandedTraceIds] = useState<Set<string>>(new Set());
  const outboundUserMessageOrderRef = useRef<string[]>([]);
  const userMessageAssetRef = useRef<Record<string, string>>({});
  const [creditsLabel, setCreditsLabel] = useState("--");
  const [commandCosts, setCommandCosts] = useState<Record<string, number>>({});
  const [billingLedger, setBillingLedger] = useState<BillingLedgerItem[]>([]);
  const [serverAssetLabel, setServerAssetLabel] = useState("--");
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [billingPanelOpen, setBillingPanelOpen] = useState(false);
  const [billingFilterSource, setBillingFilterSource] = useState<string>("all");
  const [billingFilterTask, setBillingFilterTask] = useState<string>("all");
  const [billingChargedOnly, setBillingChargedOnly] = useState(false);
  const [isContextSwitching, setIsContextSwitching] = useState(false);
  const [profileMeta, setProfileMeta] = useState<{
    style: string;
    riskProfile: string;
    subscriptionTier: string;
  }>({ style: "--", riskProfile: "--", subscriptionTier: "--" });
  const [llmMeta, setLlmMeta] = useState<{
    provider: string;
    model: string;
    available: string;
    hint: string;
  }>({
    provider: "unknown",
    model: "unknown",
    available: "Claude, Qwen, Demo",
    hint: "Set LLM_PROVIDER env var to switch (auto/claude/qwen/demo)",
  });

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

  const pushLocalUserBubble = useCallback((text: string): string => {
    const id = uuid();
    userMessageAssetRef.current[id] = (activeToken || "ETH").toUpperCase();
    setMessages((prev: any[]) => [
      ...prev,
      {
        id,
        name: "You",
        type: "user_message",
        output: text,
        createdAt: new Date().toISOString(),
      },
    ]);
    return id;
  }, [setMessages, activeToken]);

  const trackOutboundUserMessage = useCallback((id: string) => {
    if (!id) return;
    const list = outboundUserMessageOrderRef.current;
    if (list[list.length - 1] !== id) {
      list.push(id);
      if (list.length > 120) {
        list.splice(0, list.length - 120);
      }
    }
  }, []);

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
      const messageId = pushLocalUserBubble(label);
      trackOutboundUserMessage(messageId);
      setPendingRequest({ label, startedAt: Date.now() });
      if (askUser?.callback) {
        askUser.callback(action);
      }
    },
    [actionLabel, askUser, pushLocalUserBubble, trackOutboundUserMessage],
  );

  // Handle regular message-attached action click (via API callAction)
  const handleMessageAction = useCallback(
    (action: IAction) => {
      const label = actionLabel(action);
      const messageId = pushLocalUserBubble(label);
      trackOutboundUserMessage(messageId);
      setPendingRequest({ label, startedAt: Date.now() });
      if (apiClient && sessionId) {
        apiClient.callAction(action, sessionId);
      }
    },
    [actionLabel, apiClient, pushLocalUserBubble, sessionId, trackOutboundUserMessage],
  );

  const stateEvents = useMemo(() => collectStateEvents(messages), [messages]);

  // Flatten nested steps into a linear message list for display.
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements, stateEvents, userMessageAssetRef.current),
    [messages, elements, stateEvents],
  );

  const visibleMessages = useMemo(() => {
    const active = (activeToken || "").toUpperCase();
    if (!active) return flatMessages;
    return flatMessages.filter((m) => String(m.assetSymbol || "").toUpperCase() === active);
  }, [flatMessages, activeToken]);

  // Auto-scroll to bottom for both new messages and staged request-state updates.
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
  }, [messages, actions, askUser, stateEvents]);

  const requestCards = useMemo(() => {
    const traces = new Map<string, RequestTraceCard>();
    const active = (activeToken || "").toUpperCase();
    const latestUserPrompt = [...visibleMessages].reverse().find((m) => m.type === "user_message")?.output || "";
    const assetForHeader = active || "ETH";
    const userMessages = visibleMessages.filter((m) => m.type === "user_message");
    const userMessageIds = userMessages.map((m) => m.id);
    const userMessageIdSet = new Set(userMessageIds);
    const queuedUserIds = outboundUserMessageOrderRef.current.filter((id) => userMessageIdSet.has(id));
    let queuePtr = 0;
    const assignedUserIds = new Set<string>();

    const nearestUserByTime = (createdAt: string): string | undefined => {
      const ts = Date.parse(createdAt || "");
      if (!Number.isFinite(ts)) return userMessageIds[userMessageIds.length - 1];
      let candidate: string | undefined;
      for (const um of userMessages) {
        const uts = Date.parse(um.createdAt || "");
        if (Number.isFinite(uts) && uts <= ts) {
          candidate = um.id;
        }
      }
      return candidate || userMessageIds[userMessageIds.length - 1];
    };

    const allocateAnchor = (createdAt: string): string | undefined => {
      while (queuePtr < queuedUserIds.length) {
        const queued = queuedUserIds[queuePtr++];
        if (queued && !assignedUserIds.has(queued)) {
          assignedUserIds.add(queued);
          return queued;
        }
      }
      const byTime = nearestUserByTime(createdAt);
      if (byTime) assignedUserIds.add(byTime);
      return byTime;
    };

    const processRequestIds = new Set<string>();
    for (let idx = 0; idx < stateEvents.length; idx += 1) {
      const ev = stateEvents[idx];
      if (ev.event === "process_state") {
        const requestId = String(ev.requestId || "");
        if (requestId) processRequestIds.add(requestId);
      }
    }

    const processRequestIds = new Set<string>();
    for (let idx = 0; idx < stateEvents.length; idx += 1) {
      const ev = stateEvents[idx];
      if (ev.event === "process_state") {
        const requestId = String(ev.requestId || "");
        if (requestId) processRequestIds.add(requestId);
      }
    }

    for (let idx = 0; idx < stateEvents.length; idx += 1) {
      const ev = stateEvents[idx];
      if (ev.event !== "request_state" && ev.event !== "process_state") continue;
      const evAsset = String(ev.assetSymbol || "").toUpperCase();
      if (active && evAsset && evAsset !== active) continue;
      const requestId = String(ev.requestId || `request-${idx}`);
      const requestKind = String(ev.requestKind || "request");
      if (requestKind === "routing") continue;
      if (ev.event === "request_state" && processRequestIds.has(requestId)) continue;
      const stage = String(ev.stage || "Processing request");
      const createdAt = String(ev.createdAt || new Date().toISOString());

      const prev = traces.get(requestId);
      if (!prev) {
        const taskHeader = deriveTaskHeader(requestKind, stage, assetForHeader, latestUserPrompt);
        const compactStatus = compactStatusFromStage(stage);
        traces.set(requestId, {
          requestId,
          anchorMessageId: allocateAnchor(createdAt),
          requestKind,
          status: String(ev.status || "in_progress"),
          progress: Number(ev.progress || 0),
          stages: [stage],
          taskHeader: String(ev.taskHeader || taskHeader),
          compactStatus: String(ev.compactStatus || compactStatus),
          contextLine: String(ev.contextLine || contextLineFromPrompt(latestUserPrompt, assetForHeader)),
          expandedSteps: Array.isArray(ev.expandedSteps)
            ? (ev.expandedSteps as unknown[]).map((v) => String(v))
            : undefined,
          widgetAssemblyStates: Array.isArray(ev.widgetAssemblyStates)
            ? (ev.widgetAssemblyStates as unknown[]).map((v) => String(v))
            : undefined,
          finalCompletion: Array.isArray(ev.finalCompletion)
            ? (ev.finalCompletion as unknown[]).map((v) => String(v))
            : undefined,
          createdAt,
          updatedAt: createdAt,
        });
        continue;
      }

      const nextStages = prev.stages.includes(stage) ? prev.stages : [...prev.stages, stage];
      const nextStatus = String(ev.status || prev.status);
      const nextProgress = Number(ev.progress || prev.progress);
      if (
        prev.stages[prev.stages.length - 1] === stage
        && prev.status === nextStatus
        && prev.progress === nextProgress
      ) {
        continue;
      }
      traces.set(requestId, {
        ...prev,
        anchorMessageId: prev.anchorMessageId || allocateAnchor(createdAt),
        requestKind: String(ev.requestKind || prev.requestKind),
        status: nextStatus,
        progress: nextProgress,
        stages: nextStages,
        taskHeader: String(
          ev.taskHeader
            || deriveTaskHeader(
              String(ev.requestKind || prev.requestKind),
              stage,
              assetForHeader,
              latestUserPrompt,
            ),
        ),
        compactStatus: String(ev.compactStatus || compactStatusFromStage(stage)),
        contextLine: String(ev.contextLine || contextLineFromPrompt(latestUserPrompt, assetForHeader)),
        expandedSteps: Array.isArray(ev.expandedSteps)
          ? (ev.expandedSteps as unknown[]).map((v) => String(v))
          : prev.expandedSteps,
        widgetAssemblyStates: Array.isArray(ev.widgetAssemblyStates)
          ? (ev.widgetAssemblyStates as unknown[]).map((v) => String(v))
          : prev.widgetAssemblyStates,
        finalCompletion: Array.isArray(ev.finalCompletion)
          ? (ev.finalCompletion as unknown[]).map((v) => String(v))
          : prev.finalCompletion,
        updatedAt: createdAt,
      });
    }

    const ordered = Array.from(traces.values()).sort(
      (a, b) => Date.parse(a.createdAt || "") - Date.parse(b.createdAt || ""),
    );
    const activeOrStopped = ordered.filter(
      (trace) => trace.status === "in_progress" || trace.status === "stopped",
    );
    if (activeOrStopped.length > 0) return activeOrStopped;
    return ordered.length > 0 ? [ordered[ordered.length - 1]] : [];
  }, [stateEvents, activeToken, visibleMessages]);

  useEffect(() => {
    if (!isContextSwitching) return;
    const token = (activeToken || "").toUpperCase();
    if (token && serverAssetLabel.toUpperCase().startsWith(token)) {
      setIsContextSwitching(false);
    }
  }, [activeToken, isContextSwitching, serverAssetLabel]);

  const activeRequestTrace = useMemo(() => {
    if (requestCards.length === 0) return null;
    const sorted = [...requestCards].sort(
      (a, b) => Date.parse(a.updatedAt || a.createdAt || "") - Date.parse(b.updatedAt || b.createdAt || ""),
    );
    return sorted[sorted.length - 1] || null;
  }, [requestCards]);

  const activeTraceAnchorMessageId = useMemo(() => {
    if (!activeRequestTrace) return null;
    if (activeRequestTrace.anchorMessageId) return activeRequestTrace.anchorMessageId;
    const users = visibleMessages.filter((m) => m.type === "user_message");
    if (users.length === 0) return null;
    return users[users.length - 1].id;
  }, [activeRequestTrace, visibleMessages]);

  const showBottomLiveIndicator = useMemo(() => {
    if (!activeRequestTrace) return false;
    if (activeRequestTrace.status !== "in_progress") return false;

    const latestUserTs = [...visibleMessages]
      .reverse()
      .find((m) => m.type === "user_message")?.createdAt;
    const anchorTs = Date.parse(latestUserTs || activeRequestTrace.createdAt || "");
    if (!Number.isFinite(anchorTs)) return false;

    return visibleMessages.some(
      (m) =>
        m.type !== "user_message" &&
        Number.isFinite(Date.parse(m.createdAt || "")) &&
        Date.parse(m.createdAt || "") >= anchorTs,
    );
  }, [activeRequestTrace, visibleMessages]);

  const renderActiveTrace = (trace: RequestTraceCard) => {
    const title = trace.taskHeader || requestKindTitle(trace.requestKind);
    const allStages = Array.from(new Set(trace.stages.filter((s) => String(s).trim().length > 0)));
    const currentStage = trace.stages[trace.stages.length - 1] || allStages[0];
    const widgetStates =
      trace.widgetAssemblyStates && trace.widgetAssemblyStates.length > 0
        ? trace.widgetAssemblyStates
        : widgetAssemblyStates(trace.stages);
    const rawFinalSummary =
      trace.finalCompletion && trace.finalCompletion.length > 0
        ? trace.finalCompletion
        : finalSummaryLines(trace, widgetStates);
    const currentStageNormalized = String(currentStage || "").trim().toLowerCase();
    const finalSummary = Array.from(new Set(rawFinalSummary.map((v) => String(v).trim()).filter(Boolean))).filter(
      (line) => line.toLowerCase() !== currentStageNormalized,
    );
    const isDone = trace.status === "done";
    const isExpanded = expandedTraceIds.has(trace.requestId);
    const visibleStages = isExpanded ? allStages : (isDone ? allStages.slice(-2) : allStages.slice(-3));
    const canToggleHistory = allStages.length > visibleStages.length;

    const compactThinkingLine = (() => {
      const stage = String(currentStage || "Processing").trim();
      if (/^(Thinking|Analyzing|Scanning|Collecting|Building|Preparing|Checking|Routing)\b/i.test(stage)) {
        return stage;
      }
      const verbs = ["Thinking", "Analyzing", "Scanning", "Collecting", "Building", "Preparing", "Checking", "Routing"];
      const idx = Math.abs((trace.requestId || "").length + trace.stages.length) % verbs.length;
      return `${verbs[idx]} ${stage.toLowerCase()}`;
    })();

    // Done state: show completion line
    if (trace.status === "done") {
      return (
        <div
          key={`request-${trace.requestId}`}
          className="rx-request-trace rx-request-trace--done"
          role="status"
          aria-live="polite"
        >
          <div className="rx-request-trace__head">
            <span className="rx-request-trace__dot" />
            <span className="rx-request-trace__title">{currentStage || `${title} ready`}</span>
          </div>
        </div>
      );
    }

    return (
      <div
        key={`request-${trace.requestId}`}
        className={`rx-request-trace rx-request-trace--${trace.status}`}
        role="status"
        aria-live="polite"
      >
        <div className="rx-request-trace__head">
          <span className="rx-request-trace__dot" />
          <span className="rx-request-trace__title">{title}</span>
        </div>
        <div className="rx-request-trace__line">{renderStageLabel(trace.compactStatus || compactThinkingLine)}</div>
        <ul className="rx-request-trace__timeline">
          {visibleStages.map((step, idx) => {
            const isCurrent = idx === visibleStages.length - 1 && trace.status !== "done";
            return (
              <li key={`${trace.requestId}-${step}`} className={isCurrent ? "is-current" : "is-done"}>
                <span className="rx-request-trace__timeline-mark">{isCurrent ? "→" : "✓"}</span>
                <span>{step}</span>
              </li>
            );
          })}
        </ul>
        {isDone && finalSummary.length > 0 ? (
          <div className="rx-request-trace__final">
            {finalSummary.map((line) => (
              <div key={`${trace.requestId}-${line}`}>{line}</div>
            ))}
          </div>
        ) : null}
        {widgetStates.length > 0 ? (
          <div className="rx-request-trace__widgets-inline">
            {widgetStates[widgetStates.length - 1]}
          </div>
        ) : null}
        {canToggleHistory && !isExpanded ? (
          <button
            type="button"
            className="rx-request-trace__toggle"
            onClick={() => {
              setExpandedTraceIds((prev) => {
                const next = new Set(prev);
                next.add(trace.requestId);
                return next;
              });
            }}
          >
            Show history
          </button>
        ) : null}
        {isExpanded && canToggleHistory ? (
          <button
            type="button"
            className="rx-request-trace__toggle"
            onClick={() => {
              setExpandedTraceIds((prev) => {
                const next = new Set(prev);
                next.delete(trace.requestId);
                return next;
              });
            }}
          >
            Hide history
          </button>
        ) : null}
        {trace.status === "stopped" && (
          <button
            className="rx-request-trace__restart"
            onClick={() => restartTraceScenario(trace)}
            type="button"
          >
            Restart Scenario
          </button>
        )}
      </div>
    );
  };

  const renderBottomLiveIndicator = (trace: RequestTraceCard) => {
    if (trace.status !== "in_progress") return null;
    return (
      <div className="rx-chat__live-indicator" role="status" aria-live="polite">
        <span className="rx-chat__live-indicator-dot" />
        <span>{trace.compactStatus || "Processing"}</span>
      </div>
    );
  };

  const restartCommandForRequestKind = useCallback(
    (requestKind: string): string => {
      const token = (activeToken || "ETH").toUpperCase();
      const normalized = (requestKind || "").toLowerCase();
      const mapping: Record<string, string> = {
        dashboard: "dashboard",
        analyze: "analyze",
        status: "status",
        feed: "feed",
        risk: "risk",
        audit: "audit",
        compare: "compare",
        trade_setup: "plan",
        trade_ideas: "ideas",
        model: "model",
        daily_alpha: "today's alpha",
        sentiment: "market mood",
        whale_tracker: "show whales",
        token_safety: `is ${token} safe`,
        quick_research: "quick research",
        risk_overview: "risk overview",
        pre_trade: "pre trade",
      };
      return mapping[normalized] || normalized.replace(/_/g, " ");
    },
    [activeToken],
  );

  const restartTraceScenario = (trace: RequestTraceCard) => {
    const cmd = restartCommandForRequestKind(trace.requestKind);
    handleSend(cmd);
  };

  useEffect(() => {
    let latestCredits: string | null = null;
    let latestAssetLabel: string | null = null;

    for (const ev of stateEvents) {
      if (ev.event === "credits_state") {
        const status = String(ev.status || "").trim();
        if (status) latestCredits = status;
        if (ev.commandCosts && typeof ev.commandCosts === "object") {
          setCommandCosts(ev.commandCosts as Record<string, number>);
        }
      }
      if (ev.event === "billing_ledger_state" && Array.isArray(ev.items)) {
        setBillingLedger(ev.items as BillingLedgerItem[]);
      }
      if (ev.event === "request_state" || ev.event === "process_state") {
        const evAsset = String(ev.assetSymbol || "").toUpperCase();
        const active = (activeToken || "").toUpperCase();
        const sameAsset = !active || !evAsset || evAsset === active;
        if (sameAsset && String(ev.status || "") === "done") {
          setPendingRequest(null);
        }
      }
      if (ev.event === "asset_state") {
        const symbol = String(ev.symbol || "").toUpperCase();
        const pair = String(ev.pair || "").toUpperCase();
        latestAssetLabel = symbol && pair ? `${symbol} (${pair})` : symbol || null;
      }
      if (ev.event === "profile_state") {
        setProfileMeta({
          style: String(ev.style || "--"),
          riskProfile: String(ev.riskProfile || "--"),
          subscriptionTier: String(ev.subscriptionTier || "--"),
        });
      }
      if (ev.event === "llm_state") {
        const available = Array.isArray(ev.available)
          ? ev.available.map((x) => String(x)).join(", ")
          : String(ev.available || "Claude, Qwen, Demo");
        setLlmMeta({
          provider: String(ev.provider || "unknown"),
          model: String(ev.model || "unknown"),
          available,
          hint: String(ev.hint || ""),
        });
      }
    }

    if (latestCredits) {
      setCreditsLabel(latestCredits);
    }
    if (latestAssetLabel) {
      setServerAssetLabel(latestAssetLabel);
    }
  }, [stateEvents, activeToken]);

  useEffect(() => {
    if (!pendingRequest) return;
    const pendingTs = pendingRequest.startedAt;
    const hasAssistantAfterPending = visibleMessages.some(
      (m) => m.type !== "user_message" && Date.parse(m.createdAt || "") >= pendingTs,
    );
    if (hasAssistantAfterPending && !loading) {
      setPendingRequest(null);
    }
  }, [visibleMessages, loading, pendingRequest]);

  useEffect(() => {
    if (!pendingRequest) return;
    const timeout = setTimeout(() => {
      setPendingRequest(null);
    }, 30000);
    return () => clearTimeout(timeout);
  }, [pendingRequest]);

  const loadSnapshots = useCallback((): Record<string, SavedSnapshot> => {
    try {
      if (typeof localStorage === "undefined") return {};
      const raw = localStorage.getItem(SNAPSHOTS_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === "object") return parsed as Record<string, SavedSnapshot>;
    } catch {
      // ignore
    }
    return {};
  }, []);

  const persistSnapshot = useCallback((snapshot: SavedSnapshot) => {
    try {
      if (typeof localStorage === "undefined") return;
      const snapshots = loadSnapshots();
      snapshots[snapshot.sessionId] = snapshot;
      const entries = Object.entries(snapshots)
        .sort((a, b) => Date.parse(b[1].updatedAt || "") - Date.parse(a[1].updatedAt || ""))
        .slice(0, 80);
      const compact: Record<string, SavedSnapshot> = {};
      for (const [id, item] of entries) compact[id] = item;
      localStorage.setItem(SNAPSHOTS_KEY, JSON.stringify(compact));
    } catch {
      // ignore
    }
  }, [loadSnapshots]);

  // Save current session to localStorage before switching away
  const saveCurrentSession = useCallback(() => {
    if (visibleMessages.length === 0) return;
    const firstUser = visibleMessages.find((m) => m.type === "user_message");
    const lastMsg = [...visibleMessages].reverse().find((m) => m.output?.trim());
    const asset = chatProfile || "ETH";
    const session: SavedSession = {
      id: sessionId || `session-${Date.now()}`,
      asset,
      title: firstUser ? truncate(firstUser.output, 40) : `${asset} Chat`,
      lastMessage: lastMsg ? truncate(lastMsg.output, 60) : "",
      timestamp: visibleMessages[visibleMessages.length - 1]?.createdAt ?? new Date().toISOString(),
    };

    try {
      if (typeof localStorage === "undefined") return;
      const saved: SavedSession[] = JSON.parse(localStorage.getItem(SESSIONS_KEY) || "[]");
      const rest = saved.filter((s) => s.id !== session.id);
      const updated = [session, ...rest].slice(0, 50);
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(updated));

      const snapshot: SavedSnapshot = {
        sessionId: session.id,
        asset,
        messages: messages.slice(-MAX_MESSAGES_PER_COIN),
        elements: elements.slice(-MAX_MESSAGES_PER_COIN),
        actions: actions.map((a) => ({
          id: a.id,
          forId: a.forId,
          name: a.name,
          label: a.label,
          payload: a.payload,
          tooltip: a.tooltip,
        })),
        updatedAt: new Date().toISOString(),
      };
      persistSnapshot(snapshot);
    } catch {
      // ignore
    }
  }, [visibleMessages, chatProfile, sessionId, messages, elements, actions, persistSnapshot]);

  useEffect(() => {
    if (visibleMessages.length === 0) return;
    const t = setTimeout(() => saveCurrentSession(), 250);
    return () => clearTimeout(t);
  }, [visibleMessages, elements, actions, saveCurrentSession]);

  // Switch token context without generating chat messages.
  // We cache/restore local timeline and send a silent action callback so
  // backend updates server-side asset context in the same websocket session.
  const handleTokenSelect = useCallback(
    (symbol: string) => {
      if (symbol === chatProfile) return;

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

      // Update local tab/profile state.
      setChatProfile(symbol);
      setIsContextSwitching(true);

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
        const snapshots = Object.values(loadSnapshots())
          .filter((s) => s.asset === symbol)
          .sort((a, b) => Date.parse(b.updatedAt || "") - Date.parse(a.updatedAt || ""));
        const latest = snapshots[0];
        if (latest && Array.isArray(latest.messages)) {
          setMessages(latest.messages);
          setElements(Array.isArray(latest.elements) ? (latest.elements as any) : []);
          setActions(
            Array.isArray(latest.actions)
              ? latest.actions.map((a: any) => ({
                  id: String(a?.id || uuid()),
                  forId: String(a?.forId || ""),
                  name: String(a?.name || "action"),
                  label: String(a?.label || "Action"),
                  payload: (a?.payload || {}) as Record<string, string>,
                  tooltip: String(a?.tooltip || ""),
                  onClick: () => {},
                }))
              : [],
          );
        } else {
          // No cached session — start fresh
          resetClientState();
        }
      }

      // Switch server-side market context in-place (no reconnect flicker).
      if (apiClient && sessionId) {
        apiClient.callAction(
          {
            id: `set-asset-${uuid()}`,
            forId: sessionId,
            name: "set_asset_context",
            label: "Set Asset Context",
            payload: { value: symbol },
            tooltip: "",
            onClick: () => {},
          },
          sessionId,
        );
      } else {
        setIsContextSwitching(false);
      }
    },
    [chatProfile, setChatProfile, resetClientState, saveCurrentSession,
      messages, elements, actions, setMessages, setElements, setActions,
      setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist, apiClient, sessionId, loadSnapshots],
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
        const outboundId = uuid();
        userMessageAssetRef.current[outboundId] = (activeToken || "ETH").toUpperCase();
        trackOutboundUserMessage(outboundId);
        setPendingRequest({ label: content.trim(), startedAt: Date.now() });
        askUser.callback({
          id: outboundId,
          name: "User",
          type: "user_message" as const,
          output: content.trim(),
          createdAt: new Date().toISOString(),
        });
        return;
      }

      if (disabled) return;
      const outboundId = uuid();
      userMessageAssetRef.current[outboundId] = (activeToken || "ETH").toUpperCase();
      trackOutboundUserMessage(outboundId);
      setPendingRequest({ label: content.trim(), startedAt: Date.now() });
      const message = {
        id: outboundId,
        name: "User",
        type: "user_message" as const,
        output: content.trim(),
        createdAt: new Date().toISOString(),
      };
      sendMessage(message, []);
    },
    [sendMessage, disabled, askUser, trackOutboundUserMessage, activeToken],
  );

  const handleStop = useCallback(() => { stopTask(); }, [stopTask]);

  const runExecutionPreset = useCallback(
    (side: "buy" | "sell", value: string) => {
      const token = (activeToken || "ETH").toUpperCase();
      const command = side === "buy" ? `buy ${token} ${value} usd` : `sell ${token} ${value}`;
      handleSend(command);
    },
    [activeToken, handleSend],
  );

  // Handle clicking a saved session in the sidebar.
  // Sessions only store metadata (not full messages), so we can't
  // restore the conversation verbatim.  Instead we:
  //   1. Switch to the session's asset tab (which restores coinCacheRef if available)
  //   2. If the session IS the current one, just close the sidebar.
  const handleSelectSession = useCallback(
    (selectedSessionId: string) => {
      // Already viewing this session — do nothing
      if (selectedSessionId === (sessionId ?? "current")) {
        setSidebarOpen(false);
        return;
      }

      // Look up the saved session to find its asset
      try {
        if (typeof localStorage === "undefined") return;
        const saved: SavedSession[] = JSON.parse(
          localStorage.getItem(SESSIONS_KEY) || "[]",
        );
        const target = saved.find((s) => s.id === selectedSessionId);
        if (target && target.asset !== chatProfile) {
          const snap = loadSnapshots()[selectedSessionId];
          if (snap?.asset === target.asset) {
            coinCacheRef.current.set(target.asset, {
              messages: Array.isArray(snap.messages) ? snap.messages : [],
              elements: Array.isArray(snap.elements) ? snap.elements : [],
              actions: Array.isArray(snap.actions)
                ? snap.actions.map((a: any) => ({
                    id: String(a?.id || uuid()),
                    forId: String(a?.forId || ""),
                    name: String(a?.name || "action"),
                    label: String(a?.label || "Action"),
                    payload: (a?.payload || {}) as Record<string, string>,
                    tooltip: String(a?.tooltip || ""),
                    onClick: () => {},
                  }))
                : [],
            });
          }
          handleTokenSelect(target.asset);
        } else if (target && target.asset === chatProfile) {
          const snap = loadSnapshots()[selectedSessionId];
          if (snap?.asset === target.asset) {
            setMessages(Array.isArray(snap.messages) ? snap.messages : []);
            setElements(Array.isArray(snap.elements) ? (snap.elements as any) : []);
            setActions(
              Array.isArray(snap.actions)
                ? snap.actions.map((a: any) => ({
                    id: String(a?.id || uuid()),
                    forId: String(a?.forId || ""),
                    name: String(a?.name || "action"),
                    label: String(a?.label || "Action"),
                    payload: (a?.payload || {}) as Record<string, string>,
                    tooltip: String(a?.tooltip || ""),
                    onClick: () => {},
                  }))
                : [],
            );
          }
        }
      } catch {
        // ignore localStorage errors
      }

      setSidebarOpen(false);
    },
    [chatProfile, handleTokenSelect, loadSnapshots, setMessages, setElements, setActions, sessionId],
  );

  // Classify actions into ask-related buttons.
  //
  // IAction.forId is a required (non-optional) string in @chainlit/react-client,
  // so the old `!action.forId` filter never matched.  Instead we match actions
  // to the active ask by comparing forId to askUser.spec.step_id.
  const askActionButtons = useMemo(() => {
    const askStepId = askUser?.spec?.type === "action" ? askUser.spec.step_id : undefined;

    const askBtns: IAction[] = [];

    const askKeys = (askUser?.spec as any)?.keys as string[] | undefined;

    for (const action of actions) {
      if (askStepId && (action.forId === askStepId || askKeys?.includes(action.name))) {
        askBtns.push(action);
      }
    }
    return askBtns;
  }, [actions, askUser]);

  const setupState = useMemo(() => {
    const active = (activeToken || "").toUpperCase();
    const latest = [...stateEvents].reverse().find(
      (ev) =>
        ev.event === "setup_state" &&
        (!active || !String(ev.assetSymbol || "") || String(ev.assetSymbol || "").toUpperCase() === active),
    );
    const setups = Array.isArray(latest?.setups) ? (latest?.setups as SetupStateItem[]) : [];
    const safeSetups = setups.filter((s) => typeof s?.planId === "string" && s.planId.length > 0);
    const sorted = [...safeSetups].sort(
      (a, b) => Date.parse(a.updatedAt || a.createdAt || "") - Date.parse(b.updatedAt || b.createdAt || ""),
    );
    const open = sorted.filter((s) => !["cancelled", "expired"].includes(s.status));
    const drafts = setups.filter((s) => s.status === "draft");
    const confirmed = setups.filter((s) => s.status === "confirmed" || s.status === "active");
    const latestDraft = drafts.length > 0 ? drafts[drafts.length - 1] : undefined;
    return { setups: sorted, open, drafts, confirmed, latestDraft };
  }, [stateEvents, activeToken]);

  const pipelineSummary = useMemo(() => {
    const active = (activeToken || "").toUpperCase();
    const latest = [...stateEvents].reverse().find(
      (ev) =>
        ev.event === "pipeline_run_summary" &&
        (!active || !String(ev.assetSymbol || "") || String(ev.assetSymbol || "").toUpperCase() === active),
    );
    return (latest as PipelineSummaryState | undefined) || null;
  }, [stateEvents, activeToken]);

  const totalPipelineMs = useMemo(() => {
    if (!pipelineSummary?.stageMetricsMs) return 0;
    return Object.values(pipelineSummary.stageMetricsMs).reduce((acc, v) => acc + (Number(v) || 0), 0);
  }, [pipelineSummary]);

  const completenessAvg = useMemo(() => {
    if (!pipelineSummary?.widgetCompleteness) return 0;
    const values = Object.values(pipelineSummary.widgetCompleteness).map((v) => Number(v) || 0);
    if (values.length === 0) return 0;
    return values.reduce((a, b) => a + b, 0) / values.length;
  }, [pipelineSummary]);

  const fmtPrice = useCallback((value?: number) => {
    if (typeof value !== "number" || Number.isNaN(value)) return "--";
    return `$${value.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  }, []);

  const fmtPct = useCallback((value?: number) => {
    if (typeof value !== "number" || Number.isNaN(value)) return "--";
    return `${value.toFixed(1)}%`;
  }, []);

  const runHotCommand = useCallback(
    (value: string, label?: string) => {
      const token = (activeToken || "ETH").toUpperCase();
      const commandMap: Record<string, string> = {
        dashboard: `Build dashboard for ${token} on 4H`,
        "market mood": `Analyze market mood for ${token} on 4H`,
        feed: `Scan market flows and news for ${token}`,
        "today's alpha": `Generate today's alpha for ${token} with setups and risk notes`,
        ideas: `Generate trade ideas for ${token} on 4H`,
        plan: `Generate trend-following setup for ${token} on 4H with entry and invalidation`,
        analyze: `Analyze ${token} on 4H with trend, whales, and risk context`,
        compare: `Compare ${token} against its strongest peer and summarize the edge`,
        "is token safe": `Is ${token} safe on-chain`,
        "show whales": `Check whale activity for ${token} on 4H`,
        risk: `Check risk state for ${token} and open setups`,
        audit: `Explain decision trace for ${token}`,
        orders: `Show active orders for ${token}`,
        status: `Show live position status for ${token}`,
      };
      handleSend(commandMap[value] || value || label || "");
    },
    [activeToken, handleSend],
  );

  const runSetupAction = useCallback(
    (actionName: string, label: string, planId?: string) => {
      if (!apiClient || !sessionId || !planId) return;
      const token = (activeToken || "ETH").toUpperCase();
      const autoPromptMap: Record<string, string> = {
        confirm_execute: `Execute setup for ${token} with risk checks`,
        show_trace: `Explain decision trace for ${token} setup`,
        cancel_plan: `Cancel current setup for ${token}`,
        close_setup: `Close setup tracking for ${token}`,
      };
      const autoPrompt = autoPromptMap[actionName] || label;
      const messageId = pushLocalUserBubble(autoPrompt);
      trackOutboundUserMessage(messageId);
      setPendingRequest({ label: autoPrompt, startedAt: Date.now() });
      apiClient.callAction(
        {
          id: `setup-${uuid()}`,
          forId: sessionId,
          name: actionName,
          label,
          payload: { value: planId },
          tooltip: "",
          onClick: () => {},
        },
        sessionId,
      );
    },
    [apiClient, sessionId, pushLocalUserBubble, activeToken, trackOutboundUserMessage],
  );

  const hotCommands = useMemo(
    (): HotCommand[] => {
      const hint = (command: string, fallback: number): string => {
        const cost = typeof commandCosts[command] === "number" ? commandCosts[command] : fallback;
        if (cost <= 0) return "Free";
        return cost === 1 ? "1 credit" : `${cost} credits`;
      };
      return [
        { id: "dashboard", label: "Dashboard", value: "dashboard", costHint: hint("dashboard", 0) },
        { id: "market-mood", label: "Market Mood", value: "market mood", costHint: hint("market mood", 1) },
        { id: "feed", label: "Feed", value: "feed", costHint: hint("feed", 0) },
        { id: "todays-alpha", label: "Today's Alpha", value: "today's alpha", costHint: hint("today's alpha", 2) },
        { id: "ideas", label: "Ideas", value: "ideas", costHint: hint("ideas", 1) },
        { id: "plan", label: "Plan", value: "plan", costHint: hint("plan", 5) },
        { id: "analyze", label: "Analyze", value: "analyze", costHint: hint("analyze", 5) },
        { id: "orders", label: "Orders", value: "orders", costHint: hint("orders", 0) },
        { id: "status", label: "Status", value: "status", costHint: hint("status", 0) },
      ];
    },
    [commandCosts],
  );

  const commandsBusy = loading || !!pendingRequest;
  const hasStarted = visibleMessages.some((m) => m.type === "user_message");

  const billingRows = useMemo(() => [...billingLedger].reverse().slice(0, 20), [billingLedger]);

  const billingSources = useMemo(() => {
    const values = new Set<string>();
    for (const row of billingRows) {
      const source = String(row.source || "").trim();
      if (source) values.add(source);
    }
    return Array.from(values).sort();
  }, [billingRows]);

  const billingTasks = useMemo(() => {
    const values = new Set<string>();
    for (const row of billingRows) {
      const task = String(row.task_type || "").trim();
      if (task) values.add(task);
    }
    return Array.from(values).sort();
  }, [billingRows]);

  const filteredBillingRows = useMemo(() => {
    return billingRows.filter((row) => {
      const source = String(row.source || "");
      const task = String(row.task_type || "");
      const amount = Number(row.amount || 0);
      if (billingFilterSource !== "all" && source !== billingFilterSource) return false;
      if (billingFilterTask !== "all" && task !== billingFilterTask) return false;
      if (billingChargedOnly && !(amount > 0)) return false;
      return true;
    });
  }, [billingRows, billingFilterSource, billingFilterTask, billingChargedOnly]);

  const exportBillingRows = useCallback(() => {
    const payload = {
      exportedAt: new Date().toISOString(),
      filters: {
        source: billingFilterSource,
        task: billingFilterTask,
        chargedOnly: billingChargedOnly,
      },
      items: filteredBillingRows,
    };
    return payload;
  }, [filteredBillingRows, billingFilterSource, billingFilterTask, billingChargedOnly]);

  const exportBillingJson = useCallback(() => {
    const payload = exportBillingRows();
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `billing-events-${Date.now()}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  }, [exportBillingRows]);

  const copyBillingJson = useCallback(async () => {
    try {
      const payload = exportBillingRows();
      await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
    } catch {
      // clipboard may be unavailable in non-secure contexts
    }
  }, [exportBillingRows]);

  const resetBillingFilters = useCallback(() => {
    setBillingFilterSource("all");
    setBillingFilterTask("all");
    setBillingChargedOnly(false);
  }, []);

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
          messages={visibleMessages}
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
          {isContextSwitching && (
            <span className="rx-chat__context-sync" aria-live="polite">
              <span className="rx-chat__context-sync-dot" />
              Updating context
            </span>
          )}

          {!compact && tokenCount > 0 && (
            <span className="rx-chat__tokens">{tokenCount} tokens</span>
          )}
          <span className="rx-chat__server-asset" title="Server-side asset context">
            Server: {serverAssetLabel}
          </span>
          <span className="rx-chat__credits" title="Credit balance">
            Credits: {creditsLabel}
          </span>
          {!compact && billingLedger.length > 0 && (
            <div className="rx-chat__billing" title="Recent billing events">
              <span className="rx-chat__billing-title">Billing</span>
              <span className="rx-chat__billing-item">
                {(() => {
                  const last = billingLedger[billingLedger.length - 1] || {};
                  const amount = Number(last.amount || 0);
                  const charge = amount > 0 ? `-${amount}` : "free";
                  const cmd = String(last.command || last.task_type || "task");
                  const bal = Number(last.balance_after ?? NaN);
                  const balText = Number.isFinite(bal) ? `bal ${bal}` : "";
                  return `${cmd} ${charge}${balText ? ` • ${balText}` : ""}`;
                })()}
              </span>
            </div>
          )}
          <div className="rx-chat__settings-wrap">
            <button
              className="rx-chat__settings-btn"
              onClick={() => setSettingsOpen((v) => !v)}
              title="Settings"
            >
              •••
            </button>
            {settingsOpen && (
              <div className="rx-chat__settings-panel">
                <div className="rx-chat__settings-panel-head">
                  <strong>Settings</strong>
                  <button onClick={() => setSettingsOpen(false)}>Close</button>
                </div>

                <div className="rx-chat__settings-section">
                  <div className="rx-chat__settings-section-title">Profile</div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Style</span>
                    <span className="rx-chat__settings-value" title={profileMeta.style}>{profileMeta.style}</span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Risk Profile</span>
                    <span className="rx-chat__settings-value" title={profileMeta.riskProfile}>{profileMeta.riskProfile}</span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Tier</span>
                    <span className="rx-chat__settings-value" title={profileMeta.subscriptionTier}>{profileMeta.subscriptionTier}</span>
                  </div>
                </div>

                <div className="rx-chat__settings-section">
                  <div className="rx-chat__settings-section-title">Session</div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Active Token</span>
                    <span className="rx-chat__settings-value" title={String(activeToken || "--")}>{String(activeToken || "--")}</span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Server Asset</span>
                    <span className="rx-chat__settings-value" title={serverAssetLabel}>{serverAssetLabel}</span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Credits</span>
                    <span className="rx-chat__settings-value" title={creditsLabel}>{creditsLabel}</span>
                  </div>
                </div>

                <div className="rx-chat__settings-section">
                  <div className="rx-chat__settings-section-title">LLM Configuration</div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Provider</span>
                    <span className="rx-chat__settings-value" title={llmMeta.provider || "unknown"}>
                      {llmMeta.provider || "unknown"}
                    </span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Model</span>
                    <span className="rx-chat__settings-value" title={llmMeta.model || "unknown"}>
                      {llmMeta.model || "unknown"}
                    </span>
                  </div>
                  <div className="rx-chat__settings-row">
                    <span className="rx-chat__settings-key">Available</span>
                    <span className="rx-chat__settings-value" title={llmMeta.available || "Claude, Qwen, Demo"}>
                      {llmMeta.available || "Claude, Qwen, Demo"}
                    </span>
                  </div>
                  {llmMeta.hint ? (
                    <div className="rx-chat__settings-note">{llmMeta.hint}</div>
                  ) : null}
                </div>

                <div className="rx-chat__settings-panel-actions">
                  <div className="rx-chat__settings-action-row">
                    <div className="rx-chat__settings-action-meta">
                      <span className="rx-chat__settings-action-title">Billing Log</span>
                      <span className="rx-chat__settings-action-subtitle">Inspect recent ledger events</span>
                    </div>
                    <button onClick={() => { setBillingPanelOpen((v) => !v); }}>
                      {billingPanelOpen ? "Hide" : "Open"}
                    </button>
                  </div>
                  <div className="rx-chat__settings-action-row">
                    <div className="rx-chat__settings-action-meta">
                      <span className="rx-chat__settings-action-title">Re-run Onboarding</span>
                      <span className="rx-chat__settings-action-subtitle">Reset profile and regenerate defaults</span>
                    </div>
                    <button onClick={() => { setSettingsOpen(false); handleSend("reset profile"); }}>
                      Run
                    </button>
                  </div>
                </div>
              </div>
            )}
            {billingPanelOpen && (
              <div className="rx-chat__billing-panel">
                <div className="rx-chat__billing-panel-head">
                  <strong>Billing Events</strong>
                  <button onClick={() => setBillingPanelOpen(false)}>Close</button>
                </div>
                <div className="rx-chat__billing-filters">
                  <select value={billingFilterSource} onChange={(e) => setBillingFilterSource(e.target.value)}>
                    <option value="all">All sources</option>
                    {billingSources.map((source) => (
                      <option key={`source-${source}`} value={source}>{source}</option>
                    ))}
                  </select>
                  <select value={billingFilterTask} onChange={(e) => setBillingFilterTask(e.target.value)}>
                    <option value="all">All tasks</option>
                    {billingTasks.map((task) => (
                      <option key={`task-${task}`} value={task}>{task}</option>
                    ))}
                  </select>
                  <label className="rx-chat__billing-charged-only">
                    <input
                      type="checkbox"
                      checked={billingChargedOnly}
                      onChange={(e) => setBillingChargedOnly(e.target.checked)}
                    />
                    Charged only
                  </label>
                </div>
                <div className="rx-chat__billing-panel-actions">
                  <button onClick={resetBillingFilters}>Reset Filters</button>
                  <button onClick={copyBillingJson}>Copy JSON</button>
                  <button onClick={exportBillingJson}>Export JSON</button>
                </div>
                {filteredBillingRows.length === 0 ? (
                  <div className="rx-chat__billing-empty">No billing events yet.</div>
                ) : (
                  <div className="rx-chat__billing-list">
                    {filteredBillingRows.map((row, idx) => {
                      const amount = Number(row.amount || 0);
                      const when = formatRelativeTime(String(row.created_at || ""));
                      const command = String(row.command || row.task_type || "task");
                      const source = String(row.source || "system");
                      const balance = Number(row.balance_after ?? NaN);
                      return (
                        <div key={`billing-${idx}-${command}-${source}`} className="rx-chat__billing-row">
                          <div className="rx-chat__billing-row-top">
                            <span className="rx-chat__billing-cmd">{command}</span>
                            <span className={`rx-chat__billing-amount ${amount > 0 ? "rx-chat__billing-amount--charged" : "rx-chat__billing-amount--free"}`}>
                              {amount > 0 ? `-${amount}` : "free"}
                            </span>
                          </div>
                          <div className="rx-chat__billing-row-meta">
                            <span>{source}</span>
                            {Number.isFinite(balance) ? <span>balance {balance}</span> : null}
                            {when ? <span>{when}</span> : null}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        </header>

        <main className={hasStarted ? "rx-chat__messages rx-chat__messages--started" : "rx-chat__messages"}>
          {visibleMessages.length === 0 && connected && (
            <WelcomeScreen
              onSuggestion={handleSend}
              onAction={runHotCommand}
              activeToken={activeToken || "ETH"}
            />
          )}

          {visibleMessages.length === 0 && !connected && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Connecting...</span>
            </div>
          )}

          {visibleMessages.map((msg) => {
            return (
              <React.Fragment key={`msg-${msg.id}`}>
                <ErrorBoundary>
                  <MessageBubble
                    message={msg}
                    elements={elements}
                    onActionClick={handleMessageAction}
                  />
                </ErrorBoundary>
                {activeRequestTrace && activeTraceAnchorMessageId === msg.id ? (
                  <div className="rx-trace-anchor">{renderActiveTrace(activeRequestTrace)}</div>
                ) : null}
              </React.Fragment>
            );
          })}

          {activeRequestTrace && renderActiveTrace(activeRequestTrace)}
          {activeRequestTrace && showBottomLiveIndicator && renderBottomLiveIndicator(activeRequestTrace)}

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

          {setupState.open.length > 0 && (
            <div className="rx-setup-tracker">
              <div className="rx-setup-tracker__head">Active Setups</div>
              <div className="rx-setup-tracker__list">
                {setupState.open.map((setup, idx) => {
                  const planId = typeof setup.planId === "string" && setup.planId ? setup.planId : `setup-${idx}`;
                  const sideLabel = typeof setup.side === "string" ? setup.side.toUpperCase() : "--";
                  const positionId = typeof setup.positionId === "string" ? setup.positionId : "";
                  return (
                  <div key={`setup-${planId}`} className="rx-setup-tracker__item">
                    <div className="rx-setup-tracker__top">
                      <span className="rx-setup-tracker__id">{planId.slice(0, 8)}</span>
                      <span className={`rx-setup-tracker__status rx-setup-tracker__status--${setup.status}`}>{setup.status}</span>
                    </div>
                    <div className="rx-setup-tracker__meta">
                      {setup.asset} {sideLabel}
                      {setup.timeframe ? ` • ${setup.timeframe}` : ""}
                      {setup.executionStatus ? ` • exec:${setup.executionStatus}` : ""}
                      {positionId ? ` • pos:${positionId.slice(0, 8)}` : ""}
                    </div>
                    <div className="rx-setup-tracker__stats">
                      <span>E {fmtPrice(setup.entry)}</span>
                      <span>TP {fmtPrice(setup.target)}</span>
                      <span>SL {fmtPrice(setup.stop)}</span>
                      <span>Risk {fmtPct(setup.riskPct)}</span>
                      <span>R/R {typeof setup.expectedRr === "number" ? setup.expectedRr.toFixed(2) : "--"}</span>
                    </div>
                    <div className="rx-setup-tracker__actions">
                      {setup.status === "draft" && (
                        <>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("confirm_execute", `Execute ${setup.asset}`, planId)} disabled={commandsBusy}>Execute</button>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={commandsBusy}>Cancel</button>
                        </>
                      )}
                      {(setup.status === "active" || setup.status === "confirmed") && (
                        <>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={commandsBusy}>Cancel</button>
                        </>
                      )}
                      {setup.status === "executed" && (
                        <>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                          <button className="rx-quick-actions__btn" onClick={() => runSetupAction("close_setup", `Close Setup ${setup.asset}`, planId)} disabled={commandsBusy}>Close Setup</button>
                        </>
                      )}
                    </div>
                  </div>
                );})}
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </main>

        {setupState.open.length > 0 && (
          <div className="rx-setup-tracker">
            <div className="rx-setup-tracker__head">Active Setups</div>
            <div className="rx-setup-tracker__list">
              {setupState.open.map((setup, idx) => {
                const planId = typeof setup.planId === "string" && setup.planId ? setup.planId : `setup-${idx}`;
                const sideLabel = typeof setup.side === "string" ? setup.side.toUpperCase() : "--";
                const positionId = typeof setup.positionId === "string" ? setup.positionId : "";
                return (
                <div key={`setup-${planId}`} className="rx-setup-tracker__item">
                  <div className="rx-setup-tracker__top">
                    <span className="rx-setup-tracker__id">{planId.slice(0, 8)}</span>
                    <span className={`rx-setup-tracker__status rx-setup-tracker__status--${setup.status}`}>{setup.status}</span>
                  </div>
                  <div className="rx-setup-tracker__meta">
                    {setup.asset} {sideLabel}
                    {setup.timeframe ? ` • ${setup.timeframe}` : ""}
                    {setup.executionStatus ? ` • exec:${setup.executionStatus}` : ""}
                    {positionId ? ` • pos:${positionId.slice(0, 8)}` : ""}
                  </div>
                  <div className="rx-setup-tracker__stats">
                    <span>E {fmtPrice(setup.entry)}</span>
                    <span>TP {fmtPrice(setup.target)}</span>
                    <span>SL {fmtPrice(setup.stop)}</span>
                    <span>Risk {fmtPct(setup.riskPct)}</span>
                    <span>R/R {typeof setup.expectedRr === "number" ? setup.expectedRr.toFixed(2) : "--"}</span>
                  </div>
                  <div className="rx-setup-tracker__actions">
                    {setup.status === "draft" && (
                      <>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("confirm_execute", `Execute ${setup.asset}`, planId)} disabled={commandsBusy}>Execute</button>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={commandsBusy}>Cancel</button>
                      </>
                    )}
                    {(setup.status === "active" || setup.status === "confirmed") && (
                      <>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("cancel_plan", `Cancel ${setup.asset}`, planId)} disabled={commandsBusy}>Cancel</button>
                      </>
                    )}
                    {setup.status === "executed" && (
                      <>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("show_trace", `Trace ${setup.asset}`, planId)} disabled={commandsBusy}>Trace</button>
                        <button className="rx-quick-actions__btn" onClick={() => runSetupAction("close_setup", `Close Setup ${setup.asset}`, planId)} disabled={commandsBusy}>Close Setup</button>
                      </>
                    )}
                  </div>
                </div>
              );})}
            </div>
          </div>
        )}

        {pipelineSummary && (
          <div className="rx-pipeline-summary">
            <div className="rx-pipeline-summary__head">
              <span className="rx-pipeline-summary__title">Last Run</span>
              <span className={`rx-pipeline-summary__status rx-pipeline-summary__status--${pipelineSummary.status}`}>
                {pipelineSummary.status}
              </span>
            </div>
            <div className="rx-pipeline-summary__meta">
              {pipelineSummary.scenario} • {pipelineSummary.runId.slice(0, 8)}
            </div>
            <div className="rx-pipeline-summary__stats">
              <span>Latency {totalPipelineMs}ms</span>
              <span>Completeness {(completenessAvg * 100).toFixed(0)}%</span>
              {pipelineSummary.updatedAt ? <span>{formatRelativeTime(pipelineSummary.updatedAt)}</span> : null}
            </div>
            {pipelineSummary.error ? (
              <div className="rx-pipeline-summary__error">{pipelineSummary.error}</div>
            ) : null}
          </div>
        )}

        {hasStarted && (
          <div className="rx-execution-rail" aria-label="Quick execution presets">
            <div className="rx-execution-rail__side rx-execution-rail__side--sell">
              <button className="rx-execution-rail__axis rx-execution-rail__axis--sell" disabled>S</button>
              {["10%", "20%", "50%", "100%"].map((p) => (
                <button
                  key={`sell-${p}`}
                  className="rx-execution-rail__btn rx-execution-rail__btn--sell"
                  onClick={() => runExecutionPreset("sell", p)}
                  disabled={commandsBusy}
                >
                  {p}
                </button>
              ))}
            </div>
            <div className="rx-execution-rail__side rx-execution-rail__side--buy">
              <button className="rx-execution-rail__axis rx-execution-rail__axis--buy" disabled>B</button>
              {[50, 100, 300, 500, 1000].map((usd) => (
                <button
                  key={`buy-${usd}`}
                  className="rx-execution-rail__btn rx-execution-rail__btn--buy"
                  onClick={() => runExecutionPreset("buy", String(usd))}
                  disabled={commandsBusy}
                >
                  ${usd}
                </button>
              ))}
            </div>
          </div>
        )}

        {hasStarted && (
          <div className="rx-quick-actions">
            <div className="rx-quick-actions__items rx-quick-actions__items--single-row">
              {hotCommands.map((item) => (
                <button
                  key={item.id}
                  className="rx-quick-actions__btn"
                  onClick={() => runHotCommand(item.value, item.label)}
                  disabled={commandsBusy}
                  title={item.costHint ? `Cost: ${item.costHint}` : undefined}
                >
                  <span>{item.label}</span>
                </button>
              ))}

              {setupState.drafts.length > 0 && (
                <span className="rx-quick-actions__chip">Drafts: {setupState.drafts.length}</span>
              )}
            </div>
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
  assetSymbol?: string;
  streaming?: boolean;
  widgetHtml?: string;
}

function flattenMessages(
  steps: any[],
  elements: any[],
  stateEvents: StateEvent[],
  userMessageAssetMap: Record<string, string>,
): FlatMessage[] {
  const result: FlatMessage[] = [];

  const widgetHtmlByStepId = new Map<string, string[]>();
  const widgetAssetByStepId = new Map<string, string>();
  for (const el of elements) {
    if (el.type === "custom" && el.name === "WidgetCard" && el.forId) {
      const html = (el as any).props?.html;
      const asset = String((el as any).props?.asset || "").toUpperCase();
      if (html) {
        const existing = widgetHtmlByStepId.get(el.forId) ?? [];
        existing.push(String(html));
        widgetHtmlByStepId.set(el.forId, existing);
      }
      if (asset) {
        widgetAssetByStepId.set(el.forId, asset);
      }
    }
  }

  const inferAssetFromTime = (createdAt: string): string => {
    const ts = Date.parse(createdAt || "");
    if (!Number.isFinite(ts)) return "";
    let asset = "";
    for (const ev of stateEvents) {
      const evTs = Date.parse(String(ev.createdAt || ""));
      if (!Number.isFinite(evTs) || evTs > ts) continue;
      const symbol = String(ev.assetSymbol || "").toUpperCase();
      if (symbol) asset = symbol;
    }
    return asset;
  };

  for (const step of steps) {
    const output = step.output ?? "";
    const isStatePayload = typeof output === "string" && output.includes("__RX_STATE__:");
    const isStateStep = (step.name || "").toLowerCase() === "state";
    if (isStatePayload || isStateStep) {
      if (step.steps?.length) {
        result.push(...flattenMessages(step.steps, elements, stateEvents, userMessageAssetMap));
      }
      continue;
    }

    const hasContent = output.trim().length > 0;
    const widgetHtmlList = widgetHtmlByStepId.get(step.id) ?? [];
    const hasWidget = widgetHtmlList.length > 0;
    const createdAt = step.createdAt ?? new Date().toISOString();
    const inferredAsset =
      String(widgetAssetByStepId.get(step.id) || "").toUpperCase()
      || String(userMessageAssetMap[String(step.id)] || "").toUpperCase()
      || inferAssetFromTime(createdAt);

    if (step.type === "user_message") {
      result.push({
        id: step.id,
        name: step.name || "You",
        type: step.type,
        output,
        createdAt,
        assetSymbol: inferredAsset,
        streaming: step.streaming,
      });
    } else if ((hasContent || hasWidget) && step.type !== "tool" && step.type !== "llm") {
      if (hasContent) {
        result.push({
          id: step.id,
          name: step.name || "AI",
          type: step.type,
          output,
          createdAt,
          assetSymbol: inferredAsset,
          streaming: step.streaming,
        });
      }
      if (hasWidget) {
        widgetHtmlList.forEach((widgetHtml, idx) => {
          result.push({
            id: `${step.id}:widget:${idx}`,
            name: step.name || "AI",
            type: step.type,
            output: "",
            createdAt,
            assetSymbol: inferredAsset,
            streaming: false,
            widgetHtml,
          });
        });
      }
    }

    if (step.steps?.length) {
      result.push(...flattenMessages(step.steps, elements, stateEvents, userMessageAssetMap));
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

function collectStateEvents(steps: any[]): StateEvent[] {
  const events: StateEvent[] = [];

  const walk = (nodes: any[]) => {
    for (const node of nodes) {
      const output = String(node?.output || "");
      const marker = "__RX_STATE__:";
      if (output.startsWith(marker)) {
        try {
          const payload = JSON.parse(output.slice(marker.length));
          events.push({
            ...payload,
            createdAt: String(node?.createdAt || new Date().toISOString()),
          });
        } catch {
          // ignore malformed state payloads
        }
      }
      if (Array.isArray(node?.steps) && node.steps.length > 0) {
        walk(node.steps);
      }
    }
  };

  walk(steps || []);
  return events;
}

function requestKindTitle(kind: string): string {
  const map: Record<string, string> = {
    dashboard: "Dashboard",
    trade_setup: "Setup",
    analyze: "Analysis",
    sentiment: "Mood",
    whale_tracker: "Whales",
    daily_alpha: "Alpha",
    trade_ideas: "Ideas",
    compare: "Compare",
    risk: "Risk",
    risk_overview: "Risk",
    audit: "Trace",
    orders: "Orders",
    status: "Positions",
    feed: "Flows",
    model: "Model",
    follow_up: "Follow-up",
    quick_research: "Research",
    pre_trade: "Execution",
    execution: "Execution",
    modify_setup: "Setup Update",
  };
  return map[kind] || "Request";
}

function deriveTaskHeader(kind: string, stage: string, asset: string, userPrompt: string): string {
  const timeframeMatch = userPrompt.match(/\b(1m|5m|15m|1h|4h|1d|1w)\b/i);
  const tf = timeframeMatch ? timeframeMatch[1].toUpperCase() : "4H";
  const symbolMatch = userPrompt.match(/\b(BTC|ETH|SOL|BNB|ARB|GOLD)\b/i);
  const symbol = (symbolMatch?.[1] || asset || "ETH").toUpperCase();

  const map: Record<string, string> = {
    dashboard: `${symbol} dashboard`,
    analyze: `${symbol} analysis ${tf}`,
    trade_setup: `${symbol} setup`,
    sentiment: `${symbol} mood`,
    whale_tracker: `${symbol} whales`,
    follow_up: "Follow-up",
  };
  if (map[kind]) return map[kind];
  if (/whale/i.test(stage)) return `Checking Whale Activity for ${symbol}`;
  return requestKindTitle(kind);
}

function compactStatusFromStage(stage: string): string {
  const normalized = stage.toLowerCase();
  if (normalized.includes("whale")) return "checking whales";
  if (normalized.includes("context") || normalized.includes("snapshot")) return "collecting context";
  if (normalized.includes("mood")) return "reviewing mood";
  if (normalized.includes("flow")) return "scanning flows";
  if (normalized.includes("setup")) return "building setup";
  if (normalized.includes("dashboard")) return "building dashboard";
  if (normalized.includes("widget") || normalized.includes("building")) return "assembling widgets";
  if (normalized.includes("ready") || normalized.includes("done")) return "finishing";
  return stage || "Analyzing";
}

function contextLineFromPrompt(prompt: string, asset: string): string {
  void prompt;
  void asset;
  return "";
}

function widgetAssemblyStates(stages: string[]): string[] {
  const known = [
    "market snapshot",
    "mood widget",
    "whale widget",
    "flow widget",
    "setup widget",
    "summary",
  ];
  const hits = new Set<string>();
  for (const stage of stages) {
    const s = stage.toLowerCase();
    if (s.includes("snapshot") || s.includes("context")) hits.add("gathering market snapshot");
    if (s.includes("mood")) hits.add("building mood widget");
    if (s.includes("whale")) hits.add("building whale widget");
    if (s.includes("flow")) hits.add("building flow widget");
    if (s.includes("setup") || s.includes("confirm")) hits.add("building setup widget");
    if (s.includes("summary") || s.includes("ready")) hits.add("preparing summary");
  }
  const ordered = Array.from(hits);
  return ordered.sort((a, b) => known.findIndex((k) => a.includes(k)) - known.findIndex((k) => b.includes(k)));
}

function finalSummaryLines(trace: RequestTraceCard, widgets: string[]): string[] {
  if (trace.status !== "done") return [];
  const title = requestKindTitle(trace.requestKind).replace(/^Preparing\s+|^Building\s+|^Analyzing\s+/i, "");
  const lines = [`${title} ready`];
  if (widgets.length > 0) lines.push(`${widgets.length} widgets/stages built`);
  const lastStage = trace.stages[trace.stages.length - 1] || "Summary prepared";
  lines.push(compactStatusFromStage(lastStage));
  return lines;
}

function formatRelativeTime(value: string): string {
  const ts = Date.parse(value);
  if (Number.isNaN(ts)) return "";
  const deltaSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (deltaSec < 5) return "just now";
  if (deltaSec < 60) return `${deltaSec}s ago`;
  const deltaMin = Math.floor(deltaSec / 60);
  if (deltaMin < 60) return `${deltaMin}m ago`;
  const deltaHr = Math.floor(deltaMin / 60);
  if (deltaHr < 24) return `${deltaHr}h ago`;
  const deltaDay = Math.floor(deltaHr / 24);
  return `${deltaDay}d ago`;
}

function renderStageLabel(stage: string): React.ReactNode {
  const m = stage.match(/analysis|analyzing/i);
  if (!m || m.index == null) return stage;
  const i = m.index;
  const j = i + m[0].length;
  return (
    <>
      {stage.slice(0, i)}
      <span className="rx-analysis-word">{stage.slice(i, j)}</span>
      {stage.slice(j)}
    </>
  );
}
