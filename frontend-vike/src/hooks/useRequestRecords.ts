/**
 * useRequestRecords — collects request_record events into a lookup map.
 *
 * Process UX V2: provides completed request records for inline display
 * in the chat history. Each record is keyed by requestId.
 */

import { useMemo } from "react";
import type { StateEvent } from "@/types/chat";
import type { CostBreakdownPayload, RequestRecordPayload } from "@/types/record";

export function useRequestRecords(
  stateEvents: StateEvent[],
  activeCoin: string,
): Map<string, RequestRecordPayload> {
  return useMemo(() => {
    const records = new Map<string, RequestRecordPayload>();
    const active = activeCoin.toUpperCase();

    for (const ev of stateEvents) {
      if (ev.event !== "request_record") continue;
      const evAsset = String(ev.assetSymbol || "").toUpperCase();
      if (active && evAsset && evAsset !== active) continue;

      const requestId = String(ev.requestId || "");
      if (!requestId) continue;

      records.set(requestId, {
        event: "request_record",
        requestId,
        requestKind: String(ev.requestKind || ""),
        assetSymbol: evAsset,
        taskHeader: String(ev.taskHeader || ""),
        steps: Array.isArray(ev.steps) ? ev.steps : [],
        agentsUsed: Array.isArray(ev.agentsUsed) ? ev.agentsUsed : [],
        status: String(ev.status || "done"),
        sources: Array.isArray(ev.sources) ? ev.sources : [],
        dataMode: String(ev.dataMode || "unknown"),
        widgetsBuilt: Array.isArray(ev.widgetsBuilt) ? ev.widgetsBuilt : [],
        widgetCompleteness: (ev.widgetCompleteness as Record<string, number>) || {},
        creditsCharged: Number(ev.creditsCharged || 0),
        costBreakdown: (ev.costBreakdown as CostBreakdownPayload) || {
          totalCredits: 0, baseCost: 0, llmCost: 0, dataCost: 0, agentCost: 0,
          stepsCount: 0, agentsCount: 0, providersCount: 0, totalTokens: 0, summary: "",
        },
        startedAt: String(ev.startedAt || ""),
        completedAt: String(ev.completedAt || ""),
        durationMs: Number(ev.durationMs || 0),
        stageDurationsMs: (ev.stageDurationsMs as Record<string, number>) || {},
        completionSummary: String(ev.completionSummary || ""),
        finalOutcome: String(ev.finalOutcome || ""),
      });
    }

    return records;
  }, [stateEvents, activeCoin]);
}
