import assert from "node:assert/strict";
import { test } from "node:test";
import {
  bandMix, groupCounts, HOW_THE_RANK_IS_BUILT, pickGroup, pickTop, poolCounts, poolExclusion, rankPool, rankSummary, SHOW_TOP, topRanked, typeGroup,
  weekStart, type RankingRow,
} from "./ranking.ts";

function row(id: string, fields: Partial<RankingRow> = {}): RankingRow {
  return {
    id, type: "Solicitation", fit_score: 60, fit_band: "possible", human_status: null, human_at: null, has_pursuit: false, listing: "Call",
    days_left: 30, flagged_closed: false, first_seen_at: "2026-11-20T12:00:00Z", ...fields,
  };
}

const ids = (rows: { id: string }[]) => rows.map((r) => r.id);

test("an open, scored, undecided call is in the pool until its closing day", () => {
  assert.equal(poolExclusion(row("a")), null);
  assert.equal(poolExclusion(row("a", { days_left: 1 })), null);
  assert.equal(poolExclusion(row("a", { listing: null })), null);       // not yet called a call or not: counts as a call
  assert.equal(poolExclusion(row("a", { days_left: null })), null);     // no deadline: it stays in
});

test("each pool condition alone keeps a call out, and says which", () => {
  assert.equal(poolExclusion(row("a", { flagged_closed: true })), "closed");
  assert.equal(poolExclusion(row("a", { days_left: -1 })), "closed");
  assert.equal(poolExclusion(row("a", { fit_score: null, fit_band: null })), "no fit score");
  assert.equal(poolExclusion(row("a", { fit_score: 0, fit_band: "ruled out" })), "ruled out");   // David, 2 Dec 2026
  assert.equal(poolExclusion(row("a", { fit_score: 12, fit_band: "weak" })), null);              // weak stays in
  for (const status of ["pursue", "not_relevant", "submitted", "dismissed"]) {
    assert.equal(poolExclusion(row("a", { human_status: status })), "decided", status);
  }
  assert.equal(poolExclusion(row("a", { has_pursuit: true })), "has a draft");
  assert.equal(poolExclusion(row("a", { listing: "Umbrella" })), "not a call");
  assert.equal(poolExclusion(row("a", { listing: "Announcement" })), "not a call");
  assert.equal(poolExclusion(row("a", { days_left: 0 })), "closes today");
});

test("a call leaves the pool on its closing day, not 7 days before (David, 8 Dec 2026, A1)", () => {
  assert.equal(poolExclusion(row("a", { days_left: 8 })), null);
  assert.equal(poolExclusion(row("a", { days_left: 7 })), null);
  assert.equal(poolExclusion(row("a", { days_left: 1 })), null);
  assert.equal(poolExclusion(row("a", { days_left: 0 })), "closes today");
});

test("types map to Proposals, RFIs and Events from one table", () => {
  const proposals = ["Solicitation", "SBIR Phase I", "SBIR Direct to Phase II", "STTR Phase I", "STTR Direct to Phase II",
    "SBIR/STTR solicitation", "OTA Prototype", "FAR Acquisition", "Challenge", "RFP", "CSO", "BAA", "OTA", "SBIR", "STTR",
    "OTA opportunity"];   // NSTXL's own type (PRO-951)
  for (const type of proposals) assert.equal(typeGroup(type), "proposals", type);
  for (const type of ["RFI", "Sources sought", "Market Research"]) assert.equal(typeGroup(type), "rfis", type);
  for (const type of ["Industry day", "Webinar", "Conference", "Event"]) assert.equal(typeGroup(type), "events", type);
  for (const type of ["Presolicitation", "Special notice", "SBIR cycle", "STTR cycle", "A type nobody mapped", "", null]) {
    assert.equal(typeGroup(type), null, String(type));
  }
  assert.equal(typeGroup("  sources   SOUGHT "), "rfis");   // the portal's case and spacing do not matter
});

test("the pool ranks by fit score, then the nearest deadline, then the newest", () => {
  const rows = [
    row("low", { fit_score: 50 }),
    row("high", { fit_score: 90 }),
    row("tie-later", { fit_score: 70, days_left: 40 }),
    row("tie-sooner", { fit_score: 70, days_left: 10 }),
    row("tie-undated", { fit_score: 70, days_left: null }),
    row("tie-later-newer", { fit_score: 70, days_left: 40, first_seen_at: "2026-11-25T12:00:00Z" }),
  ];
  assert.deepEqual(rankPool(rows, "all").map((r) => [r.rank, r.id]),
    [[1, "high"], [2, "tie-sooner"], [3, "tie-later-newer"], [4, "tie-later"], [5, "tie-undated"], [6, "low"]]);
});

test("a full tie falls back to the call id, so the order never wobbles", () => {
  assert.deepEqual(ids(rankPool([row("b"), row("a"), row("c")], "all")), ["a", "b", "c"]);
});

test("a tab ranks only its group; All ranks the whole pool, ungrouped types included", () => {
  const rows = [
    row("proposal", { type: "Solicitation", fit_score: 60 }),
    row("rfi", { type: "Sources sought", fit_score: 80 }),
    row("notice", { type: "Special notice", fit_score: 90 }),
    row("pursued", { type: "Solicitation", fit_score: 99, human_status: "pursue" }),
  ];
  assert.deepEqual(ids(rankPool(rows, "proposals")), ["proposal"]);
  assert.deepEqual(ids(rankPool(rows, "rfis")), ["rfi"]);
  assert.deepEqual(rankPool(rows, "events"), []);
  assert.deepEqual(ids(rankPool(rows, "all")), ["notice", "rfi", "proposal"]);
  assert.deepEqual(groupCounts(rows), { proposals: 1, rfis: 1, events: 0, all: 3 });
});

test("Show top offers 5, 10, 15 and 20, 10 by default", () => {
  assert.deepEqual([...SHOW_TOP], [5, 10, 15, 20]);
  for (const n of SHOW_TOP) assert.equal(pickTop(String(n)), n);
  for (const value of [undefined, "", "3", "25", "ten", "10.5"]) assert.equal(pickTop(value), 10, String(value));
  const rows = Array.from({ length: 25 }, (_, i) => row(`c${String(i).padStart(2, "0")}`, { fit_score: 100 - i }));
  for (const n of SHOW_TOP) assert.deepEqual(ids(topRanked(rows, "all", n)), ids(rows.slice(0, n)));
  assert.equal(topRanked(rows.slice(0, 3), "all", 10).length, 3);   // a short pool shows what it has
});

test("the tab comes from the address, Proposals by default", () => {
  for (const group of ["proposals", "rfis", "events", "all"] as const) assert.equal(pickGroup(group), group);
  for (const value of [undefined, "", "Proposals", "nonsense"]) assert.equal(pickGroup(value), "proposals", String(value));
});

test("weeks start on Monday in the dashboard's time zone", () => {
  // Wednesday 2 Dec 2026, 18:00 in Denver, which is already Thursday 01:00 in UTC
  assert.deepEqual(weekStart(new Date("2026-12-03T01:00:00Z"), "America/Denver"),
    { day: "2026-11-30", instant: "2026-11-30T07:00:00.000Z", daysIn: 2 });
  // Monday 30 Nov 2026 at 06:00 UTC is still Sunday 29 Nov in Denver
  assert.deepEqual(weekStart(new Date("2026-11-30T06:00:00Z"), "America/Denver"),
    { day: "2026-11-23", instant: "2026-11-23T07:00:00.000Z", daysIn: 6 });
  assert.deepEqual(weekStart(new Date("2026-11-30T00:00:00Z"), "UTC"), { day: "2026-11-30", instant: "2026-11-30T00:00:00.000Z", daysIn: 0 });
});

test("this week's pool over the last 7 days, as New this week counts them: carried over, new, closed and pursued", () => {
  const since = "2026-11-25T18:00:00.000Z";   // 7 days before Wednesday 2 Dec, 18:00 UTC
  const rows = [
    row("carried-over", { first_seen_at: "2026-11-20T12:00:00Z" }),
    row("new", { first_seen_at: "2026-11-30T05:00:00Z" }),   // Sunday night's scan counts as new (David, 2 Dec 2026)
    row("inside-7-days", { days_left: 7 }),
    row("inside-today", { days_left: 0 }),
    row("inside-but-decided", { days_left: 6, human_status: "dismissed", human_at: "2026-11-20T12:00:00Z" }),
    row("closed", { days_left: -1 }),
    row("pursued", { human_status: "pursue", human_at: "2026-12-01T15:00:00Z" }),
    row("pursued-before", { human_status: "pursue", human_at: "2026-11-24T15:00:00Z" }),
    row("pursued-umbrella", { human_status: "pursue", human_at: "2026-12-01T15:00:00Z", listing: "Umbrella" }),
    row("dismissed", { human_status: "dismissed", human_at: "2026-12-01T15:00:00Z" }),
  ];
  assert.deepEqual(poolCounts(rows, since), { carriedOver: 2, fresh: 1, closed: 1, pursued: 1 });   // 7 days out stays in (A1)
});

test("the bar's line says how many of how many, in the tab's own words", () => {
  assert.equal(rankSummary(10, 32, "proposals"), "Top 10 of 32 proposals, ranked by fit");
  assert.equal(rankSummary(1, 1, "rfis"), "Top 1 of 1 RFI, ranked by fit");
  assert.equal(rankSummary(5, 60, "all"), "Top 5 of 60 open calls, ranked by fit");
  assert.equal(rankSummary(0, 0, "events"), "No events to rank");
});

test("how the rank is built names the rules the ranking applies", () => {
  const text = HOW_THE_RANK_IS_BUILT.join(" ");
  for (const rule of ["nobody has decided", "rules out", "on its closing day", "fit score, highest first", "nearest deadline", "10 is the default"]) {
    assert.ok(text.includes(rule), rule);
  }
});

test("Home's fit mix counts the proposals by band, strong, possible and weak, with each share of the bar", () => {
  const mix = bandMix([{ fit_band: "strong" }, { fit_band: "weak" }, { fit_band: "strong" }, { fit_band: "possible" }, { fit_band: null }]);
  assert.deepEqual(mix.map((b) => [b.band, b.count]), [["strong", 2], ["possible", 1], ["weak", 1]]);
  assert.deepEqual(mix.map((b) => b.share), [0.5, 0.25, 0.25]);
  assert.deepEqual(bandMix([]).map((b) => [b.band, b.count, b.share]), [["strong", 0, 0], ["possible", 0, 0], ["weak", 0, 0]]);
});
