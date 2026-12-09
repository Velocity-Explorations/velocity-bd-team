import assert from "node:assert/strict";
import { test } from "node:test";
import {
  byResult, dayOf, fiscalYear, HOW_COUNTED, inPeriod, measures, percent, periodChoices, periodStart, pickPeriod, pickResult, pursuitResult,
  isDecided, quarters, registerPortal, registerResult, registerSlug, registerType, registerWaiting, resultCounts, resultTone, sortSubmissions,
  submittedLine, withoutFiled, type Submission,
} from "./outcomes.ts";

const TODAY = "2026-12-02";

function sub(key: string, submitted: string | null, result: Submission["result"], source: Submission["source"] = "register"): Submission {
  return { key, title: `Submission ${key}`, portal: "SAM.gov", type: "Solicitation", submitted, result, source };
}

test("a result recorded here is its own word; without one, waiting until its expected date, then no answer", () => {
  assert.equal(pursuitResult({ result: "won", expectedBy: null }, TODAY), "won");
  assert.equal(pursuitResult({ result: "lost", expectedBy: "2027-01-01" }, TODAY), "lost");
  assert.equal(pursuitResult({ result: "cancelled_by_agency", expectedBy: null }, TODAY), "cancelled by the agency");
  assert.equal(pursuitResult({ result: "withdrawn", expectedBy: null }, TODAY), "withdrawn");
  assert.equal(pursuitResult({ result: null, expectedBy: "2026-12-02" }, TODAY), "waiting");    // due today: still waiting
  assert.equal(pursuitResult({ result: null, expectedBy: "2026-12-01" }, TODAY), "no answer");  // past its expected date
  assert.equal(pursuitResult({ result: null, expectedBy: null }, TODAY), "waiting");
});

test("a pursuit filed in the Register takes the Register's outcome until a result is recorded here", () => {
  assert.equal(pursuitResult({ result: null, expectedBy: "2026-12-01", registerOutcome: "won" }, TODAY), "won");
  assert.equal(pursuitResult({ result: null, expectedBy: "2027-01-01", registerOutcome: "pending" }, TODAY), "waiting");
  assert.equal(pursuitResult({ result: "lost", expectedBy: null, registerOutcome: "won" }, TODAY), "lost");   // recorded here wins
  assert.equal(pursuitResult({ result: null, expectedBy: "2026-12-01", registerOutcome: null }, TODAY), "no answer");
});

test("a Register date counts only as a day; anything else is undated", () => {
  assert.equal(dayOf("2026-03-14"), "2026-03-14");
  assert.equal(dayOf("2026-03-14T10:00:00Z"), "2026-03-14");
  assert.equal(dayOf("March 2026"), null);
  assert.equal(dayOf(""), null);
  assert.equal(dayOf(null), null);
});

test("a Register row filed from a pursuit recorded here is listed once, as the pursuit", () => {
  const register = [{ submission_id: "S-1" }, { submission_id: "S-2" }, { submission_id: "S-3" }];
  assert.deepEqual(withoutFiled(register, ["S-2", null]).map((r) => r.submission_id), ["S-1", "S-3"]);
  assert.deepEqual(withoutFiled(register, []).map((r) => r.submission_id), ["S-1", "S-2", "S-3"]);
});

test("a Register row keeps its outcome's word; with none, waiting for 90 days after it went in, then no answer", () => {
  assert.equal(registerResult({ outcome: "won", submitted: "2025-01-10" }, TODAY), "won");
  assert.equal(registerResult({ outcome: "lost", submitted: null }, TODAY), "lost");
  assert.equal(registerResult({ outcome: "no_award", submitted: null }, TODAY), "no award");
  assert.equal(registerResult({ outcome: "not_submitted", submitted: null }, TODAY), "not submitted");
  assert.equal(registerResult({ outcome: "pending", submitted: "2024-01-01" }, TODAY), "waiting");
  assert.equal(registerResult({ outcome: "shortlisted", submitted: "2024-01-01" }, TODAY), "waiting");
  assert.equal(registerResult({ outcome: null, submitted: "2026-09-04" }, TODAY), "waiting");     // 89 days ago
  assert.equal(registerResult({ outcome: null, submitted: "2026-09-03" }, TODAY), "no answer");   // 90 days ago
  assert.equal(registerResult({ outcome: null, submitted: null }, TODAY), "no answer");          // no date: long past
});

test("the periods: the last 12 months, the last 90 days, the fiscal year and all time", () => {
  assert.equal(pickPeriod(undefined), "12m");
  for (const p of ["12m", "90d", "fy", "all"] as const) assert.equal(pickPeriod(p), p);
  assert.equal(pickPeriod("week"), "12m");
  assert.deepEqual(periodChoices(TODAY).map((c) => c.label), ["Last 12 months", "Last 90 days", "FY27", "All time"]);
  assert.equal(periodStart("12m", TODAY), "2025-12-02");
  assert.equal(periodStart("90d", TODAY), "2026-09-03");
  assert.equal(periodStart("fy", TODAY), "2026-10-01");
  assert.equal(periodStart("all", TODAY), null);
  assert.deepEqual(fiscalYear("2026-09-30"), { label: "FY26", start: "2025-10-01", end: "2026-09-30" });
  assert.deepEqual(fiscalYear("2026-10-01"), { label: "FY27", start: "2026-10-01", end: "2027-09-30" });
});

test("a period holds the days from its start to today, both included", () => {
  assert.equal(inPeriod("2025-12-02", "2025-12-02", TODAY), true);
  assert.equal(inPeriod("2025-12-01", "2025-12-02", TODAY), false);
  assert.equal(inPeriod(TODAY, "2025-12-02", TODAY), true);
  assert.equal(inPeriod(null, "2025-12-02", TODAY), false);   // an undated submission shows under All time only
  assert.equal(inPeriod(null, null, TODAY), true);
});

test("the measures: win rate over won and lost, submission rate over drafts started, stops, and waiting", () => {
  const rows = [
    sub("w1", "2026-03-01", "won"), sub("w2", "2026-04-01", "won", "here"),
    sub("l1", "2026-05-01", "lost"), sub("na", "2026-01-01", "no answer"), sub("wt", "2026-11-20", "waiting", "here"),
    sub("wd", "2026-02-01", "withdrawn"),
  ];
  const drafts = [
    { created: "2026-02-01", state: "submitted" }, { created: "2026-06-01", state: "submitted" },
    { created: "2026-07-01", state: "closed" }, { created: "2026-08-01", state: "no_go" }, { created: "2026-11-01", state: "working" },
    { created: "2025-06-01", state: "submitted" },   // started before the period
  ];
  const m = measures(rows, drafts, "2025-12-02", TODAY);
  assert.deepEqual(m, { won: 2, lost: 1, winRate: 2 / 3, started: 5, submitted: 2, submissionRate: 2 / 5, stopped: 1, waiting: 1 });
  assert.equal(percent(m.winRate), "67%");   // whole percents everywhere (SV6)
  assert.equal(percent(0.625), "63%");
  assert.equal(percent(0), "0%");
  assert.equal(percent(1), "100%");
  assert.equal(percent(null), "n/a");
  assert.deepEqual(measures([], [], null, TODAY), { won: 0, lost: 0, winRate: null, started: 0, submitted: 0, submissionRate: null, stopped: 0, waiting: 0 });
});

test("the result filter: All, Waiting, No answer, Lost and Won", () => {
  const rows = [sub("a", "2026-01-01", "won"), sub("b", "2026-01-02", "no answer"), sub("c", "2026-01-03", "withdrawn")];
  assert.equal(pickResult(undefined), "all");
  assert.equal(pickResult("no-answer"), "no-answer");
  assert.equal(pickResult("maybe"), "all");
  assert.deepEqual(byResult(rows, "all").map((r) => r.key), ["a", "b", "c"]);
  assert.deepEqual(byResult(rows, "no-answer").map((r) => r.key), ["b"]);
  assert.deepEqual(byResult(rows, "won").map((r) => r.key), ["a"]);
});

test("submitted and won by calendar quarter, for one year", () => {
  const rows = [
    sub("a", "2026-01-15", "won"), sub("b", "2026-02-20", "lost"), sub("c", "2026-05-01", "waiting"),
    sub("d", "2026-12-01", "won"), sub("e", "2025-12-31", "won"), sub("f", null, "won"),
  ];
  assert.deepEqual(quarters(rows, 2026), [
    { quarter: 1, submitted: 2, won: 1 }, { quarter: 2, submitted: 1, won: 0 }, { quarter: 3, submitted: 0, won: 0 }, { quarter: 4, submitted: 1, won: 1 },
  ]);
});

test("how these are counted says each rule as David set it", () => {
  const text = HOW_COUNTED.join(" ");
  for (const rule of ["won over won plus lost", "No answer is not counted as lost", "drafts submitted over drafts started",
    "closed with Stop", "no-go", "90 days", "calendar quarters", "No dollar figures"]) {
    assert.ok(text.includes(rule), rule);
  }
});

test("submissions sort by the day they went in, newest first by default, undated last either way", () => {
  const rows = [sub("b", "2026-02-01", "won"), sub("u", null, "lost"), sub("a", "2026-05-01", "won"), sub("c", "2026-02-01", "lost")];
  assert.deepEqual(sortSubmissions(rows, "desc").map((r) => r.key), ["a", "b", "c", "u"]);
  assert.deepEqual(sortSubmissions(rows, "asc").map((r) => r.key), ["b", "c", "a", "u"]);
  assert.deepEqual(rows.map((r) => r.key), ["b", "u", "a", "c"]);   // the input is left as it was
});

test("each result filter's count", () => {
  const rows = [sub("a", null, "won"), sub("b", null, "won"), sub("c", null, "no answer"), sub("d", null, "withdrawn"), sub("e", null, "waiting")];
  assert.deepEqual(resultCounts(rows), { all: 5, waiting: 1, "no-answer": 1, lost: 0, won: 2 });
});

test("Home's results card says how many went in during the period, leaving out rows never submitted", () => {
  const rows = [sub("a", "2026-11-01", "won"), sub("b", "2026-10-01", "waiting"), sub("c", null, "not submitted")];
  assert.equal(submittedLine(rows, "12m", TODAY), "2 submitted in the last 12 months.");
  assert.equal(submittedLine(rows.slice(0, 1), "90d", TODAY), "1 submitted in the last 90 days.");
  assert.equal(submittedLine(rows, "fy", TODAY), "2 submitted in FY27.");
  assert.equal(submittedLine(rows, "all", TODAY), "2 submitted, all time.");
});

test("a result reads as a word: won in green, lost and no answer in grey, waiting in white (SV1)", () => {
  assert.deepEqual((["won", "lost", "no answer", "waiting", "no award", "withdrawn"] as const).map(resultTone),
    ["approve", "ink-2", "ink-3", "ink", "ink-3", "ink-3"]);
});

test("the Register's portal and type codes read as Calls names them, and back for the Portals filter (PRO-952)", () => {
  assert.equal(registerPortal("dsip"), "DSIP");
  assert.equal(registerPortal("sam-gov"), "SAM.gov");
  assert.equal(registerPortal("vulcan-sof"), "Vulcan SOF");
  assert.equal(registerPortal("dhs-sbir"), "DHS SBIR");
  assert.equal(registerPortal("SAM.gov"), "SAM.gov");   // a name already
  assert.equal(registerPortal(null), null);
  assert.equal(registerType("sbir_1"), "SBIR Phase I");
  assert.equal(registerType("sbir_2"), "SBIR Phase II");
  assert.equal(registerType("white_paper"), "White paper");
  assert.equal(registerType("Proposal"), "Proposal");
  assert.equal(registerType(null), null);
  assert.equal(registerSlug("DSIP"), "dsip");
  assert.equal(registerSlug("SAM.gov"), "sam-gov");
  assert.equal(registerSlug("Somewhere new"), "Somewhere new");
});

test("Results lists decided submissions only: not waiting, and not a Register row that was never submitted (PV6, PRO-952)", () => {
  assert.equal(isDecided("won"), true);
  assert.equal(isDecided("no answer"), true);
  assert.equal(isDecided("withdrawn"), true);
  assert.equal(isDecided("waiting"), false);
  assert.equal(isDecided("not submitted"), false);
});

test("a Register submission waiting on a result is expected 90 days after it went in (PRO-952)", () => {
  assert.deepEqual(registerWaiting("2026-11-19", "2026-12-09"), { expected: "2027-02-17", days: 20 });
  assert.deepEqual(registerWaiting(null, "2026-12-09"), { expected: null, days: null });
});
