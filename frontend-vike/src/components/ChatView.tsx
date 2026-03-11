import React, { useEffect, useRef, useState, useCallback, useContext, useMemo } from "react";
import { uuid } from "@/lib/uuid";
import { truncate } from "@/lib/utils";
import { DEFAULT_ASSET } from "@/lib/constants";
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

import { MessageBubble } from "./MessageBubble";
import { ErrorBoundary } from "./ErrorBoundary";
import { ChatInput } from "./ChatInput";
import { ConnectionStatus } from "./ConnectionStatus";
import { TokenTabs } from "./TokenTabs";
import { Sidebar } from "./Sidebar";
import { WelcomeScreen } from "./WelcomeScreen";
import { MenuIcon } from "./MenuIcon";
import { RequestTraceCardView, LiveIndicator } from "./RequestTraceCard";
import { ProcessFlowCard, ProcessLiveIndicator } from "./ProcessFlowCard";
import { RequestRecordCard } from "./RequestRecordCard";
import { SettingsPanel } from "./SettingsPanel";
import { BillingPanel } from "./BillingPanel";
import { HotCommands } from "./HotCommands";
import { SetupTracker } from "./SetupTracker";
import { ExecutionRail } from "./ExecutionRail";
import { PipelineSummary } from "./PipelineSummary";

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

  // --- Hooks ---
  const billing = useBillingState([]);
  const settings = useSettingsState();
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
  const stateEvents = useMemo(() => collectStateEvents(messages), [messages]);

  // Phase 6: Unified runtime state from backend events
  const runtimeState = useRuntimeState(stateEvents, activeToken || "");
  const flatMessages = useMemo(
    () => flattenMessages(messages, elements, stateEvents, userMessageAssetRef.current, activeToken || ""),
    [messages, elements, stateEvents, activeToken],
  );
  const visibleMessages = useMemo(() => {
    const active = (activeToken || "").toUpperCase();
    if (!active) return flatMessages;
    // WDG-3: In asset-specific mode, exclude messages without an asset tag
    return flatMessages.filter((m) => {
      const msgAsset = String(m.assetSymbol || "").toUpperCase();
      if (!msgAsset) return false;
      return msgAsset === active;
    });
  }, [flatMessages, activeToken]);

  const traces = useRequestTraces(stateEvents, activeToken, visibleMessages, outboundUserMessageOrderRef);

  // V2: Process flow state (runtime-driven, replaces traces when available)
  const processFlow = useProcessFlow(stateEvents, activeToken || "", visibleMessages);

  // V2: Request records (completed request trails persisted in chat history)
  const requestRecords = useRequestRecords(stateEvents, activeToken || "");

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
    const prev = connectFnRef.current;
    connectFnRef.current = connect;
    if (prev !== connect) {
      (prev as any).cancel?.();
    }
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
    connect({ transports: ["websocket"], userEnv: initEnv });
    // AST-6: Also set chatProfile so frontend and backend align from the start
    if (storedToken) {
      setChatProfile(storedToken);
    }
    return () => {
      hasConnectedRef.current = false;
      disconnect();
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

  // --- Process state events for billing/settings ---
  useEffect(() => {
    billing.processCreditsEvents(stateEvents);
    settings.processSettingsEvents(stateEvents);

    // LOG-1 + LOG-4: Clear pending request on done — requestId match only.
    // Previous timestamp-based fallback removed (was redundant and could
    // cause premature clearing from unrelated events).
    if (pendingRequest?.requestId) {
      for (const ev of stateEvents) {
        if (ev.event !== "request_state" && ev.event !== "process_state") continue;
        if (String(ev.status || "") !== "done") continue;
        if (String(ev.requestId) === pendingRequest.requestId) {
          setPendingRequest(null);
          break;
        }
      }
    }
  }, [stateEvents, activeToken, pendingRequest, billing.processCreditsEvents, settings.processSettingsEvents]);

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

  // LOG-4: Safety net — clear pendingRequest after 30s even if no done event arrives
  useEffect(() => {
    if (!pendingRequest) return;
    const timeout = setTimeout(() => setPendingRequest(null), 30000);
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
    const byName: Record<string, string> = {
      show_dashboard: "Dashboard", qa_daily_alpha: "Trade Setup", generate_setup: "Trade Setup",
      qa_sentiment: "Market Mood", qa_whale_tracker: "Whale Moves", qa_btc_analysis: "Full Analysis",
      qa_trade_ideas: "Trade Ideas", qa_compare: "Compare",
    };
    return byName[action.name] || action.label || "Action";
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
      connectFnRef.current({ transports: ["websocket"], userEnv: {} });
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
    const askKeys = (askUser?.spec as any)?.keys as string[] | undefined;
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

  // LOG-6: Unified busy state — derive from runtimeState.activeRequest as primary,
  // with loading and pendingRequest as fallbacks
  const commandsBusy = !!(
    runtimeState.activeRequest?.status === "in_progress"
    || loading
    || pendingRequest
  );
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
        <header className={compact ? "rx-chat__header rx-chat__header--compact" : "rx-chat__header"}>
          {!compact && (
            <div className="rx-chat__header-left">
              <button className="rx-chat__menu-btn" onClick={() => setSidebarOpen(!sidebarOpen)} title="Toggle sidebar">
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
          {!compact && tokenCount > 0 && <span className="rx-chat__tokens">{tokenCount} tokens</span>}
          <span className="rx-chat__server-asset" title="Server-side asset context">Server: {getServerAssetLabel(runtimeState)}</span>
          <span className="rx-chat__credits" title="Credit balance">Credits: {getCreditsLabel(runtimeState)}</span>
          {setupState.open.length > 0 && (
            <button
              className="rx-chat__setup-indicator"
              onClick={() => setSetupPanelOpen((v) => !v)}
              title={`${setupState.open.length} active setup${setupState.open.length > 1 ? "s" : ""}`}
            >
              {setupState.open.length} setup{setupState.open.length > 1 ? "s" : ""}
            </button>
          )}
          {!compact && billing.billingLedger.length > 0 && (
            <div className="rx-chat__billing" title="Recent billing events">
              <span className="rx-chat__billing-title">Billing</span>
              <span className="rx-chat__billing-item">
                {(() => {
                  const last = billing.billingLedger[billing.billingLedger.length - 1] || {};
                  const amount = Number(last.amount || 0);
                  const charge = amount > 0 ? `-${amount}` : "free";
                  const cmd = String(last.command || last.task_type || "task");
                  const bal = Number(last.balance_after ?? NaN);
                  const balText = Number.isFinite(bal) ? `bal ${bal}` : "";
                  return `${cmd} ${charge}${balText ? ` \u2022 ${balText}` : ""}`;
                })()}
              </span>
            </div>
          )}
          <div className="rx-chat__settings-wrap">
            <button className="rx-chat__settings-btn" onClick={() => settings.setSettingsOpen((v) => !v)} title="Settings">
              &bull;&bull;&bull;
            </button>
            {settings.settingsOpen && (
              <SettingsPanel
                onClose={() => settings.setSettingsOpen(false)}
                profileMeta={settings.profileMeta}
                llmMeta={settings.llmMeta}
                activeToken={activeToken}
                serverAssetLabel={getServerAssetLabel(runtimeState)}
                creditsLabel={getCreditsLabel(runtimeState)}
                billingPanelOpen={billing.billingPanelOpen}
                onToggleBilling={() => billing.setBillingPanelOpen((v) => !v)}
                onResetProfile={() => { settings.setSettingsOpen(false); handleSend("reset profile"); }}
              />
            )}
            {billing.billingPanelOpen && (
              <BillingPanel
                onClose={() => billing.setBillingPanelOpen(false)}
                billingFilterSource={billing.billingFilterSource}
                setBillingFilterSource={billing.setBillingFilterSource}
                billingFilterTask={billing.billingFilterTask}
                setBillingFilterTask={billing.setBillingFilterTask}
                billingChargedOnly={billing.billingChargedOnly}
                setBillingChargedOnly={billing.setBillingChargedOnly}
                billingSources={billing.billingSources}
                billingTasks={billing.billingTasks}
                filteredBillingRows={billing.filteredBillingRows}
                onResetFilters={billing.resetBillingFilters}
                onCopyJson={billing.copyBillingJson}
                onExportJson={billing.exportBillingJson}
              />
            )}
          </div>
        </header>

        <main className={hasStarted ? "rx-chat__messages rx-chat__messages--started" : "rx-chat__messages"}>
          {visibleMessages.length === 0 && connected && (
            <WelcomeScreen onSuggestion={handleSend} onAction={runHotCommand} activeToken={activeToken || DEFAULT_ASSET} />
          )}
          {visibleMessages.length === 0 && !connected && (
            <div className="rx-chat__thinking">
              <span className="rx-chat__thinking-icon" />
              <span className="rx-chat__thinking-text">Connecting...</span>
            </div>
          )}

          {visibleMessages.map((msg) => (
            <React.Fragment key={`msg-${msg.id}`}>
              <ErrorBoundary>
                <MessageBubble message={msg} elements={elements} onActionClick={handleMessageAction} />
              </ErrorBoundary>

              {/* V2: ProcessFlowCard anchored to user message (active only) */}
              {processFlow && processFlow.anchorMessageId === msg.id && processFlow.overallStatus === "active" && (
                <ProcessFlowCard flow={processFlow} position="inline" />
              )}

              {/* V2: RequestRecordCard for completed requests (replaces DoneFlowCard) */}
              {processFlow && processFlow.anchorMessageId === msg.id && processFlow.overallStatus !== "active" && (
                requestRecords.has(processFlow.requestId)
                  ? <RequestRecordCard record={requestRecords.get(processFlow.requestId)!} />
                  : <ProcessFlowCard flow={processFlow} position="inline" />
              )}

              {/* Legacy: RequestTraceCard (used when no V2 events exist) */}
              {!processFlow && traces.activeRequestTrace && traces.activeTraceAnchorMessageId === msg.id ? (
                <div className="rx-trace-anchor">
                  <RequestTraceCardView
                    trace={traces.activeRequestTrace}
                    isExpanded={traces.expandedTraceIds.has(traces.activeRequestTrace.requestId)}
                    onToggleExpand={handleTraceToggle}
                    onRestart={handleRestartTrace}
                  />
                </div>
              ) : null}
            </React.Fragment>
          ))}

          {/* V2: Bottom flow card when no inline anchor matched */}
          {processFlow && !processFlow.anchorMessageId && (
            <ProcessFlowCard flow={processFlow} position="bottom" />
          )}

          {/* V2: Live indicator below widgets when process continues */}
          {processFlow && processFlow.overallStatus === "active" && processFlow.anchorMessageId && visibleMessages.some(
            (m) => m.type !== "user_message" && Date.parse(m.createdAt) >= Date.parse(
              visibleMessages.find((u) => u.id === processFlow.anchorMessageId)?.createdAt || ""
            )
          ) && (
            <ProcessLiveIndicator flow={processFlow} />
          )}

          {/* Legacy: Bottom trace card when no V2 events */}
          {!processFlow && traces.activeRequestTrace && !traces.activeTraceAnchorMessageId && (
            <RequestTraceCardView
              trace={traces.activeRequestTrace}
              isExpanded={traces.expandedTraceIds.has(traces.activeRequestTrace.requestId)}
              onToggleExpand={handleTraceToggle}
              onRestart={handleRestartTrace}
            />
          )}
          {!processFlow && traces.activeRequestTrace && traces.showBottomLiveIndicator && (
            <LiveIndicator trace={traces.activeRequestTrace} />
          )}

          {askUser && askUser.spec.type === "action" && askActionButtons.length > 0 && (
            <div className="rx-chat__actions">
              {askActionButtons.map((action) => (
                <button key={action.id} className="rx-chat__action-btn" title={action.tooltip} onClick={() => handleAskAction(action)}>
                  {action.label}
                </button>
              ))}
            </div>
          )}

          <div ref={messagesEndRef} />
        </main>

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

        {/* Phase 7: Compact footer — only HotCommands + ChatInput */}
        <footer className="rx-chat__footer">
          {hasStarted && (
            <HotCommands
              hotCommands={hotCommands}
              onRunCommand={runHotCommand}
              disabled={commandsBusy}
              draftsCount={setupState.drafts.length}
            />
          )}

          <ChatInput
            onSend={handleSend}
            onStop={handleStop}
            disabled={inputDisabled}
            loading={loading}
            executionPresets={hasStarted ? { onPreset: runExecutionPreset, disabled: commandsBusy } : undefined}
          />
        </footer>
      </div>
    </div>
  );
}

// Re-export FlatMessage for backward compatibility
export type { FlatMessage } from "@/types/chat";
