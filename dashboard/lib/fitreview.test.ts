import assert from "node:assert/strict";
import { test } from "node:test";
import {
  checkRating, choiceLabel, currentCall, disagreements, disagrees, FIT_CHOICES, FIT_NOTE_MAX, isFitChoice, nextUnrated, place, progress,
  ratedNotice, weekCounts,
} from "./fitreview.ts";

const QUEUE = ["c1", "c2", "c3", "c4", "c5"];

test("the three choices, in the order the page offers them", () => {
  assert.deepEqual(FIT_CHOICES.map((c) => [c.value, c.label]), [["good_fit", "Good fit"], ["not_a_fit", "Not a fit"], ["unsure", "Unsure"]]);
  assert.equal(isFitChoice("good_fit"), true);
  assert.equal(isFitChoice("good_pick"), false);
  assert.equal(choiceLabel("not_a_fit"), "not a fit");
  assert.equal(choiceLabel("something else"), "something else");
});

test("the call shown is the one asked for when it is in the queue, else the first the viewer has not rated", () => {
  const mine = new Set(["c1", "c2"]);
  assert.equal(currentCall(QUEUE, mine, undefined), "c3");
  assert.equal(currentCall(QUEUE, mine, "c5"), "c5");
  assert.equal(currentCall(QUEUE, mine, "c1"), "c1");            // a rated call can be opened to change its rating
  assert.equal(currentCall(QUEUE, mine, "elsewhere"), "c3");     // not in this week's queue
  assert.equal(currentCall(QUEUE, new Set(QUEUE), undefined), null);
  assert.equal(currentCall([], new Set(), undefined), null);
});

test("Skip and Save and next go to the next unrated call after this one, round to the start, never back to it", () => {
  const mine = new Set(["c2"]);
  assert.equal(nextUnrated(QUEUE, mine, "c1"), "c3");
  assert.equal(nextUnrated(QUEUE, mine, "c5"), "c1");             // round to the start
  assert.equal(nextUnrated(QUEUE, new Set(["c1", "c2", "c3", "c4"]), "c5"), null);   // nothing else left
  assert.equal(nextUnrated(QUEUE, new Set(["c2", "c3", "c4", "c5"]), "c2"), "c1");   // from a rated call, the one left
});

test("the viewer's progress and each call's place in the queue", () => {
  assert.deepEqual(progress(QUEUE, new Set(["c1", "c4", "gone"])), { rated: 2, toGo: 3, total: 5 });
  assert.deepEqual(progress([], new Set()), { rated: 0, toGo: 0, total: 0 });
  assert.equal(place(QUEUE, "c3"), 3);
  assert.equal(place(QUEUE, "missing"), 0);
});

test("a rating needs one of the three choices and a reason within the ledger's limit", () => {
  assert.equal(checkRating("good_fit", "Matches our C2 work"), null);
  assert.equal(checkRating("", "a reason"), "Choose Good fit, Not a fit or Unsure first.");
  assert.equal(checkRating("great", "a reason"), "Choose Good fit, Not a fit or Unsure first.");
  assert.equal(checkRating("unsure", "   "), "Say why in a few words first.");
  assert.equal(checkRating("unsure", "x".repeat(FIT_NOTE_MAX + 1)), `The reason is at most ${FIT_NOTE_MAX.toLocaleString("en-US")} characters.`);
});

test("the week's counts by choice", () => {
  const ratings = [{ rating: "good_fit" }, { rating: "good_fit" }, { rating: "unsure" }, { rating: "not_a_fit" }, { rating: "odd" }];
  assert.deepEqual(weekCounts(ratings), { good_fit: 2, not_a_fit: 1, unsure: 1 });
});

test("a disagreement is Good fit on a weak or ruled out call, or Not a fit on a strong one (FR2)", () => {
  assert.equal(disagrees("good_fit", "weak"), true);
  assert.equal(disagrees("good_fit", "ruled out"), true);
  assert.equal(disagrees("good_fit", "possible"), false);
  assert.equal(disagrees("good_fit", "strong"), false);
  assert.equal(disagrees("not_a_fit", "strong"), true);
  assert.equal(disagrees("not_a_fit", "possible"), false);
  assert.equal(disagrees("not_a_fit", "weak"), false);
  assert.equal(disagrees("unsure", "strong"), false);
  assert.equal(disagrees("unsure", "ruled out"), false);
  assert.equal(disagrees("good_fit", null), false);
});

test("disagreements list newest first", () => {
  const bands: Record<string, string> = { a: "weak", b: "strong", c: "strong", d: "ruled out" };
  const ratings = [
    { call_id: "a", rating: "good_fit", given_at: "2026-12-01T10:00:00Z" },
    { call_id: "b", rating: "not_a_fit", given_at: "2026-12-02T09:00:00Z" },
    { call_id: "c", rating: "good_fit", given_at: "2026-12-02T11:00:00Z" },
    { call_id: "d", rating: "unsure", given_at: "2026-12-02T12:00:00Z" },
  ];
  assert.deepEqual(disagreements(ratings, (id) => bands[id] ?? null).map((r) => r.call_id), ["b", "a"]);
});

test("the notice after saving names the call and the choice", () => {
  assert.equal(ratedNotice("Edge sensing pilot", "good_fit"), "Saved: Edge sensing pilot, good fit.");
});
