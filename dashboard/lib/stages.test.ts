import assert from "node:assert/strict";
import { test } from "node:test";
import { BLOCKER_MAX, isStage, nextStage, nextStageLabel, REVIEW_STAGES, stageCounts, stageLabel, stageTrack } from "./stages.ts";

test("the stages are the seven gates of Shaun's color team white paper, in its order", () => {
  assert.deepEqual([...REVIEW_STAGES], ["blue", "black_hat", "pink", "red", "green", "gold", "white_glove"]);
  assert.deepEqual(REVIEW_STAGES.map(stageLabel), ["Blue team", "Black hat", "Pink team", "Red team", "Green team", "Gold team", "White glove"]);
  assert.equal(stageLabel(null), "Not started");
  assert.equal(isStage("pink"), true);
  assert.equal(isStage("submitted"), false);   // Submitted is the pursuit's state, set at the Submit gate
  assert.equal(BLOCKER_MAX, 300);              // as ledger/queries.py's BLOCKER_MAX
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
