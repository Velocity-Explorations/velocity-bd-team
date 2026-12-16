import { test } from "node:test";
import assert from "node:assert/strict";
import {
  actionsFor,
  decisionChoices,
  approveLabel,
  changeCounts,
  changeTone,
  changeWord,
  checklistProgress,
  decidedLine,
  expectedDefault,
  DISCOVERY_TASKS,
  knownAttachments,
  fitTone,
  fixRound,
  isAhead,
  draftOnDrive,
  latestReport,
  latestSteps,
  locked,
  money,
  openStep,
  parseJson,
  openChangesReason,
  permissions,
  ratingTone,
  reachedSteps,
  RECOMMENDATIONS,
  REQUIREMENT_ROWS,
  deficiencyList,
  driveFolderPath,
  factsFormat,
  gateFiles,
  checkSaid,
  cutThemes,
  gateResult,
  offeredAngle,
  gateSpend,
  headerChoices,
  materialMenu,
  draftMoves,
  statusTag,
  openChecklistItems,
  shortDay,
  STAGES,
  stageDate,
  stepInfo,
  stageFill,
  reviewLine,
  REVIEWERS,
  runsAgain,
  sectionWriters,
  sendBackSteps,
  stageStates,
  stateTone,
  stillOpen,
  waitingOn,
  stateWord,
  STEPS,
  stepTitle,
  tagTone,
  taskLine,
  taskWord,
  teamsLine,
  type ChangeRow,
  type StepRow,
} from "./workspace.ts";

function row(step: string, over: Partial<StepRow> = {}): StepRow {
  return {
    id: 1, pursuit_id: 1, step, attempt: 1, state: "ready", requested_by: "David Wood", request_note: null, summary: null,
    files: null, content: null, task_states: null, error: null, cost_usd: 0, decision: null, decided_by: null,
    decided_at: null, decision_note: null, queued_at: "2026-10-28T15:00:00Z", started_at: null, finished_at: null,
    updated_at: "2026-10-28T15:00:00Z", ...over,
  };
}

test("the steps run in the workspace's order, numbered 1 to 9 with two gates (PW3)", () => {
  assert.deepEqual(STEPS.map((s) => [s.name, s.number, s.stage]), [
    ["discovery", 1, "qualify"], ["summary", 2, "qualify"], ["alignment", 3, "qualify"], ["requirements", 4, "qualify"],
    ["go_no_go", null, "qualify"], ["outline", 5, "plan"], ["draft", 6, "draft"], ["compliance", 7, "draft"],
    ["reviews", 8, "review"], ["final", 9, "finalize"], ["submit", null, "submit"],
  ]);
  assert.equal(stepTitle("alignment"), "Step 3 of 9 · Alignment");
  assert.equal(stepTitle("go_no_go"), "Gate · Go or no-go");
  assert.ok(STEPS.every((s) => s.purpose.length > 20));
});

test("the newest attempt at each step is the one shown", () => {
  const latest = latestSteps([row("discovery", { id: 1, state: "changes_asked" }), row("discovery", { id: 2, attempt: 2, state: "working" }),
    row("summary", { id: 3, state: "queued" })]);
  assert.equal(latest.get("discovery")?.id, 2);
  assert.equal(latest.get("summary")?.state, "queued");
});

test("each state reads in one small set of words, your turn for the owner and waiting on them for anyone else (WV16)", () => {
  const states = ["queued", "working", "ready", "approved", "failed", "blocked", "stopped", "skipped"];
  const owner = { viewerIsOwner: true, ownerLabel: "David Wood" };
  const other = { viewerIsOwner: false, ownerLabel: "David Wood" };
  assert.deepEqual(states.map((state) => stateWord(row("draft", { state }), owner)),
    ["queued", "working", "your turn", "done", "failed", "budget reached", "stopped", "skipped"]);
  assert.deepEqual(states.map((state) => stateWord(row("draft", { state }), other)),
    ["queued", "working", "waiting on David Wood", "done", "failed", "budget reached", "stopped", "skipped"]);
  assert.equal(stateWord(undefined, owner), "not started");
  assert.equal(stateWord(row("draft", { state: "changes_asked" }), other), "not started");
});

test("a state's color says something only where it needs saying: yellow for the owner, red for a failure (WV17)", () => {
  const words = ["not started", "queued", "working", "your turn", "waiting on David Wood", "done", "failed", "budget reached",
    "stopped", "skipped"];
  assert.deepEqual(words.map(stateTone), ["grey", "working", "working", "accent", "grey", "grey", "conflict", "accent", "grey", "grey"]);
});

test("the stage strip marks done, now and next (PW1)", () => {
  assert.deepEqual(stageStates("alignment", "working"),
    { qualify: "now", plan: "next", draft: "next", review: "next", finalize: "next", submit: "next" });
  assert.deepEqual(stageStates("compliance", "working"),
    { qualify: "done", plan: "done", draft: "now", review: "next", finalize: "next", submit: "next" });
  assert.deepEqual(stageStates("submit", "submitted"),
    { qualify: "done", plan: "done", draft: "done", review: "done", finalize: "done", submit: "done" });
});

test("the step opened is the one asked for when it has been reached, else the current one", () => {
  const latest = latestSteps([row("discovery", { state: "approved" }), row("summary", { id: 2, state: "ready" })]);
  assert.equal(openStep("discovery", latest, "summary"), "discovery");
  assert.equal(openStep("outline", latest, "summary"), "summary");
  assert.equal(openStep(undefined, latest, "summary"), "summary");
});

test("only the owner decides; the people working with them contribute (PW17, PW24)", () => {
  assert.deepEqual(permissions("David Wood", "David Wood", ["Shaun Jones"]), { decide: true, contribute: true });
  assert.deepEqual(permissions("Shaun Jones", "David Wood", ["Shaun Jones"]), { decide: false, contribute: true });
  assert.deepEqual(permissions("Lisa Hall", "David Wood", ["Shaun Jones"]), { decide: false, contribute: false });
  assert.deepEqual(permissions(null, "David Wood", []), { decide: false, contribute: false });
});

test("a step's actions follow its state, the step and the owner (PW4, PW10, PW15, PW19)", () => {
  const owner = { pursuitState: "working", decide: true };
  assert.deepEqual(actionsFor(row("summary"), owner), { approve: true, askChanges: true, noGo: true, gate: false, retry: false, raiseCap: false, submit: false });
  assert.deepEqual(actionsFor(row("outline"), owner), { approve: true, askChanges: true, noGo: false, gate: false, retry: false, raiseCap: false, submit: false });
  assert.deepEqual(actionsFor(row("go_no_go"), owner), { approve: false, askChanges: true, noGo: false, gate: true, retry: false, raiseCap: false, submit: false });
  assert.deepEqual(actionsFor(row("submit"), owner), { approve: false, askChanges: false, noGo: false, gate: false, retry: false, raiseCap: false, submit: true });
  assert.deepEqual(actionsFor(row("draft", { state: "failed" }), owner), { approve: false, askChanges: false, noGo: false, gate: false, retry: true, raiseCap: false, submit: false });
  assert.deepEqual(actionsFor(row("draft", { state: "blocked" }), owner), { approve: false, askChanges: false, noGo: false, gate: false, retry: false, raiseCap: true, submit: false });
  assert.equal(actionsFor(row("draft", { state: "failed", decision: "retried" }), owner).retry, false);
  assert.equal(actionsFor(row("summary"), { pursuitState: "working", decide: false }).approve, false);
  assert.equal(actionsFor(row("summary"), { pursuitState: "closed", decide: true }).approve, false);
});

test("a ready step offers the same choices in its panel and its row in the step list, in one order (PRO-925)", () => {
  const owner = { pursuitState: "working", decide: true };
  const choices = (step: string, over = {}, opts = owner) => decisionChoices(actionsFor(row(step, over), opts));
  assert.deepEqual(choices("discovery"), ["approve", "ask_changes", "stop_no_go"]);
  assert.deepEqual(choices("outline"), ["approve", "ask_changes"]);
  assert.deepEqual(choices("go_no_go"), ["go", "go_with_conditions", "no_go", "ask_changes"]);
  assert.deepEqual(choices("submit"), ["submit"]);
  assert.deepEqual(choices("draft", { state: "working" }), []);
  assert.deepEqual(choices("draft", { state: "failed" }), []);   // Retry is not a decision: it stays on the card
  assert.deepEqual(choices("summary", {}, { pursuitState: "working", decide: false }), []);
  assert.deepEqual(choices("summary", {}, { pursuitState: "closed", decide: true }), []);
});

test("the checklist counts what is done, the JSON columns parse, and money reads in dollars", () => {
  assert.deepEqual(checklistProgress([{ done: 1 }, { done: 0 }, { done: true }]), { done: 2, total: 3 });
  assert.deepEqual(parseJson('{"a": 1}', {}), { a: 1 });
  assert.deepEqual(parseJson("not json", []), []);
  assert.deepEqual(parseJson(null, { none: true }), { none: true });
  assert.equal(money(0.4007), "$0.40");
  assert.equal(money(200), "$200.00");
});

test("Discovery's eight tasks read with their states and a progress line (PW6)", () => {
  assert.equal(DISCOVERY_TASKS.length, 8);
  assert.equal(DISCOVERY_TASKS[0].id, "call_page");
  assert.equal(taskLine({ call_page: "done", attachments: "working", summary: "done", key_facts: "for_owner" }), "2 of 8 done, 1 working, 1 for you");
  assert.equal(taskLine({}), "0 of 8 done");
  assert.equal(taskWord("for_owner"), "for you");
  assert.equal(taskWord(undefined), "waiting");
});

test("the screens' badges and labels: alignment tags, the fit rating, the recommendation", () => {
  assert.deepEqual(["fits", "past work", "depends", "risk", "needs", "no clash"].map(tagTone), ["grey", "grey", "caution", "caution", "caution", "grey"]);
  assert.deepEqual(["Strong fit", "Moderate fit", "Stretch fit", "Poor fit", "odd"].map(fitTone), ["grey", "caution", "caution", "conflict", "grey"]);
  assert.equal(RECOMMENDATIONS.go_with_conditions, "Go with conditions");
  assert.deepEqual(REQUIREMENT_ROWS.map(([key]) => key), ["volumes", "page_limit", "evaluation", "eligibility", "keywords"]);
  assert.equal(approveLabel("summary"), "Continue to Alignment");
  assert.equal(approveLabel("draft"), "Approve and continue");
});

test("approving the Outline locks the direction and the past work (PW8, PW11)", () => {
  assert.equal(locked([row("outline", { state: "ready" })]), false);
  assert.equal(locked([row("outline", { state: "approved" })]), true);
  assert.equal(locked([row("outline", { id: 1, state: "approved" }), row("outline", { id: 2, attempt: 2, state: "queued" })]), true);
  assert.equal(locked([row("alignment")]), false);
});

function change(state: string, over: Partial<ChangeRow> = {}): ChangeRow {
  return {
    id: 1, step_id: 9, reviewer: "evaluator_1", section: "1. Technical approach", before_text: "now", after_text: "then",
    reason: "Clearer", state, edited_text: null, decided_by: null, decided_at: null, created_at: "2026-10-28T15:00:00Z", ...over,
  };
}

test("the three reviewers in order: two evaluators who rate the criteria, then leadership, who does not (PW12, PW25)", () => {
  assert.deepEqual(REVIEWERS.map((r) => [r.code, r.name, r.rates]), [
    ["evaluator_1", "External evaluator", true], ["evaluator_2", "Second evaluator", true], ["leadership", "Velocity leadership", false]]);
});

test("ratings in words read in tones; a scale of the call's own stays grey (PW25)", () => {
  assert.deepEqual(["Outstanding", "Good", "Acceptable", "Marginal", "Unacceptable", "good", "Satisfactory", ""].map(ratingTone),
    ["grey", "grey", "grey", "caution", "conflict", "grey", "grey", "grey"]);   // layout v2: green only to move forward (WV17)
});

test("changes are counted by decision, and Reviews waits until every change is decided (PW12)", () => {
  const counts = changeCounts([change("proposed"), change("accepted"), change("edited"), change("rejected"), change("proposed")]);
  assert.deepEqual(counts, { total: 5, proposed: 2, accepted: 1, edited: 1, rejected: 1 });
  assert.equal(openChangesReason(counts.proposed), "Decide every change first: 2 still to decide.");
  assert.equal(openChangesReason(1), "Decide every change first: 1 still to decide.");
  assert.equal(openChangesReason(0), null);
  assert.equal(reviewLine(counts), "5 changes, 2 to decide");
  assert.equal(reviewLine(changeCounts([change("accepted"), change("edited"), change("rejected")])), "3 changes, 2 kept");
  assert.equal(reviewLine(changeCounts([change("accepted")])), "1 change, 1 kept");
  assert.equal(reviewLine(changeCounts([])), "No changes");
  assert.equal(decidedLine(changeCounts([change("accepted"), change("accepted"), change("rejected")])), "2 accepted, 1 rejected");
  assert.equal(decidedLine(changeCounts([])), "no changes");
});

test("each change's state in words and tones", () => {
  assert.deepEqual(["proposed", "accepted", "edited", "rejected"].map(changeWord), ["to decide", "accepted", "edited", "rejected"]);
  assert.deepEqual(["proposed", "accepted", "edited", "rejected"].map(changeTone), ["accent", "grey", "grey", "grey"]);
});


test("a draft at Submit says its packet is prepared, never that it is submitting (PRO-977)", () => {
  assert.equal(STAGES.find((s) => s.name === "submit")?.doing, "Not submitted yet");
  assert.equal(stepInfo("submit")?.label, "Submission packet");
  assert.match(stepInfo("submit")?.purpose ?? "", /It sends nothing\. The owner submits on the portal/);
  assert.ok(!STAGES.some((s) => /submitting/i.test(s.doing)));
});

test("the result expected by date the Submit gate starts with: the pursuit's, then Discovery's, then 90 days after the deadline (P4)", () => {
  assert.deepEqual(expectedDefault({ pursuit: "2027-03-01", pursuitSource: "set at the Submit gate", discovery: { date: "2027-02-01", source: "Section 6" }, due: "2026-12-01" }),
    { date: "2027-03-01", note: "set at the Submit gate" });
  assert.deepEqual(expectedDefault({ pursuit: null, pursuitSource: null, discovery: { date: "2027-02-01", source: "Section 6: awards by 1 Feb" }, due: "2026-12-01" }),
    { date: "2027-02-01", note: "From Discovery: Section 6: awards by 1 Feb" });
  assert.deepEqual(expectedDefault({ pursuit: null, pursuitSource: null, discovery: null, due: "2026-12-01T17:00:00-05:00" }),
    { date: "2027-03-01", note: "About 90 days after the deadline. Change it if the solicitation says otherwise." });
  assert.deepEqual(expectedDefault({ pursuit: null, pursuitSource: null, discovery: null, due: "30 OCT 2026 : 21:59 MDT" }),
    { date: "", note: "The deadline does not give a date to count from; set one." });
});

test("an evaluator's deficiencies come as a list, whatever shape the rating stored (PRO-911)", () => {
  assert.deepEqual(deficiencyList(["No baseline (page 4)", "", "  "]), ["No baseline (page 4)"]);
  assert.deepEqual(deficiencyList("No resume for the PI"), ["No resume for the PI"]);
  assert.deepEqual(deficiencyList(undefined), []);
  assert.deepEqual(deficiencyList(null), []);
});

test("the Outline card names each section's writer only when more than one volume writer has sections (PRO-906)", () => {
  assert.deepEqual(sectionWriters([{ writer: "technical" }, { writer: "past performance" }, { writer: "management" }]),
    ["Technical", "Past performance", "Management"]);
  assert.equal(sectionWriters([{ writer: "technical" }, { writer: "technical" }]), null);   // one writer: one call, no column
  assert.equal(sectionWriters([{}, { writer: null }]), null);                               // an outline from before the writers
  assert.deepEqual(sectionWriters([{ writer: "technical" }, { writer: "pricing" }, { writer: "management" }]),
    ["Technical", "", "Management"]);
});

test("the header's Drive path splits the folder's name on slashes, under Google Drive (WV3, assumption A3)", () => {
  assert.deepEqual(driveFolderPath("02 Submissions/2026-11-10_dsip_sample-001-example-topic"),
    { parents: ["Google Drive", "02 Submissions"], folder: "2026-11-10_dsip_sample-001-example-topic" });
  assert.deepEqual(driveFolderPath("2026-11-10_dsip_sample"), { parents: ["Google Drive"], folder: "2026-11-10_dsip_sample" });
  assert.deepEqual(driveFolderPath(" 02 Submissions / _no-go / old_folder "),
    { parents: ["Google Drive", "02 Submissions", "_no-go"], folder: "old_folder" });
  assert.deepEqual(driveFolderPath("02 Submissions//folder/"), { parents: ["Google Drive", "02 Submissions"], folder: "folder" });
  assert.deepEqual(driveFolderPath(null), { parents: ["Google Drive"], folder: "The proposal's folder" });
  assert.deepEqual(driveFolderPath("  "), { parents: ["Google Drive"], folder: "The proposal's folder" });
});

test("the header's first fact is the portal and the format, joined with a slash (WV2)", () => {
  assert.equal(factsFormat("DSIP", "SBIR or STTR technical volume"), "DSIP / SBIR or STTR technical volume");
  assert.equal(factsFormat("SAM.gov", null), "SAM.gov");
  assert.equal(factsFormat("SAM.gov", "  "), "SAM.gov");
});

test("a stage's bar fills each done step's share in grey, a waiting step's in yellow, a working step's by its percent (WV6)", () => {
  const latest = (states: Record<string, string>) => new Map(Object.entries(states).map(([step, state], i) => [step, row(step, { id: i + 1, state })]));
  const working = { pursuitState: "working" };
  assert.deepEqual(stageFill("qualify", latest({ discovery: "approved", summary: "approved", alignment: "ready" }), working),
    [{ kind: "done", share: 0.25 }, { kind: "done", share: 0.25 }, { kind: "ready", share: 0.25 }]);
  assert.deepEqual(stageFill("qualify", latest({ discovery: "approved", summary: "skipped", alignment: "approved", requirements: "approved",
    go_no_go: "ready" }), working).map((p) => p.kind), ["done", "done", "done", "done"]);   // the gate has no share
  assert.deepEqual(stageFill("plan", latest({ outline: "ready" }), working), [{ kind: "ready", share: 1 }]);
  assert.deepEqual(stageFill("draft", latest({ draft: "working" }), { ...working, percent: 50 }),
    [{ kind: "working", share: 0.25, step: "draft", full: 0.5 }]);   // the live view moves it by the step's full share
  assert.deepEqual(stageFill("draft", latest({ draft: "approved", compliance: "queued" }), working), [{ kind: "done", share: 0.5 }]);
  assert.deepEqual(stageFill("review", latest({}), working), []);
  assert.deepEqual(stageFill("finalize", latest({ final: "failed" }), working), []);
  assert.deepEqual(stageFill("submit", latest({ submit: "ready" }), working), []);
  assert.deepEqual(stageFill("submit", latest({ submit: "approved" }), { pursuitState: "submitted" }), [{ kind: "done", share: 1 }]);
});

test("a stage's date is when it was done, its last step's target, or for Submit the deadline (WV7, assumption A4)", () => {
  const latest = new Map([
    ["discovery", row("discovery", { id: 1, state: "approved", decided_at: "2026-11-09T15:00:00Z" })],
    ["go_no_go", row("go_no_go", { id: 2, state: "approved", decided_at: "2026-11-10T16:00:00Z" })],
    ["alignment", row("alignment", { id: 3, state: "approved", decided_at: "2026-11-10T09:00:00Z" })],
  ]);
  const targets = { submit_by: "2027-01-05", outline: "2026-12-10", draft: "2026-12-15", compliance: "2026-12-18", reviews: "2026-12-28", final: "2027-01-02" };
  const input = (state: "done" | "now" | "next") => ({ state, latest, targets, due: "2027-01-06" });
  assert.deepEqual(stageDate("qualify", input("done")), { word: "done", date: "2026-11-10T16:00:00Z" });
  assert.equal(stageDate("qualify", input("now")), null);
  assert.deepEqual(stageDate("plan", input("now")), { word: "target", date: "2026-12-10" });
  assert.deepEqual(stageDate("draft", input("next")), { word: "target", date: "2026-12-18" });
  assert.deepEqual(stageDate("draft", { ...input("next"), targets: { draft: "2026-12-15" } }), { word: "target", date: "2026-12-15" });
  assert.deepEqual(stageDate("review", input("next")), { word: "target", date: "2026-12-28" });
  assert.deepEqual(stageDate("finalize", input("next")), { word: "target", date: "2027-01-02" });
  assert.deepEqual(stageDate("submit", input("next")), { word: "due", date: "2027-01-06" });
  assert.equal(stageDate("review", { ...input("next"), targets: {} }), null);
  assert.equal(stageDate("submit", { ...input("next"), due: null }), null);
});

test("a short day reads as Home's cards write it, a bare date as that day and a time in the viewer's zone", () => {
  assert.equal(shortDay("2026-12-10", "America/Denver"), "10 Dec");
  assert.equal(shortDay("2026-11-10T03:00:00Z", "America/Denver"), "9 Nov");
  assert.equal(shortDay("2026-11-10T03:00:00Z", "UTC"), "10 Nov");
  assert.equal(shortDay("30 OCT 2026 : 21:59 MDT", "UTC"), "30 OCT 2026 : 21:59 MDT");   // a portal's own words stay
  assert.equal(shortDay(null, "UTC"), "");
});

test("the step list's checklist shows up to three open items, late ones first, then by due date (WV10, assumption A6)", () => {
  const item = (id: number, due: string | null, done = 0) => ({ id, text: `Item ${id}`, owner: "David Wood", due_date: due, done });
  const items = [item(1, null), item(2, "2027-02-01"), item(3, "2026-12-01", 1), item(4, "2026-12-07"), item(5, "2027-01-20"),
    item(6, "2026-11-24")];
  assert.deepEqual(openChecklistItems(items, "2026-12-08").map((i) => [i.id, i.late]), [[6, true], [4, true], [5, false]]);
  assert.deepEqual(openChecklistItems([item(1, null), item(2, null)], "2026-12-08").map((i) => i.id), [1, 2]);
  assert.deepEqual(openChecklistItems([item(1, "2026-12-08")], "2026-12-08").map((i) => i.late), [false]);   // due today is not late
  assert.deepEqual(openChecklistItems([item(1, "2026-11-01", 1)], "2026-12-08"), []);
});

test("each color team gate's result reads as a word, a line and its problems, from the content of the step that runs it", () => {
  assert.deepEqual(gateResult("blue", { blue_team: { verdict: "cuts", themes: [{}, {}, {}], cut: [{}] } }),
    { word: "1 theme cut", line: "Kept 3 win themes, cut 1", problems: 1, unread: false });
  assert.deepEqual(gateResult("blue", { blue_team: { verdict: "pass", themes: [{}, {}], cut: [] } }),
    { word: "passed", line: "Kept 2 win themes", problems: 0, unread: false });
  assert.deepEqual(gateResult("pink", { pink_team: { verdict: "pass", gaps: [] } }),
    { word: "passed", line: "Passed: every requirement has a home in the outline", problems: 0, unread: false });
  assert.deepEqual(gateResult("pink", { pink_team: { verdict: "gaps", gaps: [{}, {}, {}] } }),
    { word: "3 gaps", line: "3 gaps in the outline", problems: 3, unread: false });
  assert.deepEqual(gateResult("pink", { pink_team: { verdict: "unread", gaps: [] } }),
    { word: "read the review", line: "It gave no verdict the dashboard could read", problems: 0, unread: true });
  const passes = [{ code: "evaluator_1", status: "done", ratings: [{ criterion: "A", rating: "Good", deficiencies: ["No baseline", "No PI"] }] },
    { code: "evaluator_2", status: "done", ratings: [{ criterion: "A", rating: "Good", deficiencies: [] }] },
    { code: "leadership", status: "done", ratings: [] }];
  assert.deepEqual(gateResult("red", { passes }),
    { word: "2 deficiencies", line: "2 deficiencies, disqualifying until fixed", problems: 2, unread: false });
  assert.deepEqual(gateResult("red", { passes: passes.slice(1) }),
    { word: "passed", line: "No deficiencies recorded", problems: 0, unread: false });
  assert.deepEqual(gateResult("gold", { gold_team: { recommendation: "fix_first", reasons: ["Two deficiencies"], blockers: ["No PI letter"] } }),
    { word: "fix first", line: "Fix first: No PI letter", problems: 1, unread: false });
  assert.deepEqual(gateResult("gold", { gold_team: { recommendation: "submit", reasons: ["Every criterion answered"], blockers: [] } }),
    { word: "submit", line: "Submit: Every criterion answered", problems: 0, unread: false });
  assert.deepEqual(gateResult("gold", { gold_team: { recommendation: "no_bid", reasons: ["Out of scope"], blockers: [] } }),
    { word: "no-bid", line: "No-bid: Out of scope", problems: 1, unread: false });
  assert.deepEqual(gateResult("gold", { gold_team: { recommendation: null, reasons: [], blockers: [] } }),
    { word: "read the review", line: "It gave no recommendation the dashboard could read", problems: 0, unread: true });
  assert.deepEqual(gateResult("white_glove", { white_glove: { verdict: "fixes", findings: [{}, {}] } }),
    { word: "2 to fix", line: "2 to fix before submitting", problems: 2, unread: false });
  assert.deepEqual(gateResult("white_glove", { white_glove: { verdict: "ready", findings: [] } }),
    { word: "passed", line: "Ready: nothing to fix before submitting", problems: 0, unread: false });
  assert.equal(gateResult("pink", {}), null);
  assert.equal(gateResult("red", { passes: [] }), null);
  assert.equal(gateResult("black_hat", {}), null);
});

test("a draft goes back to the steps it has passed, and those after it count as still to come (PRO-976)", () => {
  const passed = STEPS.slice(0, 10).map((s, i) => row(s.name, { id: i + 1, state: "approved", decision: "approved", cost_usd: 1 }));
  const latest = latestSteps([...passed, row("submit", { id: 20, state: "ready" })]);
  const at = (current_step: string, state = "working") => ({ state, current_step });
  assert.deepEqual(sendBackSteps(latest, at("submit")).map((s) => s.name), STEPS.slice(0, 10).map((s) => s.name));
  assert.deepEqual(sendBackSteps(latest, at("submit", "submitted")), []);
  assert.deepEqual(sendBackSteps(latestSteps([...passed, row("submit", { id: 20, state: "working" })]), at("submit")), []);   // the worker has it
  assert.deepEqual(sendBackSteps(latestSteps([...passed, row("submit", { id: 20, state: "failed", decision: "sent_back" })]), at("submit")), []);
  assert.deepEqual(runsAgain(latest, "final"), { labels: ["Final checks", "Submission packet"], cost: 1 });
  // sent back to Reviews: what ran after it is from before
  const back = latestSteps([...passed, row("submit", { id: 20, state: "changes_asked", decision: "sent_back" }), row("reviews", { id: 21, attempt: 2, state: "queued" })]);
  assert.deepEqual(["compliance", "reviews", "final", "submit"].map((s) => isAhead(s, "reviews")), [false, false, true, true]);
  assert.deepEqual([...reachedSteps(back, "reviews").keys()].at(-1), "reviews");
  assert.deepEqual(stageFill("finalize", reachedSteps(back, "reviews"), { pursuitState: "working" }), []);
});

test("the Color Team Review is the newest one a step saved, with its Word file (PRO-975)", () => {
  const saved = (text: string, done: number) => JSON.stringify({ color_team_review: { text, done, of: 5 } });
  const steps = [
    row("alignment", { id: 1, content: saved("# Color Team Review\n\nOld", 1) }),
    row("reviews", { id: 8, content: saved("# Color Team Review\n\nNew", 4), finished_at: "2026-12-10T13:10:00Z",
      files: JSON.stringify([{ name: "Review 1" }, { name: "Color Team Review", link: "https://drive.example/report" }]) }),
    row("final", { id: 9, state: "failed" })];
  assert.deepEqual(latestReport(steps), { text: "# Color Team Review\n\nNew", done: 4, of: 5, at: "2026-12-10T13:10:00Z", link: "https://drive.example/report" });
  assert.equal(latestReport(steps.slice(0, 1))?.link, null);
});

test("the Writer's angle is offered with what the Blue team cut named once (PRO-965)", () => {
  const cut = [{ theme: "Fast fielding (45 days)", why: "No factor scores speed" }, { theme: "Prize wins." }, { theme: "" }, null];
  const content = { angle: "Lead with Echo. ", blue_team: { verdict: "cuts", cut } };
  assert.deepEqual(cutThemes(content), ["Fast fielding (45 days)", "Prize wins."]);
  const offered = "Lead with Echo. Leave out what the Blue team cut: Fast fielding (45 days); Prize wins.";
  assert.equal(offeredAngle(content), offered);
  assert.equal(offeredAngle({ ...content, angle: offered }), offered);   // the worker names them since 10 Dec 2026
  assert.equal(offeredAngle({ angle: "Lead with Echo." }), "Lead with Echo.");
  assert.equal(offeredAngle({ blue_team: { cut } }), "");
  const long = offeredAngle({ angle: "a".repeat(300), blue_team: { cut: [{ theme: "Speed" }] } }, 100);
  assert.ok(long.length === 100 && long.endsWith("a. Leave out what the Blue team cut: Speed."));
});

test("a check reads before and after the cuts, as the worker's report reads it (PRO-965)", () => {
  const read = (check: object, cut: number) => Object.values(checkSaid(check as { pass: boolean }, cut));
  assert.deepEqual(read({ pass: true, before: [7, 9], after: [6, 6] }, 3), [true, "7 of 9 before the cuts; the 6 kept all pass"]);
  assert.deepEqual(read({ pass: false, before: [7, 9], after: [5, 6] }, 3), [false, "7 of 9 before the cuts; 1 of the 6 kept fails"]);
  assert.deepEqual(read({ pass: true, before: [1, 2], after: [1, 1] }, 1), [true, "1 of 2 before the cuts; the 1 kept passes"]);
  assert.deepEqual(read({ pass: false, before: [1, 2], after: [0, 1] }, 1), [false, "1 of 2 before the cuts; the 1 kept fails"]);
  assert.deepEqual(read({ pass: false, before: [0, 2], after: [0, 0] }, 2), [false, "0 of 2 before the cuts; none was kept"]);
  assert.deepEqual(read({ pass: true, before: [6, 6], after: [6, 6] }, 0), [true, "6 of 6 pass"]);
  // A review from before the counts: what it kept passed, though its checks said fail of the themes as they came.
  assert.deepEqual(read({ pass: false, evidence: "3 of 5 hold; speed fails" }, 3), [true, "3 of 5 before the cuts; what it kept passes"]);
  assert.deepEqual(read({ pass: false, evidence: "Speed scores nowhere" }, 3), [true, "judged before the cuts; what it kept passes"]);
  assert.deepEqual(read({ pass: false, evidence: "3 of 5 hold" }, 0), [false, ""]);   // another team's check
  assert.deepEqual(read({ pass: true, evidence: "12 of 12" }, 0), [true, ""]);
});

test("the way to the newest draft's Word file is the step's that made it (PRO-983)", () => {
  const row = (id: number, step: string, content: object, files: object[]) =>
    ({ id, step, content: JSON.stringify(content), files: JSON.stringify(files) }) as unknown as StepRow;
  const word = (name: string, link?: string) => ({ name, local: `pursuit-1/${name}.md`, word: `pursuit-1/${name}.docx`, link });
  const steps = [
    row(1, "draft", { draft: "draft_v1.md" }, [word("draft_v1", "https://drive.example/v1")]),
    row(2, "compliance", { draft: "draft_v2.md" }, [word("compliance_report", "https://drive.example/c"), word("draft_v2", "https://drive.example/v2")]),
    row(3, "reviews", { draft: "draft_v2.md" }, [word("review_1", "https://drive.example/r1")]),   // it reads the draft, and makes none
  ];
  // The header names it as a version of the first draft, its final version once Final checks made it (PRO-991).
  assert.deepEqual(draftOnDrive(steps), { name: "draft_v2", link: "https://drive.example/v2", label: "First draft v2 (newest)" });
  const final = row(4, "final", { draft: "draft_v3.md" }, [word("draft_v4", "https://drive.example/kept"), word("draft_final", "https://drive.example/final")]);
  assert.deepEqual(draftOnDrive([...steps, final]), { name: "draft_final", link: "https://drive.example/final", label: "First draft, final version" });
  const round = row(5, "reviews", { draft: "draft_v4.3.md" }, [word("draft_v4.3", "https://drive.example/v4.3")]);
  assert.equal(draftOnDrive([...steps, final, round])?.label, "First draft v4.3 (newest)");
  assert.equal(draftOnDrive([row(1, "draft", { draft: "draft_v1.md" }, [word("draft_v1")])]), null);   // Drive is not set up
  assert.equal(draftOnDrive([]), null);
  assert.equal(latestReport([row("final", { content: JSON.stringify({ color_team_review: { text: " " } }) })]), null);
  assert.equal(latestReport([]), null);
});

test("what is still open comes from the last look, the newest facts check and the final version (PRO-974)", () => {
  const saved = (id: number, name: string, content: unknown) => ({ id, step: name, content: content === null ? null : JSON.stringify(content) });
  const steps = [
    saved(1, "draft", { placeholders: { "NEEDS FACT": 9, other: 0 }, unsupported: ["Old"] }),
    saved(2, "compliance", { unsupported: ["From v2"] }),
    saved(3, "reviews", { passes: [{ ratings: [{ criterion: "Merit", deficiencies: ["No plan"] }] }], gold_team: { blockers: ["Gone"] } }),
    saved(4, "reviews", { passes: [{ ratings: [{ criterion: "Merit", deficiencies: ["No schedule", "No test"], waiting: [{ finding: "No test", person: "Run it" }] }] }, null],
      gold_team: { blockers: ["No price", "No status"], waiting: [{ finding: "No status", person: "Ask" }] }, unsupported: ["The test ran"] }),
    saved(6, "final", null)];
  assert.deepEqual(stillOpen(steps), { findings: ["Merit: No schedule", "No price"], claims: ["The test ran"], placeholders: { "NEEDS FACT": 9, other: 0 } });
  const done = stillOpen([...steps, saved(7, "final", { unsupported: [], placeholders: [{ kind: "NEEDS INPUT" }, { kind: "NEEDS INPUT" }, { kind: "PERSON WRITES" }] })]);
  assert.deepEqual([done.claims, done.placeholders], [[], { "NEEDS INPUT": 2, "PERSON WRITES": 1 }]);
  assert.deepEqual(stillOpen([]), { findings: [], claims: [], placeholders: {} });
  const final = [saved(7, "final", { unsupported: [], placeholders: [{ kind: "NEEDS INPUT" }, { kind: "NEEDS INPUT" }] })];
  assert.deepEqual(stillOpen(final, [{ kind: "NEEDS INPUT" }]).placeholders, { "NEEDS INPUT": 1 });   // one was filled in since (PRO-983)
  assert.deepEqual(stillOpen(final, []).placeholders, {});
});

test("a gate says how many of its findings wait for a person, and which (PRO-973)", () => {
  assert.equal(gateResult("pink", { pink_team: { verdict: "gaps", gaps: [{}, { person: "Confirm the status" }] } })?.line,
    "2 gaps in the outline, 1 of them for a person");
  const waiting = [{ finding: "No PI", person: "Name the PI" }];
  const red = (ratings: unknown[]) => gateResult("red", { passes: [{ code: "evaluator_1", status: "done", ratings }] })?.line;
  assert.equal(red([{ deficiencies: ["No baseline", "No PI"], waiting }]), "2 deficiencies, 1 of them for a person, disqualifying until fixed");
  assert.equal(red([{ deficiencies: ["No PI"], waiting }]), "1 deficiency, for a person, disqualifying until fixed");
  assert.equal(red([{ deficiencies: ["No PI"], waiting }, { deficiencies: ["No bio"], waiting: [{ finding: "No bio", person: "Send it" }] }]),
    "2 deficiencies, all for a person, disqualifying until fixed");
  assert.deepEqual([...waitingOn(waiting)], [["No PI", "Name the PI"]]);
  assert.equal(waitingOn([{ finding: "x" }, null, "y"]).size, 0);
  assert.equal(waitingOn(undefined).size, 0);
});

test("a round of fixes reads as its number, its draft and what became of each finding (PRO-973)", () => {
  const fixes = [{ finding: "No schedule", fixed: true, how: "Added Table 2" }, { finding: "No price", fixed: false, how: "Give the price" },
    { finding: "No PI", fixed: false, how: "" }, "odd"];
  assert.deepEqual(fixRound({ round: 2, draft: "draft_v2.2.md", fixes }),
    { number: 2, draft: "draft_v2.2.md", fixes: fixes.slice(0, 3), fixed: 1, person: 1 });
  assert.equal(fixRound({ passes: [] }), null);
  assert.deepEqual(fixRound({ round: 1 }), { number: 1, draft: "", fixes: [], fixed: 0, person: 0 });
});

test("the card's status tag is the state's word, capitalized, in its color (WV11, WV17)", () => {
  assert.deepEqual(statusTag("your turn"), { text: "Your turn", tone: "accent" });
  assert.deepEqual(statusTag("budget reached"), { text: "Budget reached", tone: "accent" });
  assert.deepEqual(statusTag("working"), { text: "Working", tone: "working" });
  assert.deepEqual(statusTag("queued"), { text: "Queued", tone: "working" });
  assert.deepEqual(statusTag("done"), { text: "Done", tone: "done" });
  assert.deepEqual(statusTag("stopped"), { text: "Stopped", tone: "done" });
  assert.deepEqual(statusTag("waiting on David Wood"), { text: "Waiting on David Wood", tone: "done" });
  assert.deepEqual(statusTag("failed"), { text: "Failed", tone: "conflict" });
});

test("the header's buttons are the step's decisions in order, the no-gos moving into Add material or stop (WV12)", () => {
  const owner = { pursuitState: "working", decide: true };
  assert.deepEqual(headerChoices(actionsFor(row("discovery"), owner)), ["approve", "ask_changes"]);
  assert.deepEqual(headerChoices(actionsFor(row("go_no_go"), owner)), ["go", "go_with_conditions", "ask_changes"]);
  assert.deepEqual(headerChoices(actionsFor(row("submit"), owner)), ["submit"]);
  assert.deepEqual(headerChoices(actionsFor(row("outline", { state: "working" }), owner)), []);
  assert.deepEqual(headerChoices(actionsFor(row("discovery"), { pursuitState: "working", decide: false })), []);
});

test("Add material or stop holds Add material and the stop the step allows; alone, it reads Add material (WV12)", () => {
  const owner = { pursuitState: "working", decide: true };
  const working = { contribute: true, pursuitState: "working" };
  assert.deepEqual(materialMenu(actionsFor(row("discovery"), owner), working), { label: "Add material or stop", items: ["material", "stop_no_go"] });
  assert.deepEqual(materialMenu(actionsFor(row("go_no_go"), owner), working), { label: "Add material or stop", items: ["material", "no_go"] });
  assert.deepEqual(materialMenu(actionsFor(row("outline"), owner), working), { label: "Add material", items: ["material"] });
  assert.deepEqual(materialMenu(actionsFor(row("discovery"), { ...owner, decide: false }), working), { label: "Add material", items: ["material"] });
  assert.equal(materialMenu(actionsFor(row("discovery"), owner), { contribute: false, pursuitState: "working" }), null);
  assert.equal(materialMenu(actionsFor(row("discovery"), { ...owner, pursuitState: "submitted" }), { contribute: true, pursuitState: "submitted" }), null);
});

test("a gate review's footer takes its time and spend from the review's own entries in the step's phases (WV15, A7)", () => {
  const phases = JSON.stringify([
    { label: "reading the record", seconds: 9, cost: 0 }, { label: "building outline", seconds: 120, cost: 0.4 },
    { label: "pink team review", seconds: 48.2, cost: 0.061 },
    { label: "review 1 of 3: External evaluator", seconds: 120, cost: 0.3 }, { label: "review 2 of 3: Second independent evaluator", seconds: 100, cost: 0.25 },
    { label: "review 3 of 3: Velocity leadership", seconds: 90, cost: 0.2 }, { label: "gold team review", seconds: 30, cost: 0.05 },
  ]);
  assert.deepEqual(gateSpend("pink", phases), { seconds: 48, cost: 0.06 });
  assert.deepEqual(gateSpend("red", phases), { seconds: 220, cost: 0.55 });   // the two evaluators, not leadership
  assert.deepEqual(gateSpend("gold", phases), { seconds: 30, cost: 0.05 });
  assert.equal(gateSpend("blue", phases), null);
  const again = JSON.stringify([{ label: "fixing what the reviews found", seconds: 200, cost: 1 }, { label: "review 1 of 2: External evaluator", seconds: 60, cost: 0.2 },
    { label: "review 2 of 2: Second independent evaluator", seconds: 40, cost: 0.1 }]);
  assert.deepEqual(gateSpend("red", again), { seconds: 100, cost: 0.3 });   // the second look, after a round of fixes (PRO-973)
  assert.equal(gateSpend("pink", null), null);
  assert.equal(gateSpend("pink", "not json"), null);
});

test("a gate review links to the files it saved: its own review, or for the Red team each evaluator's (WV15)", () => {
  const files = JSON.stringify([
    { name: "Outline", local: "p/outline.md" }, { name: "Pink team review", local: "p/pink.md", link: "https://drive.example/pink" },
    { name: "Review 1, External evaluator", local: "p/review_1.md", link: "https://drive.example/r1" },
    { name: "Review 2, Second independent evaluator", local: "p/review_2.md" },
    { name: "Review 3, Velocity leadership", local: "p/review_3.md" }, { name: "Gold team review", local: "p/gold.md" },
  ]);
  assert.deepEqual(gateFiles("pink", files), [{ name: "Pink team review", local: "p/pink.md", link: "https://drive.example/pink" }]);
  assert.deepEqual(gateFiles("red", files).map((f) => f.name), ["Review 1, External evaluator", "Review 2, Second independent evaluator"]);
  assert.deepEqual(gateFiles("gold", files).map((f) => f.name), ["Gold team review"]);
  assert.deepEqual(gateFiles("white_glove", files), []);
  assert.deepEqual(gateFiles("blue", null), []);
});

test("the owner moves a draft past a gate and stops it from the workspace's menu, as Proposals' rows did (PV4, B2)", () => {
  assert.deepEqual(draftMoves({ owner: true, pursuitState: "working", nextGate: "blue" }), ["next_gate", "stop_draft"]);
  assert.deepEqual(draftMoves({ owner: true, pursuitState: "working", nextGate: null }), ["stop_draft"]);   // past the last gate
  assert.deepEqual(draftMoves({ owner: false, pursuitState: "working", nextGate: "blue" }), []);
  assert.deepEqual(draftMoves({ owner: true, pursuitState: "submitted", nextGate: "blue" }), []);
});

test("the bar under the stage track says where the color teams stand (PRO-975)", () => {
  assert.equal(teamsLine({ done: 5, of: 5, newest: { name: "Gold team", word: "fix first" }, open: 1, tasks: 8 }),
    "5 of 5 teams. Gold team: fix first. 1 still open in the text, 8 tasks for people.");
  assert.equal(teamsLine({ done: 4, of: 5, newest: { name: "Gold team", word: "submit" }, open: 0, tasks: 1 }),
    "4 of 5 teams. Gold team: submit. Nothing left for the text to fix, 1 task for people.");
  assert.equal(teamsLine({ done: 1, of: 5, newest: { name: "Blue team", word: "passed" }, open: null, tasks: 0 }), "1 of 5 teams. Blue team: passed.");
  assert.equal(teamsLine({ done: 5, of: 5, newest: null, open: null, tasks: 0 }), "5 of 5 teams.");
});

test("Discovery's tasks name what it reads and what it leaves to you (PRO-957)", () => {
  assert.deepEqual(DISCOVERY_TASKS.slice(0, 3).map((t) => t.label),
    ["Read the call's saved page", "Read the call's files", "Find the parent instructions"]);
  assert.match(STEPS[0].purpose, /the files in the draft's Drive folder/);
  assert.match(STEPS[0].purpose, /cannot open the portal/);
});

test("a call's attachments as the scan kept them: SAM.gov's links, Vulcan SOF's names, Space Florida's names and links (PRO-957)", () => {
  assert.deepEqual(knownAttachments({ samgov_attachments: ["https://sam.gov/a/download", "https://sam.gov/b/download"] }),
    [{ name: "Attachment 1", url: "https://sam.gov/a/download" }, { name: "Attachment 2", url: "https://sam.gov/b/download" }]);
  assert.deepEqual(knownAttachments({ vulcan_documents: ["Solicitation", "Pricing template"] }),
    [{ name: "Solicitation", url: null }, { name: "Pricing template", url: null }]);
  assert.deepEqual(knownAttachments({ doe_documents: [{ name: "Topics.pdf", url: "https://hub.example/topics.pdf" }] }),
    [{ name: "Topics.pdf", url: "https://hub.example/topics.pdf" }]);
  assert.deepEqual(knownAttachments({ nstxl_documents: [{ name: "RFS.pdf", url: "https://nstxl.example/rfs.pdf" }] }),
    [{ name: "RFS.pdf", url: "https://nstxl.example/rfs.pdf" }]);
  assert.deepEqual(knownAttachments({ spacefl_document_links: [{ name: "RFP", url: "https://cdn.example/rfp.pdf" }] }),
    [{ name: "RFP", url: "https://cdn.example/rfp.pdf" }]);
  assert.deepEqual(knownAttachments('{"samgov_attachments": ["https://sam.gov/x"]}'), [{ name: "Attachment 1", url: "https://sam.gov/x" }]);
  assert.deepEqual(knownAttachments(null), []);
  assert.deepEqual(knownAttachments("not json"), []);
});
