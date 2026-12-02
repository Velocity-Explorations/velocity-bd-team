import { test } from "node:test";
import assert from "node:assert/strict";
import { automationCards, callViewCards, lastRunLine, pickCallView, pressedCard, viewJudges, type CallCard } from "./views.ts";

const PARAMS = {
  portal: ["SAM.gov", "NSTXL"],
  tag: "Software",
  state: "open",
  sort: "due",
  dir: "desc",
  verdict: "yes",
  judges: "agree",
  q: "space",
};
const COUNTS: Record<CallCard, number> = {
  "needs-review": 28, unsure: 3, top10: 10, "due-soon": 2, "judges-agree": 19, "judges-disagree": 9, new: 28, all: 187,
};

function cards(current: CallCard | null, perPerson = true) {
  return callViewCards({
    current, params: PARAMS, counts: COUNTS, perPerson, dueBy: "8 Nov", newSince: "19 Oct", pool: 60,
    agree: { both: 62, agree: 48 },
  });
}

test("pickCallView knows the queue's seven views and falls back to Needs review", () => {
  for (const view of ["unsure", "top10", "due-soon", "judges-agree", "judges-disagree", "new"]) assert.equal(pickCallView(view), view);
  assert.equal(pickCallView(["due-soon", "x"]), "due-soon");
  assert.equal(pickCallView("all"), "needs-review");
  assert.equal(pickCallView(undefined), "needs-review");
});

test("Calls has eight cards in order, each keeping the bar's filters and dropping the sort and column filters (N6)", () => {
  const row = cards("due-soon");
  const kept = "portal=SAM.gov&portal=NSTXL&tag=Software&state=open";
  assert.deepEqual(
    row.map((c) => [c.label, c.href]),
    [
      ["Needs review", `/review?${kept}`],
      ["Unsure", `/review?view=unsure&${kept}`],
      ["Top 10", `/review?view=top10&${kept}`],
      ["Due soon", `/review?view=due-soon&${kept}`],
      ["Judges agree", `/review?view=judges-agree&${kept}`],
      ["Judges disagree", `/review?view=judges-disagree&${kept}`],
      ["New this week", `/review?view=new&${kept}`],
      ["All calls", `/calls?${kept}`],
    ],
  );
  assert.deepEqual(row.map((c) => c.current), [false, false, false, true, false, false, false, false]);
  assert.deepEqual(row.map((c) => c.needsYou), [true, false, false, false, false, false, false, false]);
  assert.ok(cards(null).every((c) => !c.current));
});

test("each card says what it counts (VC1)", () => {
  assert.deepEqual(
    cards("all").map((c) => [c.count, c.description]),
    [
      [28, "every call waiting for you"],
      [3, "held for the team to settle"],
      [10, "ranked across 60 open calls nobody has decided"],
      [2, "closing by 8 Nov"],
      [19, "same verdict; 77% of all calls, 48 of 62"],
      [9, "yes vs no listed first"],
      [28, "first seen since 19 Oct"],
      [187, "every call scanned, rejects too"],
    ],
  );
  const shared = callViewCards({ current: "needs-review", params: {}, counts: COUNTS, perPerson: false, dueBy: "8 Nov", newSince: "19 Oct", pool: 0, agree: null });
  assert.deepEqual([shared[0].description, shared[2].description, shared[4].description], ["nobody has decided these", "no open call to rank yet", "same verdict"]);
});

test("the judges views set the judges filter themselves", () => {
  assert.equal(viewJudges("judges-agree", ""), "agree");
  assert.equal(viewJudges("judges-disagree", "agree"), "disagree");
  assert.equal(viewJudges("needs-review", "disagree"), "disagree");
  assert.equal(viewJudges("new", ""), "");
});

test("a column filter that matches no view leaves no card pressed (VC4)", () => {
  const none = { judges: "", verdict: "", tier: "" };
  assert.equal(pressedCard("due-soon", none), "due-soon");
  assert.equal(pressedCard("needs-review", { ...none, judges: "agree" }), "judges-agree");
  assert.equal(pressedCard("needs-review", { ...none, judges: "disagree" }), "judges-disagree");
  assert.equal(pressedCard("judges-agree", { ...none, judges: "agree" }), "judges-agree");
  assert.equal(pressedCard("needs-review", { ...none, verdict: "yes" }), null);
  assert.equal(pressedCard("new", { ...none, judges: "agree" }), null);
  assert.equal(pressedCard("judges-disagree", { ...none, tier: "tight" }), null);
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
      ["Top 10 reviews", "/top10-reviews", 5, "this week's picks rated, by 2 people", false, false],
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
    [[0, "no new call this week"], ["none", "nothing rated yet"], ["none", "no pick rated yet"], [0, "nothing waiting"], [0, "none decided yet"],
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

test("one person's ratings this week say so in the singular", () => {
  const row = automationCards({ current: "reviews", waiting: 0, kinds: "", decided: 0, runs: 0, lastRun: "", problems: 0, agree: null,
    ratings: null, reviews: { ratings: 1, people: 1 } });
  assert.deepEqual([row[2].count, row[2].description, row[2].current], [1, "this week's picks rated, by 1 person", true]);
});
