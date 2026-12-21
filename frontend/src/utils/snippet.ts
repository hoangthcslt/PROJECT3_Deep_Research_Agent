/**
 * Sanitize Markdown / HTML artifacts out of external source snippets before display
 * (e.g. `#`, `##`, `**`, `[label](url)`, table pipes, raw HTML tags).
 */

export function cleanSnippet(raw?: string | null, maxLength = 220): string {
  if (!raw) return "";

  let text = raw
    // Remove fenced code block delimiters while keeping inner text compact
    .replace(/```[\w-]*\n?/g, " ")
    // Convert Markdown images ![alt](url) -> alt
    .replace(/!\[([^\]]*)\]\([^)]*\)/g, "$1")
    // Convert Markdown links [label](url) -> label
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    // Strip Markdown heading markers at line starts or inline after punctuation
    .replace(/(^|\n)\s{0,3}#{1,6}\s+/g, " ")
    .replace(/\s+#{1,6}\s+/g, " ")
    // Strip blockquotes and list bullets
    .replace(/(^|\n)\s*>\s?/g, " ")
    .replace(/(^|\n)\s*[-*+]\s+/g, " ")
    // Strip bold, italic, strikethrough, inline code markers
    .replace(/(\*\*|__|~~|`)/g, "")
    .replace(/(^|\s)[*_]([^*_]+)[*_](?=\s|$|[.,;:!?])/g, "$1$2")
    // Strip Markdown table divider lines & pipes
    .replace(/\|?[\s:-]*-{3,}[\s:-]*\|?/g, " ")
    .replace(/\|/g, " ")
    // Strip HTML tags
    .replace(/<[^>]+>/g, " ")
    // Collapse whitespace
    .replace(/\s+/g, " ")
    .trim();

  if (maxLength > 0 && text.length > maxLength) {
    const slice = text.slice(0, maxLength);
    const lastSpace = slice.lastIndexOf(" ");
    text = (lastSpace > maxLength * 0.6 ? slice.slice(0, lastSpace) : slice).trimEnd() + "…";
  }

  return text;
}
