import React, { useState, useMemo } from "react";

interface ChatSession {
  id: string;
  title: string;
  lastMessage: string;
  timestamp: string;
  asset?: string;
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
}

/**
 * Sidebar — left panel with chat history, new chat button, and session list.
 *
 * Derives the current session from live messages and also loads any
 * saved sessions from localStorage.
 */
export function Sidebar({
  isOpen,
  onToggle,
  onNewChat,
  currentSessionId,
  onSelectSession,
  messages = [],
}: SidebarProps) {
  const [search, setSearch] = useState("");

  // Derive a current session entry from the live messages
  const sessions = useMemo(() => {
    const saved = loadSessions();

    // Build a "current session" from live messages if any exist
    if (messages.length > 0) {
      const firstUser = messages.find((m) => m.type === "user_message");
      const lastMsg = [...messages].reverse().find((m) => m.output?.trim());
      const title = firstUser
        ? truncate(firstUser.output, 40)
        : "New Chat";
      const asset = extractAsset(firstUser?.output ?? "");

      const current: ChatSession = {
        id: currentSessionId ?? "current",
        title,
        lastMessage: lastMsg ? truncate(lastMsg.output, 60) : "",
        timestamp: messages[messages.length - 1]?.createdAt ?? new Date().toISOString(),
        asset: asset || undefined,
      };

      // Replace any existing entry with same ID, or prepend
      const rest = saved.filter((s) => s.id !== current.id);
      return [current, ...rest];
    }

    return saved;
  }, [messages, currentSessionId]);

  const filtered = search
    ? sessions.filter(
        (s) =>
          s.title.toLowerCase().includes(search.toLowerCase()) ||
          s.lastMessage.toLowerCase().includes(search.toLowerCase()),
      )
    : sessions;

  // Group sessions by date
  const groups = groupByDate(filtered);

  return (
    <>
      {/* Mobile overlay */}
      {isOpen && (
        <div className="rx-sidebar-overlay" onClick={onToggle} />
      )}

      <aside className={`rx-sidebar ${isOpen ? "rx-sidebar--open" : ""}`}>
        {/* Header */}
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

        {/* New chat */}
        <button className="rx-sidebar__new-chat" onClick={onNewChat}>
          <PlusIcon />
          New Chat
        </button>

        {/* Search */}
        <div className="rx-sidebar__search">
          <SearchIcon />
          <input
            type="text"
            placeholder="Search chats..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="rx-sidebar__search-input"
          />
        </div>

        {/* Chat list */}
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
                  <div className="rx-sidebar__item-title">
                    {session.asset && (
                      <span className="rx-sidebar__item-asset">{session.asset}</span>
                    )}
                    {session.title}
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

function truncate(text: string, max: number): string {
  if (!text) return "";
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? clean.slice(0, max) + "..." : clean;
}

/** Extract a token/asset symbol from the user message (e.g. BTC, ETH, SOL). */
function extractAsset(text: string): string | null {
  const match = text.match(/\b(BTC|ETH|SOL|DOGE|XRP|ADA|AVAX|DOT|MATIC|LINK|UNI|AAVE)\b/i);
  return match ? match[1].toUpperCase() : null;
}

function loadSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem("rx-chat-sessions");
    if (raw) return JSON.parse(raw);
  } catch {
    // ignore
  }
  return [];
}

interface DateGroup {
  label: string;
  sessions: ChatSession[];
}

function groupByDate(sessions: ChatSession[]): DateGroup[] {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today.getTime() - 86400000);
  const weekAgo = new Date(today.getTime() - 7 * 86400000);

  const groups: Record<string, ChatSession[]> = {};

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
