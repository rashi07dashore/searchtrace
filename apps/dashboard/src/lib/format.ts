import type { FailureType } from "./api";

export function duration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "–";
  if (ms < 1) return "<1 ms";
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(2)} s`;
}

export function dateTime(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}

export function plural(count: number, one: string, many = `${one}s`): string {
  return `${count.toLocaleString()} ${count === 1 ? one : many}`;
}

export function show(value: unknown): string {
  if (value === null || value === undefined) return "not set";
  if (Array.isArray(value)) return value.length ? value.join(", ") : "empty list";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

/** Nested settings as rows, for example ``contents.text.max_characters``. */
export function flatten(value: unknown, path = ""): [string, unknown][] {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    const entries = Object.entries(value);
    if (entries.length) {
      return entries.flatMap(([key, item]) => flatten(item, path ? `${path}.${key}` : key));
    }
  }
  return [[path, value]];
}

/** Only web links become clickable. Captured URLs are untrusted. */
export function safeHref(url: string): string | undefined {
  return /^https?:\/\//i.test(url) ? url : undefined;
}

export const FAILURE_TYPES: Record<FailureType, string> = {
  missing_source: "Missing source",
  unwanted_source: "Unwanted source",
  ranking_change: "Ranking change",
  content_change: "Content change",
  fetch_failure: "Fetch failure",
  citation_problem: "Citation problem",
  wrong_answer: "Wrong answer",
  other: "Other",
};
