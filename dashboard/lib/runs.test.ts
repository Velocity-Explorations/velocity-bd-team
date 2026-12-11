import { test } from "node:test";
import assert from "node:assert/strict";
import { isProblem, isStale, PAUSED, pickRunsSort, pickRunsView, portalScan, portalsScanned, runHeadline } from "./runs.ts";

const NOW = new Date("2026-10-28T12:00:00Z");
const run = (status: string, started: string, finished: string | null = null) => ({ status, started_at: started, finished_at: finished });

test("a run still marked running two hours after it started has no finish recorded", () => {
  assert.equal(isStale(run("running", "2026-10-28T09:59:00Z"), NOW), true);
  assert.equal(isStale(run("running", "2026-10-28T11:00:00Z"), NOW), false);
  assert.equal(isStale(run("completed", "2026-10-28T09:00:00Z", "2026-10-28T09:05:00Z"), NOW), false);
});

test("Scan problems are runs that failed, timed out or never finished (PRO-573)", () => {
  assert.equal(isProblem(run("error", "2026-10-28T11:00:00Z", "2026-10-28T11:01:00Z"), NOW), true);
  assert.equal(isProblem(run("skipped_timeout", "2026-10-28T11:00:00Z", "2026-10-28T11:05:00Z"), NOW), true);
  assert.equal(isProblem(run("running", "2026-10-28T08:00:00Z"), NOW), true);
  assert.equal(isProblem(run("running", "2026-10-28T11:30:00Z"), NOW), false);
  assert.equal(isProblem(run("completed", "2026-10-28T11:00:00Z", "2026-10-28T11:01:00Z"), NOW), false);
});

test("each run's headline in words", () => {
  assert.equal(runHeadline(run("completed", "2026-10-28T11:00:00Z", "2026-10-28T11:01:00Z"), NOW), "Completed");
  assert.equal(runHeadline(run("skipped_timeout", "2026-10-28T11:00:00Z"), NOW), "Fetch timed out and was skipped");
  assert.equal(runHeadline(run("error", "2026-10-28T11:00:00Z"), NOW), "Failed");
  assert.equal(runHeadline(run("running", "2026-10-28T11:30:00Z"), NOW), "Running now");
  assert.equal(runHeadline(run("running", "2026-10-28T08:00:00Z"), NOW), "No finish recorded");
});

test("the Started column sorts newest first, or oldest first when asked", () => {
  assert.equal(pickRunsSort(undefined), "desc");
  assert.equal(pickRunsSort("asc"), "asc");
  assert.equal(pickRunsSort(["asc", "desc"]), "asc");
  assert.equal(pickRunsSort("sideways"), "desc");
});

// ------------------------------------------------------------------ the newest scan of each portal (Task 6, 18 Nov 2026)

const scan = (status: string, started: string, counts: string | null, finished: string | null = started) =>
  ({ portal: "P", status, started_at: started, finished_at: finished, stage_counts: counts });

test("a portal's newest scan gives its counts, and a scan that read something and finished needs nothing", () => {
  assert.deepEqual(portalScan(scan("completed", "2026-10-26T05:00:00Z", '{"fetched": 290, "filtered": 90, "reviewed": 75, "new": 15}'), NOW),
    { fetched: 290, filtered: 90, reviewed: 75, added: 15, flag: "", tone: "grey" });
});

test("a failed, timed out or unfinished scan, one that found nothing, or no scan for over a week is flagged", () => {
  const counts = '{"fetched": 4, "filtered": 0, "reviewed": 0, "new": 0}';
  assert.deepEqual([portalScan(scan("error", "2026-10-26T05:00:00Z", null), NOW).flag, portalScan(scan("error", "2026-10-26T05:00:00Z", null), NOW).tone],
    ["failed", "bad"]);
  assert.equal(portalScan(scan("skipped_timeout", "2026-10-26T05:00:00Z", null), NOW).flag, "timed out");
  assert.equal(portalScan(scan("running", "2026-10-28T09:00:00Z", null, null), NOW).flag, "no finish recorded");
  const running = portalScan(scan("running", "2026-10-28T11:30:00Z", null, null), NOW);
  assert.deepEqual([running.flag, running.tone], ["running now", "grey"]);   // working is grey (SV1)
  const nothing = portalScan(scan("completed", "2026-10-26T05:00:00Z", '{"fetched": 0, "filtered": 0, "reviewed": 0, "new": 0}'), NOW);
  assert.deepEqual([nothing.flag, nothing.tone, nothing.fetched], ["found nothing", "grey", 0]);
  const quiet = portalScan(scan("completed", "2026-10-18T05:00:00Z", counts), NOW);
  assert.deepEqual([quiet.flag, quiet.tone], ["no scan for 10 days", "warn"]);   // at risk: orange
  assert.equal(portalScan(scan("completed", "2026-10-26T05:00:00Z", "not json"), NOW).fetched, null);   // counts unreadable
});

test("Portals scanned counts the portals whose newest scan completed within the weekly scan's 8 days (AV3, C2 as built)", () => {
  const hoursAgo = (h: number) => new Date(NOW.getTime() - h * 3600 * 1000).toISOString();
  const latest = [
    { status: "completed", started_at: hoursAgo(6), finished_at: hoursAgo(5.9) },
    { status: "completed", started_at: hoursAgo(23), finished_at: hoursAgo(22.9) },
    { status: "completed", started_at: hoursAgo(25), finished_at: hoursAgo(24.9) },   // a day ago: the weekly scan
    { status: "completed", started_at: hoursAgo(9 * 24), finished_at: hoursAgo(9 * 24 - 0.1) },   // over 8 days ago
    { status: "skipped_timeout", started_at: hoursAgo(2), finished_at: hoursAgo(1.9) },
    { status: "error", started_at: hoursAgo(2), finished_at: hoursAgo(2) },
    { status: "running", started_at: hoursAgo(1), finished_at: null },
  ];
  assert.deepEqual(portalsScanned(latest, NOW), { clean: 3, total: 7 });
  assert.deepEqual(portalsScanned([], NOW), { clean: 0, total: 0 });
});

test("a scan that read no calls where the one before read some says so, in red (PRO-984)", () => {
  const error = "read no calls, where the scan of 16 Nov read 60. The portal may have changed its page, ask for something new at sign-in, or have nothing open";
  const empty = { ...scan("error", "2026-10-26T05:00:00Z", '{"fetched": 0, "filtered": 0, "reviewed": 0, "new": 0}'), error };
  assert.deepEqual([portalScan(empty, NOW).flag, portalScan(empty, NOW).tone], ["read no calls, where the scan of 16 Nov read 60", "bad"]);
  assert.equal(isProblem(empty, NOW), true);
  assert.equal(portalScan({ ...empty, error: "RuntimeError: the listing. did not load" }, NOW).flag, "failed");
});

test("a paused portal says so, whatever its last scan was, and is not counted as one to scan (PRO-960)", () => {
  assert.deepEqual(Object.keys(PAUSED), ["Vulcan SOF"]);
  const old = { ...scan("error", "2026-09-01T05:00:00Z", '{"fetched": 0}'), portal: "Vulcan SOF" };
  const line = portalScan(old, NOW);
  assert.deepEqual([line.flag, line.tone], [`paused ${PAUSED["Vulcan SOF"]}`, "grey"]);
  assert.deepEqual(portalsScanned([old, scan("completed", "2026-10-26T05:00:00Z", null)], NOW), { clean: 1, total: 1 });
});

test("the run history shows every run unless Problems is chosen (AV3)", () => {
  assert.equal(pickRunsView("problems"), "problems");
  assert.equal(pickRunsView(["problems", "all"]), "problems");
  assert.equal(pickRunsView("all"), "all");
  assert.equal(pickRunsView(undefined), "all");
  assert.equal(pickRunsView("anything"), "all");
});
