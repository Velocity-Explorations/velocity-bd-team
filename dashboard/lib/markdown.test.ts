import assert from "node:assert/strict";
import { test } from "node:test";
import { anchor, blocks, contents, spans } from "./markdown.ts";

test("a line's bold, italics and code become runs, and a mark without its partner stays text (PRO-975)", () => {
  assert.deepEqual(spans("**Fix first.** Still open: `2` of *three*"), [
    { text: "Fix first.", style: "strong" }, { text: " Still open: " }, { text: "2", style: "code" }, { text: " of " }, { text: "three", style: "em" }]);
  assert.deepEqual(spans("5 * 3 is 15, and **not closed"), [{ text: "5 * 3 is 15, and **not closed" }]);
  assert.deepEqual(spans("<b>no html</b>"), [{ text: "<b>no html</b>" }]);   // drawn as text
  assert.deepEqual(spans(""), []);
});

test("a report reads as headings, paragraphs, lists two deep and tables", () => {
  const found = blocks(["# Color Team Review", "", "**A title**", "goes on", "", "## Still open", "", "- One", "  - Inside", "- Two", "", "1. First", "2. Second", "",
    "| What | Who |", "|---|---|", "| Run it | **Shaun** |", "| Sign | |", "", "After."].join("\r\n"));
  assert.deepEqual(found.map((b) => b.kind), ["heading", "paragraph", "heading", "list", "list", "table", "paragraph"]);
  assert.deepEqual(found[1], { kind: "paragraph", spans: [{ text: "A title", style: "strong" }, { text: " goes on" }] });
  assert.deepEqual(found[3], { kind: "list", ordered: false, items: [
    { spans: [{ text: "One" }], items: [[{ text: "Inside" }]] }, { spans: [{ text: "Two" }], items: [] }] });
  assert.equal(found[4].kind === "list" && found[4].ordered, true);
  assert.deepEqual(found[5], { kind: "table", head: [[{ text: "What" }], [{ text: "Who" }]],
    rows: [[[{ text: "Run it" }], [{ text: "Shaun", style: "strong" }]], [[{ text: "Sign" }], []]] });
  assert.deepEqual(contents(found), [{ text: "Still open", id: "still-open" }]);
  assert.equal(anchor("Blue team: the win themes"), "blue-team-the-win-themes");
});

test("two lists apart stay two lists, and a line with a bar but no divider is text", () => {
  const found = blocks("- One\n\nBetween.\n\n- Two\n\n| not a table");
  assert.deepEqual(found.map((b) => b.kind), ["list", "paragraph", "list", "paragraph"]);
});
