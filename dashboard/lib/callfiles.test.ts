import assert from "node:assert/strict";
import { test } from "node:test";
import { type CallFile, callFiles, fileLine, fileRows, filesCount, type FolderFile, newSinceRequirements, sizeWords, wasRead } from "./callfiles.ts";

const file = (over: Partial<CallFile>): CallFile => ({
  id: "d1", name: "BAA.pdf", link: "https://drive.example/d1", size: 805_447, origin: "", how: "PDF, 50 pages", why: "", transcript: "", characters: 1_000, sent: 1_000, ...over,
});
const step = (id: number, name: string, files: Partial<CallFile>[] | null, over = {}) => ({
  id, step: name, started_at: `2026-12-10T1${id}:00:00Z`,
  content: JSON.stringify(files ? { call_files: { folder: "https://drive.example/f", note: "", characters: 1, files: files.map(file) } } : { document: "x" }), ...over,
});

test("the list is the newest step's that looked in the folder; steps from before it are passed over (PRO-959)", () => {
  const steps = [step(3, "alignment", null), step(1, "discovery", [{ name: "Topic.txt" }]), step(2, "summary", [{ name: "Topic.txt" }, { id: "d2" }])];
  const found = callFiles(steps);
  assert.equal(found?.step, "summary");
  assert.equal(found?.at, "2026-12-10T12:00:00Z");
  assert.equal(found?.folder, "https://drive.example/f");
  assert.deepEqual(found?.files.map((f) => f.name), ["Topic.txt", "BAA.pdf"]);
  assert.equal(callFiles([step(3, "alignment", null), { id: 4, step: "requirements", content: "not json" }, { id: 5, step: "outline", content: null }]), null);
  assert.deepEqual(callFiles([step(1, "discovery", [])])?.files, []);   // an empty folder was still looked in
});

test("a file's line says how it was read and its size, or why it was not", () => {
  assert.equal(fileLine(file({})), "PDF, 50 pages, 805 KB");
  assert.equal(fileLine(file({ how: "scanned PDF, read from its transcript", size: 1_972_377 })), "Scanned PDF, read from its transcript, 2.0 MB");
  assert.equal(fileLine(file({ how: "Google Doc", size: 0 })), "Google Doc");
  assert.equal(fileLine(file({ origin: "SAM.gov" })), "PDF, 50 pages, 805 KB, from SAM.gov");
  assert.equal(fileLine(file({ sent: 400 })), "PDF, 50 pages, 805 KB, the first 40% of it read");
  assert.equal(fileLine(file({ how: "", why: "a zip file. Unpack it into the folder", sent: 0, characters: 0 })), "Not read: a zip file. Unpack it into the folder");
  const twice = file({ how: "text", size: 24, why: "the same as Topic.txt", sent: 0 });
  assert.ok(wasRead(twice));
  assert.equal(fileLine(twice), "Text, 1 KB");
});

test("what the worker could not fetch is listed with its reason; a step from before PRO-958 has none", () => {
  const left = { name: "Attachment 2", url: "https://sam.example/b", why: "SAM.gov does not give it without a login" };
  const content = JSON.stringify({ call_files: { folder: "f", note: "", files: [], to_fetch: [left, { url: "no name" }, null] } });
  const found = callFiles([{ id: 1, step: "discovery", content, started_at: "2026-12-10T10:00:00Z" }]);
  assert.deepEqual(found?.toFetch, [left]);
  const yours = { id: "to-fetch-0", name: "Attachment 2", link: "https://sam.example/b", line: "Yours to fetch: SAM.gov does not give it without a login.", state: "yours", transcript: "" };
  assert.deepEqual(fileRows(found, []), [yours]);
  assert.deepEqual(fileRows(found, [inFolder("d1")]).map((r) => r.name), ["d1.pdf", "Attachment 2"]);   // after what stands in the folder
  assert.equal(filesCount(fileRows(found, [inFolder("d1")])), "1 file, none read yet, 1 to fetch");
  assert.equal(filesCount(fileRows(found, [])), "no files yet, 1 to fetch");
  assert.deepEqual(callFiles([step(1, "discovery", [])])?.toFetch, []);
});

test("what is the owner's to fetch leaves the list once a file whose name has its words is in the folder (PRO-960)", () => {
  const ask = (name: string, named: string[]) => ({ name, url: "https://portal.example/x", why: "on the portal", named });
  const to_fetch = [ask("The topic DON27BZ02-NV099", ["topic don27bz02 nv099"]), ask("Its instructions", ["instructions"]), ask("Its questions", ["q a", "qa", "questions answers"])];
  const found = callFiles([{ id: 1, step: "discovery", content: JSON.stringify({ call_files: { folder: "f", note: "", files: [], to_fetch } }), started_at: "2026-12-10T10:00:00Z" }]);
  assert.deepEqual(found?.toFetch.map((f) => f.named), to_fetch.map((f) => f.named));
  const left = (...names: string[]) => fileRows(found, names.map((name, i) => inFolder(`f${i}`, { name }))).filter((r) => r.state === "yours").map((r) => r.name);
  assert.deepEqual(left(), ["The topic DON27BZ02-NV099", "Its instructions", "Its questions"]);
  assert.deepEqual(left("topic_DON27BZ02-NV099_Edge.DOCX"), ["Its instructions", "Its questions"]);
  assert.deepEqual(left("DON27BZ02-NV099 topic details (DSIP).pdf", "DON27BZ02-NV099 Q&A.pdf"), ["Its instructions"]);
  assert.deepEqual(left("Navy/Instructions, Release 2.pdf", "NV099_QA.docx"), ["The topic DON27BZ02-NV099"]);
  assert.deepEqual(left("DON27BZ02-NV099 notice.pdf", "topic_DON27BZ02-NV011.docx", "Quality plan.pdf"), ["The topic DON27BZ02-NV099", "Its instructions", "Its questions"]);
});

test("sizes in words", () => {
  assert.deepEqual([0, 24, 17_569, 999_600, 1_000_000, 60_000_000].map(sizeWords), ["", "1 KB", "18 KB", "1.0 MB", "1.0 MB", "60.0 MB"]);
});

test("a running step's list comes with its phases, before the step has saved anything (David, 10 Dec 2026)", () => {
  const list = { folder: "https://drive.example/f", note: "", files: [file({ name: "Topic.txt" })] };
  const phases = JSON.stringify([{ label: "reading scanned pages", seconds: 27, cost: 0.09 }, { label: "reading the call's files", seconds: 4, cost: 0, call_files: list }]);
  const running = { id: 9, step: "reviews", content: null, phases, started_at: "2026-12-10T18:00:15Z" };
  assert.deepEqual(callFiles([step(1, "discovery", null), running])?.files.map((f) => f.name), ["Topic.txt"]);
  assert.equal(callFiles([{ ...running, phases: JSON.stringify([{ label: "x", seconds: 1 }, null]) }]), null);   // it has not read them yet
});

const inFolder = (id: string, over: Partial<FolderFile> = {}): FolderFile => ({
  id, name: `${id}.pdf`, web_link: `https://drive.example/${id}`, modified_at: "2026-12-09T21:00:00.000Z", indexed_at: "2026-12-10T15:00:00.000000+00:00", ...over,
});

test("a draft whose folder nobody has read yet lists what stands in it for the next step", () => {
  const rows = fileRows(null, [inFolder("d1"), inFolder("d2")]);
  assert.deepEqual(rows.map((r) => [r.name, r.link, r.line, r.state]), [
    ["d1.pdf", "https://drive.example/d1", "In the folder. The next step reads it.", "next"],
    ["d2.pdf", "https://drive.example/d2", "In the folder. The next step reads it.", "next"]]);
  assert.equal(filesCount(rows), "2 files, none read yet");
  assert.equal(filesCount(rows.slice(1)), "1 file, none read yet");
  assert.equal(filesCount([]), "no files yet");
});

test("once the worker has looked since the last step, a new, a changed and a removed file show as they are", () => {
  const read = callFiles([step(2, "summary", [{ id: "d1", name: "d1.pdf" }, { id: "d2", name: "d2.pdf" }, { id: "gone", name: "gone.pdf" }, { id: "z", name: "z.zip", sent: 0, why: "a zip file" }])])!;
  const look = [inFolder("d1"), inFolder("d2", { modified_at: "2026-12-10T14:00:00.000Z" }), inFolder("new"), inFolder("z", { name: "z.zip" })];
  const rows = fileRows(read, look);
  assert.deepEqual(rows.map((r) => [r.name, r.state, r.line]), [
    ["d1.pdf", "read", "PDF, 50 pages, 805 KB."], ["d2.pdf", "next", "Changed since it was read. The next step reads it again."],
    ["new.pdf", "next", "In the folder. The next step reads it."], ["z.zip", "left", "Not read: a zip file."]]);
  assert.equal(filesCount(rows), "1 of 4 read");
  const earlier = look.map((f) => ({ ...f, indexed_at: "2026-12-10T11:00:00+00:00" }));   // before that step read the folder
  assert.deepEqual(fileRows(read, earlier).map((r) => r.name), ["d1.pdf", "d2.pdf", "gone.pdf", "z.zip"]);
  assert.deepEqual(fileRows(read, []).map((r) => r.name), ["d1.pdf", "d2.pdf", "gone.pdf", "z.zip"]);
  assert.deepEqual(fileRows(null, []), []);
});

test("the files that came after Requirements and checklist are counted, and nothing before it has run", () => {
  const now = [{ id: "d1" }, { id: "d2" }, { id: "d3", sent: 0, why: "a spreadsheet" }];
  const outline = step(5, "outline", now);
  const rows = fileRows(callFiles([outline]), []);
  assert.equal(newSinceRequirements([outline], rows), 0);
  assert.equal(newSinceRequirements([step(4, "requirements", null), outline], rows), 2);               // written before any step read files
  assert.equal(newSinceRequirements([step(4, "requirements", [{ id: "d1" }]), outline], rows), 1);
  assert.equal(newSinceRequirements([step(4, "requirements", now), outline], rows), 0);
  assert.equal(newSinceRequirements([step(3, "requirements", null), step(4, "requirements", now), outline], rows), 0);   // it ran again with them
  assert.equal(newSinceRequirements([step(4, "requirements", null)], fileRows(null, [inFolder("d1")])), 1);   // waiting in the folder counts too
});
