/**
 * WidgetCard — generic Chainlit CustomElement for rendering rich HTML widgets.
 *
 * Receives pre-built HTML (with embedded <style>) from Python widget renderers
 * and renders it inline in the chat via dangerouslySetInnerHTML.
 *
 * Props (globally injected by Chainlit):
 *   html       — full HTML string from render_*_html() functions
 *   widgetType — widget identifier (e.g. "MARKET_MOOD", "QUICK_STATS")
 *   asset      — asset symbol (e.g. "ETH", "BTC")
 */
import DOMPurify from "dompurify";

export default function WidgetCard() {
  const { html = "", widgetType = "", asset = "" } = props || {};

  const sanitized = DOMPurify.sanitize(html, {
    ADD_TAGS: ["style"],
    ADD_ATTR: [
      "data-action",
      "data-asset",
      "data-confirm",
      "data-payload",
      "data-toggle-id",
      "data-message",
      "data-widget",
      "data-plan-id",
      "data-side",
    ],
    FORCE_BODY: true,
  });

  return (
    <div
      data-widget={widgetType}
      data-asset={asset}
      style={{ width: "100%" }}
      dangerouslySetInnerHTML={{ __html: sanitized }}
    />
  );
}
