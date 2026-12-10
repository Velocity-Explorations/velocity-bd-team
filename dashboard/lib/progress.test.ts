import { test } from "node:test";
import assert from "node:assert/strict";
import {
  compactLine,
  duration,
  livePhases,
  liveStepOf,
  nothingSent,
  phaseList,
  rowLine,
  ordinal,
  placeInLine,
  queuedLine,
  startsIn,
  stateSignature,
  stepProgress,
  typicalTimes,
  workingLine,
  type LiveStep,
  type QueueItem,
} from "./progress.ts";

const NOW = new Date("2026-12-07T13:00:00Z");

function live(over: Partial<LiveStep> = {}): LiveStep {
  return {
    id: 7, step: "outline", state: "working", queued_at: "2026-12-07T12:55:00Z", started_at: "2026-12-07T12:58:00Z",
    phase: "building outline", phase_index: 2, phase_count: 4, phase_at: "2026-12-07T12:58:20Z", spent_usd: 0.21, ...over,
  };
}

test("the usual times come from finished attempts, with defaults until there is history (PRO-927)", () => {
  const typical = typicalTimes([
    { step: "outline", started_at: "2026-12-01T10:00:00Z", finished_at: "2026-12-01T10:04:00Z",
      phases: JSON.stringify([{ label: "building outline", seconds: 200, cost: 0.2 }, { label: "pink team review", seconds: 30, cost: 0.05 }]) },
    { step: "outline", started_at: "2026-12-02T10:00:00Z", finished_at: "2026-12-02T10:06:00Z",
      phases: JSON.stringify([{ label: "building outline", seconds: 300, cost: 0.3 }]) },
    { step: "outline", started_at: "2026-12-03T10:00:00Z", finished_at: "2026-12-03T10:05:00Z", phases: "not json" },
  ]);
  assert.equal(typical.steps.outline, 300);              // the median of 240, 360 and 300 seconds
  assert.equal(typical.steps.reviews, 740);              // no history yet: the default
  assert.equal(typical.phases["building outline"], 250); // the median of 200 and 300
  assert.equal(typical.phases["pink team review"], 30);
  assert.equal(typical.phases["Saving to Drive"], 20);   // not a model call: its default
});

test("a queued step's place counts the queued steps ahead of it, as the worker takes them by id (PRO-927)", () => {
  const queue: QueueItem[] = [
    { id: 3, step: "reviews", state: "working", started_at: "2026-12-07T12:55:00Z" },
    { id: 5, step: "summary", state: "queued", started_at: null },
    { id: 9, step: "outline", state: "queued", started_at: null },
    { id: 12, step: "draft", state: "queued", started_at: null },
  ];
  const line = placeInLine(queue, 9);
  assert.equal(line.place, 2);
  assert.deepEqual(line.ahead.map((q) => q.id), [5]);
  assert.equal(line.running?.id, 3);
  assert.equal(placeInLine(queue, 5).place, 1);
  // What is left of the running Reviews (740 usual, 300 so far), then the Summary ahead (40), then the worker's poll.
  assert.equal(startsIn(NOW, line.running, line.ahead, typicalTimes([])), 440 + 40 + 20);
  // A running step past its usual time still counts half a minute.
  assert.equal(startsIn(new Date("2026-12-07T14:00:00Z"), line.running, [], typicalTimes([])), 30 + 20);
});

test("a running step's progress is its phases done plus the current phase's share, held below 100 (PRO-927)", () => {
  const typical = typicalTimes([]);
  const p = stepProgress(NOW, live(), typical);
  assert.equal(p.elapsed, 120);
  assert.equal(p.usual, 290);
  // Phase 2 of 4: one phase done; 100 s into "building outline", whose usual share is 290 / 4 = 72.5 s, so capped at 1.
  assert.equal(p.percent, 50);
  assert.equal(stepProgress(NOW, live({ phase_index: 4 }), typical).percent, 95);   // all four phases spent: held at 95
  assert.equal(stepProgress(NOW, live({ phase: null, phase_index: null, phase_count: null, phase_at: null }), typical).percent, 41);
});

test("the lines say the place, the start, the phase, the time and the spend in words (PRO-927)", () => {
  assert.deepEqual([1, 2, 3, 4, 11, 12, 13, 21, 22].map(ordinal), ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"]);
  assert.equal(duration(45), "45 s");
  assert.equal(duration(130), "2 min 10 s");
  assert.equal(duration(120), "2 min");
  assert.equal(duration(740), "12 min");
  assert.equal(queuedLine(2, true, 500, "12:41 PM"), "Queued, 2nd in line, after the step the worker is on now. Likely starts about 12:41 PM (in 8 min).");
  assert.equal(queuedLine(1, false, 20, "12:41 PM"), "Queued, next for the worker. Likely starts about 12:41 PM (in 20 s).");
  assert.equal(workingLine(live(), stepProgress(NOW, live(), typicalTimes([]))),
    "Working: building outline, phase 2 of 4. 2 min so far, usually about 5 min. $0.21 spent so far.");
  assert.equal(workingLine(live({ phase: null, phase_index: null, phase_count: null, spent_usd: null }), stepProgress(NOW, live(), typicalTimes([]))),
    "Working. 2 min so far, usually about 5 min.");
});

test("while the submission packet is prepared, the page says nothing is sent (PRO-977)", () => {
  assert.equal(nothingSent("submit"), " Nothing is sent: the owner submits on the portal.");
  assert.equal(nothingSent("final"), "");
});

test("the live step is the newest queued or working attempt of the draft (PRO-927)", () => {
  assert.equal(liveStepOf([live({ id: 4, state: "approved" }), live({ id: 7, state: "queued" })])?.id, 7);
  assert.equal(liveStepOf([live({ id: 4, state: "approved" })]), null);
});

test("a running step's row says its phase, its share done and its time so far (layout v2, WV9)", () => {
  assert.equal(rowLine(live(), { percent: 50, elapsed: 120 }), "Phase 2 of 4, 50%. Building outline, 2 min so far");
  assert.equal(rowLine(live({ phase: null, phase_index: null, phase_count: null }), { percent: 41, elapsed: 45 }), "41%. 45 s so far");
});

test("a done step open while another works shows that step's phase and share in one line (WV14)", () => {
  assert.equal(compactLine("Outline", live(), 50), "Outline: building outline, phase 2 of 4, 50%");
  assert.equal(compactLine("First draft", live({ phase: null, phase_index: null, phase_count: null }), 12), "First draft: 12%");
});

test("What Claude is doing lists the finished phases with their times, the current one, and how many are left (WV13, A2)", () => {
  const typical = { steps: {}, phases: { "building outline": 80 } };
  const step = live({ phases: JSON.stringify([{ label: "reading the record", seconds: 9.6, cost: 0 }, { label: "discovery", seconds: 40, cost: 0.2 }, { label: 3 }]) });
  assert.deepEqual(phaseList(step, typical), {
    done: [{ label: "Reading the record", seconds: 9.6 }, { label: "Discovery", seconds: 40 }],
    current: { label: "Building outline", usual: 80 },
    more: 2,
  });
  assert.deepEqual(phaseList(live({ phases: "not json", phase: null, phase_index: null, phase_count: null }), typical),
    { done: [], current: null, more: 0 });
  assert.deepEqual(phaseList(live({ phases: null, phase_index: 4 }), { steps: {}, phases: {} }),
    { done: [], current: { label: "Building outline", usual: null }, more: 0 });
});

test("the live view is sent that a step has read the call's files, not the list, and reloads the page when it has (PRO-959)", () => {
  const before = JSON.stringify([{ label: "reading scanned pages", seconds: 27, cost: 0.09 }]);
  const after = JSON.stringify([{ label: "reading scanned pages", seconds: 27, cost: 0.09 },
    { label: "reading the call's files", seconds: 4, cost: 0, call_files: { folder: "f", files: [{ name: "BAA.pdf" }] } }]);
  assert.equal(livePhases(before), before);
  assert.equal(livePhases(null), null);
  const sent = livePhases(after);
  assert.deepEqual(JSON.parse(sent ?? ""), [{ label: "reading scanned pages", seconds: 27, cost: 0.09 }, { label: "reading the call's files", seconds: 4, cost: 0, call_files: true }]);
  assert.deepEqual(phaseList(live({ phases: sent }), typicalTimes([])).done.map((d) => d.label), ["Reading scanned pages", "Reading the call's files"]);
  const states = (phases: string | null) => stateSignature([{ id: 1, state: "approved" }, { id: 2, state: "working", phases }]);
  assert.equal(states(before), "1:approved,2:working");
  assert.equal(states(sent), "1:approved,2:working+files");
});
