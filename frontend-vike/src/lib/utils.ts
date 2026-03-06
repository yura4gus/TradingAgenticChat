/**
 * Shared utility functions used across multiple components.
 */

/** Truncate text to a maximum length, collapsing whitespace. */
export function truncate(text: string, max: number): string {
  if (!text) return "";
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? clean.slice(0, max) + "..." : clean;
}
