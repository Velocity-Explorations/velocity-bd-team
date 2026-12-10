import assert from "node:assert/strict";
import { test } from "node:test";
import {
  BLOCKER_MAX, GATE_PLACES, gateRowsAfter, gateSentence, gatesOfStage, gateTags, isStage, nextStage, nextStageLabel, REVIEW_STAGES, stageBefore, stageCounts, stageLabel,
  stageTrack, trackGates,
} from "./stages.ts";

test("each gate sits in a stage of the workspace bar and, once built, in the step that runs it (PRO-926)", () => {
  const tags = gateTags(null);
  const names = (stage: string) => gatesOfStage(tags, stage).map((t) => t.label);
  assert.deepEqual(names("qualify"), ["Blue team", "Black hat"]);
  assert.deepEqual(names("plan"), ["Pink team"]);
  assert.deepEqual(names("draft"), []);
  assert.deepEqual(names("review"), ["Red team", "Green team", "Gold team"]);
  assert.deepEqual(names("finalize"), ["White glove"]);
  assert.deepEqual(names("submit"), []);
});

test("the step list's track draws the built gates of each stage, short-named; Black hat and Green team wait (WV6)", () => {
  const short = (stage: string) => trackGates(gateTags("pink"), stage).map((t) => [t.short, t.state]);
  assert.deepEqual(short("qualify"), [["Blue", "passed"]]);
  assert.deepEqual(short("plan"), [["Pink", "passed"]]);
  assert.deepEqual(short("review"), [["Red", "next"], ["Gold", "later"]]);
  assert.deepEqual(short("finalize"), [["White glove", "later"]]);
  assert.deepEqual(short("draft"), []);
});

test("each built gate has a row after the step that runs it, named for what it does (WV8)", () => {
  const rows = (step: string) => gateRowsAfter(step).map((key) => GATE_PLACES[key].row);
  assert.deepEqual(rows("alignment"), ["Blue team review"]);
  assert.deepEqual(rows("outline"), ["Pink team review"]);
  assert.deepEqual(rows("reviews"), ["Red team scoring", "Gold team decision"]);   // Green team, planned between, is not drawn
  assert.deepEqual(rows("final"), ["White glove review"]);
  assert.deepEqual(rows("go_no_go"), []);
  assert.deepEqual(rows("discovery"), []);
});

test("a gate is passed up to the review stage, the next built gate is next, and two are not built yet (PRO-926)", () => {
  const states = (stage: string | null) => gateTags(stage).map((t) => [t.key, t.state]);
  assert.deepEqual(states(null), [["blue", "next"], ["black_hat", "not built"], ["pink", "later"], ["red", "later"],
    ["green", "not built"], ["gold", "later"], ["white_glove", "later"]]);
  assert.deepEqual(states("pink"), [["blue", "passed"], ["black_hat", "not built"], ["pink", "passed"], ["red", "next"],
    ["green", "not built"], ["gold", "later"], ["white_glove", "later"]]);
  assert.deepEqual(states("white_glove").map(([, s]) => s), ["passed", "not built", "passed", "passed", "not built", "passed", "passed"]);
  const [blue, blackHat] = gateTags("blue");
  assert.equal(blue.title, "Blue team: passed, at the end of Alignment");
  assert.equal(blackHat.title, "Black hat: not built yet, planned after Alignment and before Go or no-go");
  assert.equal(gateTags("blue")[2].title, "Pink team: next, at the end of the Outline");
});

test("the stages are the seven gates of Shaun's color team white paper, in its order", () => {
  assert.deepEqual([...REVIEW_STAGES], ["blue", "black_hat", "pink", "red", "green", "gold", "white_glove"]);
  assert.deepEqual(REVIEW_STAGES.map(stageLabel), ["Blue team", "Black hat", "Pink team", "Red team", "Green team", "Gold team", "White glove"]);
  assert.equal(stageLabel(null), "Not started");
  assert.equal(isStage("pink"), true);
  assert.equal(isStage("submitted"), false);   // Submitted is the pursuit's state, set at the Submit gate
  assert.equal(BLOCKER_MAX, 300);              // as ledger/queries.py's BLOCKER_MAX
});

test("a draft sent back returns to the last built gate before the step (PRO-976), as ledger/queries.py does", () => {
  const steps = ["discovery", "summary", "alignment", "requirements", "go_no_go", "outline", "draft", "compliance", "reviews", "final", "submit"];
  assert.deepEqual(steps.map((s) => stageBefore(s, steps)), [null, null, null, "blue", "blue", "blue", "pink", "pink", "pink", "gold", "white_glove"]);
});

test("a draft moves one gate at a time, and Mark submitted follows the last", () => {
  assert.equal(nextStage(null), "blue");
  assert.equal(nextStage("blue"), "black_hat");
  assert.equal(nextStage("gold"), "white_glove");
  assert.equal(nextStage("white_glove"), null);
  assert.equal(nextStageLabel(null), "Move to blue team");
  assert.equal(nextStageLabel("blue"), "Move to black hat");
  assert.equal(nextStageLabel("gold"), "Move to white glove");
  assert.equal(nextStageLabel("white_glove"), "Mark submitted");
});

test("the track fills each gate up to the current one and marks it", () => {
  const track = stageTrack("pink");
  assert.equal(track.length, 7);
  assert.deepEqual(track.map((g) => g.done), [true, true, true, false, false, false, false]);
  assert.deepEqual(track.filter((g) => g.now).map((g) => g.key), ["pink"]);
  assert.deepEqual(stageTrack(null).map((g) => g.done), Array(7).fill(false));
  assert.equal(track[0].short, "Blue");
  assert.equal(track[6].short, "White glove");
});

test("Home counts the drafts at each stage, in the gates' order, Not started first, leaving out empty stages", () => {
  assert.deepEqual(stageCounts(["red", null, "blue", "red", "bogus", "white_glove"]), [
    { key: "not-started", label: "Not started", count: 2 },
    { key: "blue", label: "Blue team", count: 1 },
    { key: "red", label: "Red team", count: 2 },
    { key: "white_glove", label: "White glove", count: 1 },
  ]);
  assert.deepEqual(stageCounts([]), []);
});

test("Your call adds what the step's gate found, in one sentence (WV11)", () => {
  assert.equal(gateSentence("pink", { word: "passed", unread: false }), "The Pink team passed it.");
  assert.equal(gateSentence("pink", { word: "3 gaps", unread: false }), "The Pink team found 3 gaps.");
  assert.equal(gateSentence("blue", { word: "1 theme cut", unread: false }), "The Blue team found 1 theme cut.");
  assert.equal(gateSentence("gold", { word: "fix first", unread: false }), "The Gold team recommends fix first.");
  assert.equal(gateSentence("gold", { word: "submit", unread: false }), "The Gold team recommends submit.");
  assert.equal(gateSentence("white_glove", { word: "2 to fix", unread: false }), "The White glove found 2 to fix.");
  assert.equal(gateSentence("red", { word: "read the review", unread: true }), "Read the Red team's review.");
});
