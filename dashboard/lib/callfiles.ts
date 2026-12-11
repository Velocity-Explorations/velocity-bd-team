// The call's own files (PRO-958, PRO-959): what a draft's 00_solicitation folder on Drive held when a step read it, how the
// Writer read each one or why not, the portal the worker fetched it from, and what it could not fetch. The worker saves the
// list with the step's phases as soon as it has read them, and in the step's content when it ends. Between steps it looks in
// the folder every two minutes, so a file put there since is listed before the next step reads it. No imports, so
// `node --test` can load it directly.

export type CallFile = {
  id: string; name: string; link: string; size: number; origin: string; how: string; why: string; transcript: string;
  characters: number; sent: number;
};
/** A file that is the owner's to fetch, because the portal would not give it to the worker or no robot may ask (PRO-960): its
 *  name, its link, the reason or where it is, and the words its name has once it is in the folder. */
export type ToFetch = { name: string; url: string; why: string; named?: string[] };
type Listed = { folder: string; note: string; files: CallFile[]; toFetch: ToFetch[] };
export type CallFiles = Listed & { step: string; at: string | null };
/** A file in the folder as the idle worker last saw it (drive_items). */
export type FolderFile = { id: string; name: string; web_link: string | null; modified_at: string | null; indexed_at: string };
type Step = { id: number; step: string; content?: string | null; phases?: string | null; started_at?: string | null };

function parsed(text: string | null | undefined): unknown {
  try {
    return JSON.parse(text || "null");
  } catch {
    return null;
  }
}

/** The files a step recorded, or null for one that ran before the worker read them, or that has not read them yet. */
function recorded(step: Step): Listed | null {
  const phases = parsed(step.phases);
  const found = (parsed(step.content) as Record<string, unknown> | null)?.call_files
    ?? (Array.isArray(phases) ? (phases as Record<string, unknown>[]).find((p) => p?.call_files)?.call_files : null);
  if (!found || typeof found !== "object") return null;
  const { folder, note, files, to_fetch } = found as Record<string, unknown>;
  if (!Array.isArray(files)) return null;
  const words = (value: unknown) => (typeof value === "string" ? value : "");
  const named = (value: unknown) => (Array.isArray(value) ? value : [])
    .filter((f): f is Record<string, unknown> => Boolean(f) && typeof f === "object" && typeof f.name === "string");
  return {
    folder: words(folder), note: words(note),
    files: named(files).map((f) => ({
      id: words(f.id), name: words(f.name), link: words(f.link), size: Number(f.size) || 0, origin: words(f.origin), how: words(f.how),
      why: words(f.why), transcript: words(f.transcript), characters: Number(f.characters) || 0, sent: Number(f.sent) || 0,
    })),
    toFetch: named(to_fetch).map((f) => ({
      name: words(f.name), url: words(f.url), why: words(f.why),
      ...(Array.isArray(f.named) ? { named: f.named.filter((w): w is string => typeof w === "string" && w !== "") } : {}),
    })),
  };
}

/** The files as the newest step that looked in the folder found them, or null when none has. */
export function callFiles(steps: Step[]): CallFiles | null {
  for (const step of [...steps].sort((a, b) => b.id - a.id)) {
    const found = recorded(step);
    if (found) return { step: step.step, at: step.started_at ?? null, ...found };
  }
  return null;
}

/** Whether the Writer has a file's words: the file itself, or another in the folder that says the same. */
export function wasRead(file: CallFile): boolean {
  return file.sent > 0 || file.why.startsWith("the same as ");
}

/** "786 KB", "1.9 MB"; nothing for a Google Doc, which has no size. */
export function sizeWords(bytes: number): string {
  if (!bytes) return "";
  return bytes < 999_500 ? `${Math.max(1, Math.round(bytes / 1_000))} KB` : `${(bytes / 1_000_000).toFixed(1)} MB`;
}

/** A file's line: what it is and how it was read, its size, where the worker fetched it, and how much of a long one each call
 *  holds; or why it was not read. */
export function fileLine(file: CallFile): string {
  if (!wasRead(file)) return `Not read: ${file.why || "no reason was recorded"}`;
  const how = file.how || file.why;
  const cut = file.sent && file.sent < file.characters ? `the first ${Math.round((file.sent / file.characters) * 100)}% of it read` : "";
  const line = [how, sizeWords(file.size), file.origin && `from ${file.origin}`, cut].filter(Boolean).join(", ");
  return line ? line[0].toUpperCase() + line.slice(1) : "Read";
}

/** Whether a file in the folder is the one: its name has every word of one of the entries, as drafting/owner_files.py here(). */
function isHere(wanted: ToFetch, folder: FolderFile[]): boolean {
  const held = folder.map((f) => new Set(f.name.toLowerCase().match(/[a-z0-9]+/g) ?? []));
  return (wanted.named ?? []).some((entry) => held.some((words) => entry.split(" ").every((word) => words.has(word))));
}

/** A row of the section: the file, its line, and whether the Writer has it ("read"), will at the next step ("next"), does not
 *  ("left"), or it is the owner's to fetch ("yours"). */
export type FileRow = { id: string; name: string; link: string; line: string; state: "read" | "next" | "left" | "yours"; transcript: string };

/** Each file as the newest step found it. Once the worker has looked in the folder since, what came or changed after that
 *  step is the next one's to read, and what is gone is left out. Last, what is the owner's to fetch and not there yet. */
export function fileRows(found: CallFiles | null, folder: FolderFile[]): FileRow[] {
  const time = (at: string | null | undefined) => (at ? Date.parse(at) : 0);
  const row = (f: CallFile): FileRow => ({ id: f.id, name: f.name, link: f.link, line: `${fileLine(f)}.`, state: wasRead(f) ? "read" : "left", transcript: f.transcript });
  const read = time(found?.at);
  const yours = (found?.toFetch ?? []).filter((f) => !isHere(f, folder))
    .map((f, i): FileRow => ({ id: `to-fetch-${i}`, name: f.name, link: f.url, line: `Yours to fetch: ${f.why}.`, state: "yours", transcript: "" }));
  if (!folder.length || (found && Math.max(...folder.map((f) => time(f.indexed_at))) <= read)) return [...(found?.files ?? []).map(row), ...yours];
  const known = new Map((found?.files ?? []).map((f) => [f.id, f]));
  const standing = folder.map((f): FileRow => {
    const before = known.get(f.id);
    if (before && time(f.modified_at) <= read) return row(before);
    return { id: f.id, name: f.name, link: f.web_link ?? "", transcript: "", state: "next",
      line: before ? "Changed since it was read. The next step reads it again." : "In the folder. The next step reads it." };
  });
  return [...standing, ...yours];
}

/** "4 of 5 read", "5 files, none read yet", or "no files yet", then ", 3 to fetch" when some are the owner's. */
export function filesCount(rows: FileRow[]): string {
  const files = rows.filter((r) => r.state !== "yours");
  const read = files.filter((r) => r.state === "read").length;
  const yours = rows.length - files.length;
  const have = !files.length ? "no files yet" : read ? `${read} of ${files.length} read` : `${files.length} ${files.length === 1 ? "file" : "files"}, none read yet`;
  return yours ? `${have}, ${yours} to fetch` : have;
}

/** How many of the files the Writer has, or will at the next step, that Requirements and checklist was written without; 0
 *  before it has run. The later steps work from that analysis, so a draft whose files came after it is worth sending back
 *  there. */
export function newSinceRequirements(steps: Step[], rows: FileRow[]): number {
  const last = [...steps].sort((a, b) => b.id - a.id).find((s) => s.step === "requirements" && s.content);
  if (!last) return 0;
  const had = new Set((recorded(last)?.files ?? []).filter(wasRead).map((f) => f.id));
  return rows.filter((r) => (r.state === "read" || r.state === "next") && !had.has(r.id)).length;
}
