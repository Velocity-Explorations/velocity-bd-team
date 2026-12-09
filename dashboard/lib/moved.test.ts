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

test("a current address stays where it is", () => {
  const current: [string, string][] = [["/review", ""], ["/review", "?view=top10"], ["/review", "?quick=new"], ["/calls", "?state=all"],
    ["/calls", "?judges="], ["/proposals", "?view=drafting"], ["/proposals/abc", "?view=closing"], ["/", ""]];
  for (const [path, search] of current) assert.equal(movedTo(path, search), null, `${path}${search}`);
});
