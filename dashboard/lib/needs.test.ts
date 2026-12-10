import assert from "node:assert/strict";
import { test } from "node:test";
import { needsYou, type NeedsInput } from "./needs.ts";

const LABELS: Record<string, string> = { submit: "Submission packet", go_no_go: "Go or no-go", reviews: "Reviews", outline: "Outline", draft: "First draft", final: "Final checks" };
const step = (name: string, over: Partial<NeedsInput["step"]> = {}) => ({ name, label: LABELS[name], state: "ready", error: null, ...over });
const gate = (name: string, word: string, unread = false) => ({ name, word, unread });
const item = (id: number, text: string, due: string | null, owner = "David Wood", done = 0, origin = "reviews") => ({ id, text, owner, due_date: due, done, origin });
const input = (over: Partial<NeedsInput> = {}): NeedsInput => ({
  step: step("submit"), gate: null, brief: null, mode: "auto", budget: 200, proposed: 0, open: { findings: [], claims: [], placeholders: {} }, checklist: [], submitBy: null, due: null, today: "2026-12-10", ...over });

test("it says where the draft got to and why it stopped, and what to decide (PRO-974)", () => {
  const said = (over: Partial<NeedsInput>) => {
    const found = needsYou(input(over));
    return [found.why, ...found.decide];
  };
  assert.deepEqual(said({}), ["It has reached its submission packet. Nothing has been sent: only its owner can submit it.",
    "Submit it on the portal, or send it back to a step to use what has been added since."]);
  assert.deepEqual(said({ step: step("go_no_go"), brief: "No-go" }), ["Auto stopped here, since the brief recommends No-go.", "Go, Go with conditions, or No-go."]);
  assert.equal(said({ step: step("go_no_go") })[0], "Auto stopped here, since nobody could read what the brief recommends.");
  assert.equal(said({ step: step("go_no_go"), brief: "Go", mode: "semi_auto" })[0], "Go or no-go is ready. The brief recommends Go.");
  assert.deepEqual(said({ step: step("reviews"), gate: gate("Gold team", "no-bid") }), ["Auto stopped here, since the Gold team says no-bid.", "Approve the draft, or ask for changes."]);
  assert.deepEqual(said({ step: step("reviews"), gate: gate("Gold team", "fix first"), mode: "semi_auto", proposed: 3 }),
    ["Reviews are ready, and the Gold team recommends fix first.", "Accept, reject or edit the 3 changes still to decide, then approve the draft or ask for changes."]);
  assert.deepEqual(said({ step: step("outline"), gate: gate("Pink team", "2 gaps"), mode: "semi_auto" }),
    ["The Outline is ready, and the Pink team found 2 gaps.", "Approve it, or ask for changes."]);
  assert.equal(said({ step: step("outline"), gate: gate("Pink team", "passed"), mode: "manual" })[0], "The Outline is ready, and the Pink team passed it.");
  assert.equal(said({ step: step("outline"), gate: gate("Pink team", "read the review", true), mode: "manual" })[0], "The Outline is ready.");
  assert.equal(said({ step: step("draft"), mode: "manual" })[0], "First draft is ready.");
  assert.deepEqual(said({ step: step("draft", { state: "failed", error: "the model refused this request" }) }),
    ["First draft failed: the model refused this request", "Retry it, once the reason is dealt with."]);
  assert.deepEqual(said({ step: step("draft", { state: "blocked", error: "budget reached" }) }),
    ["It has reached its $200 cap at First draft.", "Raise the cap, or stop the draft."]);
});

test("it says what to supply, by kind, and what is still wrong after the rounds", () => {
  const open = { findings: ["No schedule", "No price"], claims: ["The test ran"], placeholders: { "NEEDS INPUT": 49, "NEEDS FACT": 1, "PERSON WRITES": 4, other: 0 } };
  const found = needsYou(input({ open }));
  assert.deepEqual(found.supply, ["49 inputs", "1 company fact", "4 passages in a person's own words"]);
  assert.deepEqual(found.wrong, { items: ["No fact behind it: The test ran", "No schedule", "No price"], more: 0 });
  const many = needsYou(input({ open: { ...open, findings: Array.from({ length: 9 }, (_, i) => `Finding ${i}`) } }));
  assert.equal(many.wrong.items.length, 4);
  assert.equal(many.wrong.more, 6);
});

test("it lists the next tasks, late ones first, and the dates that matter", () => {
  const checklist = [item(1, "Sign the letter", "2026-12-18"), item(2, "Open the account", "2026-12-09"), item(3, "Any time", null), item(4, "Done", "2026-12-08", "David Wood", 1),
    item(5, "Fill the 49 inputs", "2026-12-11", "David Wood", 0, "final"), item(6, "Record the video", "2026-12-21", "Shaun Jones", 0, "requirements"),
    item(7, "Read the rules", "2026-12-18"), item(8, "Last", "2027-01-20")];
  const found = needsYou(input({ checklist, submitBy: "2027-01-29", due: "2027-02-03" }));
  assert.deepEqual(found.tasks.items.map((t) => [t.text, t.who, t.due, t.late]), [
    ["Open the account", "David Wood", "2026-12-09", true], ["Sign the letter", "David Wood", "2026-12-18", false],
    ["Read the rules", "David Wood", "2026-12-18", false], ["Record the video", "Shaun Jones", "2026-12-21", false]]);
  assert.equal(found.tasks.more, 2);                                    // the placeholders are under what to supply
  assert.deepEqual(found.dates, [{ label: "Submit by", date: "2027-01-29" }, { label: "Due", date: "2027-02-03" }]);
});

test("a draft with nothing else open says only why it waits and what to decide", () => {
  const found = needsYou(input());
  assert.deepEqual([found.supply, found.wrong, found.tasks, found.dates], [[], { items: [], more: 0 }, { items: [], more: 0 }, []]);
});
