import { test } from "node:test";
import assert from "node:assert/strict";
import { movedTo } from "./moved.ts";

test("Calls' old views open Needs review with the matching quick filter (CV1, B4)", () => {
  assert.equal(movedTo("/review", "?view=due-soon"), "/review?quick=due-soon");
  assert.equal(movedTo("/review", "?view=new&portal=SAM.gov&tag=Software"), "/review?portal=SAM.gov&tag=Software&quick=new");
  assert.equal(movedTo("/review", "?view=judges-agree"), "/review?quick=judges-agree");
  assert.equal(movedTo("/review", "?view=judges-disagree&quick=due-soon"), "/review?quick=due-soon&quick=judges-disagree");
  assert.equal(movedTo("/review", "?view=due-soon&quick=due-soon"), "/review?quick=due-soon");
});

test("the old judges filter becomes its quick filter on Calls and All calls (SV4)", () => {
  assert.equal(movedTo("/review", "?view=unsure&judges=agree"), "/review?view=unsure&quick=judges-agree");
  assert.equal(movedTo("/calls", "?judges=disagree&state=all"), "/calls?state=all&quick=judges-disagree");
});

test("Proposals' Closing in 14 days opens Drafting with its quick filter (PV1)", () => {
  assert.equal(movedTo("/proposals", "?view=closing&portal=NSTXL"), "/proposals?view=drafting&portal=NSTXL&quick=closing");
});

test("Results' Waiting opens Submitted and waiting, its own view (PV6)", () => {
  assert.equal(movedTo("/proposals/results", "?result=waiting&portal=NSTXL&period=all"), "/proposals/submitted?portal=NSTXL");
  assert.equal(movedTo("/proposals/results", "?result=won"), null);
});

test("Scans, Scan problems and Judges open Health, with the run history open or at the judges (AV1)", () => {
  assert.equal(movedTo("/runs", ""), "/health?runs=all#runs");
  assert.equal(movedTo("/runs", "?view=problems"), "/health?runs=problems#runs");
  assert.equal(movedTo("/runs", "?portal=NSTXL&portal=SAM.gov&dir=asc"), "/health?runs=all&portal=NSTXL&portal=SAM.gov&dir=asc#runs");
  assert.equal(movedTo("/runs", "?view=problems&dir=desc"), "/health?runs=problems#runs");
  assert.equal(movedTo("/judges", ""), "/health#judges");
});

test("Fit review opens Needs review with New this week on (AV5), and Top 10 reviews the briefs' pick ratings (AV6)", () => {
  assert.equal(movedTo("/fit-review", ""), "/review?quick=new");
  assert.equal(movedTo("/fit-review", "?call=abc"), "/review?quick=new");
  assert.equal(movedTo("/top10-reviews", ""), "/brief#pick-ratings");
});

test("a current address stays where it is", () => {
  const current: [string, string][] = [["/review", ""], ["/review", "?view=top10"], ["/review", "?quick=new"], ["/calls", "?state=all"],
    ["/calls", "?judges="], ["/proposals", "?view=drafting"], ["/proposals/abc", "?view=closing"], ["/", ""],
    ["/requests", ""], ["/requests", "?view=decided"], ["/health", "?runs=problems"], ["/fit", "?section=keyword"], ["/runs/12/log", ""], ["/brief", ""]];
  for (const [path, search] of current) assert.equal(movedTo(path, search), null, `${path}${search}`);
});
