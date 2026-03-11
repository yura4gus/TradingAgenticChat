import { useRef, useCallback } from "react";
import { uuid } from "@/lib/uuid";
import { DEFAULT_ASSET } from "@/lib/constants";
import type { IAction } from "@/lib/chat-client";
import type { SavedSession, SavedSnapshot } from "@/types/chat";

const SESSIONS_KEY = "ratexai-chat-sessions";
const SNAPSHOTS_KEY = "ratexai-chat-snapshots";
const MAX_CACHED_COINS = 10;
const MAX_MESSAGES_PER_COIN = 200;

interface CoinCacheEntry {
  messages: any[];
  elements: any[];
  actions: IAction[];
}

interface RecoilSetters {
  setMessages: (fn: any) => void;
  setElements: (fn: any) => void;
  setActions: (fn: any) => void;
  setTokenCount: (v: number) => void;
  setFirstInteraction: (v: any) => void;
  setLoading: (v: boolean) => void;
  setSideView: (v: any) => void;
  setTasklist: (v: any) => void;
}

export function useCoinCache() {
  const coinCacheRef = useRef<Map<string, CoinCacheEntry>>(new Map());
  const connectTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const switchCountRef = useRef(0);

  // WDG-2: Validate snapshot shape before using it
  const isValidSnapshot = useCallback((snap: any): snap is SavedSnapshot => {
    return (
      snap != null &&
      typeof snap === "object" &&
      typeof snap.sessionId === "string" &&
      typeof snap.asset === "string" &&
      Array.isArray(snap.messages)
    );
  }, []);

  const loadSnapshots = useCallback((): Record<string, SavedSnapshot> => {
    try {
      if (typeof localStorage === "undefined") return {};
      const raw = localStorage.getItem(SNAPSHOTS_KEY);
      if (!raw) return {};
      const parsed = JSON.parse(raw);
      if (!parsed || typeof parsed !== "object") return {};
      // WDG-2: Validate each snapshot entry
      const validated: Record<string, SavedSnapshot> = {};
      for (const [key, value] of Object.entries(parsed)) {
        if (isValidSnapshot(value)) {
          validated[key] = value;
        }
      }
      return validated;
    } catch {
      // Corrupted localStorage — clear snapshots to prevent further errors
      try { localStorage.removeItem(SNAPSHOTS_KEY); } catch {}
      return {};
    }
  }, [isValidSnapshot]);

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

  const cacheCurrentCoin = useCallback((
    currentCoin: string,
    messages: any[],
    elements: any[],
    actions: any[],
  ) => {
    const cachedMessages = messages.length > MAX_MESSAGES_PER_COIN
      ? messages.slice(-MAX_MESSAGES_PER_COIN)
      : [...messages];
    coinCacheRef.current.set(currentCoin, {
      messages: cachedMessages,
      elements: [...elements],
      actions: [...actions],
    });

    if (coinCacheRef.current.size > MAX_CACHED_COINS) {
      const keys = Array.from(coinCacheRef.current.keys());
      for (const key of keys) {
        if (coinCacheRef.current.size <= MAX_CACHED_COINS) break;
        if (key !== currentCoin) {
          coinCacheRef.current.delete(key);
        }
      }
    }
  }, []);

  const restoreCoinState = useCallback((
    symbol: string,
    setters: RecoilSetters,
    resetClientState: () => void,
  ) => {
    const cached = coinCacheRef.current.get(symbol);
    if (cached && cached.messages.length > 0) {
      setters.setMessages(cached.messages);
      setters.setElements(cached.elements as any);
      setters.setActions(cached.actions);
      setters.setTokenCount(0);
      setters.setFirstInteraction(undefined);
      setters.setLoading(false);
      setters.setSideView(undefined);
      setters.setTasklist([]);
      return;
    }

    const snapshots = Object.values(loadSnapshots())
      .filter((s) => s.asset === symbol)
      .sort((a, b) => Date.parse(b.updatedAt || "") - Date.parse(a.updatedAt || ""));
    const latest = snapshots[0];
    if (latest && Array.isArray(latest.messages)) {
      setters.setMessages(latest.messages);
      setters.setElements(Array.isArray(latest.elements) ? (latest.elements as any) : []);
      setters.setActions(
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
      resetClientState();
    }
  }, [loadSnapshots]);

  const restoreSnapshotToCoinCache = useCallback((
    sessionId: string,
    asset: string,
  ) => {
    const snap = loadSnapshots()[sessionId];
    if (snap?.asset === asset) {
      coinCacheRef.current.set(asset, {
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
  }, [loadSnapshots]);

  const restoreSnapshotDirectly = useCallback((
    sessionId: string,
    asset: string,
    setters: Pick<RecoilSetters, "setMessages" | "setElements" | "setActions">,
  ) => {
    const snap = loadSnapshots()[sessionId];
    if (snap?.asset === asset) {
      setters.setMessages(Array.isArray(snap.messages) ? snap.messages : []);
      setters.setElements(Array.isArray(snap.elements) ? (snap.elements as any) : []);
      setters.setActions(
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
  }, [loadSnapshots]);

  const saveCurrentSession = useCallback((
    visibleMessages: any[],
    chatProfile: string | undefined,
    sessionId: string | undefined,
    messages: any[],
    elements: any[],
    actions: any[],
    truncateFn: (s: string, n: number) => string,
  ) => {
    if (visibleMessages.length === 0) return;
    const firstUser = visibleMessages.find((m: any) => m.type === "user_message");
    const lastMsg = [...visibleMessages].reverse().find((m: any) => m.output?.trim());
    const asset = chatProfile || DEFAULT_ASSET;
    const session: SavedSession = {
      id: sessionId || `session-${Date.now()}`,
      asset,
      title: firstUser ? truncateFn(firstUser.output, 40) : `${asset} Chat`,
      lastMessage: lastMsg ? truncateFn(lastMsg.output, 60) : "",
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
        actions: actions.map((a: any) => ({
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
  }, [persistSnapshot]);

  const deleteCoinCache = useCallback((coin: string) => {
    coinCacheRef.current.delete(coin);
  }, []);

  return {
    coinCacheRef,
    connectTimeoutRef,
    switchCountRef,
    loadSnapshots,
    persistSnapshot,
    cacheCurrentCoin,
    restoreCoinState,
    restoreSnapshotToCoinCache,
    restoreSnapshotDirectly,
    saveCurrentSession,
    deleteCoinCache,
  };
}
