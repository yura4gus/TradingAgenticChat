/**
 * useProcessFlow — pure reducer for V2 process_step events.
 *
 * The frontend is a PURE RENDERER of backend state. This hook:
 * - Folds process_step events into a single ProcessFlowState
 * - Does NOT derive labels, steps, or completion summaries independently
 * - Filters by active coin
 * - Anchors flow to the last user message
 *
 * Falls back to legacy process_state events if no process_step events exist
 * (backward compatibility during migration).
 */

import { useMemo } from "react";
import type { StateEvent, FlatMessage } from "@/types/chat";
import type { ProcessFlowState, ProcessStepPayload } from "@/types/process";

// ---------------------------------------------------------------------------
// Reducer: fold process_step events into ProcessFlowState
// ---------------------------------------------------------------------------

function reduceProcessFlow(
  stateEvents: StateEvent[],
  activeCoin: string,
  visibleMessages: FlatMessage[],
): ProcessFlowState | null {
  const active = activeCoin.toUpperCase();

  // Find the last user message as anchor
  const lastUserMessage = [...visibleMessages]
    .reverse()
    .find((m) => m.type === "user_message");
  const anchorMessageId = lastUserMessage?.id || null;

  // Track flows by requestId — last event wins
  const flows = new Map<string, ProcessFlowState>();
  // #1: Track terminal requestIds so stale active events after done are ignored
  const terminalIds = new Set<string>();
  let hasV2Events = false;

  // Pre-scan: collect all requestIds that reached a terminal state
  for (const ev of stateEvents) {
    if (ev.event === "process_step") {
      const rid = String(ev.requestId || "");
      const status = String(ev.overallStatus || "");
      if (rid && (status === "done" || status === "failed" || status === "stopped")) {
        terminalIds.add(rid);
      }
    }
  }

  for (const ev of stateEvents) {
    if (ev.isHydration) continue;

    const evAsset = String(ev.assetSymbol || "").toUpperCase();
    if (active && evAsset && evAsset !== active) continue;

    // V2 process_step events
    if (ev.event === "process_step") {
      hasV2Events = true;
      const requestId = String(ev.requestId || "");
      if (!requestId) continue;

      const overallStatus = (ev.overallStatus as ProcessFlowState["overallStatus"]) || "active";

      // #1: Drop stale active events for requests that already reached terminal state
      if (overallStatus === "active" && terminalIds.has(requestId)) {
        continue;
      }

      const step = ev.step as ProcessStepPayload | null;
      const completedSteps = Array.isArray(ev.completedSteps)
        ? (ev.completedSteps as ProcessStepPayload[])
        : [];
      const agentsActive = Array.isArray(ev.agentsActive)
        ? (ev.agentsActive as string[])
        : [];

      flows.set(requestId, {
        requestId,
        requestKind: String(ev.requestKind || ""),
        assetSymbol: evAsset,
        taskHeader: String(ev.taskHeader || ""),
        activeStep: step || null,
        completedSteps,
        agentsActive,
        overallStatus,
        completionSummary: ev.completionSummary ? String(ev.completionSummary) : null,
        completionHeader: ev.completionHeader ? String(ev.completionHeader) : null,
        anchorMessageId,
      });
      continue;
    }

    // Legacy fallback: process_state events → synthesize ProcessFlowState
    if (!hasV2Events && ev.event === "process_state") {
      const requestId = String(ev.requestId || "");
      if (!requestId) continue;
      const requestKind = String(ev.requestKind || "request");
      if (requestKind === "routing") continue;

      const status = String(ev.status || "in_progress");
      const overallStatus = status === "in_progress" ? "active"
        : status === "done" ? "done"
        : status === "failed" ? "failed"
        : status === "stopped" ? "stopped"
        : "active";

      const stage = String(ev.stage || "Processing");
      const expandedSteps = Array.isArray(ev.expandedSteps)
        ? (ev.expandedSteps as string[])
        : [];

      // Build completed steps from expandedSteps (all except last are completed)
      const completedSteps: ProcessStepPayload[] = [];
      let activeStep: ProcessStepPayload | null = null;

      if (overallStatus === "done") {
        // All steps are completed
        for (const s of expandedSteps) {
          completedSteps.push({ id: s, label: s, status: "completed" });
        }
      } else if (expandedSteps.length > 0) {
        // All except last are completed, last is active
        for (let i = 0; i < expandedSteps.length - 1; i++) {
          completedSteps.push({ id: expandedSteps[i], label: expandedSteps[i], status: "completed" });
        }
        const lastStep = expandedSteps[expandedSteps.length - 1];
        activeStep = { id: lastStep, label: lastStep, status: "active" };
      } else {
        activeStep = { id: stage, label: stage, status: "active" };
      }

      const finalCompletion = Array.isArray(ev.finalCompletion)
        ? (ev.finalCompletion as string[]).filter(Boolean)
        : [];

      flows.set(requestId, {
        requestId,
        requestKind,
        assetSymbol: evAsset,
        taskHeader: String(ev.taskHeader || ""),
        activeStep: overallStatus === "done" ? null : activeStep,
        completedSteps,
        agentsActive: [],
        overallStatus,
        completionSummary: finalCompletion.length > 0 ? finalCompletion[0] : null,
        completionHeader: null,
        anchorMessageId,
      });
    }
  }

  if (flows.size === 0) return null;

  // #5: If any flow reached terminal state, never return a stale active flow
  // for the same requestId. Only prefer active flows from genuinely new requests
  // whose requestId is NOT in the terminal set.
  const all = Array.from(flows.values());

  // Find latest terminal flow
  const terminalFlows = all.filter(
    (f) => f.overallStatus === "done" || f.overallStatus === "failed" || f.overallStatus === "stopped",
  );
  const latestTerminal = terminalFlows.length > 0 ? terminalFlows[terminalFlows.length - 1] : null;

  // Only consider active flows whose requestId is NOT already terminal
  const genuinelyActiveFlows = all.filter(
    (f) => f.overallStatus === "active" && !terminalIds.has(f.requestId),
  );

  if (genuinelyActiveFlows.length > 0) {
    return genuinelyActiveFlows[genuinelyActiveFlows.length - 1];
  }

  // No genuinely active flows — return latest terminal
  if (latestTerminal) {
    return latestTerminal;
  }

  return all[all.length - 1];
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

export function useProcessFlow(
  stateEvents: StateEvent[],
  activeCoin: string,
  visibleMessages: FlatMessage[],
): ProcessFlowState | null {
  return useMemo(
    () => reduceProcessFlow(stateEvents, activeCoin, visibleMessages),
    [stateEvents, activeCoin, visibleMessages],
  );
}
