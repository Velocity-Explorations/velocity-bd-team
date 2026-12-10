import assert from "node:assert/strict";
import { test } from "node:test";
import { decidedByWorker, draftMode, goesOnIn, modeLabel, MODES, needsOwner, toMode, type Mode } from "./modes.ts";

const STEPS = ["discovery", "summary", "alignment", "requirements", "go_no_go", "outline", "draft", "compliance", "reviews", "final", "submit"];
const SAID: Record<string, unknown> = { go_no_go: { recommendation: "go" }, reviews: { gold_team: { recommendation: "fix_first" } } };
const row = (step: string, content: unknown = SAID[step] ?? {}) => ({ step, content: JSON.stringify(content) });

test("each mode stops where David said (PRO-969), as ledger/queries.py does", () => {
  const stops = (mode: Mode) => STEPS.filter((s) => needsOwner(row(s), mode));
  assert.deepEqual(stops("manual"), STEPS);
  assert.deepEqual(stops("semi_auto"), ["alignment", "go_no_go", "outline", "reviews", "final", "submit"]);
  assert.deepEqual(stops("auto"), ["submit"]);
});

test("Auto stops when the work says not to bid, or when nobody could read the brief", () => {
  assert.equal(needsOwner(row("go_no_go", { recommendation: "go_with_conditions" }), "auto"), false);
  assert.equal(needsOwner(row("go_no_go", { recommendation: "no_go" }), "auto"), true);
  assert.equal(needsOwner({ step: "go_no_go", content: null }, "auto"), true);
  assert.equal(needsOwner({ step: "go_no_go", content: "not json" }, "auto"), true);
  assert.equal(needsOwner(row("reviews", { gold_team: { recommendation: "no_bid" } }), "auto"), true);
  assert.equal(needsOwner(row("reviews", { gold_team: null }), "auto"), false);
  assert.equal(needsOwner({ step: "reviews", content: null }, "auto"), false);
});

test("the modes a waiting step would go on in are those a switch approves it for", () => {
  assert.deepEqual(goesOnIn(row("discovery")), ["semi_auto", "auto"]);
  assert.deepEqual(goesOnIn(row("outline")), ["auto"]);
  assert.deepEqual(goesOnIn(row("go_no_go", { recommendation: "no_go" })), []);
  assert.deepEqual(goesOnIn(row("submit")), []);
});

test("a draft from before the modes keeps what its approval setting meant", () => {
  assert.equal(draftMode({ mode: null, approval_mode: "every_step" }), "manual");
  assert.equal(draftMode({ mode: null, approval_mode: "key_gates" }), "semi_auto");
  assert.equal(draftMode({ mode: "auto", approval_mode: "key_gates" }), "auto");
  assert.equal(draftMode({}), "manual");
  assert.equal(toMode("sometimes"), null);
  assert.deepEqual(MODES.map((m) => modeLabel(m.value)), ["Manual", "Semi-Auto", "Auto"]);
});

test("the worker's own decisions are told from a person's", () => {
  for (const who of ["worker (Auto)", "worker (Semi-Auto)", "worker (key gates only)"]) assert.equal(decidedByWorker(who), true);
  for (const who of ["David Wood", "worker", null, undefined]) assert.equal(decidedByWorker(who), false);
});

test("each mode says where it stops, and that Auto never submits (PRO-977)", () => {
  assert.deepEqual(MODES.map((m) => m.stops), [
    "Stops after every step for the owner to review",
    "Stops after each color team review, at Go or no-go and once the submission packet is ready",
    "Runs on until the submission packet is ready, and stops sooner only if the work says not to bid. It never submits"]);
});
