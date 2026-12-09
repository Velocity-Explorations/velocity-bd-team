// The ledger's allowed column values (see docs/LEDGER_SCHEMA.md). No imports.

export const VERDICTS = ["yes", "maybe", "no"] as const;
export const HUMAN_STATUSES = ["pursue", "not_relevant", "submitted", "dismissed"] as const;
export const FILTER_RESULTS = ["pending", "kept", "rejected"] as const;

export type Decision = (typeof HUMAN_STATUSES)[number];

/**
 * What a person can say about a call: the call's four decisions, and Unsure (David, 16 Nov 2026, migration 020), which
 * holds the call for the team. Unsure is a vote in `decisions` only; the call's own decision (human_status) never
 * takes it, so the call waits under Calls' Unsure view until someone decides it.
 */
export const VOTES = [...HUMAN_STATUSES, "unsure"] as const;
export type Vote = (typeof VOTES)[number];

/** The Decide menu, in button order. */
export const DECISIONS: { value: Vote; label: string }[] = [
  { value: "pursue", label: "Pursue" },
  { value: "not_relevant", label: "Not relevant" },
  { value: "unsure", label: "Unsure" },
  { value: "submitted", label: "Submitted" },
  { value: "dismissed", label: "Dismiss" },
];

export const STATUS_LABELS: Record<Vote, string> = {
  pursue: "Pursue",
  not_relevant: "Not relevant",
  unsure: "Unsure",
  submitted: "Submitted",
  dismissed: "Dismissed",
};

export function isDecision(value: unknown): value is Decision {
  return typeof value === "string" && (HUMAN_STATUSES as readonly string[]).includes(value);
}

export function isVote(value: unknown): value is Vote {
  return typeof value === "string" && (VOTES as readonly string[]).includes(value);
}

/**
 * What Unsure does, given the person's own latest vote (`mine`) and whether the call's decision is theirs (`own`).
 * "clear" takes their decision off the call, which then waits for the team again; "add" records their Unsure beside
 * whatever the call has; "note" only appends the note to an Unsure they already gave.
 */
export function unsurePlan(input: { mine: string | null; note: string; own: boolean }): "clear" | "add" | "note" | "noop" {
  if (input.mine === "unsure") return input.note.trim() ? "note" : "noop";
  return input.own ? "clear" : "add";
}

export type DecisionPlan = "decide" | "add" | "note" | "noop";

/**
 * What saving a decision does, given the call's decision (`current`), the person's own latest
 * decision on the call (`mine`, null if they have not decided it) and whether the call's
 * decision must stay as it is (`keepCallDecision`: the review queue while everyone decides
 * every call). "decide" sets the call's decision and records the person's; "add" records the
 * person's beside the call's, which stays; "note" only appends the note.
 */
export function planDecision(
  current: Decision | null,
  chosen: Decision,
  note: string,
  mine: string | null,
  keepCallDecision = false,
): DecisionPlan {
  if (current === null || (chosen !== current && !keepCallDecision)) return "decide";
  if (chosen !== mine) return "add";
  return note.trim() ? "note" : "noop";
}

/**
 * Whether a decision only adds the person's vote, leaving the call's decision as it is: one made from the review queue
 * while everyone decides every call, once the call has a decision, unless that decision is the person's own. Changing
 * your own mind changes the call (David, 16 Nov 2026: Pursue then Not relevant on Home's Top 10 left E-ICAM, JVCC and
 * ERIS at Pursue, so they sat in Proposals' To draft). `aliases` are the names the person's decisions are under.
 */
export function keepsCallDecision(keepFlag: boolean, history: boolean, decidedBy: string | null, aliases: string[]): boolean {
  return keepFlag && history && !(decidedBy !== null && aliases.includes(decidedBy));
}

/**
 * Whether choosing a vote again only repeats what is saved (Task 1, 18 Nov 2026): the person's latest vote is already
 * `chosen`, no note comes with it, and the call has not moved away underneath (its decision is `chosen`, or the person's
 * vote sits beside someone else's decision, `keep`, while that decision stands). Unsure never becomes the call's
 * decision, so repeating it changes nothing whatever the call holds. A double click, or a second click before the page came back, lands here and is told
 * it is already saved; a call someone else changed since the page showed it is still refused, so the person sees that.
 */
export function alreadySaved(input: { chosen: Vote; mine: string | null; current: Decision | null; keep: boolean; note: string }): boolean {
  if (input.note.trim() || input.mine !== input.chosen) return false;
  return input.chosen === "unsure" || input.current === input.chosen || (input.keep && input.current !== null);
}

export type QueueMode = "each" | "shared";

/**
 * DASHBOARD_QUEUE. "each" (the default, for the training phase): a call stays in each person's
 * review queue until they decide it. "shared": the first decision takes it off everyone's.
 */
export function pickQueueMode(raw: string | undefined): QueueMode {
  return raw?.trim().toLowerCase() === "shared" ? "shared" : "each";
}

/** A search-param value if it is one of `allowed`, else "". */
export function pickAllowed<T extends string>(raw: string | string[] | undefined, allowed: readonly T[]): T | "" {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value !== undefined && (allowed as readonly string[]).includes(value) ? (value as T) : "";
}

/** A status word's color (sitewide v2, SV1): grey by default; white for a decision that moves a call on; green only
 *  for a win; red only for a failure. A tone names a color, not a meaning. */
export type WordTone = "ink-strong" | "ink" | "ink-2" | "ink-3" | "ink-4" | "approve" | "caution" | "conflict" | "accent";

const WORD_TONES: Record<string, WordTone> = {
  pursue: "ink-strong", submitted: "ink-strong",                       // decisions (All calls): white 600
  not_relevant: "ink-2", dismissed: "ink-2", unsure: "ink-2",
  completed: "ink-3", running: "ink-2", skipped_timeout: "conflict", error: "conflict",   // scans
  kept: "ink-2", pending: "ink-3", rejected: "ink-4",                  // the filter's result
  won: "approve", lost: "ink-2", shortlisted: "ink", no_award: "ink-3", withdrawn: "ink-3", cancelled_by_agency: "ink-3",
  proposed: "ink", approved: "ink", applying: "ink-2", applied: "ink", failed: "conflict",   // agent update requests
};

/** The color of a status word; nothing at all is the faintest grey. */
export function wordTone(value: string | null | undefined): WordTone {
  if (!value) return "ink-4";
  return WORD_TONES[value] ?? "ink-2";
}
