/**
 * Session-scoped form draft persistence & guardrail error parsing
 * for smooth recovery when Planner rejects an uploaded PDF or out-of-domain topic.
 */

import type { OutputLanguage, ResearchGoal } from "../types/research";

export type ResearchDepth = "quick" | "standard" | "deep";

export interface SavedResearchDraft {
  question: string;
  depth: ResearchDepth;
  researchGoal: ResearchGoal;
  outputLanguage: OutputLanguage;
  autoApprovePlan: boolean;
  yearFrom: string;
  yearTo: string;
  urls: string[];
}

export interface ResearchInputLocationState {
  restoreDraft?: boolean;
  openAdvanced?: boolean;
  notice?: string;
}

const DRAFT_STORAGE_KEY = "mowsis:last-research-draft";

export function saveLastResearchDraft(draft: SavedResearchDraft): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(DRAFT_STORAGE_KEY, JSON.stringify(draft));
  } catch {
    // Ignore storage quota / private mode failures
  }
}

export function loadLastResearchDraft(): SavedResearchDraft | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(DRAFT_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<SavedResearchDraft>;
    if (typeof parsed.question !== "string") return null;
    const depth: ResearchDepth =
      parsed.depth === "quick" || parsed.depth === "deep" ? parsed.depth : "standard";
    const researchGoal: ResearchGoal =
      parsed.researchGoal === "overview" || parsed.researchGoal === "critical"
        ? parsed.researchGoal
        : "technical";
    const outputLanguage: OutputLanguage =
      parsed.outputLanguage === "vi" || parsed.outputLanguage === "en"
        ? parsed.outputLanguage
        : "auto";
    const urls = Array.isArray(parsed.urls)
      ? parsed.urls.filter((u): u is string => typeof u === "string")
      : [""];
    return {
      question: parsed.question,
      depth,
      researchGoal,
      outputLanguage,
      autoApprovePlan: Boolean(parsed.autoApprovePlan),
      yearFrom: typeof parsed.yearFrom === "string" ? parsed.yearFrom : "2020",
      yearTo: typeof parsed.yearTo === "string" ? parsed.yearTo : "2026",
      urls: urls.length > 0 ? urls : [""],
    };
  } catch {
    return null;
  }
}

export type GuardrailRejectionKind = "pdf_rejected" | "topic_rejected" | "generic";

export interface ParsedGuardrailError {
  kind: GuardrailRejectionKind;
  message: string;
}

const PDF_ERROR_PREFIXES = ["REJECTED_IRRELEVANT_PDF:", "REJECTED_UNREADABLE_PDF:"];
const TOPIC_ERROR_PREFIXES = ["REJECTED_OUT_OF_DOMAIN:", "REJECTED_NON_RESEARCH:"];

export function parseGuardrailError(rawMessage: string | null | undefined): ParsedGuardrailError {
  const trimmed = (rawMessage || "").trim();
  if (!trimmed) {
    return { kind: "generic", message: "" };
  }

  for (const prefix of PDF_ERROR_PREFIXES) {
    if (trimmed.startsWith(prefix)) {
      return {
        kind: "pdf_rejected",
        message: trimmed.slice(prefix.length).trim() || trimmed,
      };
    }
  }

  for (const prefix of TOPIC_ERROR_PREFIXES) {
    if (trimmed.startsWith(prefix)) {
      return {
        kind: "topic_rejected",
        message: trimmed.slice(prefix.length).trim() || trimmed,
      };
    }
  }

  return { kind: "generic", message: trimmed };
}
