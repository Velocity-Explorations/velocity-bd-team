import { test } from "node:test";
import assert from "node:assert/strict";
import { automationCards, callViewCards, lastRunLine, pickCallView, pickQuick, quickJudges, quickPills, VIEW_QUICK, type CallCard } from "./views.ts";

const PARAMS = {
  portal: ["SAM.gov", "NSTXL"],
  tag: "Software",
  state: "open",
  sort: "due",
  dir: "desc",
  verdict: "yes",
  quick: ["new"],
  q: "space",
};
const COUNTS: Record<CallCard, number> = { "needs-review": 28, unsure: 3, top10: 10, all: 187 };

function cards(current: CallCard | null, perPerson = true) {
  return callViewCards({ current, params: PARAMS, counts: COUNTS, perPerson, pool: 60 });
}

test("pickCallView knows Calls' three views on /review and falls back to Needs review (CV1)", () => {
  for (const view of ["unsure", "top10"]) assert.equal(pickCallView(view), view);
  assert.equal(pickCallView(["unsure", "x"]), "unsure");
  for (const old of ["due-soon", "new", "judges-agree", "judges-disagree", "all", undefined]) assert.equal(pickCallView(old), "needs-review");
});

test("Calls has four cards, each keeping the bar's filters; only All calls, on a page of its own, carries an arrow (CV1, SV3)", () => {
  const row = cards("unsure");
  const kept = "portal=SAM.gov&portal=NSTXL&tag=Software&state=open";
  assert.deepEqual(
    row.map((c) => [c.label, c.href, c.current, c.needsYou, Boolean(c.opens)]),
    [
      ["Needs review", `/review?${kept}`, false, true, false],
      ["Unsure", `/review?view=unsure&${kept}`, true, false, false],
      ["Top 10", `/review?view=top10&${kept}`, false, false, false],
      ["All calls", `/calls?${kept}`, false, false, true],
    ],
  );
  assert.ok(cards(null).every((c) => !c.current));
});

test("each Calls card says what it counts", () => {
  assert.deepEqual(
    cards("all").map((c) => [c.count, c.description]),
    [[28, "every call waiting for you"], [3, "held for the team to settle"], [10, "ranked across 60 open calls nobody has decided"],
      [187, "every call scanned, rejects too"]],
  );
  const shared = callViewCards({ current: "needs-review", params: {}, counts: COUNTS, perPerson: false, pool: 0 });
  assert.deepEqual([shared[0].description, shared[2].description], ["nobody has decided these", "no open call to rank yet"]);
});

test("quick filters are the view's own, in its order, once each, and Judges agree and disagree never both (CV2)", () => {
  assert.deepEqual(VIEW_QUICK["needs-review"], ["due-soon", "new", "judges-agree", "judges-disagree"]);
  assert.deepEqual(VIEW_QUICK.unsure, VIEW_QUICK["needs-review"]);
  assert.deepEqual(VIEW_QUICK.all, VIEW_QUICK["needs-review"]);
  assert.deepEqual(VIEW_QUICK.top10, ["due-soon", "new"]);
  assert.deepEqual(pickQuick(["new", "due-soon", "new", "x"], VIEW_QUICK["needs-review"]), ["due-soon", "new"]);
  assert.deepEqual(pickQuick(["judges-disagree", "judges-agree"], VIEW_QUICK.all), ["judges-disagree"]);
  assert.deepEqual(pickQuick("judges-agree", VIEW_QUICK.top10), []);
  assert.deepEqual(pickQuick(undefined, VIEW_QUICK.unsure), []);
  assert.equal(quickJudges(["due-soon", "judges-agree"]), "agree");
  assert.equal(quickJudges(["judges-disagree"]), "disagree");
  assert.equal(quickJudges(["new"]), "");
});

test("each quick filter is a toggle with its count that keeps the rest of the view (SV4)", () => {
  const pills = quickPills("/review", { view: "unsure", portal: ["SAM.gov"], quick: ["new", "judges-agree"], sort: "due" },
    ["new", "judges-agree"], VIEW_QUICK.unsure, { "due-soon": 2, new: 5, "judges-agree": 4, "judges-disagree": 1 });
  assert.deepEqual(
    pills.map((p) => [p.label, p.count, p.pressed, p.href]),
    [
      ["Due soon", 2, false, "/review?view=unsure&portal=SAM.gov&quick=due-soon&quick=new&quick=judges-agree&sort=due"],
      ["New this week", 5, true, "/review?view=unsure&portal=SAM.gov&quick=judges-agree&sort=due"],
      ["Judges agree", 4, true, "/review?view=unsure&portal=SAM.gov&quick=new&sort=due"],
      ["Judges disagree", 1, false, "/review?view=unsure&portal=SAM.gov&quick=new&quick=judges-disagree&sort=due"],
    ],
  );
});

test("Automation has eight cards, Fit review first (FR3, 2 Dec 2026), then Fit ratings and Top 10 reviews, each linking its view and marking the open one", () => {
  const row = automationCards({
    current: "problems", waiting: 2, kinds: "a keyword change, a scan", decided: 3, runs: 26,
    lastRun: "last completed 2026-10-24 08:07 MDT", problems: 4, agree: { both: 62, agree: 48 }, ratings: 116,
    reviews: { ratings: 5, people: 2 }, review: { rated: 4, total: 11, viewer: true },
  });
  assert.deepEqual(
    row.map((c) => [c.label, c.href, c.count, c.description, c.current, c.needsYou]),
    [
      ["Fit review", "/fit-review", 4, "rated of 11 new this week", false, false],
      ["Fit ratings", "/fit", 116, "what every call's fit score is built from", false, false],
      ["Top 10 reviews", "/top10-reviews", 5, "past weeks' picks rated, by 2 people", false, false],
      ["Agent update requests", "/requests", 2, "a keyword change, a scan", false, true],
      ["Decided requests", "/requests?view=decided", 3, "the last 50, with their result", false, false],
      ["Scans", "/runs", 26, "last completed 2026-10-24 08:07 MDT", false, false],
      ["Scan problems", "/runs?view=problems", 4, "timeouts and errors", true, false],
      ["Judges agree", "/judges", "77%", "48 of 62 calls", false, false],
    ],
  );
  const none = automationCards({ current: "judges", waiting: 0, kinds: "", decided: 0, runs: 0, lastRun: "", problems: 0, agree: null, ratings: null });
  assert.deepEqual(
    none.map((c) => [c.count, c.description]),
    [[0, "no new call this week"], ["none", "nothing rated yet"], ["none", "no pick was rated"], [0, "nothing waiting"], [0, "none decided yet"],
      [0, "no scans yet"], [0, "no timeouts or errors"], ["none", "no call judged by both yet"]],
  );
});

test("Fit review's card counts the viewer's ratings of this week's new calls, or the new calls when nobody is chosen", () => {
  const base = { current: "fit-review" as const, waiting: 0, kinds: "", decided: 0, runs: 0, lastRun: "", problems: 0, agree: null, ratings: null };
  const mine = automationCards({ ...base, review: { rated: 0, total: 9, viewer: true } })[0];
  assert.deepEqual([mine.count, mine.description, mine.current], [0, "rated of 9 new this week", true]);
  const nobody = automationCards({ ...base, review: { rated: 0, total: 9, viewer: false } })[0];
  assert.deepEqual([nobody.count, nobody.description], [9, "new this week, to rate"]);
  const empty = automationCards({ ...base, review: { rated: 0, total: 0, viewer: true } })[0];
  assert.deepEqual([empty.count, empty.description], [0, "no new call this week"]);
});

test("Unsure is the second card: the calls someone held for the team, which nobody has decided (David, 16 Nov 2026)", () => {
  const row = cards("unsure");
  assert.deepEqual(row.slice(0, 3).map((c) => c.label), ["Needs review", "Unsure", "Top 10"]);
  const card = row[1];
  assert.equal(card.href, "/review?view=unsure&portal=SAM.gov&portal=NSTXL&tag=Software&state=open");
  assert.equal(card.count, 3);
  assert.equal(card.current, true);
  assert.equal(card.description, "held for the team to settle");
});

test("the Scans card puts the last scan's time on a line of its own, so its date never breaks at a hyphen (Task 3, 18 Nov 2026)", () => {
  assert.equal(lastRunLine("2026-11-16 11:46 MST"), "last completed\n2026-11-16 11:46 MST");
  assert.equal(lastRunLine(""), "none completed yet");
});

test("one person's past ratings say so in the singular", () => {
  const row = automationCards({ current: "reviews", waiting: 0, kinds: "", decided: 0, runs: 0, lastRun: "", problems: 0, agree: null,
    ratings: null, reviews: { ratings: 1, people: 1 } });
  assert.deepEqual([row[2].count, row[2].description, row[2].current], [1, "past weeks' picks rated, by 1 person", true]);
});
