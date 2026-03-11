import { useMemo, useState, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { WidgetRenderer } from "./WidgetRenderer";
import { ErrorBoundary } from "./ErrorBoundary";
import type { IAction } from "@/lib/chat-client";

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
  /** Handler for message-attached action clicks */
  onActionClick?: (action: IAction) => void;
}

/**
 * MessageBubble — renders a single chat message.
 *
 * Rendering priority:
 *   1. widgetHtml (from CustomElement) → WidgetRenderer
 *   2. output contains HTML widget → WidgetRenderer
 *   3. plain text / markdown → ReactMarkdown
 */
export function MessageBubble({
  message,
  elements,
  onActionClick,
}: MessageBubbleProps) {
  void onActionClick;
  const isUser = message.type === "user_message";
  const [copied, setCopied] = useState(false);
  const agentLabel = "Trading Agent";
  const modelLabel = "RXAI v1";

  // Determine what to render
  const widgetHtml = message.widgetHtml;
  const isOutputHtml = !widgetHtml && hasHtmlWidget(message.output);
  const hasTextContent = message.output.trim().length > 0;

  const handleCopy = useCallback(() => {
    const text = message.output || "";
    navigator.clipboard.writeText(text).then(
      () => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      },
      () => {
        // Clipboard access denied (non-HTTPS or permission denied) — silently ignore
      },
    );
  }, [message.output]);

  // Find non-widget elements attached to this message (images, files, etc.)
  const messageElements = useMemo(
    () =>
      (elements ?? []).filter(
        (el: any) => el.forId === message.id && el.type !== "custom",
      ),
    [elements, message.id],
  );

  const metaTimestamp = useMemo(() => {
    try {
      const dt = new Date(message.createdAt);
      if (Number.isNaN(dt.getTime())) return "";

      const now = new Date();
      const isSameDay =
        dt.getFullYear() === now.getFullYear() &&
        dt.getMonth() === now.getMonth() &&
        dt.getDate() === now.getDate();

      if (isSameDay) {
        return dt.toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
          hour12: true,
        });
      }

      if (dt.getFullYear() === now.getFullYear()) {
        return dt.toLocaleDateString([], {
          day: "numeric",
          month: "short",
        });
      }

      return dt.toLocaleDateString([], {
        day: "numeric",
        month: "short",
        year: "numeric",
      });
    } catch {
      return "";
    }
  }, [message.createdAt]);

  return (
    <div
      className={`rx-bubble ${isUser ? "rx-bubble--user" : "rx-bubble--assistant"}`}
    >
      {/* Message content */}
      <div className="rx-bubble__content">
        {/* 1. Widget from CustomElement */}
        {widgetHtml && <ErrorBoundary><WidgetRenderer html={widgetHtml} /></ErrorBoundary>}

        {/* 2. Widget HTML in output */}
        {!widgetHtml && isOutputHtml && (
          <ErrorBoundary><WidgetRenderer html={message.output} /></ErrorBoundary>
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

      {/* Service row under message */}
      <div className="rx-bubble__service-row">
        {!message.streaming && (hasTextContent || widgetHtml) && (
          <button
            className="rx-bubble__copy"
            onClick={handleCopy}
            title={copied ? "Copied" : "Copy"}
            aria-label={copied ? "Copied" : "Copy message"}
          >
            {copied ? <CheckIcon /> : <CopyIcon />}
          </button>
        )}
        <span className="rx-bubble__service-meta">
          <span className="rx-bubble__service-name">{agentLabel}</span>
          <span className="rx-bubble__service-sep">•</span>
          <span className="rx-bubble__service-model">{modelLabel}</span>
          {metaTimestamp && (
            <>
              <span className="rx-bubble__service-sep">•</span>
              <span className="rx-bubble__service-time">{metaTimestamp}</span>
            </>
          )}
          {message.streaming && (
            <>
              <span className="rx-bubble__service-sep">•</span>
              <span className="rx-bubble__streaming-badge">
                <span className="rx-bubble__streaming-dot" />
                Generating
              </span>
            </>
          )}
        </span>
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
  // Only detect HTML that contains known RX widget classes or data attributes
  if (trimmed.includes("rx-card") || trimmed.includes("rx-widget")) return true;
  if (trimmed.includes('data-widget="')) return true;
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
