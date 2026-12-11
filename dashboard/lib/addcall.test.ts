import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { test } from "node:test";
import { addedNotice, callIdFor, portalOf, readAdded, sameLink } from "./addcall.ts";

const hash = (text: string) => createHash("sha256").update(text).digest("hex");
const TEXT = "The command wants an application that shows every radio net on one page.";
const form = (over: Record<string, unknown> = {}) => ({ title: "Radio net display", url: "https://example.mil/notice/7", portal: "Email", type: "RFI", agency: "A command", due: "2027-01-31", text: TEXT, ...over });

test("a link to a portal the scans know gives the call that portal and the id its scan would (PRO-985)", () => {
  const uuid = "3FE305E0-bc23-4569-b0bf-c095ef340001";
  assert.deepEqual(portalOf(`https://vulcan-sof.com/login/ng2/call/${uuid}/about`, ""), { portal: "Vulcan SOF", id: `vulcan-${uuid.toLowerCase()}` });
  assert.deepEqual(portalOf(`https://vulcan-sof.com/login/ng2/search?collectionUuid=${uuid}`, ""), { portal: "Vulcan SOF", id: `vulcan-${uuid.toLowerCase()}` });
  const notice = "B02E94772d674a89ab5e1e954dae9d3f";
  assert.deepEqual(portalOf(`https://sam.gov/opp/${notice}/view`, ""), { portal: "SAM.gov", id: `samgov-${notice.toLowerCase()}` });
  assert.deepEqual(portalOf(`https://sam.gov/workspace/contract/opp/${notice}/view`, ""), { portal: "SAM.gov", id: `samgov-${notice.toLowerCase()}` });
  assert.deepEqual(portalOf("https://www.diu.mil/work-with-us/submit-solution/PROJ00655", ""), { portal: "DIU", id: "diu-PROJ00655" });
  assert.deepEqual(portalOf("https://www.dodsbirsttr.mil/topics-app/", "don27bz02-nv099 Edge radio nets"), { portal: "DSIP", id: "dsip-don27bz02-nv099" });
  for (const url of ["https://nstxl.org/opportunity/a/", "https://vulcan-sof.com.evil.net/call/" + uuid, "https://sam.gov/search", "not a link", ""]) {
    assert.equal(portalOf(url, "Radio net display"), null, url);
  }
});

test("any other call gets an id of its own, the same for the same link, or for the same title with none", () => {
  const id = callIdFor({ title: "Radio net display", url: "https://example.mil/notice/7/", portal: "Email" }, hash);
  assert.match(id, /^added-[0-9a-f]{16}$/);
  assert.equal(callIdFor({ title: "Another name", url: "https://EXAMPLE.mil/notice/7", portal: "GovTribe" }, hash), id);
  const byTitle = callIdFor({ title: "Radio  Net display", url: "", portal: "Email" }, hash);
  assert.equal(callIdFor({ title: "radio net display ", url: "", portal: "email" }, hash), byTitle);
  assert.notEqual(callIdFor({ title: "radio net display", url: "", portal: "GovTribe" }, hash), byTitle);
});

test("the form is read with its spaces tidied and its text whole", () => {
  const read = readAdded(form({ title: "  Radio  net display ", text: `  ${TEXT}\r\n\r\nSecond part.  ` }));
  assert.ok(read.ok);
  assert.deepEqual(read.call, { title: "Radio net display", url: "https://example.mil/notice/7", portal: "Email", type: "RFI", agency: "A command", due: "2027-01-31", text: `${TEXT}\n\nSecond part.` });
  const least = readAdded(form({ url: "", type: "", agency: undefined, due: "" }));
  assert.ok(least.ok && least.call.url === "" && least.call.agency === "" && least.call.due === "");
});

test("what is missing or wrong is said for its own field", () => {
  const wrong = (over: Record<string, unknown>) => {
    const read = readAdded(form(over));
    return read.ok ? {} : read.errors;
  };
  assert.deepEqual(wrong({ title: " " }), { title: "Give the call a title." });
  assert.deepEqual(wrong({ portal: "" }), { portal: "Say where it was posted." });
  assert.deepEqual(wrong({ url: "javascript:alert(1)" }), { url: "Give a full link, starting with https://, or leave it empty." });
  assert.deepEqual(wrong({ url: "example.mil/7" }), { url: "Give a full link, starting with https://, or leave it empty." });
  assert.deepEqual(wrong({ due: "2027-02-31" }), { due: "That is not a date." });
  assert.deepEqual(wrong({ text: "Too short." }), { text: "Paste the call's text: the judges rate what they can read." });
  assert.deepEqual(wrong({ text: "x".repeat(50_001) }), { text: "The text is 50,001 characters; keep it under 50,000." });
  assert.deepEqual(Object.keys(wrong({ title: "", portal: "", text: "" })).sort(), ["portal", "text", "title"]);
});

test("two links to the same page are the same, whatever their case, slash or fragment", () => {
  assert.equal(sameLink("https://Example.mil/Notice/7/#top"), sameLink("http://example.mil/Notice/7"));
  assert.notEqual(sameLink("https://example.mil/notice?id=7"), sameLink("https://example.mil/notice?id=8"));
  assert.equal(sameLink(""), "");
});

test("the notice says when the verdicts come, and that they wait while the scan PC is off", () => {
  const now = Date.parse("2026-12-11T15:00:00Z");
  assert.equal(addedNotice("Radio net display", "2026-12-11T14:59:30Z", now), "Added Radio net display. Claude and Grok are rating it; reload in a minute or two for their verdicts.");
  assert.equal(addedNotice("Radio net display", "2026-12-11T14:00:00Z", now), "Added Radio net display. Claude and Grok will rate it when the scan PC is back on.");
  assert.equal(addedNotice("Radio net display", null, now), "Added Radio net display. Claude and Grok will rate it when the scan PC is back on.");
});
