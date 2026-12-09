import assert from "node:assert/strict";
import { test } from "node:test";
import {
  choiceLabel, disagreements, disagrees, FIT_CHOICES, isFitChoice, weekCounts, weekLine,
} from "./fitreview.ts";


test("the three choices, in the order the page offers them", () => {
  assert.deepEqual(FIT_CHOICES.map((c) => [c.value, c.label]), [["good_fit", "Good fit"], ["not_a_fit", "Not a fit"], ["unsure", "Unsure"]]);
  assert.equal(isFitChoice("good_fit"), true);
  assert.equal(isFitChoice("good_pick"), false);
  assert.equal(choiceLabel("not_a_fit"), "not a fit");
  assert.equal(choiceLabel("something else"), "something else");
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

test("the week's ratings as a line for Disagreements to review (AV4)", () => {
  assert.equal(weekLine({ good_fit: 2, not_a_fit: 1, unsure: 0 }), "This week: 2 good fit, 1 not a fit, 0 unsure.");
  assert.equal(weekLine({ good_fit: 0, not_a_fit: 0, unsure: 0 }), "No rating this week yet.");
});
