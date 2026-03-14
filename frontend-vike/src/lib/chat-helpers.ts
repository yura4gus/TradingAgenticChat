import type { FlatMessage, StateEvent } from "@/types/chat";
import { DEFAULT_ASSET } from "@/lib/constants";

export function flattenMessages(
  steps: any[],
  elements: any[],
  stateEvents: StateEvent[],
  userMessageAssetMap: Record<string, string>,
  activeAsset: string = "",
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

  const fallbackAsset = activeAsset.toUpperCase();

  for (const step of steps) {
    const output = step.output ?? "";
    const isStatePayload = typeof output === "string" && output.includes("__RX_STATE__:");
    const isStateStep = (step.name || "").toLowerCase() === "state";
    if (isStatePayload || isStateStep) {
      if (step.steps?.length) {
        result.push(...flattenMessages(step.steps, elements, stateEvents, userMessageAssetMap, activeAsset));
      }
      continue;
    }

    const hasContent = output.trim().length > 0;
    const widgetHtmlList = widgetHtmlByStepId.get(step.id) ?? [];
    const hasWidget = widgetHtmlList.length > 0;
    const createdAt = step.createdAt ?? new Date().toISOString();
    // P0.3: Prefer assetSymbol from wire protocol (set by backend message_bus)
    // WDG-1: Ensure every message gets an asset tag — fall back to DEFAULT_ASSET
    // when activeAsset is empty (no tab selected)
    const wireAsset = String(step.assetSymbol || "").toUpperCase();
    const inferredFromTags =
      wireAsset
      || String(widgetAssetByStepId.get(step.id) || "").toUpperCase()
      || String(userMessageAssetMap[String(step.id)] || "").toUpperCase();
    const inferredAsset =
      inferredFromTags
      || (step.type === "user_message" ? (fallbackAsset || DEFAULT_ASSET) : "");
    const inferredChatId = String(step.chatId || "");

    if (step.type === "user_message") {
        result.push({
          id: step.id,
          name: step.name || "You",
          type: step.type,
          output,
          createdAt,
          assetSymbol: inferredAsset,
          chatId: inferredChatId,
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
          chatId: inferredChatId,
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
            chatId: inferredChatId,
            streaming: false,
            widgetHtml,
          });
        });
      }
    }

    if (step.steps?.length) {
      result.push(...flattenMessages(step.steps, elements, stateEvents, userMessageAssetMap, activeAsset));
    }
  }

  return result;
}

// P1.3: Cache previous result to return stable reference when content hasn't changed.
// This prevents downstream useMemo/useEffect from re-triggering on every message append.
let _prevStateEventsKey = "";
let _prevStateEvents: StateEvent[] = [];

export function collectStateEvents(steps: any[]): StateEvent[] {
  const events: StateEvent[] = [];
  const seen = new Set<string>();

  const walk = (nodes: any[]) => {
    for (const node of nodes) {
      const output = String(node?.output || "");
      const marker = "__RX_STATE__:";
      if (output.startsWith(marker)) {
        try {
          const payload = JSON.parse(output.slice(marker.length));
          const ev = payload.event || "";
          const rid = payload.requestId || "";
          const stage = payload.stage || "";
          const status = payload.status || "";

          if ((ev === "request_state" || ev === "process_state") && rid) {
            // LOG-3: Include progress in dedup key so 10%→20%→30% updates aren't lost
            const progress = payload.progress ?? "";
            const key = `${rid}:${stage}:${status}:${progress}`;
            if (seen.has(key)) continue;
            seen.add(key);
          }

          // V2 process_step events: dedup by requestId + overallStatus + step.id + completedCount
          if (ev === "process_step" && rid) {
            const stepId = payload.step?.id || "";
            const overall = payload.overallStatus || "";
            const completedCount = Array.isArray(payload.completedSteps) ? payload.completedSteps.length : 0;
            const key = `ps2:${rid}:${stepId}:${overall}:${completedCount}`;
            if (seen.has(key)) continue;
            seen.add(key);
          }

          // LOG-5: Skip non-terminal hydrated events to prevent stale dedup collisions
          const isHydrated = !!payload.isHydration;
          const isTerminal = status === "done" || status === "stopped" || status === "failed";
          if (isHydrated && !isTerminal) continue;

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

  // P1.3: Return stable reference if content hasn't changed
  const key = events.length + ":" + (events.length > 0
    ? (events[events.length - 1].requestId || "") + ":" + (events[events.length - 1].event || "") + ":" + (events[events.length - 1].status || "")
    : "");
  if (key === _prevStateEventsKey && events.length === _prevStateEvents.length) {
    return _prevStateEvents;
  }
  _prevStateEventsKey = key;
  _prevStateEvents = events;
  return events;
}

export function formatRelativeTime(value: string): string {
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
