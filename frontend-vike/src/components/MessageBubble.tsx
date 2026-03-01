import React, { useMemo, useState, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { WidgetRenderer } from "./WidgetRenderer";
import type { IAction } from "@chainlit/react-client";

interface MessageBubbleProps {
  message: {
    id: string;
    name: string;
    type: string;
    output: string;
    createdAt: string;
    streaming?: boolean;
    /** Pre-extracted widget HTML from CustomElement */
    widgetHtml?: string;
  };
  elements?: any[];
  /** Actions attached to this message (non-askUser regular actions) */
  messageActions?: IAction[];
  /** Handler for message-attached action clicks */
  onActionClick?: (action: IAction) => void;
  onReply?: (text: string) => void;
}

/**
 * MessageBubble — renders a single chat message.
 *
 * Rendering priority:
 *   1. widgetHtml (from CustomElement) → WidgetRenderer
 *   2. output contains HTML widget → WidgetRenderer
 *   3. plain text / markdown → ReactMarkdown
 *
 * Also renders message-attached action buttons (Quick Actions, etc.)
 */
export function MessageBubble({
  message,
  elements,
  messageActions,
  onActionClick,
  onReply,
}: MessageBubbleProps) {
  const isUser = message.type === "user_message";
  const [copied, setCopied] = useState(false);

  // Determine what to render
  const widgetHtml = message.widgetHtml;
  const isOutputHtml = !widgetHtml && hasHtmlWidget(message.output);
  const hasTextContent = message.output.trim().length > 0;

  const handleCopy = useCallback(() => {
    const text = message.output || "";
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }, [message.output]);

  // Find non-widget elements attached to this message (images, files, etc.)
  const messageElements = useMemo(
    () =>
      (elements ?? []).filter(
        (el: any) => el.forId === message.id && el.type !== "custom",
      ),
    [elements, message.id],
  );

  const time = useMemo(() => {
    try {
      return new Date(message.createdAt).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return "";
    }
  }, [message.createdAt]);

  return (
    <div
      className={`rx-bubble ${isUser ? "rx-bubble--user" : "rx-bubble--assistant"}`}
    >
      {/* Avatar + name */}
      <div className="rx-bubble__meta">
        <span className="rx-bubble__avatar">
          {isUser ? "\u{1F464}" : "\u{1F916}"}
        </span>
        <span className="rx-bubble__name">{message.name}</span>
        {time && <span className="rx-bubble__time">{time}</span>}
        {message.streaming && (
          <span className="rx-bubble__streaming-badge">
            <span className="rx-bubble__streaming-dot" />
            Generating
          </span>
        )}
      </div>

      {/* Message content */}
      <div className="rx-bubble__content">
        {/* 1. Widget from CustomElement */}
        {widgetHtml && <WidgetRenderer html={widgetHtml} />}

        {/* 2. Widget HTML in output */}
        {!widgetHtml && isOutputHtml && (
          <WidgetRenderer html={message.output} />
        )}

        {/* 3. Markdown/text output (show alongside widget if message has both) */}
        {!widgetHtml && !isOutputHtml && hasTextContent && (
          <div className="rx-bubble__text rx-markdown">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeHighlight]}
            >
              {message.output}
            </ReactMarkdown>
            {message.streaming && <span className="rx-cursor" />}
          </div>
        )}

        {/* If widget + text content exist together, show text too */}
        {(widgetHtml || isOutputHtml) && hasTextContent && !isOutputHtml && (
          <div className="rx-bubble__text rx-markdown">
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              rehypePlugins={[rehypeHighlight]}
            >
              {message.output}
            </ReactMarkdown>
          </div>
        )}

        {/* Message-attached action buttons (Quick Actions, etc.) */}
        {messageActions && messageActions.length > 0 && (
          <div className="rx-chat__actions rx-chat__actions--inline">
            {messageActions.map((action) => (
              <button
                key={action.id}
                className="rx-chat__action-btn"
                title={action.tooltip}
                onClick={() => onActionClick?.(action)}
              >
                {action.label}
              </button>
            ))}
          </div>
        )}

        {/* Copy / reply actions */}
        {!message.streaming && (hasTextContent || widgetHtml) && (
          <div className="rx-bubble__actions">
            <button
              className="rx-bubble__action-btn"
              onClick={handleCopy}
              title={copied ? "Copied!" : "Copy message"}
            >
              {copied ? <CheckIcon /> : <CopyIcon />}
            </button>
            {!isUser && onReply && (
              <button
                className="rx-bubble__action-btn"
                onClick={() => onReply(message.output)}
                title="Quote in reply"
              >
                <ReplyIcon />
              </button>
            )}
          </div>
        )}

        {/* Attached elements (images, files, etc.) */}
        {messageElements.map((el: any) => (
          <div key={el.id} className="rx-bubble__element">
            {el.type === "image" && el.url && (
              <img
                src={el.url}
                alt={el.name || "image"}
                className="rx-bubble__image"
              />
            )}
            {el.type === "text" && (
              <pre className="rx-bubble__code">{el.content}</pre>
            )}
            {el.type === "file" && el.url && (
              <a
                href={el.url}
                target="_blank"
                rel="noopener noreferrer"
                className="rx-bubble__file"
              >
                {el.name}
              </a>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

/**
 * Check if the output string contains an HTML widget card.
 * The Python backend sends widgets as HTML with:
 *   - <div class="rx-card ..."> wrapper
 *   - Sometimes prefixed with <style> blocks
 *   - Any content with rx-card or rx-widget classes
 */
function hasHtmlWidget(output: string): boolean {
  if (!output) return false;
  const trimmed = output.trimStart();
  // Detect HTML that contains widget classes (may start with <style>, <div>, etc.)
  if (trimmed.includes("rx-card") || trimmed.includes("rx-widget")) return true;
  // Detect any output that starts with an HTML tag and contains structured HTML
  if (trimmed.startsWith("<") && (trimmed.includes("class=") || trimmed.includes("style="))) return true;
  return false;
}

// ─── Icons ────────────────────────────────────────────────────────────────

function CopyIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
      <path d="M5 15H4a2 2 0 01-2-2V4a2 2 0 012-2h9a2 2 0 012 2v1" />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

function ReplyIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="9 17 4 12 9 7" />
      <path d="M20 18v-2a4 4 0 00-4-4H4" />
    </svg>
  );
}
