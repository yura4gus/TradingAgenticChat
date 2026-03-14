import React, { useEffect, useRef, useState, useCallback, useContext, useMemo } from "react";
import { uuid } from "@/lib/uuid";
import { truncate } from "@/lib/utils";
import { DEFAULT_ASSET, ACTION_LABELS } from "@/lib/constants";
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
  chatIdState,
  ChatContext,
  type IAction,
} from "@/lib/chat-client";
import { useRecoilValue, useSetRecoilState } from "recoil";
import { collectStateEvents, flattenMessages } from "@/lib/chat-helpers";
import { useRequestTraces } from "@/hooks/useRequestTraces";
import { useProcessFlow } from "@/hooks/useProcessFlow";
import { useBillingState } from "@/hooks/useBillingState";
import { useSettingsState } from "@/hooks/useSettingsState";
import { useCoinCache } from "@/hooks/useCoinCache";
import {
  useRuntimeState,
  serverAssetLabel as getServerAssetLabel,
  creditsLabel as getCreditsLabel,
  commandCosts as getCommandCosts,
  openSetups,
  draftSetups,
} from "@/hooks/useRuntimeState";
import type { HotCommand } from "@/types/chat";

import { useRequestRecords } from "@/hooks/useRequestRecords";
import { remoteLog } from "@/lib/remote-log";

import { Sidebar } from "./Sidebar";
import { SetupTracker } from "./SetupTracker";
import { ChatHeader } from "./ChatHeader";
import { ChatMessages } from "./ChatMessages";
import { ChatFooter } from "./ChatFooter";

/**
 * ChatView — full-screen chat interface with sidebar.
 *
 * Each token tab (BTC/ETH/SOL) maps to a "chat profile".
 * Switching tokens disconnects immediately, caches/restores per-coin
 * messages locally, and reconnects with the new chatProfile.
 */
interface ChatViewProps {
  compact?: boolean;
}

export function ChatView({ compact = false }: ChatViewProps = {}) {
  const apiClient = useContext(ChatContext);
  const { connect, disconnect, sessionId, chatProfile, setChatProfile } = useChatSession();
  const { messages } = useChatMessages();
  const { sendMessage, stopTask } = useChatInteract();
  const { loading, connected, disabled, askUser, elements, actions } = useChatData();
  const tokenCount = useRecoilValue(tokenCountState);
  const currentChatId = useRecoilValue(chatIdState);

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
  // LOG-1: pendingRequest now carries requestId for precise clearing
  const [pendingRequest, setPendingRequest] = useState<{ label: string; startedAt: number; requestId?: string } | null>(null);
  const outboundUserMessageOrderRef = useRef<string[]>([]);
  const userMessageAssetRef = useRef<Record<string, string>>({});
  const [isContextSwitching, setIsContextSwitching] = useState(false);
  // HYD-1 + HYD-3: Guard against overlapping token switch operations
  const [isSwitching, setIsSwitching] = useState(false);

  const activeToken = chatProfile || undefined;

  // Debug: log every UI button click to backend terminal.
  // This provides a precise click trail during manual QA sessions.
  useEffect(() => {
    const handler = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (!target) return;
      const el = target.closest("button, [role='button']") as HTMLElement | null;
      if (!el) return;

      const text = (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 120);
      const dataAttrs = Object.fromEntries(
        Object.entries(el.dataset || {}).map(([k, v]) => [k, String(v || "")]),
      );

      remoteLog("ui_button_click", {
        tag: el.tagName.toLowerCase(),
        id: el.id || null,
        className: el.className || null,
        text: text || null,
        title: el.getAttribute("title") || null,
        ariaLabel: el.getAttribute("aria-label") || null,
        disabled: (el as HTMLButtonElement).disabled === true,
        data: dataAttrs,
        activeToken: (activeToken || "").toUpperCase() || null,
        path: window.location.pathname,
      });
    };

    document.addEventListener("click", handler, true);
    return () => document.removeEventListener("click", handler, true);
  }, [activeToken]);

  // --- Hooks ---
  const billing = useBillingState([]);
  const coinCache = useCoinCache();
  const connectFnRef = useRef(connect);

  const setters = useMemo(() => ({
    setMessages, setElements, setActions, setTokenCount,
    setFirstInteraction, setLoading, setSideView, setTasklist,
  }), [setMessages, setElements, setActions, setTokenCount, setFirstInteraction, setLoading, setSideView, setTasklist]);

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

  // --- Derived state ---
  const routeChatId = (() => {
    const match = window.location.pathname.match(/^\/chat\/([a-f0-9]{12})$/);
    return match ? match[1] : "";
  })();
  const effectiveChatId = routeChatId || currentChatId || "";

  const stateEvents = useMemo(() => {
    const all = collectStateEvents(messages);
    if (!effectiveChatId) return all;
    const active = String(activeToken || "").toUpperCase();
    return all.filter((ev) => {
      const evChatId = String(ev.chatId || "");
      if (evChatId) return evChatId === effectiveChatId;
      const evAsset = String(ev.assetSymbol || "").toUpperCase();
      if (active && evAsset) return evAsset === active;
      return true;
    });
  }, [messages, effectiveChatId, activeToken]);

  // Phase 6: Unified runtime state from backend events
  const runtimeState = useRuntimeState(stateEvents, activeToken || "");
  // Phase 2: Settings derived from runtimeState (consolidated from useSettingsState)
  const settings = useSettingsState(runtimeState);
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements, stateEvents, userMessageAssetRef.current, activeToken || ""),
    [messages, elements, stateEvents, activeToken],
  );
  const visibleMessages = useMemo(() => {
    if (!effectiveChatId) return flatMessages;
    const active = String(activeToken || "").toUpperCase();
    return flatMessages.filter((m) => {
      const msgChatId = String(m.chatId || "");
      if (msgChatId) return msgChatId === effectiveChatId;
      const msgAsset = String(m.assetSymbol || "").toUpperCase();
      if (active && msgAsset) return msgAsset === active;
      return true;
    });
  }, [flatMessages, effectiveChatId, activeToken]);

  const traces = useRequestTraces(stateEvents, undefined, visibleMessages, outboundUserMessageOrderRef);

  // V2: Process flow state (runtime-driven, replaces traces when available)
  const processFlow = useProcessFlow(stateEvents, "", visibleMessages);

  // V2: Request records (completed request trails persisted in chat history)
  const requestRecords = useRequestRecords(stateEvents, "");

  // V2: Anchor each completed request record to the user message that triggered it.
  // This ensures RequestRecordCards persist in the chat independently of processFlow.
  const anchoredRecords = useMemo(() => {
    const map = new Map<string, import("@/types/record").RequestRecordPayload[]>();
    if (requestRecords.size === 0) return map;

    // Build ordered list of user messages
    const userMsgs = visibleMessages.filter((m) => m.type === "user_message");
    const anyMsgs = visibleMessages.filter((m) => m.type === "user_message" || m.type === "assistant_message");
    if (userMsgs.length === 0 && anyMsgs.length === 0) return map;

    // For each record, find the process_step event to determine timing,
    // then anchor to the last user message before that event.
    for (const [requestId, record] of requestRecords) {
      const recAsset = String(record.assetSymbol || activeToken || "").toUpperCase();
      const firstEvent = stateEvents.find(
        (ev) => {
          if ((ev.event !== "process_step" && ev.event !== "process_state") || ev.requestId !== requestId) {
            return false;
          }
          const evAsset = String(ev.assetSymbol || "").toUpperCase();
          if (!recAsset || !evAsset) return true;
          return evAsset === recAsset;
        },
      );
      const eventTime = firstEvent?.createdAt || record.startedAt || "";

      let anchorId: string | null = null;

      if (userMsgs.length > 0) {
        for (const msg of userMsgs) {
          if (!eventTime || msg.createdAt <= eventTime) {
            anchorId = msg.id;
          }
        }
        // Fallback: last user message
        if (!anchorId) anchorId = userMsgs[userMsgs.length - 1].id;
      } else if (anyMsgs.length > 0) {
        // Hydration fallback: when user messages are absent in this view,
        // anchor record to latest visible message to keep cards attached.
        anchorId = anyMsgs[anyMsgs.length - 1].id;
      }

      if (!anchorId) continue;

      const existing = map.get(anchorId) || [];
      existing.push(record);
      map.set(anchorId, existing);
    }
    return map;
  }, [requestRecords, stateEvents, visibleMessages]);

  // P1.3: Move debug logs from render path to useEffect to prevent re-render loops
  useEffect(() => {
    if (requestRecords.size > 0 || anchoredRecords.size > 0) {
      remoteLog("persistence-chain", {
        requestRecords: requestRecords.size,
        anchoredRecords: anchoredRecords.size,
        anchors: Array.from(anchoredRecords.entries()).map(([msgId, recs]) => ({
          msgId,
          recordIds: recs.map(r => r.requestId),
        })),
      });
    }
  }, [requestRecords.size, anchoredRecords.size]);
  useEffect(() => {
    if (processFlow) {
      remoteLog("processFlow", {
        requestId: processFlow.requestId,
        status: processFlow.overallStatus,
        anchor: processFlow.anchorMessageId,
      });
    }
  }, [processFlow?.requestId, processFlow?.overallStatus]);

  // Phase 6: Setup panel state (popup instead of fixed block)
  const [setupPanelOpen, setSetupPanelOpen] = useState(false);

  // --- Persist token ---
  useEffect(() => {
    if (activeToken) {
      try { localStorage.setItem("ratexai-last-token", activeToken); } catch {}
    }
  }, [activeToken]);

  // Keep connectFnRef in sync
  useEffect(() => {
    connectFnRef.current = connect;
  }, [connect]);

  // FE-2: StrictMode guard — prevent double connections on double-render
  const hasConnectedRef = useRef(false);
  useEffect(() => {
    if (hasConnectedRef.current) return;
    hasConnectedRef.current = true;

    let storedToken: string | undefined;
    try { storedToken = localStorage.getItem("ratexai-last-token") || undefined; } catch {}
    const initEnv: Record<string, string> = {};
    if (storedToken) {
      // AST-6: Send explicit asset context on initial connect
      initEnv.selected_asset = storedToken;
    }

    // URL-routing: extract chatId from /chat/:chatId path
    const pathMatch = window.location.pathname.match(/^\/chat\/([a-f0-9]{12})$/);
    if (pathMatch) {
      initEnv.chatId = pathMatch[1];
    }

    connect({ transports: ["websocket", "polling"], userEnv: initEnv });
    // AST-6: Also set chatProfile so frontend and backend align from the start
    if (storedToken) {
      setChatProfile(storedToken);
    }
    return () => {
      if (coinCache.connectTimeoutRef.current) {
        clearTimeout(coinCache.connectTimeoutRef.current);
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Auto-scroll
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "auto", block: "end" });
  }, [messages, actions, askUser, stateEvents]);

  // --- Process state events for billing ---
  useEffect(() => {
    billing.processCreditsEvents(stateEvents);

    // LOG-1 + LOG-4: Clear pending request on any done event.
    // requestId matching removed — frontend and backend IDs are different.
    if (pendingRequest) {
      for (const ev of stateEvents) {
        if (ev.event === "process_step" && String(ev.overallStatus || "") === "done") {
          setPendingRequest(null);
          break;
        }
        if ((ev.event === "request_state" || ev.event === "process_state") && String(ev.status || "") === "done") {
          setPendingRequest(null);
          break;
        }
      }
    }
  }, [stateEvents, activeToken, pendingRequest, billing.processCreditsEvents]);

  // Context switching detection
  useEffect(() => {
    if (!isContextSwitching) return;
    const token = (activeToken || "").toUpperCase();
    const runtimeAssetLabel = getServerAssetLabel(runtimeState);
    if (token && runtimeAssetLabel.toUpperCase().startsWith(token)) {
      setIsContextSwitching(false);
      setIsSwitching(false); // HYD-1: Unblock switching
    }
  }, [activeToken, isContextSwitching, runtimeState]);

  useEffect(() => {
    if (!isContextSwitching) return;
    const timeout = setTimeout(() => {
      setIsContextSwitching(false);
      setIsSwitching(false); // HYD-1: Unblock on timeout
    }, 10000);
    return () => clearTimeout(timeout);
  }, [isContextSwitching]);

  // LOG-4: Safety net — clear pendingRequest after 8s even if no done event arrives
  useEffect(() => {
    if (!pendingRequest) return;
    const timeout = setTimeout(() => setPendingRequest(null), 8000);
    return () => clearTimeout(timeout);
  }, [pendingRequest]);

  // Auto-save session
  useEffect(() => {
    if (visibleMessages.length === 0) return;
    const t = setTimeout(() => {
      coinCache.saveCurrentSession(visibleMessages, chatProfile, sessionId, messages, elements, actions, truncate);
    }, 250);
    return () => clearTimeout(t);
  }, [visibleMessages, elements, actions, chatProfile, sessionId, messages, coinCache.saveCurrentSession]);

  // --- Message sending helpers ---
  const pushLocalUserBubble = useCallback((text: string): string => {
    const id = uuid();
    userMessageAssetRef.current[id] = (activeToken || DEFAULT_ASSET).toUpperCase();
    setMessages((prev: any[]) => [
      ...prev,
      { id, name: "You", type: "user_message", output: text, createdAt: new Date().toISOString() },
    ]);
    return id;
  }, [setMessages, activeToken]);

  const trackOutboundUserMessage = useCallback((id: string) => {
    if (!id) return;
    const list = outboundUserMessageOrderRef.current;
    if (list[list.length - 1] !== id) {
      list.push(id);
      if (list.length > 120) list.splice(0, list.length - 120);
    }
  }, []);

  const actionLabel = useCallback((action: IAction) => {
    return ACTION_LABELS[action.name] || action.label || "Action";
  }, []);

  const handleSend = useCallback(
    (content: string) => {
      if (!content.trim()) return;
      if (askUser && askUser.spec.type === "text") {
        const outboundId = uuid();
        userMessageAssetRef.current[outboundId] = (activeToken || DEFAULT_ASSET).toUpperCase();
        trackOutboundUserMessage(outboundId);
        setPendingRequest({ label: content.trim(), startedAt: Date.now() });
        askUser.callback({
          id: outboundId, name: "User", type: "user_message" as const,
          output: content.trim(), createdAt: new Date().toISOString(),
        });
        return;
      }
      if (disabled) return;
      const outboundId = uuid();
      userMessageAssetRef.current[outboundId] = (activeToken || DEFAULT_ASSET).toUpperCase();
      trackOutboundUserMessage(outboundId);
      setPendingRequest({ label: content.trim(), startedAt: Date.now(), requestId: outboundId });
      sendMessage({ id: outboundId, name: "User", type: "user_message" as const, output: content.trim(), createdAt: new Date().toISOString() }, []);
    },
    [sendMessage, disabled, askUser, trackOutboundUserMessage, activeToken],
  );

  const handleStop = useCallback(() => { stopTask(); }, [stopTask]);

  const handleAskAction = useCallback(
    (action: IAction) => {
      const label = actionLabel(action);
      const messageId = pushLocalUserBubble(label);
      trackOutboundUserMessage(messageId);
      setPendingRequest({ label, startedAt: Date.now() });
      if (askUser?.callback) askUser.callback(action);
    },
    [actionLabel, askUser, pushLocalUserBubble, trackOutboundUserMessage],
  );

  const handleMessageAction = useCallback(
    (action: IAction) => {
      const label = actionLabel(action);
      const messageId = pushLocalUserBubble(label);
      trackOutboundUserMessage(messageId);
      setPendingRequest({ label, startedAt: Date.now() });
      if (apiClient && sessionId) apiClient.callAction(action, sessionId);
    },
    [actionLabel, apiClient, pushLocalUserBubble, sessionId, trackOutboundUserMessage],
  );

  // --- Token switching ---
  const handleTokenSelect = useCallback(
    (symbol: string) => {
      // HYD-1 + HYD-3: Block rapid switches that cause state interleaving
      if (symbol === chatProfile || isSwitching) return;
      setIsSwitching(true);
      coinCache.switchCountRef.current++;
      coinCache.saveCurrentSession(visibleMessages, chatProfile, sessionId, messages, elements, actions, truncate);
      coinCache.cacheCurrentCoin(chatProfile || DEFAULT_ASSET, messages, elements, actions);
      setChatProfile(symbol);
      setIsContextSwitching(true);
      coinCache.restoreCoinState(symbol, setters, resetClientState);

      if (apiClient && sessionId) {
        apiClient.callAction(
          { id: `set-asset-${uuid()}`, forId: sessionId, name: "set_asset_context", label: "Set Asset Context", payload: { value: symbol }, tooltip: "", onClick: () => {} },
          sessionId,
        );
      } else {
        setIsContextSwitching(false);
        setIsSwitching(false);
      }
    },
    [chatProfile, setChatProfile, resetClientState, coinCache, visibleMessages, sessionId, messages, elements, actions, setters, apiClient, isSwitching],
  );

  const handleNewChat = useCallback(() => {
    if (coinCache.connectTimeoutRef.current) {
      clearTimeout(coinCache.connectTimeoutRef.current);
      coinCache.connectTimeoutRef.current = null;
    }
    ++coinCache.switchCountRef.current;
    coinCache.saveCurrentSession(visibleMessages, chatProfile, sessionId, messages, elements, actions, truncate);
    coinCache.deleteCoinCache(chatProfile || DEFAULT_ASSET);
    disconnect();
    resetClientState();
    coinCache.connectTimeoutRef.current = setTimeout(() => {
      connectFnRef.current({ transports: ["websocket", "polling"], userEnv: {} });
    }, 100);
  }, [coinCache, visibleMessages, chatProfile, sessionId, messages, elements, actions, resetClientState, disconnect]);

  // HYD-2: History restore is separated from context switch.
  // Restoring messages from sidebar does NOT trigger set_asset_context
  // unless the asset actually differs from the current one.
  const handleSelectSession = useCallback(
    (selectedSessionId: string) => {
      if (selectedSessionId === (sessionId ?? "current")) {
        setSidebarOpen(false);
        return;
      }
      try {
        if (typeof localStorage === "undefined") return;
        const saved = JSON.parse(localStorage.getItem("ratexai-chat-sessions") || "[]");
        const target = saved.find((s: any) => s.id === selectedSessionId);
        if (!target) return;

        if (target.asset !== chatProfile) {
          // Different asset — need to switch context
          coinCache.restoreSnapshotToCoinCache(selectedSessionId, target.asset);
          handleTokenSelect(target.asset);
        } else {
          // Same asset — restore messages locally without triggering backend
          coinCache.restoreSnapshotDirectly(selectedSessionId, target.asset, { setMessages, setElements, setActions });
        }
      } catch {
        // ignore localStorage errors
      }
      setSidebarOpen(false);
    },
    [chatProfile, handleTokenSelect, coinCache, setMessages, setElements, setActions, sessionId],
  );

  // --- Derived UI data ---
  const runHotCommand = useCallback(
    (value: string, label?: string) => {
      const token = (activeToken || DEFAULT_ASSET).toUpperCase();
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

  const runExecutionPreset = useCallback(
    (side: "buy" | "sell", value: string) => {
      const token = (activeToken || DEFAULT_ASSET).toUpperCase();
      handleSend(side === "buy" ? `buy ${token} ${value} usd` : `sell ${token} ${value}`);
    },
    [activeToken, handleSend],
  );

  const runSetupAction = useCallback(
    (actionName: string, label: string, planId?: string) => {
      if (!apiClient || !sessionId || !planId) return;
      const token = (activeToken || DEFAULT_ASSET).toUpperCase();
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
        { id: `setup-${uuid()}`, forId: sessionId, name: actionName, label, payload: { value: planId }, tooltip: "", onClick: () => {} },
        sessionId,
      );
    },
    [apiClient, sessionId, pushLocalUserBubble, activeToken, trackOutboundUserMessage],
  );

  // Phase 6: Derive command costs from runtime state
  const runtimeCommandCosts = useMemo(() => getCommandCosts(runtimeState), [runtimeState]);

  const hotCommands = useMemo(
    (): HotCommand[] => {
      const hint = (command: string, fallback: number): string => {
        const cost = typeof runtimeCommandCosts[command] === "number" ? runtimeCommandCosts[command] : fallback;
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
    [runtimeCommandCosts],
  );

  const askActionButtons = useMemo(() => {
    const askStepId = askUser?.spec?.type === "action" ? askUser.spec.step_id : undefined;
    const askBtns: IAction[] = [];
    const askKeys = (askUser?.spec as Record<string, unknown>)?.keys as string[] | undefined;
    for (const action of actions) {
      if (askStepId && (action.forId === askStepId || askKeys?.includes(action.name))) {
        askBtns.push(action);
      }
    }
    return askBtns;
  }, [actions, askUser]);

  // Phase 6: Setup state and pipeline summary from unified runtime state
  const setupState = useMemo(() => ({
    open: openSetups(runtimeState),
    drafts: draftSetups(runtimeState),
  }), [runtimeState]);

  const pipelineSummary = runtimeState.pipelineSummary;

  // LOG-6: Unified busy state — derive from active flow or task loading
  const isFlowActive = processFlow?.overallStatus === "active";
  const commandsBusy = !!(isFlowActive || loading);
  const hasStarted = visibleMessages.some((m) => m.type === "user_message");
  const inputDisabled = askUser?.spec.type === "text" ? false : disabled;
  const layoutClasses = compact ? "rx-layout rx-layout--compact" : "rx-layout";

  const handleTraceToggle = useCallback((requestId: string, expand: boolean) => {
    traces.setExpandedTraceIds((prev) => {
      const next = new Set(prev);
      if (expand) next.add(requestId); else next.delete(requestId);
      return next;
    });
  }, [traces.setExpandedTraceIds]);

  const restartCommandForRequestKind = useCallback(
    (requestKind: string): string => {
      const token = (activeToken || DEFAULT_ASSET).toUpperCase();
      const normalized = (requestKind || "").toLowerCase();
      const mapping: Record<string, string> = {
        dashboard: "dashboard", analyze: "analyze", status: "status", feed: "feed",
        risk: "risk", audit: "audit", compare: "compare", trade_setup: "plan",
        trade_ideas: "ideas", model: "model", daily_alpha: "today's alpha",
        sentiment: "market mood", whale_tracker: "show whales",
        token_safety: `is ${token} safe`, quick_research: "quick research",
        risk_overview: "risk overview", pre_trade: "pre trade",
      };
      return mapping[normalized] || normalized.replace(/_/g, " ");
    },
    [activeToken],
  );

  const handleRestartTrace = useCallback(
    (trace: { requestKind: string }) => {
      handleSend(restartCommandForRequestKind(trace.requestKind));
    },
    [handleSend, restartCommandForRequestKind],
  );

  // --- Render ---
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
        <ChatHeader
          compact={compact}
          connected={!!connected}
          activeToken={activeToken}
          tokenCount={tokenCount}
          runtimeState={runtimeState}
          isContextSwitching={isContextSwitching}
          setupState={setupState}
          billing={billing}
          settings={settings}
          onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
          onTokenSelect={handleTokenSelect}
          onSetupPanelToggle={() => setSetupPanelOpen((v) => !v)}
          onSend={handleSend}
        />

        <ChatMessages
          visibleMessages={visibleMessages}
          elements={elements}
          connected={!!connected}
          hasStarted={hasStarted}
          activeToken={activeToken}
          processFlow={processFlow}
          requestRecords={requestRecords}
          anchoredRecords={anchoredRecords}
          traces={traces}
          askUser={askUser}
          askActionButtons={askActionButtons}
          messagesEndRef={messagesEndRef}
          onMessageAction={handleMessageAction}
          onAskAction={handleAskAction}
          onSend={handleSend}
          onAction={runHotCommand}
          onTraceToggle={handleTraceToggle}
          onRestartTrace={handleRestartTrace}
        />

        {/* Phase 6: Setup panel as popup overlay (not fixed block) */}
        {setupPanelOpen && setupState.open.length > 0 && (
          <div className="rx-setup-panel-overlay" onClick={() => setSetupPanelOpen(false)}>
            <div className="rx-setup-panel" onClick={(e) => e.stopPropagation()}>
              <div className="rx-setup-panel__head">
                <strong>Active Setups</strong>
                <button onClick={() => setSetupPanelOpen(false)}>Close</button>
              </div>
              <SetupTracker setups={setupState.open} onAction={runSetupAction} disabled={commandsBusy} />
            </div>
          </div>
        )}

        <ChatFooter
          hasStarted={hasStarted}
          hotCommands={hotCommands}
          commandsBusy={commandsBusy}
          draftsCount={setupState.drafts.length}
          inputDisabled={inputDisabled}
          loading={loading}
          executionPresets={{ onPreset: runExecutionPreset, disabled: commandsBusy }}
          onRunCommand={runHotCommand}
          onSend={handleSend}
          onStop={handleStop}
        />
      </div>
    </div>
  );
}

// Re-export FlatMessage for backward compatibility
export type { FlatMessage } from "@/types/chat";
