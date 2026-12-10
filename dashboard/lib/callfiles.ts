// The call's own files (PRO-959): what a draft's 00_solicitation folder on Drive held when a step read it, how the Writer
// read each one, and why not when it did not. The worker keeps the list in each step's content. No imports, so
// `node --test` can load it directly.

export type CallFile = {
  id: string; name: string; link: string; size: number; how: string; why: string; transcript: string; characters: number; sent: number;
};
export type CallFiles = { step: string; at: string | null; folder: string; note: string; files: CallFile[] };
type Step = { id: number; step: string; content?: string | null; started_at?: string | null };

/** The files a step recorded, or null for one that ran before the worker read them. */
function recorded(step: Step): { folder: string; note: string; files: CallFile[] } | null {
  let found: unknown;
  try {
    found = (JSON.parse(step.content || "null") as Record<string, unknown> | null)?.call_files;
  } catch {
    return null;
  }
  if (!found || typeof found !== "object") return null;
  const { folder, note, files } = found as Record<string, unknown>;
  if (!Array.isArray(files)) return null;
  const words = (value: unknown) => (typeof value === "string" ? value : "");
  return {
    folder: words(folder), note: words(note),
    files: files.filter((f): f is Record<string, unknown> => Boolean(f) && typeof f === "object" && typeof f.name === "string").map((f) => ({
      id: words(f.id), name: words(f.name), link: words(f.link), size: Number(f.size) || 0, how: words(f.how), why: words(f.why),
      transcript: words(f.transcript), characters: Number(f.characters) || 0, sent: Number(f.sent) || 0,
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

/** A file's line: what it is and how it was read, its size, and how much of a long one each call holds; or why it was not read. */
export function fileLine(file: CallFile): string {
  if (!wasRead(file)) return `Not read: ${file.why || "no reason was recorded"}`;
  const how = file.how || file.why;
  const cut = file.sent && file.sent < file.characters ? `the first ${Math.round((file.sent / file.characters) * 100)}% of it read` : "";
  const line = [how, sizeWords(file.size), cut].filter(Boolean).join(", ");
  return line ? line[0].toUpperCase() + line.slice(1) : "Read";
}

/** How many files the Writer reads now that Requirements and checklist was written without, or 0 before it has run. The
 *  later steps work from that analysis, so a draft whose files came after it is worth sending back there. */
export function newSinceRequirements(steps: Step[], found: CallFiles): number {
  const last = [...steps].sort((a, b) => b.id - a.id).find((s) => s.step === "requirements" && s.content);
  if (!last) return 0;
  const had = new Set((recorded(last)?.files ?? []).filter(wasRead).map((f) => f.id));
  return found.files.filter((f) => wasRead(f) && !had.has(f.id)).length;
}
