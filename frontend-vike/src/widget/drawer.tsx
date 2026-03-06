/**
 * RateXAIChatDrawer — Floating sidebar/drawer wrapper (à la Intercom).
 *
 * Renders a FAB (Floating Action Button) in the corner of the page.
 * Clicking it slides open a drawer panel containing the full chat widget.
 *
 * Usage:
 *   import { RateXAIChatDrawer } from '@ratexai/chat-widget';
 *   import '@ratexai/chat-widget/style.css';
 *
 *   <RateXAIChatDrawer
 *     chainlitUrl="https://chat.ratexai.io"
 *     position="right"
 *     width="400px"
 *   />
 *
 * For Vike SSR apps, wrap in clientOnly():
 *   import { clientOnly } from 'vike/clientOnly';
 *   const Drawer = clientOnly(() =>
 *     import('@ratexai/chat-widget').then(m => ({ default: m.RateXAIChatDrawer }))
 *   );
 */

import React, { useState, useCallback, useEffect, useRef } from "react";
import { RateXAIChatWidget, type MountOptions } from "../lib/embed";

// Import drawer-specific styles (extracted to style.css by Vite)
import "../styles/drawer.scss";

export interface DrawerOptions extends MountOptions {
  /** Which side of the screen the drawer slides from. Default: "right". */
  position?: "right" | "left";
  /** Drawer panel width. Default: "400px". */
  width?: string;
  /** Whether the drawer starts open. Default: false. */
  defaultOpen?: boolean;
  /** Custom FAB icon (React node). Default: chat bubble SVG. */
  fabIcon?: React.ReactNode;
  /** Custom FAB aria-label. Default: "Open chat". */
  fabLabel?: string;
  /** Callback when drawer opens. */
  onOpen?: () => void;
  /** Callback when drawer closes. */
  onClose?: () => void;
  /** Z-index for the drawer layer. Default: 9999. */
  zIndex?: number;
  /** Offset from the edge (bottom). Default: "24px". */
  fabBottom?: string;
  /** Offset from the edge (side). Default: "24px". */
  fabSide?: string;
}

export function RateXAIChatDrawer({
  position = "right",
  width = "400px",
  defaultOpen = false,
  fabIcon,
  fabLabel = "Open chat",
  onOpen,
  onClose,
  zIndex = 9999,
  fabBottom = "24px",
  fabSide = "24px",
  // MountOptions pass-through
  chainlitUrl,
  theme,
  className,
  compact: _compact, // ignored — drawer always uses compact
  height: _height, // ignored — drawer fills panel height
  onReady,
  onError,
  onExecute,
  onNavigate,
}: DrawerOptions) {
  const [open, setOpen] = useState(defaultOpen);
  const [mounted, setMounted] = useState(defaultOpen);
  const panelRef = useRef<HTMLDivElement>(null);

  const handleOpen = useCallback(() => {
    setMounted(true);
    // Allow a frame for the DOM to mount before triggering the animation
    requestAnimationFrame(() => {
      requestAnimationFrame(() => setOpen(true));
    });
    onOpen?.();
  }, [onOpen]);

  const handleClose = useCallback(() => {
    setOpen(false);
    onClose?.();
  }, [onClose]);

  const handleToggle = useCallback(() => {
    if (open) {
      handleClose();
    } else {
      handleOpen();
    }
  }, [open, handleOpen, handleClose]);

  // Unmount the widget after close animation completes (save resources)
  const handleTransitionEnd = useCallback(() => {
    if (!open) {
      setMounted(false);
    }
  }, [open]);

  // Close on Escape key
  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") handleClose();
    };
    document.addEventListener("keydown", handleKey);
    return () => document.removeEventListener("keydown", handleKey);
  }, [open, handleClose]);

  const positionStyles: React.CSSProperties = {
    ["--rx-drawer-z" as string]: zIndex,
    ["--rx-drawer-width" as string]: width,
    ["--rx-drawer-fab-bottom" as string]: fabBottom,
    ["--rx-drawer-fab-side" as string]: fabSide,
  };

  const side = position === "left" ? "rx-drawer--left" : "rx-drawer--right";

  return (
    <div
      className={`rx-drawer ${side}`}
      style={positionStyles}
    >
      {/* Backdrop — click to close */}
      {open && (
        <div
          className="rx-drawer__backdrop"
          onClick={handleClose}
          aria-hidden="true"
        />
      )}

      {/* Panel */}
      <div
        ref={panelRef}
        className={`rx-drawer__panel ${open ? "rx-drawer__panel--open" : ""}`}
        onTransitionEnd={handleTransitionEnd}
        role="dialog"
        aria-label="RateXAI Trading Chat"
        aria-hidden={!open}
      >
        {/* Drawer header with close button */}
        <div className="rx-drawer__header">
          <span className="rx-drawer__header-title">RateXAI Chat</span>
          <button
            className="rx-drawer__close"
            onClick={handleClose}
            aria-label="Close chat"
          >
            <CloseIcon />
          </button>
        </div>

        {/* Chat widget — only mounted when panel is visible */}
        <div className="rx-drawer__body">
          {mounted && (
            <RateXAIChatWidget
              chainlitUrl={chainlitUrl}
              theme={theme}
              className={className}
              compact={true}
              height="100%"
              onReady={onReady}
              onError={onError}
              onExecute={onExecute}
              onNavigate={onNavigate}
            />
          )}
        </div>
      </div>

      {/* FAB — always visible when drawer is closed */}
      <button
        className={`rx-drawer__fab ${open ? "rx-drawer__fab--hidden" : ""}`}
        onClick={handleToggle}
        aria-label={fabLabel}
        title={fabLabel}
      >
        {fabIcon ?? <ChatBubbleIcon />}
      </button>
    </div>
  );
}

// ─── Icons ──────────────────────────────────────────────────────────────

function ChatBubbleIcon() {
  return (
    <svg
      width="24"
      height="24"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}
