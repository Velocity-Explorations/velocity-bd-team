// What Start the draft suggests (David, 7 Nov 2026): Claude's recommendation for a call, read from draft_suggestions,
// to fill the dialog in for the person to change. Its only import is a type, so `node --test` can load it.

import type { Mode } from "./modes";

export type Suggestion = {
  format: string | null;
  formatWhy: string;
  mode: Mode | null;
  modeWhy: string;
  direction: string;
  buildsOn: { id: string; why: string }[];
};
export type SuggestionRow = { id: number; state: string; suggestion: string | null; note: string | null; answered_at: string | null };

const OFFLINE_MS = 2 * 60 * 1000;
const text = (v: unknown): string => (typeof v === "string" ? v.trim() : "");

/** The modes a stored suggestion may name: the three, and the two names kept from before 10 Dec 2026 (PRO-969). */
const SUGGESTED_MODES: Record<string, Mode> = { manual: "manual", semi_auto: "semi_auto", auto: "auto", every_step: "manual", key_gates: "semi_auto" };

/** A stored suggestion, keeping only the formats and the past work the dialog offers; null when it cannot be read. */
export function parseSuggestion(json: string | null | undefined, formats: string[], itemIds: Set<string>): Suggestion | null {
  let value: unknown;
  try {
    value = JSON.parse(json ?? "");
  } catch {
    return null;
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const v = value as Record<string, unknown>;
  const buildsOn = Array.isArray(v.builds_on)
    ? v.builds_on.flatMap((b) => {
        if (!b || typeof b !== "object") return [];
        const { id, why } = b as Record<string, unknown>;
        return typeof id === "string" && itemIds.has(id) ? [{ id, why: text(why) }] : [];
      })
    : [];
  return {
    format: typeof v.format === "string" && formats.includes(v.format) ? v.format : null,
    formatWhy: text(v.format_why),
    mode: SUGGESTED_MODES[String(v.mode ?? v.approval_mode)] ?? null,
    modeWhy: text(v.mode_why ?? v.approval_why),
    direction: text(v.direction),
    buildsOn,
  };
}

/** The Builds on groups with Claude's picks first, in its order, and out of their usual group. */
export function withSuggestedFirst<T extends { id: string }>(groups: { title: string; items: T[] }[], picked: string[]): { title: string; items: T[] }[] {
  if (!picked.length) return groups;
  const byId = new Map(groups.flatMap((g) => g.items.map((i) => [i.id, i] as const)));
  const first = picked.map((id) => byId.get(id)).filter((i): i is T => Boolean(i));
  if (!first.length) return groups;
  const rest = groups.map((g) => ({ title: g.title, items: g.items.filter((i) => !picked.includes(i.id)) })).filter((g) => g.items.length);
  return [{ title: "Suggested by Claude", items: first }, ...rest];
}

/** Whether the assistant has gone quiet: never seen, or not for two minutes. */
function offline(seenAt: string | null, now: number): boolean {
  const seen = seenAt ? Date.parse(seenAt) : Number.NaN;
  return Number.isNaN(seen) || now - seen > OFFLINE_MS;
}

/**
 * What a waiting suggestion says while the person waits. `asking` is the dialog's own state from the click until the
 * request is stored (Task 2, 18 Nov 2026), so something shows at once; queued and working are the stored request's.
 */
export function suggestStatus(state: string, seenAt: string | null, now: number = Date.now()): string {
  if (state === "asking") return "Asking Claude...";
  if (state !== "queued" && state !== "working") return "";
  if (offline(seenAt, now)) return "The assistant is offline, so the suggestion waits until it is back";
  return "Claude is reading the call and your past work, about half a minute";
}

/**
 * Whether a suggestion is on its way from an assistant that is running (Task 2, 18 Nov 2026), so the dialog holds Start
 * back until it lands: on 9 Nov the draft was started 15 seconds before its suggestion came. A request parked while the
 * assistant is offline holds nothing back, so a draft can still start without it.
 */
export function suggestionInFlight(state: string, seenAt: string | null, now: number = Date.now()): boolean {
  if (state === "asking") return true;
  return (state === "queued" || state === "working") && !offline(seenAt, now);
}
