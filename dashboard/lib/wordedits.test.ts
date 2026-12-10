import { test } from "node:test";
import assert from "node:assert/strict";
import { editsCount, leftInWord, wordEdits } from "./wordedits.ts";

const change = { section: "1. Price", before: "The price is [NEEDS INPUT: price].", after: "The price is $250,000." };
const edits = { draft: "draft_final.md", who: "Shaun Jones", at: "2026-12-10T21:05:00Z", link: "https://drive.example.invalid/x",
  changes: [change, { section: "2. Team", before: "", after: "A new line." }], missed: [], comments: 0, pictures: 0 };

test("each reading of a Word file is listed, the newest first, with who saved it and when", () => {
  const found = wordEdits([
    { id: 4, scanned_at: "2026-12-10T21:12:00Z", edits },
    { id: 9, scanned_at: "2026-12-11T15:00:00Z", edits: { ...edits, who: "David Wood", changes: [change] } },
    { id: 10, scanned_at: "2026-12-11T16:00:00Z", edits: { ...edits, changes: [] } },   // formatting alone changed
    { id: 11, scanned_at: "2026-12-11T17:00:00Z", edits: null },
  ]);
  assert.deepEqual(found.map((e) => [e.id, e.who, e.draft, e.savedAt, e.readAt, e.changes.length]), [
    [9, "David Wood", "draft_final.md", "2026-12-10T21:05:00Z", "2026-12-11T15:00:00Z", 1],
    [4, "Shaun Jones", "draft_final.md", "2026-12-10T21:05:00Z", "2026-12-10T21:12:00Z", 2]]);
  assert.deepEqual(found[1].changes[1], { section: "2. Team", before: "", after: "A new line." });
  assert.equal(editsCount(found), "3 changes");
  assert.deepEqual(wordEdits([]), []);
});

test("what stays in the Word file alone is said, and so is a change the draft had no place for", () => {
  const [one] = wordEdits([{ id: 1, scanned_at: "t", edits: { ...edits, comments: 2, pictures: 1, missed: [change] } }]);
  assert.equal(leftInWord(one), "2 comments and 1 picture stay in the Word file alone. Put what the Writer should know in Add material. " +
    "1 change had no place in the draft any more:");
  assert.equal(leftInWord({ ...one, comments: 1, pictures: 0, missed: [] }),
    "1 comment stays in the Word file alone. Put what the Writer should know in Add material.");
  assert.equal(leftInWord({ ...one, comments: 0, pictures: 0, missed: [] }), "");
  assert.equal(leftInWord({ ...one, comments: 0, pictures: 0, missed: [], dashes: 2 }), "The new words have 2 dashes: take them out in the Word file too.");
});
