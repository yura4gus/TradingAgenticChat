/**
 * Tests for state event processing logic — hydration filtering,
 * requestCards building, and event classification.
 *
 * These tests verify the pure logic that ChatView.tsx uses to build
 * request trace cards from state events, particularly the hydration
 * awareness added in Phase 5.
 */
import { describe, it, expect } from "vitest";

// ---------------------------------------------------------------------------
// Replicate the core interfaces from ChatView.tsx for testing
// ---------------------------------------------------------------------------

interface StateEvent {
  event: string;
  createdAt: string;
  isHydration?: boolean;
  requestId?: string;
  requestKind?: string;
  status?: string;
  progress?: number;
  assetSymbol?: string;
  stage?: string;
  taskHeader?: string;
  compactStatus?: string;
  [key: string]: unknown;
}

interface RequestTraceCard {
  requestId: string;
  requestKind: string;
  status: string;
  progress: number;
  stages: string[];
}

// ---------------------------------------------------------------------------
// Extract the requestCards filtering logic for testing
// ---------------------------------------------------------------------------

function buildRequestCards(
  stateEvents: StateEvent[],
  activeToken: string,
): RequestTraceCard[] {
  const traces = new Map<string, RequestTraceCard>();
  const active = activeToken.toUpperCase();

  const processRequestIds = new Set<string>();
  for (const ev of stateEvents) {
    if (ev.event === "process_state" && ev.requestId) {
      processRequestIds.add(ev.requestId);
    }
  }

  for (const ev of stateEvents) {
    if (ev.event !== "request_state" && ev.event !== "process_state") continue;

    // Phase 5: Skip hydrated events that aren't terminal
    if (ev.isHydration && ev.status !== "done" && ev.status !== "stopped") {
      continue;
    }

    const evAsset = (ev.assetSymbol || "").toUpperCase();
    if (active && evAsset && evAsset !== active) continue;

    const requestId = ev.requestId || "unknown";
    const requestKind = ev.requestKind || "request";
    if (requestKind === "routing") continue;
    if (ev.event === "request_state" && processRequestIds.has(requestId)) {
      continue;
    }

    const stage = ev.stage || "Processing";
    const prev = traces.get(requestId);

    if (!prev) {
      traces.set(requestId, {
        requestId,
        requestKind,
        status: ev.status || "in_progress",
        progress: ev.progress || 0,
        stages: [stage],
      });
      continue;
    }

    traces.set(requestId, {
      ...prev,
      status: ev.status || prev.status,
      progress: ev.progress || prev.progress,
      stages: prev.stages.includes(stage)
        ? prev.stages
        : [...prev.stages, stage],
    });
  }

  const ordered = Array.from(traces.values()).sort(
    (a, b) => a.requestId.localeCompare(b.requestId),
  );
  const activeOrStopped = ordered.filter(
    (t) => t.status === "in_progress" || t.status === "stopped",
  );
  if (activeOrStopped.length > 0) return activeOrStopped;
  return ordered.length > 0 ? [ordered[ordered.length - 1]] : [];
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("State event hydration filtering (Phase 5)", () => {
  it("skips hydrated in_progress events", () => {
    const events: StateEvent[] = [
      {
        event: "request_state",
        requestId: "req-old",
        status: "in_progress",
        stage: "Building dashboard",
        assetSymbol: "BTC",
        isHydration: true,
        createdAt: "2026-01-01T00:00:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(0);
  });

  it("keeps hydrated done events", () => {
    const events: StateEvent[] = [
      {
        event: "request_state",
        requestId: "req-old",
        status: "done",
        stage: "Done",
        assetSymbol: "BTC",
        isHydration: true,
        createdAt: "2026-01-01T00:00:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(1);
    expect(cards[0].status).toBe("done");
  });

  it("keeps hydrated stopped events", () => {
    const events: StateEvent[] = [
      {
        event: "request_state",
        requestId: "req-old",
        status: "stopped",
        stage: "Paused",
        assetSymbol: "BTC",
        isHydration: true,
        createdAt: "2026-01-01T00:00:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(1);
    expect(cards[0].status).toBe("stopped");
  });

  it("keeps live (non-hydrated) in_progress events", () => {
    const events: StateEvent[] = [
      {
        event: "process_state",
        requestId: "req-new",
        status: "in_progress",
        stage: "Collecting",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:01:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(1);
    expect(cards[0].status).toBe("in_progress");
  });
});

describe("State event per-coin filtering", () => {
  it("filters events by active token", () => {
    const events: StateEvent[] = [
      {
        event: "process_state",
        requestId: "req-btc",
        status: "done",
        stage: "Done",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:00Z",
      },
      {
        event: "process_state",
        requestId: "req-eth",
        status: "in_progress",
        stage: "Building",
        assetSymbol: "ETH",
        createdAt: "2026-01-01T00:00:01Z",
      },
    ];

    const btcCards = buildRequestCards(events, "BTC");
    expect(btcCards).toHaveLength(1);
    expect(btcCards[0].requestId).toBe("req-btc");

    const ethCards = buildRequestCards(events, "ETH");
    expect(ethCards).toHaveLength(1);
    expect(ethCards[0].requestId).toBe("req-eth");
  });

  it("shows all when no active token", () => {
    const events: StateEvent[] = [
      {
        event: "process_state",
        requestId: "req-btc",
        status: "done",
        stage: "Done",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:00Z",
      },
      {
        event: "process_state",
        requestId: "req-eth",
        status: "done",
        stage: "Done",
        assetSymbol: "ETH",
        createdAt: "2026-01-01T00:00:01Z",
      },
    ];
    const cards = buildRequestCards(events, "");
    // Both done — returns only the last one
    expect(cards.length).toBeGreaterThanOrEqual(1);
  });
});

describe("Request trace card building", () => {
  it("accumulates stages for the same requestId", () => {
    const events: StateEvent[] = [
      {
        event: "process_state",
        requestId: "req-1",
        status: "in_progress",
        stage: "Collecting",
        progress: 20,
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:00Z",
      },
      {
        event: "process_state",
        requestId: "req-1",
        status: "in_progress",
        stage: "Analyzing",
        progress: 50,
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:01Z",
      },
      {
        event: "process_state",
        requestId: "req-1",
        status: "done",
        stage: "Done",
        progress: 100,
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:02Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(1);
    expect(cards[0].stages).toEqual(["Collecting", "Analyzing", "Done"]);
    expect(cards[0].status).toBe("done");
    expect(cards[0].progress).toBe(100);
  });

  it("prioritizes in_progress over done", () => {
    const events: StateEvent[] = [
      {
        event: "process_state",
        requestId: "req-done",
        status: "done",
        stage: "Done",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:00Z",
      },
      {
        event: "process_state",
        requestId: "req-active",
        status: "in_progress",
        stage: "Building",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:01Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    // Should return only in_progress
    expect(cards).toHaveLength(1);
    expect(cards[0].requestId).toBe("req-active");
    expect(cards[0].status).toBe("in_progress");
  });

  it("skips routing request kind", () => {
    const events: StateEvent[] = [
      {
        event: "request_state",
        requestId: "req-route",
        requestKind: "routing",
        status: "done",
        stage: "Routed",
        assetSymbol: "BTC",
        createdAt: "2026-01-01T00:00:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(0);
  });

  it("ignores non-state events", () => {
    const events: StateEvent[] = [
      {
        event: "credits_state",
        createdAt: "2026-01-01T00:00:00Z",
        status: "ok",
      },
      {
        event: "asset_state",
        createdAt: "2026-01-01T00:00:00Z",
      },
      {
        event: "hydration_complete",
        createdAt: "2026-01-01T00:00:00Z",
      },
    ];
    const cards = buildRequestCards(events, "BTC");
    expect(cards).toHaveLength(0);
  });

  it("coin switch scenario: hydrated BTC + live ETH", () => {
    const events: StateEvent[] = [
      // Hydrated BTC done event (from previous session)
      {
        event: "process_state",
        requestId: "req-btc-old",
        status: "done",
        stage: "Done",
        assetSymbol: "BTC",
        isHydration: true,
        createdAt: "2026-01-01T00:00:00Z",
      },
      // Hydrated BTC in_progress event (should be filtered)
      {
        event: "process_state",
        requestId: "req-btc-stale",
        status: "in_progress",
        stage: "Building",
        assetSymbol: "BTC",
        isHydration: true,
        createdAt: "2026-01-01T00:00:01Z",
      },
      // Live ETH request
      {
        event: "process_state",
        requestId: "req-eth-new",
        status: "in_progress",
        stage: "Collecting",
        assetSymbol: "ETH",
        createdAt: "2026-01-01T00:01:00Z",
      },
    ];

    // Viewing BTC tab: should see only the done event, NOT the stale in_progress
    const btcCards = buildRequestCards(events, "BTC");
    expect(btcCards).toHaveLength(1);
    expect(btcCards[0].requestId).toBe("req-btc-old");
    expect(btcCards[0].status).toBe("done");

    // Viewing ETH tab: should see only the live in_progress
    const ethCards = buildRequestCards(events, "ETH");
    expect(ethCards).toHaveLength(1);
    expect(ethCards[0].requestId).toBe("req-eth-new");
    expect(ethCards[0].status).toBe("in_progress");
  });
});
