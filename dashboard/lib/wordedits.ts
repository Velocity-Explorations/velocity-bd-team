// What people changed in a draft's Word file on Drive (PRO-983). The worker reads the file, puts the changes in the draft
// and keeps them with the scan it makes of it then (slop_scans.result_json.edits, drafting/word_edits.py). No imports, so
// `node --test` can load it directly.

export type WordChange = { section: string; before: string; after: string };
export type WordEdits = {
  id: number;
  draft: string;        // the draft's file name, draft_final.md
  who: string;
  savedAt: string;      // when they saved the Word file
  readAt: string;       // and when the worker read it
  link: string;
  changes: WordChange[];
  missed: WordChange[]; // changes to words the draft no longer had
  comments: number;     // what stays in the Word file alone
  pictures: number;
  dashes: number;       // in the new words: taken out of the draft, still in the Word file
};

function changesOf(value: unknown): WordChange[] {
  return (Array.isArray(value) ? value : []).filter((c): c is Record<string, unknown> => Boolean(c) && typeof c === "object")
    .map((c) => ({ section: String(c.section ?? ""), before: String(c.before ?? ""), after: String(c.after ?? "") }))
    .filter((c) => c.before || c.after);
}

/** Each time the worker read changes in a draft's Word file, the newest first. */
export function wordEdits(rows: { id: number; scanned_at: string; edits: unknown }[]): WordEdits[] {
  return rows.flatMap((row) => {
    const found = row.edits && typeof row.edits === "object" ? (row.edits as Record<string, unknown>) : {};
    const changes = changesOf(found.changes), missed = changesOf(found.missed);
    if (!changes.length && !missed.length) return [];
    return [{
      id: row.id, draft: String(found.draft ?? ""), who: String(found.who ?? "Someone"), savedAt: String(found.at ?? "") || row.scanned_at,
      readAt: row.scanned_at, link: String(found.link ?? ""), changes, missed,
      comments: Number(found.comments) || 0, pictures: Number(found.pictures) || 0, dashes: Number(found.dashes) || 0,
    }];
  }).sort((a, b) => b.id - a.id);
}

function count(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** What was not read with them, for the owner to act on, or "". */
export function leftInWord(edits: WordEdits): string {
  const alone = [edits.comments ? count(edits.comments, "comment") : "", edits.pictures ? count(edits.pictures, "picture") : ""].filter(Boolean);
  const n = edits.comments + edits.pictures;
  return [
    alone.length ? `${alone.join(" and ")} ${n === 1 ? "stays" : "stay"} in the Word file alone. Put what the Writer should know in Add material.` : "",
    edits.dashes ? `The new words have ${count(edits.dashes, "dash", "dashes")}: take ${edits.dashes === 1 ? "it" : "them"} out in the Word file too.` : "",
    edits.missed.length ? `${count(edits.missed.length, "change")} had no place in the draft any more:` : "",
  ].filter(Boolean).join(" ");
}

/** "5 changes", with the ones the draft had no place for counted too. */
export function editsCount(edits: WordEdits[]): string {
  return count(edits.reduce((sum, e) => sum + e.changes.length + e.missed.length, 0), "change");
}
