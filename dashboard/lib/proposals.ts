// The Proposals section (P1 to P5, PRO-575): which view a pursued, drafting or submitted call belongs
// to, why a call cannot be drafted, the workspace's step names, days waiting, the result expected by
// date, and the five view cards. No imports, so `node --test` can load it directly.

export type ProposalView = "to-draft" | "drafting" | "submitted" | "results";

/** A call with its pursuit, if it has one, and the state of the pursuit's current step. */
export type ProposalCall = {
  fit_score?: number | null;   // To draft's Fit (PV3)
  fit_band?: string | null;
  fit_why?: string | null;
  id: string;
  portal: string;
  title: string | null;
  url: string | null;
  type: string | null;
  department: string | null;
  naics_code: string | null;
  set_aside: string | null;
  due_date: string | null;
  days_left: number | null;
  default_result_by: string | null;
  extra: string | null;
  listing: string | null;   // Call, Umbrella or Announcement (migration 015); null counts as a call
  ai_verdict: string | null;
  ai_reasoning: string | null;
  human_status: string | null;
  human_by: string | null;
  human_at: string | null;
  pursuit_id: number | null;
  owner: string | null;
  pursuit_state: string | null;
  current_step: string | null;
  step_state: string | null;
  step_phase?: string | null;         // the running step's phase, its place and its count (PRO-927, migration 024)
  step_phase_index?: number | null;
  step_phase_count?: number | null;
  drive_folder_id: string | null;
  submitted_at: string | null;
  submitted_by: string | null;
  confirmation_number: string | null;
  result_expected_by: string | null;
  result_expected_source: string | null;
  result: string | null;
  result_at: string | null;
  debrief: string | null;
  next_time: string | null;
  review_stage: string | null;   // the draft's review stage (RS1, migration 023), or null
  blocker: string | null;
  pursuit_created_at: string | null;   // when the draft started: Results' submission rate counts from it (OC1)
  submission_id: string | null;        // the Register row a filed draft became, so Results counts it once (OC2)
};

/** Days ahead that make a pursued or drafting call Closing in 14 days. */
export const CLOSING_DAYS = 14;

function extraFlags(extra: string | null): Record<string, unknown> {
  if (!extra) return {};
  try {
    const data: unknown = JSON.parse(extra);
    return data && typeof data === "object" && !Array.isArray(data) ? (data as Record<string, unknown>) : {};
  } catch {
    return {};
  }
}

/** Whether a portal flagged the call closed: a key ending in "_closed" set to true in calls.extra (CLOSED_PATTERN). */
function flaggedClosed(extra: string | null): boolean {
  return Object.entries(extraFlags(extra)).some(([key, value]) => key.endsWith("_closed") && value === true);
}

/**
 * Why a pursued call cannot be drafted, or null when it can (P2). An umbrella's calls are drafted one by one, and an
 * announcement has nothing to submit yet (PRO-922); a call with no kind yet counts as a call. A call is closed when its
 * portal flagged it or its deadline has passed, as the lists count it (PRO-923).
 */
export function draftBlock(row: Pick<ProposalCall, "extra"> & { listing?: string | null; days_left?: number | null }):
  "an umbrella" | "an announcement" | "closed" | "needs the solicitation first" | null {
  if (row.listing === "Umbrella") return "an umbrella";
  if (row.listing === "Announcement") return "an announcement";
  if ((row.days_left != null && row.days_left < 0) || flaggedClosed(row.extra)) return "closed";
  if (extraFlags(row.extra).nstxl_members_only === true) return "needs the solicitation first";
  return null;
}

const byDue = (a: ProposalCall, b: ProposalCall) => (a.days_left ?? Number.MAX_SAFE_INTEGER) - (b.days_left ?? Number.MAX_SAFE_INTEGER);

function submittedAt(row: ProposalCall): string {
  return row.submitted_at ?? row.human_at ?? "";
}

/**
 * The views each call belongs to: To draft (pursued, no pursuit, deadline not passed), Drafting (a
 * pursuit being worked), Closing in 14 days (either of those closing within 14 days), Submitted and
 * waiting (submitted, no result yet) and Results (a result recorded here). Each in its view's order.
 */
export function sortIntoViews(rows: ProposalCall[]): Record<ProposalView, ProposalCall[]> {
  // To draft and Closing hold open calls only: not past the deadline and not flagged closed by the portal (PRO-923).
  const toDraft = rows.filter((r) => r.human_status === "pursue" && r.pursuit_id === null && (r.days_left === null || r.days_left >= 0)
    && !flaggedClosed(r.extra)).sort(byDue);
  const drafting = rows.filter((r) => r.pursuit_state === "working").sort(byDue);
  const submitted = rows
    .filter((r) => (r.human_status === "submitted" || r.pursuit_state === "submitted") && !r.result)
    .sort((a, b) => submittedAt(a).localeCompare(submittedAt(b)));
  const results = rows.filter((r) => Boolean(r.result)).sort((a, b) => (b.result_at ?? "").localeCompare(a.result_at ?? ""));
  return { "to-draft": toDraft, drafting, submitted, results };
}

const STEP_NAMES: Record<string, string> = {
  discovery: "Step 1, Discovery",
  summary: "Step 2, Opportunity summary",
  alignment: "Step 3, Alignment",
  requirements: "Step 4, Requirements and checklist",
  go_no_go: "Go or no-go gate",
  outline: "Step 5, Outline",
  draft: "Step 6, First draft",
  compliance: "Step 7, Compliance check",
  reviews: "Step 8, Reviews",
  final: "Step 9, Final checks",
  submit: "Submission packet",
};

/** A workspace step as the step list numbers it (PW3). */
export function stepLabel(step: string | null): string {
  return (step && STEP_NAMES[step]) || step || "";
}

/** A step's state in words (PW2, P3). */
export function stepStateWords(state: string | null): string {
  switch (state) {
    case "queued":
      return "waiting";
    case "ready":
      return "ready for the owner";
    case "blocked":
      return "budget reached";
    case "approved":
      return "done";
    default:
      return state ?? "";
  }
}

/** Whole days since the call was submitted. */
export function waitingDays(row: ProposalCall, now: Date): number {
  const at = submittedAt(row);
  if (!at) return 0;
  return Math.max(0, Math.floor((now.getTime() - new Date(at).getTime()) / (24 * 3600 * 1000)));
}

/**
 * When the result is expected (P4): the date Discovery found in the call, with where; else 90 days
 * after the deadline. Overdue once that date has passed.
 */
export function resultExpected(row: ProposalCall, today: string): { date: string | null; source: string; overdue: boolean } {
  const date = row.result_expected_by ?? row.default_result_by;
  const source = row.result_expected_source ?? (date ? "default, 90 days after the deadline" : "no deadline to count from");
  return { date, source, overdue: date !== null && date < today };
}

type Card = { key: string; label: string; count: number; description: string; href: string; current: boolean; needsYou: boolean };

const PATHS: Record<ProposalView, [string, string | null]> = {
  "to-draft": ["/proposals", null],
  drafting: ["/proposals", "drafting"],
  submitted: ["/proposals/submitted", null],
  results: ["/proposals/results", null],
};

function href(view: ProposalView, params: Record<string, string | readonly string[]>): string {
  const [path, name] = PATHS[view];
  const query = new URLSearchParams();
  if (name) query.append("view", name);
  for (const key of ["portal", "tag", "state"]) {
    const value = params[key];
    for (const item of typeof value === "string" ? [value] : (value ?? [])) if (item) query.append(key, item);
  }
  const text = query.toString();
  return text ? `${path}?${text}` : path;
}

/** Proposals' four cards (P1, sitewide v2 PV1): To draft carries the accent, as does Submitted and waiting while a result
 *  is overdue. Drafting counts the drafts waiting on the viewer; Results counts won, lost and no answer. Each keeps the
 *  bar's portal, tag and open or closed filters. */
export function proposalCards(input: {
  current: ProposalView;
  params: Record<string, string | readonly string[]>;
  counts: Record<ProposalView, number>;
  yourTurn: number;
  longestWait: number;
  overdue: number;
  results: { won: number; lost: number; noAnswer: number };
}): Card[] {
  const { won, lost, noAnswer } = input.results;
  const lines: Record<ProposalView, string> = {
    "to-draft": "pursued, no draft yet",
    drafting: input.yourTurn ? `${input.yourTurn} waiting on you` : "none waiting on you",
    submitted: input.overdue
      ? `${input.overdue} ${input.overdue === 1 ? "result" : "results"} overdue`
      : input.counts.submitted ? `longest ${input.longestWait} ${input.longestWait === 1 ? "day" : "days"}` : "none waiting",
    results: won + lost + noAnswer ? `${won} won, ${lost} lost, ${noAnswer} no answer` : "no results yet",
  };
  const labels: Record<ProposalView, string> = {
    "to-draft": "To draft",
    drafting: "Drafting",
    submitted: "Submitted and waiting",
    results: "Results",
  };
  return (Object.keys(PATHS) as ProposalView[]).map((view) => ({
    key: view,
    label: labels[view],
    count: input.counts[view],
    description: lines[view],
    href: href(view, input.params),
    current: input.current === view,
    needsYou: view === "to-draft" || (view === "submitted" && input.overdue > 0),
  }));
}

/** Proposals' quick filters (PV2): Closing in 14 days on To draft and Drafting, Your turn on Drafting, Result overdue on
 *  Submitted and waiting. Combinable, kept in the address as repeated ?quick=. */
export type ProposalQuick = "closing" | "your-turn" | "overdue";

export const PROPOSAL_QUICK_LABELS: Record<ProposalQuick, string> = {
  closing: "Closing in 14 days",
  "your-turn": "Your turn",
  overdue: "Result overdue",
};

export const PROPOSAL_QUICK: Record<ProposalView, ProposalQuick[]> = {
  "to-draft": ["closing"],
  drafting: ["closing", "your-turn"],
  submitted: ["overdue"],
  results: [],
};

/** The quick filters in the address that this view offers, in its order, once each. */
export function pickProposalQuick(raw: string | string[] | undefined, view: ProposalView): ProposalQuick[] {
  const asked = (Array.isArray(raw) ? raw : raw === undefined ? [] : [raw]).map((value) => value.trim());
  return PROPOSAL_QUICK[view].filter((quick) => asked.includes(quick));
}

/** Open and due within CLOSING_DAYS: what Closing in 14 days keeps. */
function closingSoon(row: ProposalCall): boolean {
  return row.days_left !== null && row.days_left >= 0 && row.days_left <= CLOSING_DAYS && !flaggedClosed(row.extra);
}

/** A draft whose current step waits on its owner, who is the viewer (one of `names`): WV16's "your turn". */
function yourTurn(row: ProposalCall, names: readonly string[]): boolean {
  return row.step_state === "ready" && row.owner !== null && names.includes(row.owner);
}

/** The rows every quick filter in force keeps, in their order. */
export function withQuick(rows: ProposalCall[], quick: readonly ProposalQuick[], at: { today: string; names: readonly string[] }): ProposalCall[] {
  return rows.filter((row) => quick.every((q) => (q === "closing" ? closingSoon(row) : q === "your-turn" ? yourTurn(row, at.names)
    : resultExpected(row, at.today).overdue)));
}

/** How many of these drafts wait on the viewer: Drafting's card line. */
export function yourTurnCount(rows: ProposalCall[], names: readonly string[]): number {
  return rows.filter((row) => yourTurn(row, names)).length;
}

// ------------------------------------------------------------------------- Start the draft

/** The formats a draft can take; Start the draft picks one from the call's type (P6). */
export const FORMATS = ["White paper", "RFI response", "SBIR or STTR technical volume", "Full proposal", "Pitch deck", "Other"];

/** The format a call's type suggests. */
export function draftFormat(type: string | null): string {
  const t = (type ?? "").toLowerCase();
  if (/\brfi\b|sources sought|request for information/.test(t)) return "RFI response";
  if (/\bsbir\b|\bsttr\b/.test(t)) return "SBIR or STTR technical volume";
  if (t.includes("white paper")) return "White paper";
  if (/solicitation|\brfp\b|\bbaa\b|proposal/.test(t)) return "Full proposal";
  return "White paper";
}

function slug(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
}

/** The draft's folder in the Proposal Library (docs/LIBRARY_CONVENTIONS.md): 02 Submissions/YYYY-MM-DD_portal_short-title/. */
export function folderName(date: string, portal: string, title: string): string {
  const short = slug(title.trim().split(/\s+/).slice(0, 3).join(" ")) || "untitled";
  return `02 Submissions/${date}_${slug(portal)}_${short}/`;
}

/**
 * The notice after Start the draft (Task 2, 18 Nov 2026): what was started and where it shows up, since on 9 Nov it was
 * not clear where to look. Proposals' Drafting view and the workspace follow it; the worker makes its Drive folder.
 */
export function startedNotice(title: string): string {
  return `Started the draft for ${title}. Discovery is queued for the worker. Follow it here under Drafting and in its `
    + "workspace; its files go in its own folder in the Proposal Library's 02 Submissions on Drive.";
}

/** Minutes without a heartbeat after which the worker counts as offline. */
export const WORKER_STALE_MINUTES = 10;

/** Whether drafting can start (P8): not set up until the worker has been seen; offline once it goes quiet. */
export function workerReadiness(worker: { seen_at: string; state: string } | null, now: Date): "ready" | "offline" | "not set up" {
  if (!worker) return "not set up";
  if (worker.state === "stopped") return "offline";
  return now.getTime() - new Date(worker.seen_at).getTime() > WORKER_STALE_MINUTES * 60 * 1000 ? "offline" : "ready";
}

/**
 * Why Start the draft is refused, or null when it may go ahead (P2, P6, P8). An offline worker does not
 * refuse: Discovery waits in the queue until it is back.
 */
export function startRefusal(
  call: { human_status: string | null; extra: string | null; listing?: string | null; days_left?: number | null },
  held: { owner: string; created_at: string } | null,
  readiness: "ready" | "offline" | "not set up",
): string | null {
  if (readiness === "not set up") return "Drafting is not set up yet.";
  if (held) return `This call already has a draft, started by ${held.owner} on ${held.created_at.slice(0, 10)}.`;
  const block = draftBlock(call);
  if (block === "an umbrella") return "This is an umbrella: start the draft on one of its calls.";
  if (block === "an announcement") return "This is an announcement: there is nothing to submit yet.";
  if (call.human_status === "not_relevant") return "This call is marked Not relevant.";
  if (call.human_status !== "pursue") return "Choose Pursue for this call first.";
  if (block === "closed") return "This call is closed.";
  if (block === "needs the solicitation first") {
    return "This call needs its solicitation first: its page is members only, so the worker cannot read it.";
  }
  return null;
}

/**
 * A call's draft badge (DB1, DB2): draft started, step N while it is worked, Go or no-go at the gate,
 * draft finished at the Submit gate, or submitted with its date. Null for a call with no draft.
 */
/** A Drafting row's step line (PRO-927): the step's state in words, and the phase while the worker runs it. */
export function stepLine(r: Pick<ProposalCall, "step_state" | "step_phase" | "step_phase_index" | "step_phase_count">, words: string): string {
  return r.step_state === "working" && r.step_phase && r.step_phase_index && r.step_phase_count
    ? `${words}: ${r.step_phase}, ${r.step_phase_index} of ${r.step_phase_count}`
    : words;
}

export function draftBadge(p: { pursuit_state: string | null; current_step: string | null; step_state: string | null; submitted_at: string | null }):
  { text: string; tone: "grey" } | null {   // draft badges are grey (sitewide v2, SV1)
  if (!p.pursuit_state) return null;
  if (p.pursuit_state === "submitted") return { text: p.submitted_at ? `submitted ${p.submitted_at.slice(0, 10)}` : "submitted", tone: "grey" };
  if (p.pursuit_state === "no_go") return { text: "no-go", tone: "grey" };
  if (p.pursuit_state === "closed") return { text: "draft closed", tone: "grey" };
  if (p.current_step === "submit") return { text: "draft finished", tone: "grey" };
  if (p.current_step === "go_no_go") return { text: "Go or no-go", tone: "grey" };
  if (p.current_step === "discovery" && p.step_state === "queued") return { text: "draft started", tone: "grey" };
  const number = /^Step (\d+)/.exec(stepLabel(p.current_step))?.[1];
  return { text: number ? `step ${number}` : "draft started", tone: "grey" };
}

// ------------------------------------------------------------------- Submitted and waiting (P4, phase 9b)

function overdue(row: ProposalCall, today: string): boolean {
  return resultExpected(row, today).overdue;
}

/** Overdue results first, the oldest expected date first; the rest keep their order (P4). */
export function overdueFirst(rows: ProposalCall[], today: string): ProposalCall[] {
  const late = rows.filter((r) => overdue(r, today))
    .sort((a, b) => (resultExpected(a, today).date ?? "").localeCompare(resultExpected(b, today).date ?? ""));
  return [...late, ...rows.filter((r) => !overdue(r, today))];
}

/** How many submitted calls are past their result expected by date; these count where the team looks (P4). */
export function overdueCount(rows: ProposalCall[], today: string): number {
  return rows.filter((r) => overdue(r, today)).length;
}

/** No news yet moves the result expected by date on by some days (P4). */
export function pushDate(date: string, days: number): string {
  const [year, month, day] = date.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10);
}

export const RESULTS: { value: string; label: string }[] = [
  { value: "won", label: "Won" },
  { value: "lost", label: "Lost" },
  { value: "withdrawn", label: "Withdrawn" },
  { value: "cancelled_by_agency", label: "Cancelled by the agency" },
];

/** A recorded result in words. */
export function resultWord(result: string): string {
  return result === "cancelled_by_agency" ? "cancelled by the agency" : result;
}

/** The Proposals views that sit beside the draft pages (app/proposals/submitted and results), so are no call. */
const PROPOSAL_VIEWS = new Set(["submitted", "results"]);

/**
 * The call a draft page's address names (/proposals/<call id>), or null for any other address (9 Nov 2026). The proxy
 * uses it to answer 404 for a call the ledger does not hold.
 */
export function draftPageCallId(path: string): string | null {
  const match = /^\/proposals\/([^/]+)\/?$/.exec(path);
  if (!match || PROPOSAL_VIEWS.has(match[1])) return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return null;
  }
}
