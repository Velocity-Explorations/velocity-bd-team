import { test } from "node:test";
import assert from "node:assert/strict";
import { dayMonth, daysLeftText, draftTurn, homeStepLine, kindsLine, nextDueLine, portalLogo, scanLate, shortWhen, topTenOrder } from "./home.ts";

test("days left reads as words", () => {
  assert.equal(daysLeftText(null), "");
  assert.equal(daysLeftText(0), "closes today");
  assert.equal(daysLeftText(1), "1 day left");
  assert.equal(daysLeftText(402), "402 days left");
  assert.equal(daysLeftText(-1), "closed yesterday");
  assert.equal(daysLeftText(-3), "closed 3 days ago");
});

test("the requests waiting, by kind, in a few words", () => {
  assert.equal(kindsLine([]), "");
  assert.equal(kindsLine(["keyword_change", "scan"]), "a keyword change, a scan");
  assert.equal(kindsLine(["scan", "scan", "rereview"]), "2 scans, a re-review");
  assert.equal(kindsLine(["fault_report", "draft", "mystery"]), "a fault report, a draft, a mystery request");
});

test("a day and month in the dashboard's zone", () => {
  assert.equal(dayMonth(new Date("2026-11-11T05:00:00Z"), "America/Denver"), "10 Nov");
  assert.equal(dayMonth(new Date("2026-11-11T12:00:00Z"), "America/Denver"), "11 Nov");
});

test("each portal shows its logo, or an initials tile when it has none", () => {
  assert.deepEqual(portalLogo("SAM.gov"), { src: "/logos/sam-gov.png" });
  assert.deepEqual(portalLogo("SSC Front Door"), { src: "/logos/ssc.png" });
  assert.deepEqual(portalLogo("NASA Forecast"), { src: "/logos/nasa.png" });
  assert.deepEqual(portalLogo("DOE SBIR"), { initials: "DOE" });
  assert.deepEqual(portalLogo("Space Florida"), { initials: "SF" });
  assert.deepEqual(portalLogo("APFIT"), { initials: "AP" });
  assert.deepEqual(portalLogo("Somewhere New"), { initials: "SN" });
});

test("Top 10 keeps the brief's order and drops calls the ledger no longer has", () => {
  assert.deepEqual(topTenOrder(["c", "a", "zz", "b"], new Set(["a", "b", "c"])), ["c", "a", "b"]);
  assert.deepEqual(topTenOrder([], new Set(["a"])), []);
});

test("Home's Drafting card says when the next draft is due", () => {
  assert.equal(nextDueLine([12, null, 5, 30]), "next due in 5 days");
  assert.equal(nextDueLine([1]), "next due in 1 day");
  assert.equal(nextDueLine([0, 3]), "next due today");
  assert.equal(nextDueLine([-2, 4]), "next due in 4 days");   // a past deadline is not the next one
  assert.equal(nextDueLine([null]), "");
  assert.equal(nextDueLine([]), "");
});

test("whose turn a draft is, for the viewer: theirs, Claude's or someone else's (HV3, C1)", () => {
  const names = ["David Wood"];
  assert.equal(draftTurn({ step_state: "ready", owner: "David Wood" }, names), "you");
  assert.equal(draftTurn({ step_state: "ready", owner: "Shaun Jones" }, names), "others");
  assert.equal(draftTurn({ step_state: "working", owner: "David Wood" }, names), "claude");
  assert.equal(draftTurn({ step_state: "queued", owner: "Shaun Jones" }, names), "claude");
  assert.equal(draftTurn({ step_state: "blocked", owner: "David Wood" }, names), "others");
  assert.equal(draftTurn({ step_state: null, owner: null }, names), "others");
});

test("a draft's step in a few words: the ask on your turn, the percent while Claude works (HV3)", () => {
  assert.equal(homeStepLine("Step 5, Outline", "you", null), "Outline: approve or ask for changes");
  assert.equal(homeStepLine("Step 6, First draft", "claude", 40), "First draft, 40%");
  assert.equal(homeStepLine("Step 6, First draft", "claude", null), "First draft");
  assert.equal(homeStepLine("Step 9, Final checks", "others", null), "Final checks");
  assert.equal(homeStepLine("Go or no-go gate", "you", null), "Go or no-go: your call");
  assert.equal(homeStepLine("", "others", null), "Not started");
});

test("the last scan is late when it failed or is over 8 days old, since the scan runs weekly (HV2, 9 Dec 2026)", () => {
  const now = new Date("2026-12-09T12:00:00Z");
  assert.equal(scanLate({ status: "completed", started_at: "2026-12-09T06:00:00Z", finished_at: "2026-12-09T06:30:00Z" }, now), false);
  assert.equal(scanLate({ status: "completed", started_at: "2026-12-08T06:00:00Z", finished_at: "2026-12-08T06:30:00Z" }, now), false);
  assert.equal(scanLate({ status: "completed", started_at: "2026-12-01T13:00:00Z", finished_at: "2026-12-01T13:30:00Z" }, now), false);
  assert.equal(scanLate({ status: "completed", started_at: "2026-11-30T06:00:00Z", finished_at: "2026-11-30T06:30:00Z" }, now), true);
  assert.equal(scanLate({ status: "error", started_at: "2026-12-09T06:00:00Z", finished_at: null }, now), true);
  assert.equal(scanLate({ status: "skipped_timeout", started_at: "2026-12-09T06:00:00Z", finished_at: null }, now), true);
  assert.equal(scanLate(null, now), true);
});

test("a moment as a short day and time in the team's zone (HV2, C5)", () => {
  assert.equal(shortWhen("2026-12-08T11:06:00Z", "America/New_York"), "Dec 8, 06:06");
  assert.equal(shortWhen(null, "America/New_York"), "");
});
