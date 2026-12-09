import { test } from "node:test";
import assert from "node:assert/strict";
import { automationCards, callViewCards, pickCallView, pickQuick, quickJudges, quickPills, VIEW_QUICK, type CallCard } from "./views.ts";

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

test("Automation has three cards, Requests, Health and Fit settings, each linking its page and marking the open one (AV1)", () => {
  const row = automationCards({
    current: "health", waiting: 2, kinds: "a keyword change, a scan", scans: { clean: 6, total: 8 }, match: 81, unrated: 15,
  });
  assert.deepEqual(
    row.map((c) => [c.key, c.label, c.href, c.count, c.description, c.current, c.needsYou]),
    [
      ["requests", "Requests", "/requests", 2, "waiting: a keyword change, a scan", false, true],
      ["health", "Health", "/health", "6 of 8", "portals scanned cleanly; judges match the team 81%", true, false],
      ["fit", "Fit settings", "/fit", 15, "tags and codes not rated yet", false, true],
    ],
  );
});

test("Automation's cards when nothing waits, nothing is scanned or judged, and everything is rated", () => {
  const quiet = automationCards({ current: "requests", waiting: 0, kinds: "", scans: { clean: 0, total: 0 }, match: null, unrated: 0 });
  assert.deepEqual(
    quiet.map((c) => [c.count, c.description, c.needsYou]),
    [[0, "nothing waiting", false], ["none", "no scans yet", false], [0, "everything is rated", false]],
  );
  const unjudged = automationCards({ current: "fit", waiting: 0, kinds: "", scans: { clean: 3, total: 4 }, match: null, unrated: null });
  assert.deepEqual(unjudged.map((c) => [c.count, c.description]).slice(1), [["3 of 4", "portals scanned cleanly"], ["none", "not set up yet"]]);
  assert.equal(unjudged[2].current, true);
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
