/**
 * Shared citation parsing, normalization, numbering, and heading utilities
 * used by both ReportView (Screen 3) and ReportReviewSheet (HITL 3).
 *
 * Handles:
 * - Standard inline citations: `[^REF_1]`, `[^REF_PDF_2]`, `[^REF_URL_1]`
 * - Grouped citations LLM occasionally emits: `[^REF_1, ^REF_2]`, `[^REF_1; REF_2]`
 * - Escaped markdown brackets: `\[\^REF_1\]`
 * - Separate anchor conversion for Section 5 (References) so clicking an inline
 *   superscript chip scrolls smoothly to `#ref-REF_X`.
 */

export interface ReportHeading {
  id: string;
  text: string;
  level: number;
}

const SINGLE_REF_TOKEN_RE = /REF_[\w-]+/g;
const INLINE_CITE_GROUP_RE =
  /\\?\[\\?\^(REF_[\w-]+(?:\s*[,;]\s*\^?(?:REF_[\w-]+))*)\s*\\?\]/g;
const SECTION_5_HEADING_RE = /^(##\s+(?:5\b[^\n]*|(?:tài liệu tham khảo|references|bibliography)\b[^\n]*))$/im;

export function slugifyHeading(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s-]/gu, "")
    .trim()
    .replace(/\s+/g, "-");
}

export function extractReportHeadings(markdown: string): ReportHeading[] {
  const matches = markdown.matchAll(/^(#{1,3})\s+(.+)$/gm);
  return Array.from(matches).map((m, i) => ({
    id: `${slugifyHeading(m[2])}-${i}`,
    text: m[2].trim(),
    level: m[1].length,
  }));
}

function splitAtReferencesSection(markdown: string): { body: string; refs: string } {
  const match = SECTION_5_HEADING_RE.exec(markdown);
  if (!match || match.index === undefined) {
    return { body: markdown, refs: "" };
  }
  return {
    body: markdown.slice(0, match.index),
    refs: markdown.slice(match.index),
  };
}

/**
 * Return unique `REF_X` IDs cited in the report body in first-appearance order.
 */
export function extractCitedRefIds(markdown: string): string[] {
  const { body } = splitAtReferencesSection(markdown);
  const ordered: string[] = [];
  const seen = new Set<string>();

  for (const match of body.matchAll(INLINE_CITE_GROUP_RE)) {
    const groupText = match[1];
    const refs = groupText.match(SINGLE_REF_TOKEN_RE) || [];
    for (const refId of refs) {
      if (!seen.has(refId)) {
        seen.add(refId);
        ordered.push(refId);
      }
    }
  }
  return ordered;
}

/**
 * Build a stable 1-based display number map (`REF_1 -> 1`, `REF_2 -> 2`, ...)
 * strictly ordered by first appearance in the report body.
 */
export function buildCitationNumberMap(markdown: string): Map<string, number> {
  const ordered = extractCitedRefIds(markdown);
  const map = new Map<string, number>();
  ordered.forEach((refId, idx) => {
    map.set(refId, idx + 1);
  });
  return map;
}

/**
 * Preprocess Markdown citations for `ReactMarkdown`:
 * - Body (Sections 1–4): `[^REF_1]` or `[^REF_1, ^REF_2]` -> `[REF_1](#cite-REF_1)`
 * - References (Section 5): `- [^REF_1]: ...` -> `- [REF_1](#ref-anchor-REF_1): ...`
 *   so Section 5 renders clean anchored reference labels instead of superscript chips.
 */
export function preprocessCitations(markdown: string): string {
  if (!markdown) return "";

  const { body, refs } = splitAtReferencesSection(markdown);

  const processedBody = body.replace(INLINE_CITE_GROUP_RE, (_full, group: string) => {
    const ids = group.match(SINGLE_REF_TOKEN_RE) || [];
    if (ids.length === 0) return _full;
    return ids.map((id) => `[${id}](#cite-${id})`).join("");
  });

  if (!refs) {
    return processedBody;
  }

  const processedRefs = refs.replace(INLINE_CITE_GROUP_RE, (_full, group: string) => {
    const ids = group.match(SINGLE_REF_TOKEN_RE) || [];
    if (ids.length === 0) return _full;
    return ids.map((id) => `[${id}](#ref-anchor-${id})`).join(" ");
  });

  return `${processedBody}${processedRefs}`;
}
