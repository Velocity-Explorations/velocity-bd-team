import { test } from "node:test";
import assert from "node:assert/strict";
import { asksReason, decideLabel, dueLine, dueSoon, NOT_RELEVANT_REASONS, noteSource, readChoice, reasonNote, rowAnchor, rowOutcome, yourVote } from "./decide.ts";

const VOTES = [
  { person: "Shaun Jones", status: "pursue", decided_at: "2026-10-27T10:00:00Z" },
  { person: "David Wood", status: "dismissed", decided_at: "2026-10-27T11:00:00Z" },
];

test("your vote is your latest decision on the call, or none", () => {
  assert.deepEqual(yourVote(VOTES, "David Wood"), VOTES[1]);
  assert.equal(yourVote(VOTES, "Lisa"), null);
  assert.equal(yourVote(VOTES, null), null);
});

test("the Decide button reads Decide, Change or Add yours (Q14, C5)", () => {
  assert.equal(decideLabel({ yours: null, callStatus: null }), "Decide");
  assert.equal(decideLabel({ yours: VOTES[1], callStatus: "pursue" }), "Change");
  assert.equal(decideLabel({ yours: null, callStatus: "pursue" }), "Add yours");
});

test("a call you have not decided that closes within 14 days says when", () => {
  assert.equal(dueLine(0), "due today");
  assert.equal(dueLine(1), "due tomorrow");
  assert.equal(dueLine(3), "due in 3 days");
  assert.equal(dueLine(14), "due in 14 days");
  assert.equal(dueLine(15), "");
  assert.equal(dueLine(-1), "");
  assert.equal(dueLine(null), "");
});

test("a note came from a Slack thread reply when its author is a Slack member id", () => {
  assert.equal(noteSource("U08V7ULPH1N"), "Slack thread reply");
  assert.equal(noteSource("David Wood"), "on the dashboard");
  assert.equal(noteSource(null), "on the dashboard");
});


test("Not relevant asks why when Claude rated the call yes or maybe (David, 5 Nov)", () => {
  assert.equal(asksReason("yes"), true);
  assert.equal(asksReason("maybe"), true);
  assert.equal(asksReason("no"), false);
  assert.equal(asksReason(null), false);
});

test("the reasons offered: the work, the customer, the listing, the time (David, 5 and 16 Nov)", () => {
  assert.deepEqual(NOT_RELEVANT_REASONS.map((r) => r.label), [
    "Too large for Velocity", "Too specialized for Velocity", "Mostly hardware", "Cyber or enterprise IT", "Staffing or IT support",
    "Wrong customer or eligibility",
    "Too broad, no clear fit", "Planning only, no award", "Award or sole-source notice",
    "Too little time to respond",
  ]);
  assert.equal(new Set(NOT_RELEVANT_REASONS.map((r) => r.key)).size, NOT_RELEVANT_REASONS.length);
  for (const r of NOT_RELEVANT_REASONS) assert.deepEqual(readChoice(`not_relevant:${r.key}`), { status: "not_relevant", reason: r.key });
});

test("a Decide button's value carries the decision and, for Not relevant, its reason", () => {
  assert.deepEqual(readChoice("pursue"), { status: "pursue", reason: null });
  assert.deepEqual(readChoice("pursue_draft"), { status: "pursue_draft", reason: null });
  assert.deepEqual(readChoice("not_relevant:hardware"), { status: "not_relevant", reason: "hardware" });
  assert.deepEqual(readChoice("not_relevant:other"), { status: "not_relevant", reason: "other" });
  assert.deepEqual(readChoice("not_relevant:nonsense"), { status: "not_relevant", reason: null });
  assert.deepEqual(readChoice(null), { status: null, reason: null });
});

test("the reason becomes the decision's note, with the person's own words after it", () => {
  assert.equal(reasonNote("hardware", ""), "Mostly hardware");
  assert.equal(reasonNote("hardware", " the software is a small part of a radar upgrade "), "Mostly hardware: the software is a small part of a radar upgrade");
  assert.equal(reasonNote("large", "a full JADC2 prime"), "Too large for Velocity: a full JADC2 prime");
  assert.equal(reasonNote("other", "Only open to universities"), "Only open to universities");
  assert.equal(reasonNote("other", "  "), "");
  assert.equal(reasonNote(null, "a note"), "a note");
});

test("Umbrella announcement only is a listing tag now, not a Not relevant reason (David, 16 Nov 2026)", () => {
  assert.equal(NOT_RELEVANT_REASONS.some((r) => r.key === "umbrella"), false);
  assert.deepEqual(readChoice("not_relevant:umbrella"), { status: "not_relevant", reason: null });   // an old form: the words alone
});

test("a call's row has an id safe in a URL fragment, so a decision can come back to it (Task 1, 18 Nov 2026)", () => {
  assert.equal(rowAnchor("afwerx-dow-sttr-specific-topic-27-tz-release-1"), "call-afwerx-dow-sttr-specific-topic-27-tz-release-1");
  assert.equal(rowAnchor("dsip-AF27T-001"), "call-dsip-AF27T-001");
  assert.equal(rowAnchor("nstxl:4521/spec x"), "call-nstxl_4521_spec_x");
});

test("the Decide cell of the call a decision came back to says Saved, Already saved, or why not", () => {
  const id = "sam-123";
  assert.deepEqual(rowOutcome({ row: id, notice: "Pursue: Radar study." }, id), { tone: "good", text: "Saved" });
  assert.deepEqual(rowOutcome({ row: id, notice: "Already saved: Pursue on Radar study." }, id), { tone: "good", text: "Already saved" });
  assert.deepEqual(rowOutcome({ row: id, error: "It was changed meanwhile to not_relevant by Shaun Jones. Nothing saved; reload and try again." }, id),
    { tone: "conflict", text: "It was changed meanwhile to not_relevant by Shaun Jones. Nothing saved; reload and try again." });
  assert.equal(rowOutcome({ row: "other-call", notice: "Pursue: Other." }, id), null);   // only the call that was decided
  assert.equal(rowOutcome({ notice: "Pursue: Radar study." }, id), null);
  assert.equal(rowOutcome({ row: id }, id), null);
});

test("the due line is orange only within 7 days, as closing soon is everywhere else (SV1, PRO-952)", () => {
  assert.equal(dueSoon(0), true);
  assert.equal(dueSoon(7), true);
  assert.equal(dueSoon(8), false);
  assert.equal(dueSoon(14), false);
  assert.equal(dueSoon(null), false);
  assert.equal(dueSoon(-1), false);
});
