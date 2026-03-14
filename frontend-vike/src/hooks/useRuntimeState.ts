/**
 * useRuntimeState — processes raw state events into typed RuntimeState.
 *
 * Phase 6: Single hook that replaces scattered state derivation across
 * ChatView, useSettingsState, useBillingState, and useRequestTraces.
 *
 * State events arrive as ``__RX_STATE__:`` payloads embedded in messages.
 * This hook parses them once and produces a typed ``RuntimeState`` object
 * that all UI components consume.
 */

import { useMemo } from "react";
import type { StateEvent } from "@/types/chat";
import type {
  RuntimeState,
  ProcessStateEvent,
  SetupItem,
  PipelineSummaryEvent,
  CreditsStateEvent,
  AssetStateEvent,
  ProfileStateEvent,
  LlmStateEvent,
  BillingLedgerItem,
  FlowStateEvent,
  SetupStateEvent,
} from "@/types/runtime";

// ---------------------------------------------------------------------------
// Reducer: fold state events into RuntimeState
// ---------------------------------------------------------------------------

function reduceStateEvents(
  events: StateEvent[],
  activeCoin: string,
): RuntimeState {
  const active = activeCoin.toUpperCase();

  const processTraces = new Map<string, ProcessStateEvent>();
  let activeRequest: ProcessStateEvent | null = null;
  let flowState: FlowStateEvent | null = null;
  let setupState: SetupStateEvent | null = null;
  let pipelineSummary: PipelineSummaryEvent | null = null;
  let creditsState: CreditsStateEvent | null = null;
  let assetState: AssetStateEvent | null = null;
  let profileState: ProfileStateEvent | null = null;
  let llmState: LlmStateEvent | null = null;
  let billingLedger: BillingLedgerItem[] = [];

  for (const ev of events) {
    const evAsset = String(ev.assetSymbol || "").toUpperCase();

    switch (ev.event) {
      case "process_state": {
        const rid = String(ev.requestId || "");
        if (!rid) break;
        // Filter by active coin
        if (active && evAsset && evAsset !== active) break;
        if (ev.isHydration) break;

        const requestKind = String(ev.requestKind || "request");
        if (requestKind === "routing") break;

        const pse: ProcessStateEvent = {
          event: "process_state",
          requestId: rid,
          requestKind,
          status: (ev.status as ProcessStateEvent["status"]) || "in_progress",
          progress: Number(ev.progress || 0),
          assetSymbol: evAsset,
          stage: String(ev.stage || "Processing"),
          mode: String(ev.mode || "compact"),
          taskHeader: String(ev.taskHeader || ""),
          compactStatus: String(ev.compactStatus || ""),
          contextLine: String(ev.contextLine || ""),
          expandedSteps: Array.isArray(ev.expandedSteps)
            ? (ev.expandedSteps as unknown[]).map(String)
            : undefined,
          widgetAssemblyStates: Array.isArray(ev.widgetAssemblyStates)
            ? (ev.widgetAssemblyStates as unknown[]).map(String)
            : undefined,
          finalCompletion: Array.isArray(ev.finalCompletion)
            ? (ev.finalCompletion as unknown[]).map(String)
            : undefined,
          createdAt: String(ev.createdAt || new Date().toISOString()),
        };

        // Merge into existing trace
        const prev = processTraces.get(rid);
        if (prev) {
          processTraces.set(rid, {
            ...pse,
            // Keep first createdAt
            createdAt: prev.createdAt,
          });
        } else {
          processTraces.set(rid, pse);
        }

        // Track active request (latest in_progress or stopped)
        if (pse.status === "in_progress" || pse.status === "stopped") {
          activeRequest = pse;
        } else if (activeRequest?.requestId === rid) {
          // Request finished — update its final state
          activeRequest = pse;
        }
        break;
      }

      case "request_state": {
        // request_state is consumed by process_state — skip standalone
        break;
      }

      case "flow_state": {
        if (active && evAsset && evAsset !== active) break;
        flowState = {
          event: "flow_state",
          flow: String(ev.flow || ""),
          status: String(ev.status || "active"),
          assetSymbol: evAsset,
          context: String(ev.context || ""),
          updatedAt: String(ev.updatedAt || ev.createdAt || ""),
        };
        break;
      }

      case "setup_state": {
        if (active && evAsset && evAsset !== active) break;
        const setups = Array.isArray(ev.setups)
          ? (ev.setups as SetupItem[])
          : [];
        setupState = {
          event: "setup_state",
          assetSymbol: evAsset,
          setups,
        };
        break;
      }

      case "pipeline_run_summary": {
        if (active && evAsset && evAsset !== active) break;
        pipelineSummary = {
          event: "pipeline_run_summary",
          runId: String(ev.runId || ""),
          scenario: String(ev.scenario || ""),
          assetSymbol: evAsset,
          status: String(ev.status || ""),
          stageMetricsMs: (ev.stageMetricsMs as Record<string, number>) || undefined,
          widgetCompleteness: (ev.widgetCompleteness as Record<string, number>) || undefined,
          widgetSources: (ev.widgetSources as Record<string, string>) || undefined,
          error: ev.error ? String(ev.error) : undefined,
          updatedAt: String(ev.updatedAt || ev.createdAt || ""),
        };
        break;
      }

      case "credits_state": {
        creditsState = {
          event: "credits_state",
          balance: Number(ev.balance || 0),
          dailyLimit: Number(ev.dailyLimit || 0),
          status: String(ev.status || ""),
          tier: String(ev.tier || ""),
          commandCosts: (ev.commandCosts as Record<string, number>) || undefined,
        };
        break;
      }

      case "asset_state": {
        assetState = {
          event: "asset_state",
          symbol: String(ev.symbol || "").toUpperCase(),
          pair: String(ev.pair || "").toUpperCase(),
          name: String(ev.name || ""),
        };
        break;
      }

      case "profile_state": {
        profileState = {
          event: "profile_state",
          style: String(ev.style || "--"),
          riskProfile: String(ev.riskProfile || "--"),
          goals: Array.isArray(ev.goals) ? (ev.goals as string[]) : undefined,
          subscriptionTier: String(ev.subscriptionTier || "--"),
        };
        break;
      }

      case "llm_state": {
        const available = Array.isArray(ev.available)
          ? (ev.available as string[])
          : [String(ev.available || "")];
        llmState = {
          event: "llm_state",
          provider: String(ev.provider || "unknown"),
          model: String(ev.model || "unknown"),
          available,
          hint: String(ev.hint || ""),
        };
        break;
      }

      case "billing_ledger_state": {
        if (Array.isArray(ev.items)) {
          billingLedger = ev.items as BillingLedgerItem[];
        }
        break;
      }
    }
  }

  return {
    activeCoin: active,
    activeRequest,
    processTraces,
    flowState,
    setupState,
    pipelineSummary,
    creditsState,
    assetState,
    profileState,
    llmState,
    billingLedger,
  };
}

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

export function useRuntimeState(
  stateEvents: StateEvent[],
  activeCoin: string,
): RuntimeState {
  // Memoize based on events array reference + active coin
  const state = useMemo(
    () => reduceStateEvents(stateEvents, activeCoin),
    [stateEvents, activeCoin],
  );

  return state;
}

// ---------------------------------------------------------------------------
// Derived helpers
// ---------------------------------------------------------------------------

/** Get server asset label from runtime state */
export function serverAssetLabel(state: RuntimeState): string {
  if (!state.assetState) return "--";
  const { symbol, pair } = state.assetState;
  return symbol && pair ? `${symbol} (${pair})` : symbol || "--";
}

/** Get credits label from runtime state */
export function creditsLabel(state: RuntimeState): string {
  return state.creditsState?.status || "--";
}

/** Get command costs from runtime state */
export function commandCosts(state: RuntimeState): Record<string, number> {
  return state.creditsState?.commandCosts || {};
}

/** Get sorted open setups from runtime state */
export function openSetups(state: RuntimeState): SetupItem[] {
  if (!state.setupState) return [];
  const setups = state.setupState.setups.filter(
    (s) => typeof s?.planId === "string" && s.planId.length > 0,
  );
  const sorted = [...setups].sort(
    (a, b) =>
      Date.parse(a.updatedAt || a.createdAt || "") -
      Date.parse(b.updatedAt || b.createdAt || ""),
  );
  return sorted.filter((s) => !["cancelled", "expired"].includes(s.status));
}

/** Get draft setups from runtime state */
export function draftSetups(state: RuntimeState): SetupItem[] {
  if (!state.setupState) return [];
  return state.setupState.setups.filter((s) => s.status === "draft");
}
