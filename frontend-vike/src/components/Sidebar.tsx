import { useState, useMemo } from "react";
import { truncate } from "@/lib/utils";
import { DEFAULT_ASSET } from "@/lib/constants";

/** Must match the key in ChatView.tsx. */
const SESSIONS_KEY = "ratexai-chat-sessions";

interface SavedSession {
  id: string;
  asset: string;
  title: string;
  lastMessage: string;
  timestamp: string;
}

interface SidebarMessage {
  id: string;
  name: string;
  type: string;
  output: string;
  createdAt: string;
}

interface SidebarProps {
  isOpen: boolean;
  onToggle: () => void;
  onNewChat: () => void;
  currentSessionId?: string;
  onSelectSession: (id: string) => void;
  messages?: SidebarMessage[];
  activeAsset?: string;
  filterByAsset?: boolean;
}

/**
 * Sidebar — left panel with chat history.
 *
 * Shows the current active session (derived from live messages)
 * plus saved sessions from localStorage.
 */
export function Sidebar({
  isOpen,
  onToggle,
  onNewChat,
  currentSessionId,
  onSelectSession,
  messages = [],
  activeAsset,
  filterByAsset = false,
}: SidebarProps) {
  const [search, setSearch] = useState("");

  const sessions = useMemo(() => {
    const saved = loadSessions();

    // Build current session entry from live messages
    if (messages.length > 0) {
      const firstUser = messages.find((m) => m.type === "user_message");
      const lastMsg = [...messages].reverse().find((m) => m.output?.trim());
      const asset = activeAsset || DEFAULT_ASSET;
      const title = firstUser
        ? truncate(firstUser.output, 40)
        : `${asset} Chat`;

      const current: SavedSession = {
        id: currentSessionId ?? "current",
        asset,
        title,
        lastMessage: lastMsg ? truncate(lastMsg.output, 60) : "",
        timestamp: messages[messages.length - 1]?.createdAt ?? new Date().toISOString(),
      };

      const rest = saved.filter((s) => s.id !== current.id);
      return [current, ...rest];
    }

    return saved;
  }, [messages, currentSessionId, activeAsset]);

  // Filter by active coin when filterByAsset is enabled
  const assetFiltered = filterByAsset && activeAsset
    ? sessions.filter((s) => s.asset === activeAsset)
    : sessions;

  const filtered = search
    ? assetFiltered.filter(
        (s) =>
          s.title.toLowerCase().includes(search.toLowerCase()) ||
          s.lastMessage.toLowerCase().includes(search.toLowerCase()) ||
          s.asset.toLowerCase().includes(search.toLowerCase()),
      )
    : assetFiltered;

  const groups = groupByDate(filtered);
  const totalVisible = filtered.length;

  return (
    <>
      {isOpen && (
        <div className="rx-sidebar-overlay" onClick={onToggle} />
      )}

      <aside className={`rx-sidebar ${isOpen ? "rx-sidebar--open" : ""}`}>
        <div className="rx-sidebar__header">
          <span className="rx-sidebar__logo">RateX<span>AI</span></span>
          <button
            className="rx-sidebar__close"
            onClick={onToggle}
            title="Close sidebar"
          >
            <ChevronLeftIcon />
          </button>
        </div>

        <button className="rx-sidebar__new-chat" onClick={onNewChat}>
          <PlusIcon />
          New Chat
        </button>

        <div className="rx-sidebar__search">
          <SearchIcon />
          <input
            type="text"
            placeholder="Search history"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rx-sidebar__search-input"
          />
          {search && (
            <button
              className="rx-sidebar__search-clear"
              onClick={() => setSearch("")}
              title="Clear search"
            >
              <CloseIcon />
            </button>
          )}
        </div>

        <div className="rx-sidebar__meta">{totalVisible} chats</div>

        <nav className="rx-sidebar__list">
          {groups.length === 0 && (
            <div className="rx-sidebar__empty">
              {search ? "No matching chats" : "No chat history yet"}
            </div>
          )}

          {groups.map((group) => (
            <div key={group.label} className="rx-sidebar__group">
              <div className="rx-sidebar__group-label">{group.label}</div>
              {group.sessions.map((session) => (
                <button
                  key={session.id}
                  className={`rx-sidebar__item ${
                    session.id === (currentSessionId ?? "current") ? "rx-sidebar__item--active" : ""
                  }`}
                  onClick={() => onSelectSession(session.id)}
                  title={session.lastMessage}
                >
                  <div className="rx-sidebar__item-head">
                    <div className="rx-sidebar__item-title">
                      <span className="rx-sidebar__item-asset">{session.asset}</span>
                      {session.title}
                    </div>
                    <span className="rx-sidebar__item-time">{formatRelativeTime(session.timestamp)}</span>
                  </div>
                  <div className="rx-sidebar__item-preview">{session.lastMessage}</div>
                </button>
              ))}
            </div>
          ))}
        </nav>
      </aside>
    </>
  );
}

// ─── Helpers ──────────────────────────────────────────────────────────────

function loadSessions(): SavedSession[] {
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore
  }
  return [];
}

interface DateGroup {
  label: string;
  sessions: SavedSession[];
}

function groupByDate(sessions: SavedSession[]): DateGroup[] {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today.getTime() - 86400000);
  const weekAgo = new Date(today.getTime() - 7 * 86400000);

  const groups: Record<string, SavedSession[]> = {};

  for (const s of sessions) {
    const d = new Date(s.timestamp);
    let label: string;
    if (d >= today) label = "Today";
    else if (d >= yesterday) label = "Yesterday";
    else if (d >= weekAgo) label = "This Week";
    else label = "Older";

    (groups[label] ??= []).push(s);
  }

  const order = ["Today", "Yesterday", "This Week", "Older"];
  return order
    .filter((l) => groups[l]?.length)
    .map((label) => ({ label, sessions: groups[label] }));
}

// ─── Icons ────────────────────────────────────────────────────────────────

function PlusIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="12" y1="5" x2="12" y2="19" />
      <line x1="5" y1="12" x2="19" y2="12" />
    </svg>
  );
}

function SearchIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  );
}

function ChevronLeftIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="15 18 9 12 15 6" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}

function formatRelativeTime(iso: string): string {
  const ts = Date.parse(iso);
  if (Number.isNaN(ts)) return "";
  const diffMin = Math.floor((Date.now() - ts) / 60000);
  if (diffMin < 1) return "now";
  if (diffMin < 60) return `${diffMin}m`;
  const diffH = Math.floor(diffMin / 60);
  if (diffH < 24) return `${diffH}h`;
  const diffD = Math.floor(diffH / 24);
  if (diffD < 7) return `${diffD}d`;
  return new Date(ts).toLocaleDateString();
}
