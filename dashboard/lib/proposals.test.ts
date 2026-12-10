import { test } from "node:test";
import assert from "node:assert/strict";
import { PROPOSAL_QUICK, pickProposalQuick, withQuick, yourTurnCount, type ProposalQuick,
  draftPageCallId,
  draftBadge,
  draftBlock,
  draftFormat,
  folderName,
  overdueCount,
  overdueFirst,
  proposalCards,
  pushDate,
  startedNotice,
  resultExpected,
  resultWord,
  sortIntoViews,
  startRefusal,
  stepLine,
  stepLabel,
  stepStateWords,
  waitingDays,
  workerReadiness,
  type ProposalCall,
} from "./proposals.ts";

function call(id: string, over: Partial<ProposalCall> = {}): ProposalCall {
  return {
    id, portal: "SAM.gov", title: id, url: null, type: null, department: null, naics_code: null, set_aside: null,
    due_date: "2026-11-10", days_left: 13, default_result_by: "2027-02-08", extra: null, listing: null, ai_verdict: "yes", ai_reasoning: null,
    human_status: "pursue", human_by: "David Wood", human_at: "2026-10-20T10:00:00Z",
    pursuit_id: null, owner: null, pursuit_state: null, current_step: null, step_state: null, drive_folder_id: null,
    submitted_at: null, submitted_by: null, confirmation_number: null, result_expected_by: null, result_expected_source: null, debrief: null, next_time: null,
    result: null, result_at: null, review_stage: null, blocker: null, pursuit_created_at: null, submission_id: null,
    ...over,
  };
}

const NOW = new Date("2026-10-28T12:00:00Z");

test("pursued, drafting and submitted calls fall into the four views; Closing in 14 days is a quick filter on two (P1 to P5, PV1)", () => {
  const rows = [
    call("to-draft-soon"),
    call("to-draft-later", { days_left: 40 }),
    call("past-deadline", { days_left: -2 }),
    call("drafting", { pursuit_id: 1, pursuit_state: "working", current_step: "outline", step_state: "ready", days_left: 5 }),
    call("submitted", { human_status: "submitted", human_at: "2026-10-20T10:00:00Z" }),
    call("submitted-drafted", { human_status: "submitted", pursuit_id: 2, pursuit_state: "submitted", submitted_at: "2026-10-25T10:00:00Z" }),
    call("won", { human_status: "submitted", pursuit_id: 3, pursuit_state: "submitted", result: "won", result_at: "2026-10-27T10:00:00Z" }),
    call("not-relevant", { human_status: "not_relevant" }),
  ];
  const views = sortIntoViews(rows);
  assert.deepEqual(views["to-draft"].map((r) => r.id), ["to-draft-soon", "to-draft-later"]);
  assert.deepEqual(views.drafting.map((r) => r.id), ["drafting"]);
  const at = { today: "2026-10-28", names: [] };
  assert.deepEqual(withQuick(views["to-draft"], ["closing"], at).map((r) => r.id), ["to-draft-soon"]);
  assert.deepEqual(withQuick(views.drafting, ["closing"], at).map((r) => r.id), ["drafting"]);
  assert.deepEqual(views.submitted.map((r) => r.id), ["submitted", "submitted-drafted"]);
  assert.deepEqual(views.results.map((r) => r.id), ["won"]);
});

test("a call that cannot be drafted says why (P2)", () => {
  assert.equal(draftBlock(call("a", { extra: JSON.stringify({ sam_closed: true }) })), "closed");
  assert.equal(draftBlock(call("b", { extra: JSON.stringify({ nstxl_members_only: true }) })), "needs the solicitation first");
  assert.equal(draftBlock(call("c")), null);
});

test("a call past its deadline reads as closed, and To draft and Closing hold no closed call (PRO-923)", () => {
  assert.equal(draftBlock(call("past", { days_left: -1 })), "closed");
  assert.equal(draftBlock(call("today", { days_left: 0 })), null);
  assert.equal(draftBlock(call("no-deadline", { days_left: null })), null);
  const views = sortIntoViews([
    call("open-soon", { days_left: 5 }),
    call("flagged-soon", { days_left: 5, extra: JSON.stringify({ sam_closed: true }) }),
  ]);
  assert.deepEqual(views["to-draft"].map((r) => r.id), ["open-soon"]);
  assert.deepEqual(withQuick(views["to-draft"], ["closing"], { today: "2026-10-28", names: [] }).map((r) => r.id), ["open-soon"]);
});

test("an umbrella or an announcement cannot be drafted, and a call with no kind yet can (PRO-922)", () => {
  assert.equal(draftBlock(call("umbrella", { listing: "Umbrella" })), "an umbrella");
  assert.equal(draftBlock(call("announcement", { listing: "Announcement" })), "an announcement");
  assert.equal(draftBlock(call("call", { listing: "Call" })), null);
  assert.equal(draftBlock(call("unsaid", { listing: null })), null);
  // A closed umbrella says what it is: closing does not make it draftable.
  assert.equal(draftBlock(call("closed-umbrella", { listing: "Umbrella", extra: JSON.stringify({ sam_closed: true }) })), "an umbrella");
});

test("a Drafting row names the running step's phase, its place and its count (PRO-927)", () => {
  assert.equal(stepLine({ step_state: "working", step_phase: "building outline", step_phase_index: 2, step_phase_count: 4 }, "working"),
    "working: building outline, 2 of 4");
  assert.equal(stepLine({ step_state: "working", step_phase: null }, "working"), "working");   // before migration 024
  assert.equal(stepLine({ step_state: "ready", step_phase: "Saving to Drive", step_phase_index: 3, step_phase_count: 3 }, "ready"), "ready");
});

test("steps read as the workspace numbers them, and their states in words (P3, PW2, PW3)", () => {
  assert.equal(stepLabel("discovery"), "Step 1, Discovery");
  assert.equal(stepLabel("requirements"), "Step 4, Requirements and checklist");
  assert.equal(stepLabel("go_no_go"), "Go or no-go gate");
  assert.equal(stepLabel("outline"), "Step 5, Outline");
  assert.equal(stepLabel("final"), "Step 9, Final checks");
  assert.equal(stepLabel("submit"), "Submission packet");
  assert.equal(stepStateWords("ready"), "ready for the owner");
  assert.equal(stepStateWords("queued"), "waiting");
  assert.equal(stepStateWords("working"), "working");
  assert.equal(stepStateWords("failed"), "failed");
  assert.equal(stepStateWords("blocked"), "budget reached");
});

test("days waiting count from the submission, and the result is expected 90 days after the deadline unless found (P4)", () => {
  assert.equal(waitingDays(call("a", { human_status: "submitted", human_at: "2026-10-20T10:00:00Z" }), NOW), 8);
  assert.equal(waitingDays(call("b", { submitted_at: "2026-10-27T13:00:00Z", human_at: "2026-10-01T00:00:00Z" }), NOW), 0);
  assert.deepEqual(resultExpected(call("c"), "2026-10-28"), { date: "2027-02-08", source: "default, 90 days after the deadline", overdue: false });
  assert.deepEqual(
    resultExpected(call("d", { result_expected_by: "2026-10-01", result_expected_source: "Section 6: awards by 1 Oct" }), "2026-10-28"),
    { date: "2026-10-01", source: "Section 6: awards by 1 Oct", overdue: true },
  );
  assert.deepEqual(resultExpected(call("e", { default_result_by: null }), "2026-10-28"), { date: null, source: "no deadline to count from", overdue: false });
});

test("Proposals has four cards; To draft in the accent, Submitted and waiting while a result is overdue (PV1)", () => {
  const cards = proposalCards({
    current: "submitted",
    params: { portal: ["NSTXL"], state: "open", sort: "due" },
    counts: { "to-draft": 0, drafting: 3, submitted: 2, results: 4 },
    yourTurn: 2,
    longestWait: 1,
    overdue: 1,
    results: { won: 1, lost: 1, noAnswer: 2 },
  });
  assert.deepEqual(
    cards.map((c) => [c.label, c.href, c.count, c.description, c.current, c.needsYou]),
    [
      ["To draft", "/proposals?portal=NSTXL&state=open", 0, "pursued, no draft yet", false, true],
      ["Drafting", "/proposals?view=drafting&portal=NSTXL&state=open", 3, "2 waiting on you", false, false],
      ["Submitted and waiting", "/proposals/submitted?portal=NSTXL&state=open", 2, "1 result overdue", true, true],
      ["Results", "/proposals/results?portal=NSTXL&state=open", 4, "1 won, 1 lost, 2 no answer", false, false],
    ],
  );
  const empty = proposalCards({
    current: "to-draft", params: {}, counts: { "to-draft": 0, drafting: 0, submitted: 0, results: 0 },
    yourTurn: 0, longestWait: 0, overdue: 0, results: { won: 0, lost: 0, noAnswer: 0 },
  });
  assert.deepEqual(empty.map((c) => c.description), ["pursued, no draft yet", "none waiting on you", "none waiting", "no results yet"]);
});

test("Proposals' quick filters: Closing in 14 days, Your turn and Result overdue, each on its views (PV2)", () => {
  assert.deepEqual(PROPOSAL_QUICK, { "to-draft": ["closing"], drafting: ["closing", "your-turn"], submitted: ["overdue"], results: [] });
  assert.deepEqual(pickProposalQuick(["your-turn", "closing", "overdue", "x"], "drafting"), ["closing", "your-turn"]);
  assert.deepEqual(pickProposalQuick("your-turn", "to-draft"), []);
  const rows = [
    call("a", { days_left: 3 }), call("b", { days_left: 30 }), call("c", { days_left: -1 }),
    call("d", { days_left: 10, step_state: "ready", owner: "David Wood" }), call("e", { days_left: 10, step_state: "ready", owner: "Shaun Jones" }),
  ];
  const keep = (quick: ProposalQuick[]) => withQuick(rows, quick, { today: "2026-10-28", names: ["David Wood"] }).map((r) => r.id);
  assert.deepEqual(keep(["closing"]), ["a", "d", "e"]);
  assert.deepEqual(keep(["closing", "your-turn"]), ["d"]);
  assert.deepEqual(keep([]), ["a", "b", "c", "d", "e"]);
  const late = [call("f", { result_expected_by: "2026-10-01" }), call("g", { result_expected_by: "2026-12-01" })];
  assert.deepEqual(withQuick(late, ["overdue"], { today: "2026-10-28", names: [] }).map((r) => r.id), ["f"]);
  assert.equal(yourTurnCount(rows, ["David Wood"]), 1);
});

test("a call's draft badge says where its draft stands (DB1, DB2)", () => {
  const p = (over: object) => ({ pursuit_state: "working", current_step: "discovery", step_state: "queued", submitted_at: null, ...over });
  assert.deepEqual(draftBadge(p({})), { text: "draft started", tone: "grey" });   // draft badges are grey (SV1)
  assert.deepEqual(draftBadge(p({ current_step: "outline", step_state: "ready" })), { text: "step 5", tone: "grey" });
  assert.deepEqual(draftBadge(p({ current_step: "go_no_go", step_state: "ready" })), { text: "Go or no-go", tone: "grey" });
  assert.deepEqual(draftBadge(p({ current_step: "submit", step_state: "ready" })), { text: "draft finished", tone: "grey" });
  assert.deepEqual(draftBadge(p({ pursuit_state: "submitted", submitted_at: "2026-10-25T10:00:00Z" })), { text: "submitted 2026-10-25", tone: "grey" });
  assert.deepEqual(draftBadge(p({ pursuit_state: "no_go" })), { text: "no-go", tone: "grey" });
  assert.deepEqual(draftBadge(p({ pursuit_state: "closed" })), { text: "draft closed", tone: "grey" });
});

test("Start the draft is refused with the reason (P2, P6, P8)", () => {
  const call = (over: object) => ({ human_status: "pursue", extra: null, ...over });
  assert.equal(startRefusal(call({}), null, "ready"), null);
  assert.equal(startRefusal(call({}), null, "offline"), null);
  assert.equal(startRefusal(call({}), null, "not set up"), "Drafting is not set up yet.");
  assert.equal(startRefusal(call({ human_status: "not_relevant" }), null, "ready"), "This call is marked Not relevant.");
  assert.equal(startRefusal(call({ human_status: null }), null, "ready"), "Choose Pursue for this call first.");
  assert.equal(
    startRefusal(call({}), { owner: "Shaun Jones", created_at: "2026-10-27T15:00:00Z" }, "ready"),
    "This call already has a draft, started by Shaun Jones on 2026-10-27.",
  );
  assert.equal(startRefusal(call({ extra: JSON.stringify({ sam_closed: true }) }), null, "ready"), "This call is closed.");
  assert.equal(
    startRefusal(call({ extra: JSON.stringify({ nstxl_members_only: true }) }), null, "ready"),
    "This call needs its solicitation first: its page is members only, so the worker cannot read it.",
  );
  assert.equal(startRefusal(call({ listing: "Umbrella" }), null, "ready"), "This is an umbrella: start the draft on one of its calls.");
  assert.equal(startRefusal(call({ listing: "Announcement" }), null, "ready"), "This is an announcement: there is nothing to submit yet.");
  assert.equal(startRefusal(call({ listing: "Call" }), null, "ready"), null);
  assert.equal(startRefusal(call({ days_left: -1 }), null, "ready"), "This call is closed.");   // PRO-923
  assert.equal(startRefusal(call({ days_left: 0 }), null, "ready"), null);
});

test("drafting is set up once the worker has been seen, and it is offline after ten minutes without a beat", () => {
  assert.equal(workerReadiness(null, NOW), "not set up");
  assert.equal(workerReadiness({ seen_at: "2026-10-28T11:55:00Z", state: "idle" }, NOW), "ready");
  assert.equal(workerReadiness({ seen_at: "2026-10-28T11:00:00Z", state: "working" }, NOW), "offline");
  assert.equal(workerReadiness({ seen_at: "2026-10-28T11:59:00Z", state: "stopped" }, NOW), "offline");
});

test("a draft's format starts from the call's type, and its folder follows the Library's naming", () => {
  assert.equal(draftFormat("Sources Sought"), "RFI response");
  assert.equal(draftFormat("RFI"), "RFI response");
  assert.equal(draftFormat("SBIR or STTR"), "SBIR or STTR technical volume");
  assert.equal(draftFormat("STTR cycle"), "SBIR or STTR technical volume");
  assert.equal(draftFormat("White paper"), "White paper");
  assert.equal(draftFormat("Solicitation"), "Full proposal");
  assert.equal(draftFormat(null), "White paper");
  assert.equal(folderName("2026-10-28", "SAM.gov", "RFI-FY27-SI Powered Communications and Video Intelligence"),
    "02 Submissions/2026-10-28_sam-gov_rfi-fy27-si-powered-communications/");
  assert.equal(folderName("2026-10-28", "SSC Front Door", "A"), "02 Submissions/2026-10-28_ssc-front-door_a/");
});


test("overdue results come first, the rest keep their order (P4)", () => {
  const rows = [
    call("waiting", { human_status: "submitted", result_expected_by: "2027-01-10" }),
    call("late-2", { human_status: "submitted", result_expected_by: "2026-10-20" }),
    call("late-1", { human_status: "submitted", result_expected_by: "2026-09-01" }),
    call("default-late", { human_status: "submitted", result_expected_by: null, default_result_by: "2026-10-01" }),
  ];
  assert.deepEqual(overdueFirst(rows, "2026-10-28").map((r) => r.id), ["late-1", "default-late", "late-2", "waiting"]);
  assert.equal(overdueCount(rows, "2026-10-28"), 3);
});

test("No news yet moves the date on, and results read in words", () => {
  assert.equal(pushDate("2027-02-22", 30), "2027-03-24");
  assert.equal(pushDate("2026-12-15", 60), "2027-02-13");
  assert.deepEqual(["won", "lost", "withdrawn", "cancelled_by_agency", "odd"].map(resultWord),
    ["won", "lost", "withdrawn", "cancelled by the agency", "odd"]);
});

test("a draft page's address names its call; the Proposals views and deeper paths do not (9 Nov 2026)", () => {
  assert.equal(draftPageCallId("/proposals/sam-123"), "sam-123");
  assert.equal(draftPageCallId("/proposals/sam-123/"), "sam-123");
  assert.equal(draftPageCallId("/proposals/vulcan%3A42"), "vulcan:42");
  assert.equal(draftPageCallId("/proposals"), null);
  assert.equal(draftPageCallId("/proposals/submitted"), null);
  assert.equal(draftPageCallId("/proposals/results"), null);
  assert.equal(draftPageCallId("/proposals/a/b"), null);
  assert.equal(draftPageCallId("/calls"), null);
  assert.equal(draftPageCallId("/proposals/%E0%A4%A"), null);   // not a valid encoding
});

test("the notice after Start the draft says where the draft shows up (Task 2, 18 Nov 2026)", () => {
  assert.equal(startedNotice("Radar data fusion"),
    "Started the draft for Radar data fusion. Discovery is queued for the worker. Follow it here under Drafting and in its "
    + "workspace; its files go in its own folder in the Proposal Library's 02 Submissions on Drive.");
});
