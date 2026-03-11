import { useMemo, useState } from "react";
import { DEFAULT_ASSET } from "@/lib/constants";
import {
  deriveTaskHeader,
  compactStatusFromStage,
  contextLineFromPrompt,
} from "@/lib/trace-helpers";
import type { RequestTraceCard, StateEvent, FlatMessage } from "@/types/chat";

export function useRequestTraces(
  stateEvents: StateEvent[],
  activeToken: string | undefined,
  visibleMessages: FlatMessage[],
  outboundUserMessageOrderRef: React.MutableRefObject<string[]>,
) {
  const [expandedTraceIds, setExpandedTraceIds] = useState<Set<string>>(new Set());

  const requestCards = useMemo(() => {
    const traces = new Map<string, RequestTraceCard>();
    const active = (activeToken || "").toUpperCase();
    const latestUserPrompt = [...visibleMessages].reverse().find((m) => m.type === "user_message")?.output || "";
    const assetForHeader = active || DEFAULT_ASSET;
    const userMessages = visibleMessages.filter((m) => m.type === "user_message");
    const userMessageIds = userMessages.map((m) => m.id);
    const userMessageIdSet = new Set(userMessageIds);
    const queuedUserIds = outboundUserMessageOrderRef.current.filter((id) => userMessageIdSet.has(id));
    let queuePtr = 0;
    const assignedUserIds = new Set<string>();

    // LOG-2: requestId → user message direct mapping (replaces timestamp-based matching)
    const requestIdToAnchor = new Map<string, string>();

    const allocateAnchor = (requestId: string, _createdAt: string): string | undefined => {
      // 1. Check if this requestId was already allocated
      const existing = requestIdToAnchor.get(requestId);
      if (existing && userMessageIdSet.has(existing)) {
        return existing;
      }

      // 2. Queue-based allocation from outbound user message order
      while (queuePtr < queuedUserIds.length) {
        const queued = queuedUserIds[queuePtr++];
        if (queued && !assignedUserIds.has(queued)) {
          assignedUserIds.add(queued);
          if (requestId) requestIdToAnchor.set(requestId, queued);
          return queued;
        }
      }

      // 3. Fallback: last user message (deterministic, no timestamp guessing)
      const fallback = userMessageIds[userMessageIds.length - 1];
      if (fallback) assignedUserIds.add(fallback);
      return fallback;
    };

    const processRequestIds = new Set<string>();
    const requestIdAssetMap = new Map<string, string>();
    for (let idx = 0; idx < stateEvents.length; idx += 1) {
      const ev = stateEvents[idx];
      if (ev.event === "process_state") {
        const requestId = String(ev.requestId || "");
        if (requestId) processRequestIds.add(requestId);
      }
      if (ev.event === "request_state" || ev.event === "process_state") {
        const rid = String(ev.requestId || "");
        const asset = String(ev.assetSymbol || "").toUpperCase();
        if (rid && asset && !requestIdAssetMap.has(rid)) {
          requestIdAssetMap.set(rid, asset);
        }
      }
    }

    for (let idx = 0; idx < stateEvents.length; idx += 1) {
      const ev = stateEvents[idx];
      if (ev.event !== "request_state" && ev.event !== "process_state") continue;
      if (ev.isHydration) continue;
      const evAsset = String(ev.assetSymbol || "").toUpperCase();
      if (active && evAsset && evAsset !== active) continue;
      if (active && !evAsset) {
        const knownAsset = requestIdAssetMap.get(String(ev.requestId || ""));
        if (knownAsset && knownAsset !== active) continue;
      }
      const requestId = String(ev.requestId || `request-${idx}`);
      const requestKind = String(ev.requestKind || "request");
      if (requestKind === "routing") continue;
      if (ev.event === "request_state" && processRequestIds.has(requestId)) continue;
      const stage = String(ev.stage || "Processing request");
      const createdAt = String(ev.createdAt || new Date().toISOString());

      const prev = traces.get(requestId);
      if (!prev) {
        const taskHeader = deriveTaskHeader(requestKind, stage, assetForHeader, latestUserPrompt);
        const compact = compactStatusFromStage(stage);
        traces.set(requestId, {
          requestId,
          anchorMessageId: allocateAnchor(requestId, createdAt),
          requestKind,
          status: String(ev.status || "in_progress"),
          progress: Number(ev.progress || 0),
          stages: [stage],
          taskHeader: String(ev.taskHeader || taskHeader),
          compactStatus: String(ev.compactStatus || compact),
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
        anchorMessageId: prev.anchorMessageId || allocateAnchor(requestId, createdAt),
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

  return {
    requestCards,
    activeRequestTrace,
    activeTraceAnchorMessageId,
    showBottomLiveIndicator,
    expandedTraceIds,
    setExpandedTraceIds,
  };
}
