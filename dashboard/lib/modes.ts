// How far a draft runs before it stops for its owner (PRO-969, David, 10 Dec 2026), as ledger/queries.py's needs_owner
// says it. No imports, so `node --test` can load it directly.

export type Mode = "manual" | "semi_auto" | "auto";

export const MODES: { value: Mode; label: string; stops: string }[] = [
  { value: "manual", label: "Manual", stops: "Stops after every step for the owner to review" },
  { value: "semi_auto", label: "Semi-Auto", stops: "Stops after each color team review, at Go or no-go and once the submission packet is ready" },
  { value: "auto", label: "Auto", stops: "Runs on until the submission packet is ready, and stops sooner only if the work says not to bid. It never submits" },
];

/** The steps Semi-Auto stops at: those that end with a color team's review, then the two gates. */
const SEMI_AUTO_STOPS = ["alignment", "outline", "reviews", "final", "go_no_go", "submit"];

/** A mode as a form or a stored suggestion gives it, the names from before the modes included; null for anything else. */
export function toMode(value: unknown): Mode | null {
  if (value === "every_step") return "manual";
  if (value === "key_gates") return "semi_auto";
  return MODES.find((m) => m.value === value)?.value ?? null;
}

/** The draft's mode. One started before migration 025 has none, and keeps what its approval setting meant. */
export function draftMode(pursuit: { mode?: string | null; approval_mode?: string | null }): Mode {
  return toMode(pursuit.mode) ?? toMode(pursuit.approval_mode) ?? "manual";
}

export function modeLabel(mode: Mode): string {
  return MODES.find((m) => m.value === mode)?.label ?? mode;
}

export function modeStops(mode: Mode): string {
  return MODES.find((m) => m.value === mode)?.stops ?? "";
}

/** Whether a step waits for the owner in this mode, from what it saved; otherwise the worker goes on by itself. */
export function needsOwner(step: { step: string; content?: string | null }, mode: Mode): boolean {
  if (mode === "manual" || step.step === "submit") return true;
  if (mode === "semi_auto") return SEMI_AUTO_STOPS.includes(step.step);
  if (step.step !== "go_no_go" && step.step !== "reviews") return false;
  let content: Record<string, unknown> = {};
  try {
    const found: unknown = JSON.parse(step.content || "{}");
    if (found && typeof found === "object" && !Array.isArray(found)) content = found as Record<string, unknown>;
  } catch {
    // Nobody could read it, so a brief waits for the owner below.
  }
  if (step.step === "go_no_go") return content.recommendation !== "go" && content.recommendation !== "go_with_conditions";
  return (content.gold_team as { recommendation?: unknown } | null | undefined)?.recommendation === "no_bid";
}

/** The modes that would go on from a step waiting for its owner: switching to one approves it. */
export function goesOnIn(step: { step: string; content?: string | null }): Mode[] {
  return MODES.map((m) => m.value).filter((mode) => !needsOwner(step, mode));
}

/** Whether a decision was the worker's own, in Semi-Auto or Auto, or with key gates only before 10 Dec 2026. */
export function decidedByWorker(who: string | null | undefined): boolean {
  return Boolean(who?.startsWith("worker ("));
}
