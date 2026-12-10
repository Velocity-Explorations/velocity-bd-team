import assert from "node:assert/strict";
import { test } from "node:test";
import { firstLine, materialNotes, mayRemove, readLine, withLinks } from "./material.ts";

const event = (id: number, kind: string, text: string, at = "2026-12-10T11:25:00Z") => ({ id, kind, text, at, who: "David Wood" });
const step = (name: string, read: number[] | null, started = "2026-12-10T12:00:00Z") =>
  ({ step: name, started_at: started, content: JSON.stringify(read ? { document: "x", material_read: read } : { document: "x" }) });
const label = (s: string) => ({ outline: "Outline", draft: "First draft", compliance: "Compliance check" })[s] ?? s;

test("the notes are the added material, oldest first, without the removed ones or the rest of the history", () => {
  const notes = materialNotes([event(9, "material", " Second "), event(2, "approved", "Approved"), event(3, "material", "First"),
    event(4, "material_off", "Taken back"), event(5, "material_removed", "Removed added material: Taken back")], []);
  assert.deepEqual(notes.map((n) => [n.id, n.text]), [[3, "First"], [9, "Second"]]);
});

test("each note names the steps whose prompts held it, once each", () => {
  const [a, b] = materialNotes([event(1, "material", "A"), event(2, "material", "B")],
    [step("outline", [1]), step("draft", [1, 2]), step("draft", [1, 2]), step("compliance", [])]);
  assert.equal(readLine(a, label), "Read by Outline, First draft");
  assert.equal(readLine(b, label), "Read by First draft");
});

test("a step from before the worker recorded it says nothing either way", () => {
  const before = materialNotes([event(1, "material", "A")], [step("outline", null)]);
  assert.equal(readLine(before[0], label), "Steps so far did not record what they read");
  const earlier = materialNotes([event(1, "material", "A")], [step("outline", null, "2026-12-10T11:00:00Z")]);   // ran before the note
  assert.equal(readLine(earlier[0], label), "The next step reads it");
  const since = materialNotes([event(1, "material", "A")], [step("outline", null), step("compliance", [1])]);
  assert.equal(readLine(since[0], label), "Read by Compliance check");
  const broken = materialNotes([event(1, "material", "A")], [{ step: "outline", started_at: "2026-12-10T12:00:00Z", content: "not json" }]);
  assert.equal(broken[0].readBy.length, 0);
});

test("a note's row shows its first line with words", () => {
  assert.equal(firstLine("\r\n\r\n1. The benchmark is due 18 Dec\r\n2. More"), "The benchmark is due 18 Dec");
  assert.equal(firstLine("https://example.invalid/baa.pdf"), "https://example.invalid/baa.pdf");
  assert.equal(firstLine("2026 is the year"), "2026 is the year");
});

test("a link in a note opens, without the sentence's full stop", () => {
  assert.deepEqual(withLinks("See https://example.invalid/baa.pdf. Then ask."),
    [{ text: "See " }, { text: "https://example.invalid/baa.pdf", href: "https://example.invalid/baa.pdf" }, { text: ". Then ask." }]);
  assert.deepEqual(withLinks("javascript:alert(1)"), [{ text: "javascript:alert(1)" }]);
});

test("the owner removes any note, and anyone else only their own", () => {
  assert.equal(mayRemove({ who: "Shaun Jones" }, "David Wood", "David Wood"), true);
  assert.equal(mayRemove({ who: "Shaun Jones" }, "Shaun Jones", "David Wood"), true);
  assert.equal(mayRemove({ who: "Lisa Hall" }, "Shaun Jones", "David Wood"), false);
  assert.equal(mayRemove({ who: "Lisa Hall" }, null, "David Wood"), false);
});
