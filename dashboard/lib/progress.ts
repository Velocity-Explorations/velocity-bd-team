// A workspace step's live status (PRO-927, David, 7 Dec 2026): a queued step's place in line and likely start, a
// running step's phase, share done, time so far and usual time, and the words the workspace shows. The worker records
// the phases (migration 024); the usual times come from finished attempts. No imports, so `node --test` can load it.

/** A step of the draft as the live view reads it. The phase columns are null before migration 024 or the worker. */
export type LiveStep = {
  id: number;
  step: string;
  state: string;
  queued_at: string;
  started_at: string | null;
  phase: string | null;
  phase_index: number | null;
  phase_count: number | null;
  phase_at: string | null;
  spent_usd: number | null;
  phases?: string | null;   // the finished phases, JSON: label, seconds, cost (layout v2, WV13)
};

/** A step waiting for the worker or being worked, in any draft being worked. */
export type QueueItem = { id: number; step: string; state: string; started_at: string | null };

/** Usual seconds per step and per phase label. */
export type Typical = { steps: Record<string, number>; phases: Record<string, number> };

/** Seconds each step usually takes until there is history: the ledger's medians on 7 Dec 2026, rounded up. */
export const DEFAULT_STEP_SECONDS: Record<string, number> = {
  discovery: 90, summary: 40, alignment: 75, requirements: 215, go_no_go: 65, outline: 290, draft: 210,
  compliance: 295, reviews: 740, final: 600, submit: 60,
};

/** The worker's own phases, which are not model calls and so have no history. */
const DEFAULT_PHASE_SECONDS: Record<string, number> = { "Reading the record": 10, "Saving to Drive": 20 };

/** The worker looks for work every 20 seconds. */
const POLL_SECONDS = 20;

/** The most the bar shows before the step is saved. */
const HELD = 95;

function seconds(from: string | null | undefined, to: Date | string): number | null {
  if (!from) return null;
  const start = new Date(from).getTime();
  const end = typeof to === "string" ? new Date(to).getTime() : to.getTime();
  return Number.isNaN(start) || Number.isNaN(end) ? null : Math.max(0, Math.round((end - start) / 1000));
}

export function median(values: number[]): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

/** The usual times: the median of finished attempts per step and of finished model calls per label, else defaults. */
export function typicalTimes(finished: { step: string; started_at: string; finished_at: string; phases: string | null }[]): Typical {
  const bySteps = new Map<string, number[]>();
  const byPhases = new Map<string, number[]>();
  for (const row of finished) {
    const took = seconds(row.started_at, row.finished_at);
    if (took !== null) bySteps.set(row.step, [...(bySteps.get(row.step) ?? []), took]);
    let phases: unknown = [];
    try {
      phases = JSON.parse(row.phases ?? "[]");
    } catch {
      phases = [];
    }
    for (const p of Array.isArray(phases) ? phases : []) {
      if (p && typeof p === "object" && typeof p.label === "string" && typeof p.seconds === "number") {
        byPhases.set(p.label, [...(byPhases.get(p.label) ?? []), p.seconds]);
      }
    }
  }
  const steps: Record<string, number> = { ...DEFAULT_STEP_SECONDS };
  for (const [step, values] of bySteps) steps[step] = median(values) ?? steps[step];
  const phases: Record<string, number> = { ...DEFAULT_PHASE_SECONDS };
  for (const [label, values] of byPhases) phases[label] = median(values) ?? 0;
  return { steps, phases };
}

/** A queued step's place: the queued steps ahead of it by id, as the worker takes them, and the step it is on now. */
export function placeInLine(queue: QueueItem[], stepId: number): { place: number; ahead: QueueItem[]; running: QueueItem | null } {
  const ahead = queue.filter((q) => q.state === "queued" && q.id < stepId);
  return { place: ahead.length + 1, ahead, running: queue.find((q) => q.state === "working") ?? null };
}

/** Seconds until a queued step likely starts: what is left of the running step (half a minute at least once it runs
 *  past its usual time), the usual time of each step ahead, and the worker's next look for work. */
export function startsIn(now: Date, running: QueueItem | null, ahead: QueueItem[], typical: Typical): number {
  const usual = (step: string) => typical.steps[step] ?? 120;
  const left = running ? Math.max(30, usual(running.step) - (seconds(running.started_at, now) ?? 0)) : 0;
  return left + ahead.reduce((sum, q) => sum + usual(q.step), 0) + POLL_SECONDS;
}

/** A running step's share done: its finished phases plus the current phase's share by its usual time, held below 100
 *  until the step is saved; by time alone when no phase is recorded. */
export function stepProgress(now: Date, s: LiveStep, typical: Typical): { percent: number; elapsed: number; usual: number | null } {
  const elapsed = seconds(s.started_at, now) ?? 0;
  const usual = typical.steps[s.step] ?? null;
  let share: number;
  if (s.phase && s.phase_index && s.phase_count) {
    const phaseUsual = typical.phases[s.phase] ?? (usual ? usual / s.phase_count : 60);
    const within = Math.min(1, (seconds(s.phase_at, now) ?? 0) / Math.max(1, phaseUsual));
    share = (s.phase_index - 1 + within) / s.phase_count;
  } else {
    share = usual ? elapsed / usual : 0;
  }
  return { percent: Math.max(1, Math.min(HELD, Math.round(share * 100))), elapsed, usual };
}

export function ordinal(n: number): string {
  const tens = n % 100;
  const suffix = tens >= 11 && tens <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix}`;
}

/** Seconds in words: "45 s", "2 min 10 s"; rough, or from 10 minutes, to the minute. */
export function duration(total: number, rough = false): string {
  const s = Math.max(0, Math.round(total));
  if (s < 60) return `${s} s`;
  if (rough || s >= 600) return `${Math.round(s / 60)} min`;
  const minutes = Math.floor(s / 60);
  const rest = s % 60;
  return rest ? `${minutes} min ${rest} s` : `${minutes} min`;
}

/** What the page adds while the submission packet is prepared, so nobody reads it as a proposal going out (PRO-977). */
export function nothingSent(step: string): string {
  return step === "submit" ? " Nothing is sent: the owner submits on the portal." : "";
}

/** "Queued, 2nd in line, after the step the worker is on now. Likely starts about 12:41 PM (in 8 min)." */
export function queuedLine(place: number, running: boolean, startsInSeconds: number, clock: string): string {
  const where = place === 1 && !running ? "next for the worker" : `${ordinal(place)} in line${running ? ", after the step the worker is on now" : ""}`;
  return `Queued, ${where}. Likely starts about ${clock} (in ${duration(startsInSeconds, true)}).`;
}

/** "Working: building outline, phase 2 of 4. 2 min so far, usually about 5 min. $0.21 spent so far." */
export function workingLine(s: LiveStep, p: { elapsed: number; usual: number | null }): string {
  const phase = s.phase && s.phase_index && s.phase_count ? `: ${s.phase}, phase ${s.phase_index} of ${s.phase_count}` : "";
  const usual = p.usual ? `, usually about ${duration(p.usual, true)}` : "";
  const spent = s.spent_usd !== null && s.spent_usd !== undefined ? ` $${s.spent_usd.toFixed(2)} spent so far.` : "";
  return `Working${phase}. ${duration(p.elapsed)} so far${usual}.${spent}`;
}

function capital(text: string): string {
  return text ? text[0].toUpperCase() + text.slice(1) : text;
}

/** A running step's line in the step list (layout v2, WV9): "Phase 2 of 4, 50%. Building outline, 2 min so far". */
export function rowLine(s: LiveStep, p: { percent: number; elapsed: number }): string {
  const phase = s.phase && s.phase_index && s.phase_count ? `Phase ${s.phase_index} of ${s.phase_count}, ${p.percent}%. ${capital(s.phase)}, ` : `${p.percent}%. `;
  return `${phase}${duration(p.elapsed)} so far`;
}

/** The compact line on a done step's card while another step works (WV14): "Outline: building outline, phase 2 of 4, 50%". */
export function compactLine(name: string, s: LiveStep, percent: number): string {
  const phase = s.phase && s.phase_index && s.phase_count ? `${s.phase}, phase ${s.phase_index} of ${s.phase_count}, ` : "";
  return `${name}: ${phase}${percent}%`;
}

/** What Claude is doing (WV13, assumption A2): the phases already finished with their seconds, the one running with its
 *  usual time, and how many are still to come; their names are not recorded until they run. */
export function phaseList(s: LiveStep, typical: Typical): {
  done: { label: string; seconds: number }[];
  current: { label: string; usual: number | null } | null;
  more: number;
} {
  let found: unknown = [];
  try {
    found = JSON.parse(s.phases ?? "[]");
  } catch {
    found = [];
  }
  const done = (Array.isArray(found) ? found : [])
    .filter((p): p is { label: string; seconds: number } => Boolean(p) && typeof p === "object" && typeof p.label === "string" && typeof p.seconds === "number")
    .map((p) => ({ label: capital(p.label), seconds: p.seconds }));
  const current = s.phase ? { label: capital(s.phase), usual: typical.phases[s.phase] ?? null } : null;
  const more = s.phase_index && s.phase_count ? Math.max(0, s.phase_count - s.phase_index) : 0;
  return { done, current, more };
}

/** The draft's step the live view follows: its newest attempt waiting for the worker or being worked, if any. */
export function liveStepOf(steps: LiveStep[]): LiveStep | null {
  const live = steps.filter((s) => s.state === "queued" || s.state === "working");
  return live.length ? live.reduce((a, b) => (b.id > a.id ? b : a)) : null;
}

/** A step's finished phases as the live view is sent them every few seconds: the list of the call's files that one of them
 *  carries (PRO-959) is cut to a mark that it is there. */
export function livePhases(phases: string | null | undefined): string | null {
  if (!phases?.includes('"call_files"')) return phases ?? null;
  try {
    const found: unknown = JSON.parse(phases);
    return JSON.stringify((Array.isArray(found) ? found : []).map((p) => (p && typeof p === "object" && "call_files" in p ? { ...p, call_files: true } : p)));
  } catch {
    return null;
  }
}

/** The steps' states, and whether each has read the call's files, as one string: when it changes, the page is reloaded to show
 *  what landed. */
export function stateSignature(steps: { id: number; state: string; phases?: string | null }[]): string {
  return steps.map((s) => `${s.id}:${s.state}${s.phases?.includes('"call_files"') ? "+files" : ""}`).join(",");
}
