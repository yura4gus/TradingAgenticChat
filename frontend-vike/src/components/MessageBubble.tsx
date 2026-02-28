import React, { useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { WidgetRenderer } from "./WidgetRenderer";

interface MessageBubbleProps {
  message: {
    id: string;
    name: string;
    type: string;
    output: string;
    createdAt: string;
    streaming?: boolean;
  };
  elements?: any[];
}

/**
 * MessageBubble — renders a single chat message.
 *
 * Detects HTML widget content (starts with <div class="rx-) and renders
 * it via WidgetRenderer. Text content is rendered through react-markdown
 * with GFM support (tables, strikethrough, task lists) and syntax
 * highlighting for code blocks.
 */
export function MessageBubble({ message, elements }: MessageBubbleProps) {
  const isUser = message.type === "user_message";
  const isHtml = hasHtmlWidget(message.output);

  // Find elements attached to this message
  const messageElements = useMemo(
    () => (elements ?? []).filter((el: any) => el.forId === message.id),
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
        {isHtml ? (
          <WidgetRenderer html={message.output} />
        ) : (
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
 * Our Python backend wraps widgets in <div class="rx-card ...">
 */
function hasHtmlWidget(output: string): boolean {
  if (!output) return false;
  const trimmed = output.trimStart();
  return (
    trimmed.startsWith("<div") &&
    (trimmed.includes("rx-card") || trimmed.includes("rx-widget"))
  );
}
