// The proposal workspace (PW1 to PW25, PRO-580): the steps in order with their stages and numbers, each
// step's state in words, what each step is for, which step is open, and who may do what. No imports, so
// `node --test` can load it directly.

export type StageName = "qualify" | "plan" | "draft" | "review" | "finalize" | "submit";

/** One attempt at a step, as pursuit_steps holds it. */
export type StepRow = {
  id: number;
  pursuit_id: number;
  step: string;
  attempt: number;
  state: string;
  requested_by: string;
  request_note: string | null;
  summary: string | null;
  files: string | null;
  content: string | null;
  task_states: string | null;
  error: string | null;
  cost_usd: number;
  decision: string | null;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
  updated_at: string;
};

export const STAGES: { name: StageName; label: string; doing: string }[] = [
  { name: "qualify", label: "Qualify", doing: "Qualifying" },
  { name: "plan", label: "Plan", doing: "Planning" },
  { name: "draft", label: "Draft", doing: "Drafting" },
  { name: "review", label: "Review", doing: "Reviewing" },
  { name: "finalize", label: "Finalize", doing: "Finalizing" },
  { name: "submit", label: "Submit", doing: "Not submitted yet" },   // nothing here reaches a portal (PRO-977)
];

/** The steps in order (PW3): nine numbered steps and two gates, each with what it is for (PW4). */
export const STEPS: { name: string; label: string; number: number | null; stage: StageName; purpose: string }[] = [
  { name: "discovery", label: "Discovery", number: 1, stage: "qualify",
    purpose: "The Writer reads the call's saved page, the files in the draft's Drive folder, our past work and the team's record, and lists the pages and files still to fetch. It cannot open the portal; the worker fetches the files SAM.gov, NSTXL, DOE SBIR and Space Florida post." },
  { name: "summary", label: "Opportunity summary", number: 2, stage: "qualify",
    purpose: "A two-minute read so you can decide whether the call is worth an alignment check." },
  { name: "alignment", label: "Alignment", number: 3, stage: "qualify",
    purpose: "How well the call fits Velocity, and the angle the Writer proposes, so the requirements step reads the call the way you mean to answer it." },
  { name: "requirements", label: "Requirements and checklist", number: 4, stage: "qualify",
    purpose: "Everything the submission must contain and every rule it must meet, so nothing is found missing at the end." },
  { name: "go_no_go", label: "Go or no-go", number: null, stage: "qualify",
    purpose: "Steps 1 to 4 are approved. Decide whether Velocity writes this proposal." },
  { name: "outline", label: "Outline", number: 5, stage: "plan",
    purpose: "The sections, the criterion each answers, its share of the page limit, and the past work it draws on. The draft cites only what is listed." },
  { name: "draft", label: "First draft", number: 6, stage: "draft",
    purpose: "The full proposal, written section by section from the approved outline and the evidence list." },
  { name: "compliance", label: "Compliance check", number: 7, stage: "draft",
    purpose: "A mechanical check of the draft against the call's own words: keywords, functions, thresholds, phase scope and references." },
  { name: "reviews", label: "Reviews", number: 8, stage: "review",
    purpose: "The AI slop check runs on every new draft on its own. Then three reviewers read the draft in turn and suggest changes; you accept, reject or edit each, and Final checks puts the ones you keep into the next draft. What the Red and the Gold team find goes back to the Writer when you ask for changes, and by itself in Auto, up to three times." },
  { name: "final", label: "Final checks", number: 9, stage: "finalize",
    purpose: "The last checks before submitting: formatting, placeholders, the AI slop check and the checklist." },
  { name: "submit", label: "Submission packet", number: null, stage: "submit",
    purpose: "The worker runs the last checks and writes the packet: which file goes in which portal slot, and the portal's steps. It sends nothing. The owner submits on the portal, then records it here with Mark submitted." },
];

/** The steps whose card offers Stop here, no-go (PW4); the gate has its own No-go (PW10). */
export const NO_GO_STEPS = ["discovery", "summary", "alignment", "requirements"];

export function stepInfo(name: string): (typeof STEPS)[number] | undefined {
  return STEPS.find((s) => s.name === name);
}

/** The card's band: "Step 3 of 9 · Alignment", or "Gate · Go or no-go". */
export function stepTitle(name: string): string {
  const info = stepInfo(name);
  if (!info) return name;
  return info.number === null ? `Gate · ${info.label}` : `Step ${info.number} of 9 · ${info.label}`;
}

/** The newest attempt at each step. */
export function latestSteps(rows: StepRow[]): Map<string, StepRow> {
  const latest = new Map<string, StepRow>();
  for (const r of rows) {
    const seen = latest.get(r.step);
    if (!seen || r.id > seen.id) latest.set(r.step, r);
  }
  return latest;
}

function order(step: string): number {
  return STEPS.findIndex((s) => s.name === step);
}

/** Whether a step lies after the draft's current one. A draft sent back (PRO-976) has steps ahead of it that ran before and
 *  run again. */
export function isAhead(step: string, current: string): boolean {
  return order(step) > order(current);
}

/** The newest attempt at each step the draft stands at or has passed. After a draft goes back, its later steps stay
 *  readable, but the progress counts them as still to come. */
export function reachedSteps(latest: Map<string, StepRow>, current: string): Map<string, StepRow> {
  return new Map([...latest].filter(([step]) => !isAhead(step, current)));
}

/** The steps a draft can be sent back to (PRO-976): those it has passed, while a step waits. Empty while the worker has one,
 *  and once the draft is no longer worked. */
export function sendBackSteps(latest: Map<string, StepRow>, pursuit: { state: string; current_step: string }): (typeof STEPS)[number][] {
  const waiting = latest.get(pursuit.current_step);
  if (pursuit.state !== "working" || !waiting || waiting.decision !== null || !["ready", "failed", "blocked"].includes(waiting.state)) return [];
  return STEPS.slice(0, order(pursuit.current_step)).filter((s) => latest.get(s.name)?.state === "approved");
}

/** What runs again when a draft goes back to a step: the steps from there on that it has reached, and what they cost last. */
export function runsAgain(latest: Map<string, StepRow>, step: string): { labels: string[]; cost: number } {
  const again = STEPS.slice(order(step)).filter((s) => latest.has(s.name));
  return { labels: again.map((s) => s.label), cost: again.reduce((sum, s) => sum + Number(latest.get(s.name)?.cost_usd ?? 0), 0) };
}

/** Who is reading the page: the owner decides; anyone else reads whom the step waits on (PW17, WV19). */
export type Viewer = { viewerIsOwner: boolean; ownerLabel: string };

/** A step's state in words (PW2, PW15, PW19; layout v2, WV16): one small set, always a word as well as a color. A step
 *  waiting on its owner reads "your turn" to the owner and "waiting on {owner}" to anyone else. */
export function stateWord(r: StepRow | undefined, viewer: Viewer): string {
  switch (r?.state) {
    case "queued":
      return "queued";
    case "working":
      return "working";
    case "ready":
      return viewer.viewerIsOwner ? "your turn" : `waiting on ${viewer.ownerLabel}`;
    case "approved":
      return "done";
    case "failed":
      return "failed";
    case "blocked":
      return "budget reached";
    case "stopped":
      return "stopped";
    case "skipped":
      return "skipped";
    default:
      return "not started";
  }
}

export type StateTone = "accent" | "working" | "conflict" | "grey";

/** A state word's color (WV17): grey by default and for done work, a lighter grey while working or queued, yellow only
 *  where the owner must act, red for a failure. Never green or blue for a state. */
export function stateTone(word: string): StateTone {
  switch (word) {
    case "your turn":
    case "budget reached":
      return "accent";
    case "working":
    case "queued":
      return "working";
    case "failed":
      return "conflict";
    default:
      return "grey";
  }
}

/** One part of a stage's bar in the track: its kind and its share of the bar, 0 to 1. A working part also names its step
 *  and that step's full share, so the live view moves it as the step runs. */
export type FillPart = { kind: "done" | "ready" | "working"; share: number; step?: string; full?: number };

/**
 * A stage's bar in the step list's track (WV6): left to right, each done step fills its share in grey, a step waiting
 * on its owner its share in yellow, a working step its share times its percent in the working stripes; a queued step
 * fills nothing. A step's share is one over the numbered steps of its stage; the gates are not steps. Submit is the gate
 * alone and fills when the proposal is submitted.
 */
export function stageFill(stage: StageName, latest: Map<string, StepRow>, opts: { pursuitState: string; percent?: number | null }): FillPart[] {
  if (stage === "submit") return opts.pursuitState === "submitted" ? [{ kind: "done", share: 1 }] : [];
  const steps = STEPS.filter((s) => s.stage === stage && s.number !== null);
  const share = 1 / steps.length;
  const parts: FillPart[] = [];
  for (const s of steps) {
    const state = latest.get(s.name)?.state;
    if (state === "approved" || state === "skipped") parts.push({ kind: "done", share });
    else if (state === "ready") parts.push({ kind: "ready", share });
    else if (state === "working") {
      parts.push({ kind: "working", share: (share * Math.max(0, Math.min(100, opts.percent ?? 0))) / 100, step: s.name, full: share });
    }
  }
  return parts;
}

/** The milestone that dates each stage, its last step's first (assumption A4); Qualify ends before any are set. */
const STAGE_TARGETS: Partial<Record<StageName, string[]>> = {
  plan: ["outline"], draft: ["compliance", "draft"], review: ["reviews"], finalize: ["final"],
};

/** A stage's date in the step list (WV7, assumption A4): a done stage, when its last step or gate was decided; a stage
 *  not done, the target of its last step from the pursuit's milestones; Submit, the call's deadline. Null when unknown. */
export function stageDate(stage: StageName, input: {
  state: "done" | "now" | "next";
  latest: Map<string, StepRow>;
  targets: Record<string, string | null | undefined>;
  due: string | null;
}): { word: "done" | "target" | "due"; date: string } | null {
  if (input.state === "done") {
    const decided = STEPS.filter((s) => s.stage === stage).map((s) => input.latest.get(s.name)?.decided_at).filter((d): d is string => Boolean(d));
    const last = decided.reduce<string | null>((a, b) => (a === null || new Date(b).getTime() > new Date(a).getTime() ? b : a), null);
    return last ? { word: "done", date: last } : null;
  }
  if (stage === "submit") return input.due ? { word: "due", date: input.due } : null;
  const key = (STAGE_TARGETS[stage] ?? []).find((k) => input.targets[k]);
  return key ? { word: "target", date: String(input.targets[key]) } : null;
}

/** "10 Dec", as Home's cards write a day: a bare date as that day, a time in the viewer's zone, and a portal's own
 *  words as they are. */
export function shortDay(value: string | null | undefined, timeZone: string): string {
  const text = (value ?? "").trim();
  if (!text) return "";
  const bare = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  const date = bare ? new Date(Date.UTC(Number(bare[1]), Number(bare[2]) - 1, Number(bare[3]))) : new Date(text);
  if (Number.isNaN(date.getTime()) || !/^\d{4}-\d{2}-\d{2}/.test(text)) return text;
  const format = (zone: string) => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: zone }).format(date);
  try {
    return format(bare ? "UTC" : timeZone);
  } catch {
    return format("UTC");
  }
}

/** The stage strip (PW1): stages before the current step's are done, its own is now, the rest next. */
export function stageStates(currentStep: string, pursuitState: string): Record<StageName, "done" | "now" | "next"> {
  const at = STAGES.findIndex((s) => s.name === stepInfo(currentStep)?.stage);
  const states = {} as Record<StageName, "done" | "now" | "next">;
  STAGES.forEach((s, i) => {
    states[s.name] = pursuitState === "submitted" || i < at ? "done" : i === at ? "now" : "next";
  });
  return states;
}

/** The step to open: the one asked for when the pursuit has reached it, else the current step. */
export function openStep(asked: string | undefined, latest: Map<string, StepRow>, current: string): string {
  return asked && latest.has(asked) ? asked : current;
}

/** The owner decides (PW17); the people working with them add material and tick items (PW24). */
export function permissions(viewer: string | null, owner: string, collaborators: string[]): { decide: boolean; contribute: boolean } {
  const decide = viewer !== null && viewer === owner;
  return { decide, contribute: decide || (viewer !== null && collaborators.includes(viewer)) };
}

/** What a step's card offers its owner, by the step and its state. Nothing while the pursuit is not worked. */
export function actionsFor(r: StepRow | undefined, opts: { pursuitState: string; decide: boolean }) {
  const none = { approve: false, askChanges: false, noGo: false, gate: false, retry: false, raiseCap: false, submit: false };
  if (!r || !opts.decide || opts.pursuitState !== "working") return none;
  if (r.state === "ready") {
    return {
      ...none,
      approve: r.step !== "go_no_go" && r.step !== "submit",
      askChanges: r.step !== "submit",
      noGo: NO_GO_STEPS.includes(r.step),
      gate: r.step === "go_no_go",
      submit: r.step === "submit",   // the Submit gate ends with Mark submitted (PW14)
    };
  }
  if ((r.state === "failed" || r.state === "blocked") && r.decision === null) {
    return r.state === "blocked" ? { ...none, raiseCap: true } : { ...none, retry: true };   // past the cap, only a higher cap helps
  }
  return none;
}

/** A ready step's decisions, in the order its panel and its row in the step list show them (PRO-925). */
export type DecisionChoice = "submit" | "approve" | "go" | "go_with_conditions" | "no_go" | "ask_changes" | "stop_no_go";

/** The decisions actionsFor allows, in their order; Retry and Raise the cap are not decisions and stay on the card. */
export function decisionChoices(acts: ReturnType<typeof actionsFor>): DecisionChoice[] {
  const out: DecisionChoice[] = [];
  if (acts.submit) out.push("submit");
  if (acts.approve) out.push("approve");
  if (acts.gate) out.push("go", "go_with_conditions", "no_go");
  if (acts.askChanges) out.push("ask_changes");
  if (acts.noGo) out.push("stop_no_go");
  return out;
}

/** The header's first fact (layout v2, WV2): "DSIP / SBIR or STTR technical volume", or the portal alone. */
export function factsFormat(portal: string, format: string | null | undefined): string {
  const named = (format ?? "").trim();
  return named ? `${portal} / ${named}` : portal;
}

/** The header's Drive path (WV3, assumption A3): Google Drive, then the folder name's segments split on slashes, the last
 *  being the proposal's own folder. A name with no slash sits straight under Google Drive. The dashboard never asks Drive. */
export function driveFolderPath(name: string | null | undefined): { parents: string[]; folder: string } {
  const parts = (name ?? "").split("/").map((part) => part.trim()).filter(Boolean);
  const folder = parts.pop() ?? "The proposal's folder";
  return { parents: ["Google Drive", ...parts], folder };
}

/** The step list's checklist block (WV10, assumption A6): up to three items still open, late ones first (due before
 *  today in the viewer's zone), then by due date, then the rest in their order. */
export function openChecklistItems<T extends { done: number | boolean; due_date: string | null }>(items: T[], today: string, limit = 3): (T & { late: boolean })[] {
  const rank = (item: { due_date: string | null; late: boolean }) => (item.late ? 0 : item.due_date ? 1 : 2);
  return items
    .filter((item) => !item.done)
    .map((item) => ({ ...item, late: Boolean(item.due_date && item.due_date < today) }))
    .sort((a, b) => rank(a) - rank(b) || (a.due_date ?? "").localeCompare(b.due_date ?? ""))
    .slice(0, limit);
}

/** The card's status tag (layout v2, WV11, WV17): the state's word, capitalized, yellow where the owner must act,
 *  light grey while working or queued, red for a failure, quiet grey for the rest. */
export function statusTag(word: string): { text: string; tone: "accent" | "working" | "done" | "conflict" } {
  const tone = stateTone(word);
  return { text: word ? word[0].toUpperCase() + word.slice(1) : word, tone: tone === "grey" ? "done" : tone };
}

/** The decisions in the card's header (WV12), in decisionChoices' order: the no-gos move into Add material or stop. */
export function headerChoices(acts: ReturnType<typeof actionsFor>): DecisionChoice[] {
  return decisionChoices(acts).filter((choice) => choice !== "no_go" && choice !== "stop_no_go");
}

/** The header's Add material or stop menu (WV12, B4): Add material for anyone working on the draft, then the stop the
 *  step allows its owner, or the gate's No-go. Holding Add material alone, it says so. Null when there is nothing. */
export function materialMenu(acts: ReturnType<typeof actionsFor>, opts: { contribute: boolean; pursuitState: string }):
  { label: string; items: ("material" | "stop_no_go" | "no_go")[] } | null {
  if (!opts.contribute || opts.pursuitState !== "working") return null;
  const stops = decisionChoices(acts).filter((choice): choice is "stop_no_go" | "no_go" => choice === "no_go" || choice === "stop_no_go");
  return { label: stops.length ? "Add material or stop" : "Add material", items: ["material", ...stops] };
}

/** The owner's moves in the workspace's Add material or stop menu (sitewide v2, PV4; B2, David, 9 Dec 2026): Move to the
 *  next gate, while the color team gates are moved by hand until their agents exist, and Stop the draft (it closes and
 *  counts as started, not finished), both moved off Proposals' Drafting rows. */
export function draftMoves(opts: { owner: boolean; pursuitState: string; nextGate: string | null }): ("next_gate" | "stop_draft")[] {
  if (!opts.owner || opts.pursuitState !== "working") return [];
  return opts.nextGate ? ["next_gate", "stop_draft"] : ["stop_draft"];
}

export function checklistProgress(items: { done: number | boolean }[]): { done: number; total: number } {
  return { done: items.filter((i) => Boolean(i.done)).length, total: items.length };
}

/** A JSON column, or the fallback when it is empty or does not parse. */
export function parseJson<T>(text: string | null | undefined, fallback: T): T {
  if (!text) return fallback;
  try {
    return JSON.parse(text) as T;
  } catch {
    return fallback;
  }
}

export function money(n: number): string {
  return `$${Number(n || 0).toFixed(2)}`;
}

// ------------------------------------------------------------------- each step's own screen (PRO-581)

/** Discovery's eight tasks (PW6), as the opportunity-assessment skill lists them. */
export const DISCOVERY_TASKS: { id: string; label: string; detail: string }[] = [
  { id: "call_page", label: "Read the call's saved page", detail: "The page text the scan saved: still open, the deadline, and the amendments and questions it mentions. Checking the live page is yours." },
  { id: "attachments", label: "Read the call's files", detail: "The solicitation or BAA, the statement of work, templates, forms and amendments in the draft's Drive folder, whole. The worker fetches what SAM.gov, NSTXL, DOE SBIR and Space Florida post; the rest the call names is yours to fetch." },
  { id: "parent_instructions", label: "Find the parent instructions", detail: "The BAA or the agency's own instructions the call points to, which hold page limits and format rules: in the folder, or yours to fetch." },
  { id: "key_facts", label: "Pull out the key facts", detail: "Number, agency, point of contact, dates in our time zone, phase, funding, eligibility, the portal, and when results are announced." },
  { id: "past_work", label: "Compare with our past work", detail: "Starting from the past work chosen at Start the draft: similar topics, the same agency, wins, losses and debriefs." },
  { id: "clashes", label: "Check for clashes", detail: "An earlier submission to this call, the same call on another portal, and other pursued calls closing near the same date." },
  { id: "record", label: "Bring in the dashboard's record", detail: "Both judges' reasons, and the team's votes and notes." },
  { id: "summary", label: "Write the Discovery summary", detail: "What was found, what is missing and why, and questions for the point of contact." },
];

const TASK_WORDS: Record<string, string> = { done: "done", working: "working", for_owner: "for you", waiting: "waiting" };

export function taskWord(state: string | undefined): string {
  return (state && TASK_WORDS[state]) || "waiting";
}

/** "6 of 8 done, 2 for you": the progress line over Discovery's tasks. */
export function taskLine(tasks: Record<string, string>): string {
  const count = (state: string) => DISCOVERY_TASKS.filter((t) => tasks[t.id] === state).length;
  const parts = [`${count("done")} of ${DISCOVERY_TASKS.length} done`];
  if (count("working")) parts.push(`${count("working")} working`);
  if (count("for_owner")) parts.push(`${count("for_owner")} for you`);
  return parts.join(", ");
}

/** How each alignment point's tag reads (PW8; layout v2, WV17): what fits quiet in grey, what depends or is at risk in
 *  orange. */
export function tagTone(tag: string): "grey" | "caution" {
  return tag === "fits" || tag === "past work" || tag === "no clash" ? "grey" : "caution";
}

/** A fit rating's color (WV17): strong is quiet, moderate and stretch at risk in orange, poor a problem in red. */
export function fitTone(fit: string): "caution" | "conflict" | "grey" {
  switch (fit) {
    case "Strong fit":
      return "grey";
    case "Moderate fit":
    case "Stretch fit":
      return "caution";
    case "Poor fit":
      return "conflict";
    default:
      return "grey";
  }
}

export const RECOMMENDATIONS: Record<string, string> = { go: "Go", go_with_conditions: "Go with conditions", no_go: "No-go" };

/** The volume writers as the Outline card names them (color team plan, step 3; PRO-905). */
export const WRITERS: Record<string, string> = { technical: "Technical", management: "Management", "past performance": "Past performance" };

/** Each section's writer in words, for the Outline card's Writer column (PRO-906); null when one writer drafts every
 * section, so the First draft runs in one call, or the outline is from before the writers. */
/** An evaluator's deficiencies as a list (the Red team, PRO-911): the worker stores a list, and an older or odd rating
 * may hold one string or nothing. */
export function deficiencyList(value: unknown): string[] {
  const found = Array.isArray(value) ? value : typeof value === "string" ? [value] : [];
  return found.filter((d): d is string => typeof d === "string").map((d) => d.trim()).filter(Boolean);
}

/** What a review says a person must give, decide or do about each finding no change to the text can fix (PRO-973), by the
 *  finding; empty for a review from before that. */
export function waitingOn(value: unknown): Map<string, string> {
  const found = new Map<string, string>();
  for (const item of Array.isArray(value) ? value : []) {
    if (!item || typeof item !== "object") continue;
    const { finding, person } = item as { finding?: unknown; person?: unknown };
    if (typeof finding === "string" && typeof person === "string" && finding.trim() && person.trim()) found.set(finding.trim(), person.trim());
  }
  return found;
}

/** How many of a review's findings wait for a person, for its line; the worker's card says the same. */
function forAPerson(found: number, waits: number): string {
  if (!waits) return "";
  return waits < found ? `, ${waits} of them for a person` : found > 1 ? ", all for a person" : ", for a person";
}

/** The Color Team Review as the newest step that has it saved it (PRO-975): its text, how many of the teams have reviewed the
 *  draft, when it was put together and its Word file on Drive, if it is there. Null before the first team's review, and for
 *  a draft whose teams all ran before 10 Dec 2026. */
export function latestReport(steps: StepRow[]): { text: string; done: number; of: number; at: string | null; link: string | null } | null {
  for (const row of [...steps].sort((a, b) => b.id - a.id)) {
    const found = parseJson<{ color_team_review?: { text?: unknown; done?: unknown; of?: unknown } }>(row.content, {}).color_team_review;
    if (!found || typeof found.text !== "string" || !found.text.trim()) continue;
    const files = parseJson<SavedFile[]>(row.files, []);
    const file = Array.isArray(files) ? files.find((f) => f?.name === "Color Team Review") : undefined;
    return { text: found.text, done: Number(found.done) || 0, of: Number(found.of) || 5, at: row.finished_at, link: file?.link ?? null };
  }
  return null;
}

/** The newest draft's Word file on Drive, the one people fill in (PRO-983): its name on the step's card, its link, and what
 *  the workspace header calls it: the first draft's final version once Final checks has made it, else the version it is
 *  (PRO-991). Null while no step has put one there. */
export function draftOnDrive(steps: StepRow[]): { name: string; link: string; label: string } | null {
  for (const row of [...steps].sort((a, b) => b.id - a.id)) {
    if (!row.content || !["draft", "compliance", "reviews", "final"].includes(row.step)) continue;
    const made = row.step === "final" ? "draft_final.md" : parseJson<{ draft?: unknown }>(row.content, {}).draft;
    const files = parseJson<SavedFile[]>(row.files, []);
    const file = typeof made === "string" && Array.isArray(files) ? files.find((f) => f?.link && f.word?.endsWith(`/${made.replace(/\.md$/, ".docx")}`)) : undefined;
    if (file?.link && typeof made === "string") return { name: file.name, link: file.link, label: firstDraftLabel(made) };
  }
  return null;
}

/** A draft as the header names it: "First draft, final version", or "First draft v2 (newest)" before there is one. */
function firstDraftLabel(made: string): string {
  const version = /^draft_(v\d+(?:\.\d+)*)\.md$/.exec(made)?.[1];
  return version ? `First draft ${version} (newest)` : "First draft, final version";
}

/** What is still open in a draft's text: the findings the text could fix, the claims no fact supports, and how many
 *  placeholders of each kind. */
export type StillOpen = { findings: string[]; claims: string[]; placeholders: Record<string, number> };

/** What is still open, from what the draft's steps saved, as drafting/review_report.py's still_open reads it: the last Red
 *  and Gold team look, the newest facts check, and the final version's placeholders, or the first draft's before there is
 *  one. `left` is the final version's as a newer check of it found them, once people have filled some in (PRO-983). */
export function stillOpen(steps: { id: number; step: string; content: string | null }[], left: { kind: string }[] | null = null): StillOpen {
  const saved = steps.filter((s) => s.content).sort((a, b) => b.id - a.id)
    .map((s) => ({ step: s.step, content: parseJson<Record<string, unknown>>(s.content, {}) }));
  const of = (step: string) => saved.find((s) => s.step === step)?.content ?? {};
  const objects = (value: unknown) => (Array.isArray(value) ? value : []).filter((v): v is Record<string, unknown> => Boolean(v) && typeof v === "object");
  const reviews = of("reviews");
  const gold = reviews.gold_team && typeof reviews.gold_team === "object" ? (reviews.gold_team as Record<string, unknown>) : {};
  const kept = (found: unknown, waits: unknown) => deficiencyList(found).filter((f) => !waitingOn(waits).has(f));
  const ratings = objects(reviews.passes).flatMap((p) => objects(p.ratings));
  const checked = saved.find((s) => ["final", "reviews", "compliance"].includes(s.step) && Array.isArray(s.content.unsupported));
  const written = saved.find((s) => (s.step === "final" && Array.isArray(s.content.placeholders)) || (s.step === "draft" && s.content.placeholders));
  const placeholders: Record<string, number> = {};
  if (Array.isArray(written?.content.placeholders)) {
    for (const p of left ?? objects(written.content.placeholders)) placeholders[String(p.kind)] = (placeholders[String(p.kind)] ?? 0) + 1;
  } else if (written) Object.assign(placeholders, written.content.placeholders);
  return {
    findings: [...ratings.flatMap((r) => kept(r.deficiencies, r.waiting).map((d) => `${r.criterion}: ${d}`)), ...kept(gold.blockers, gold.waiting)],
    claims: deficiencyList(checked?.content.unsupported),
    placeholders,
  };
}

/** What the bar under the stage track says of the color teams (PRO-975): how many have finished, the newest one's word, what
 *  the text still has open, once Reviews has read it, and how many tasks the teams left for people. */
export function teamsLine({ done, of, newest, open, tasks }: {
  done: number; of: number; newest: { name: string; word: string } | null; open: number | null; tasks: number;
}): string {
  const left = [open === null ? "" : open ? `${open} still open in the text` : "nothing left for the text to fix", tasks ? `${tasks} ${tasks === 1 ? "task" : "tasks"} for people` : ""]
    .filter(Boolean).join(", ");
  return [`${done} of ${of} teams`, newest ? `${newest.name}: ${newest.word}` : "", left ? left[0].toUpperCase() + left.slice(1) : ""]
    .filter(Boolean).map((part) => `${part}.`).join(" ");
}

export type Fix = { finding: string; fixed: boolean; how: string };
export type FixRound = { number: number; draft: string; fixes: Fix[]; fixed: number; person: number };

/** The round of fixes a Reviews attempt made before it looked again (PRO-973): its number, the draft it read, and what
 *  became of each finding. Null for a first look. */
export function fixRound(content: Record<string, unknown>): FixRound | null {
  if (typeof content.round !== "number") return null;
  const fixes = (Array.isArray(content.fixes) ? content.fixes : []).flatMap((f): Fix[] => {
    if (!f || typeof f !== "object" || typeof (f as Fix).finding !== "string") return [];
    const { finding, fixed, how } = f as Partial<Fix>;
    return [{ finding: finding ?? "", fixed: fixed === true, how: typeof how === "string" ? how : "" }];
  });
  return { number: content.round, draft: typeof content.draft === "string" ? content.draft : "", fixes,
    fixed: fixes.filter((f) => f.fixed).length, person: fixes.filter((f) => !f.fixed && f.how).length };
}

/** What a color team gate found (WV8, WV15): its word for the step list and the review row, a one-line result, how many
 *  problems it raised (gaps, cut themes, deficiencies, blockers, findings), and whether its verdict could not be read. */
export type GateResult = { word: string; line: string; problems: number; unread: boolean };

const GOLD_WORDS: Record<string, string> = { submit: "submit", fix_first: "fix first", no_bid: "no-bid" };

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

function listOf(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function stringsOf(value: unknown): string[] {
  return listOf(value).filter((v): v is string => typeof v === "string" && Boolean(v.trim())).map((v) => v.trim());
}

/** A gate's result from the content of the step that runs it: the Blue team's from Alignment, the Pink team's from the
 *  Outline, the Red team's (the evaluators' deficiencies) and the Gold team's from Reviews, the White glove's from Final
 *  checks. Null when that content holds no review from the gate. */
export function gateResult(gate: string, content: Record<string, unknown>): GateResult | null {
  const unread = (what: string): GateResult => ({ word: "read the review", line: `It gave no ${what} the dashboard could read`, problems: 0, unread: true });
  const block = (key: string) => (content[key] && typeof content[key] === "object" ? (content[key] as Record<string, unknown>) : null);
  switch (gate) {
    case "blue": {
      const review = block("blue_team");
      if (!review) return null;
      const kept = listOf(review.themes).length;
      const cut = listOf(review.cut).length;
      if (review.verdict === "cuts" || cut) {
        return { word: `${count(cut, "theme", "themes")} cut`, line: `Kept ${count(kept, "win theme", "win themes")}, cut ${cut}`, problems: cut, unread: false };
      }
      if (review.verdict === "pass") {
        return { word: "passed", line: kept ? `Kept ${count(kept, "win theme", "win themes")}` : "Every win theme scores against a stated factor", problems: 0, unread: false };
      }
      return unread("verdict");
    }
    case "pink": {
      const review = block("pink_team");
      if (!review) return null;
      const gaps = listOf(review.gaps).length;
      const waits = listOf(review.gaps).filter((g) => g && typeof g === "object" && (g as { person?: unknown }).person).length;
      if (review.verdict === "gaps" || gaps) {
        return { word: count(gaps, "gap", "gaps"), line: `${count(gaps, "gap", "gaps")} in the outline${forAPerson(gaps, waits)}`, problems: gaps, unread: false };
      }
      if (review.verdict === "pass") {
        return { word: "passed", line: "Passed: every requirement has a home in the outline", problems: 0, unread: false };
      }
      return unread("verdict");
    }
    case "red": {
      const scored = listOf(content.passes).filter((p): p is Record<string, unknown> =>
        Boolean(p) && typeof p === "object" && (p as Record<string, unknown>).status === "done" && listOf((p as Record<string, unknown>).ratings).length > 0);
      if (!scored.length) return null;
      const ratings = scored.flatMap((p) => listOf(p.ratings)).filter((r): r is Record<string, unknown> => Boolean(r) && typeof r === "object");
      const found = ratings.reduce<number>((sum, r) => sum + deficiencyList(r.deficiencies).length, 0);
      const waits = ratings.reduce<number>((sum, r) => sum + waitingOn(r.waiting).size, 0);
      return found
        ? { word: count(found, "deficiency", "deficiencies"),
            line: `${count(found, "deficiency", "deficiencies")}${forAPerson(found, waits)}, disqualifying until fixed`, problems: found, unread: false }
        : { word: "passed", line: "No deficiencies recorded", problems: 0, unread: false };
    }
    case "gold": {
      const review = block("gold_team");
      if (!review) return null;
      const said = typeof review.recommendation === "string" ? GOLD_WORDS[review.recommendation] : undefined;
      if (!said) return unread("recommendation");
      const blockers = stringsOf(review.blockers);
      const reasons = stringsOf(review.reasons);
      const first = (review.recommendation === "fix_first" ? [...blockers, ...reasons] : reasons)[0];
      const word = said[0].toUpperCase() + said.slice(1);
      // Anything but submit is a problem to read, blockers or not (B7 opens it, the step list colors it).
      return { word: said, line: first ? `${word}: ${first}` : word, problems: Math.max(blockers.length, said === "submit" ? 0 : 1), unread: false };
    }
    case "white_glove": {
      const review = block("white_glove");
      if (!review) return null;
      const findings = listOf(review.findings).length;
      if (review.verdict === "fixes" || findings) {
        return { word: `${findings} to fix`, line: `${findings} to fix before submitting`, problems: findings, unread: false };
      }
      if (review.verdict === "ready") {
        return { word: "passed", line: "Ready: nothing to fix before submitting", problems: 0, unread: false };
      }
      return unread("verdict");
    }
    default:
      return null;
  }
}

/** The themes the Blue team cut, from what the Alignment step saved. */
export function cutThemes(content: Record<string, unknown>): string[] {
  const review = content.blue_team;
  const cut = review && typeof review === "object" ? (review as Record<string, unknown>).cut : null;
  return listOf(cut).flatMap((c) => {
    const theme = c && typeof c === "object" ? (c as { theme?: unknown }).theme : null;
    return typeof theme === "string" && theme.trim() ? [theme.trim()] : [];
  });
}

const LEAVE_OUT = "Leave out what the Blue team cut:";   // drafting/steps.py CUT

/** The Writer's angle as its owner may take it (PRO-965): with the themes the Blue team cut named, for the later steps to leave
 *  out, as drafting/steps.py leave_out writes it. One the worker saved with them named stays as it is. */
export function offeredAngle(content: Record<string, unknown>, limit = 2000): string {
  const angle = typeof content.angle === "string" ? content.angle.trim() : "";
  const cut = cutThemes(content);
  const said = angle && cut.length && !angle.includes(LEAVE_OUT) ? `${/[.!?]$/.test(angle) ? "" : "."} ${LEAVE_OUT} ${cut.map((theme) => theme.replace(/[. ]+$/, "")).join("; ")}.` : "";
  return angle.slice(0, limit - said.length) + said;
}

/** Whether what a gate kept passes a check, and the check before and after the Blue team's cuts in words, "" where there is
 *  nothing to say of them (PRO-965); as drafting/steps.py check_said reads it. What the Blue team keeps passes by its own rules,
 *  so a review from before it gave counts does too, whatever it said of the themes as they came. */
export function checkSaid(check: { pass: boolean; evidence?: unknown; before?: unknown; after?: unknown }, cut: number): { ok: boolean; line: string } {
  const counted = (value: unknown): [number, number] | null =>
    Array.isArray(value) && value.length === 2 && value.every((n) => Number.isInteger(n)) && value[0] >= 0 && value[0] <= value[1] ? [value[0], value[1]] : null;
  const before = counted(check.before), after = counted(check.after);
  if (before && after) {
    const [still, kept] = after;
    if (!cut) return { ok: still === kept, line: `${still} of ${kept} pass` };
    const fails = kept - still;
    const ends = !kept ? "none was kept" : !fails ? `the ${kept} kept ${kept === 1 ? "passes" : "all pass"}` : kept === 1 ? "the 1 kept fails" : `${fails} of the ${kept} kept ${fails === 1 ? "fails" : "fail"}`;
    return { ok: kept > 0 && !fails, line: `${before[0]} of ${before[1]} before the cuts; ${ends}` };
  }
  if (cut && !check.pass) {
    const found = /^\d+ of \d+\b/.exec(typeof check.evidence === "string" ? check.evidence : "");
    return { ok: true, line: `${found ? `${found[0]} before` : "judged before"} the cuts; what it kept passes` };
  }
  return { ok: check.pass, line: "" };
}

/** Each gate's own model calls among a step's phases, by their labels; the Red team is the two evaluators' passes. */
const GATE_CALLS: Record<string, (label: string) => boolean> = {
  blue: (label) => label === "blue team review",
  pink: (label) => label === "pink team review",
  red: (label) => /^review [12] of \d/.test(label),   // of 3 at the first look, of 2 after a round of fixes (PRO-973)
  gold: (label) => label === "gold team review",
  white_glove: (label) => label === "white glove review",
};

/** A gate review's time and spend for its footer (WV15, assumption A7): its own entries among the step's finished
 *  phases, rounded to the second and the cent; null when the step's phases hold none. */
export function gateSpend(gate: string, phasesJson: string | null | undefined): { seconds: number; cost: number } | null {
  const calls = GATE_CALLS[gate];
  const found = parseJson<unknown>(phasesJson, []);
  const mine = (Array.isArray(found) ? found : []).filter((p): p is { label: string; seconds?: unknown; cost?: unknown } =>
    Boolean(p) && typeof p === "object" && typeof (p as { label?: unknown }).label === "string" && Boolean(calls?.((p as { label: string }).label)));
  if (!mine.length) return null;
  const sum = (key: "seconds" | "cost") => mine.reduce((total, p) => total + (typeof p[key] === "number" ? (p[key] as number) : 0), 0);
  return { seconds: Math.round(sum("seconds")), cost: Math.round(sum("cost") * 100) / 100 };
}

/** The files a gate's review saved with its step (WV15): its own review, or each evaluator's for the Red team. */
const GATE_FILES: Record<string, (name: string) => boolean> = {
  blue: (name) => name === "Blue team review",
  pink: (name) => name === "Pink team review",
  red: (name) => name.startsWith("Review 1,") || name.startsWith("Review 2,"),
  gold: (name) => name === "Gold team review",
  white_glove: (name) => name === "White glove review",
};

export type SavedFile = { name: string; local?: string; word?: string; link?: string };

export function gateFiles(gate: string, filesJson: string | null | undefined): SavedFile[] {
  const named = GATE_FILES[gate];
  const found = parseJson<unknown>(filesJson, []);
  return (Array.isArray(found) ? found : []).filter((f): f is SavedFile =>
    Boolean(f) && typeof f === "object" && typeof (f as SavedFile).name === "string" && Boolean(named?.((f as SavedFile).name)));
}

export function sectionWriters(sections: { writer?: string | null }[]): string[] | null {
  const words = sections.map((s) => (s.writer ? WRITERS[s.writer] ?? "" : ""));
  return new Set(words.filter(Boolean)).size > 1 ? words : null;
}

/** Requirements and checklist's summary rows (PW9). */
export const REQUIREMENT_ROWS: [string, string][] = [
  ["volumes", "Volumes"],
  ["page_limit", "Page limit and format"],
  ["evaluation", "Evaluation"],
  ["eligibility", "Eligibility"],
  ["keywords", "Keywords"],
];

/** The approve button's words: the summary continues to Alignment (PW7); the rest approve and continue. */
export function approveLabel(step: string): string {
  return step === "summary" ? "Continue to Alignment" : "Approve and continue";
}

/** Approving the Outline locks the direction and the past work (PW8, PW11): any approved attempt locks them. */
export function locked(rows: StepRow[]): boolean {
  return rows.some((r) => r.step === "outline" && r.state === "approved");
}

// ------------------------------------------------------------------- Reviews, change by change (phase 8b)

/** One reviewer's proposed change, as step_changes holds it (migration 008). */
export type ChangeRow = {
  id: number;
  step_id: number;
  reviewer: string;
  section: string | null;
  before_text: string | null;
  after_text: string | null;
  reason: string | null;
  state: string;
  edited_text: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
};

/** The three reviewers in turn (PW12), by the code the worker stores; the evaluators rate the criteria (PW25). */
export const REVIEWERS: { code: string; name: string; note: string; rates: boolean }[] = [
  { code: "evaluator_1", name: "External evaluator", note: "Reads it as the agency's evaluator would, against the evaluation criteria.", rates: true },
  { code: "evaluator_2", name: "Second evaluator", note: "A second, independent read against the same criteria.", rates: true },
  { code: "leadership", name: "Velocity leadership", rates: false,
    note: "Overpromises, missed strengths, strategic fit, voice and resources; it does not rate the criteria." },
];

/** An evaluator's rating in words (PW25; layout v2, WV17): Marginal at risk in orange, Unacceptable red, the rest grey. */
export function ratingTone(rating: string): "caution" | "conflict" | "grey" {
  const word = rating.trim().toLowerCase().split(/[\s,;:(]/)[0];
  if (word === "marginal") return "caution";
  if (word === "unacceptable") return "conflict";
  return "grey";
}

export type ChangeCounts = { total: number; proposed: number; accepted: number; edited: number; rejected: number };

export function changeCounts(changes: { state: string }[]): ChangeCounts {
  const count = (state: string) => changes.filter((c) => c.state === state).length;
  return { total: changes.length, proposed: count("proposed"), accepted: count("accepted"), edited: count("edited"), rejected: count("rejected") };
}

/** Why Reviews cannot be approved yet (PW12): a change still to decide. */
export function openChangesReason(proposed: number): string | null {
  return proposed ? `Decide every change first: ${proposed} still to decide.` : null;
}

/** A reviewer's row: "14 changes, 3 to decide", or "14 changes, 13 kept" once decided. */
export function reviewLine(c: ChangeCounts): string {
  if (!c.total) return "No changes";
  const head = `${c.total} ${c.total === 1 ? "change" : "changes"}`;
  return c.proposed ? `${head}, ${c.proposed} to decide` : `${head}, ${c.accepted + c.edited} kept`;
}

/** What the owner decided, for the history when Reviews is approved: "30 accepted, 3 edited, 2 rejected". */
export function decidedLine(c: ChangeCounts): string {
  const parts = (["accepted", "edited", "rejected"] as const).filter((state) => c[state]).map((state) => `${c[state]} ${state}`);
  return parts.length ? parts.join(", ") : "no changes";
}

export function changeWord(state: string): string {
  return state === "proposed" ? "to decide" : state;
}

/** A change's state (WV17): one still to decide waits on the owner, in yellow; a decided one is quiet. */
export function changeTone(state: string): "accent" | "grey" {
  return state === "proposed" ? "accent" : "grey";
}

// ------------------------------------------------------------------- the Submit gate (phase 9b)

/** The result expected by date the Submit gate starts with (P4): the pursuit's, then Discovery's, then 90 days after the deadline. */
export function expectedDefault(input: {
  pursuit: string | null;
  pursuitSource: string | null;
  discovery: { date?: string | null; source?: string | null } | null;
  due: string | null;
}): { date: string; note: string } {
  if (input.pursuit) return { date: input.pursuit, note: input.pursuitSource ?? "" };
  if (input.discovery?.date) {
    return { date: input.discovery.date, note: `From Discovery${input.discovery.source ? `: ${input.discovery.source}` : ""}` };
  }
  const deadline = /^(\d{4})-(\d{2})-(\d{2})/.exec(input.due ?? "");
  if (!deadline) return { date: "", note: "The deadline does not give a date to count from; set one." };
  const date = new Date(Date.UTC(Number(deadline[1]), Number(deadline[2]) - 1, Number(deadline[3]) + 90)).toISOString().slice(0, 10);
  return { date, note: "About 90 days after the deadline. Change it if the solicitation says otherwise." };
}

/** A call's attachments as its scan kept them (PRO-957): SAM.gov's links (unnamed, so numbered), Vulcan SOF's document names,
 *  and Space Florida's, NSTXL's and DOE SBIR's names with their links. The Discovery screen lists them for the owner to put in the draft's folder. */
export function knownAttachments(extra: unknown): { name: string; url: string | null }[] {
  let data: unknown = extra;
  if (typeof extra === "string") {
    try {
      data = JSON.parse(extra);
    } catch {
      return [];
    }
  }
  if (!data || typeof data !== "object") return [];
  const record = data as Record<string, unknown>;
  const found: { name: string; url: string | null }[] = [];
  if (Array.isArray(record.samgov_attachments)) {
    record.samgov_attachments.filter((u): u is string => typeof u === "string" && u.trim() !== "")
      .forEach((url, i) => found.push({ name: `Attachment ${i + 1}`, url }));
  }
  if (Array.isArray(record.vulcan_documents)) {
    for (const name of record.vulcan_documents) if (typeof name === "string" && name.trim()) found.push({ name: name.trim(), url: null });
  }
  for (const links of [record.spacefl_document_links, record.nstxl_documents, record.doe_documents]) {
    for (const item of Array.isArray(links) ? links : []) {
      if (item && typeof item === "object" && typeof (item as { name?: unknown }).name === "string") {
        const { name, url } = item as { name: string; url?: unknown };
        found.push({ name: name.trim(), url: typeof url === "string" && url.trim() ? url.trim() : null });
      }
    }
  }
  return found;
}
