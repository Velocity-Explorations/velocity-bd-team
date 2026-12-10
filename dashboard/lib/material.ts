// The material people added to a draft (PRO-971, David, 10 Dec 2026): each note or link with who added it, and the steps
// whose prompts held it, which the worker records as it sends them. No imports, so `node --test` can load it directly.

export type MaterialEvent = { id: number; at: string; who: string; kind: string; text: string };
export type MaterialStep = { step: string; content?: string | null; started_at?: string | null };
export type Note = { id: number; at: string; who: string; text: string; readBy: string[]; unrecorded: boolean };

/** What a step recorded it read, or null for one that ran before the worker recorded it. */
function readIds(step: MaterialStep): number[] | null {
  try {
    const found: unknown = JSON.parse(step.content || "null");
    const ids = found && typeof found === "object" ? (found as Record<string, unknown>).material_read : null;
    return Array.isArray(ids) ? ids.filter((id): id is number => typeof id === "number") : null;
  } catch {
    return null;
  }
}

/**
 * The notes a draft's later steps read, oldest first, removed ones left out. `readBy` names each step once, in the order
 * they first read it; `unrecorded` is true when no step is known to have read it but one that ran since it was added
 * recorded nothing, so nobody can say.
 */
export function materialNotes(events: MaterialEvent[], steps: MaterialStep[]): Note[] {
  return events
    .filter((e) => e.kind === "material")
    .sort((a, b) => a.id - b.id)
    .map((e) => {
      const readBy = [...new Set(steps.filter((s) => readIds(s)?.includes(e.id)).map((s) => s.step))];
      const unrecorded = !readBy.length && steps.some((s) => s.content && (s.started_at ?? "") > e.at && readIds(s) === null);
      return { id: e.id, at: e.at, who: e.who, text: e.text.trim(), readBy, unrecorded };
    });
}

/** Which steps read a note, in words. */
export function readLine(note: Note, label: (step: string) => string): string {
  if (note.readBy.length) return `Read by ${note.readBy.map(label).join(", ")}`;
  return note.unrecorded ? "Steps so far did not record what they read" : "The next step reads it";
}

/** A note's first line with words in it, for its row; a list's number or bullet stays out. */
export function firstLine(text: string): string {
  return (text.split(/\r?\n/).map((l) => l.trim()).find((l) => /\p{L}/u.test(l)) ?? text.trim()).replace(/^(?:[-*]|\d+[.)])\s+/, "");
}

/** A note cut into its links and the words between them, so a link in it opens. */
export function withLinks(text: string): { text: string; href?: string }[] {
  return text.split(/(https?:\/\/[^\s<>"')\]]+[^\s<>"')\].,;:!?])/).filter(Boolean)
    .map((part) => (/^https?:\/\//.test(part) ? { text: part, href: part } : { text: part }));
}

/** Who may remove a note: the draft's owner, and the person who added it. */
export function mayRemove(note: { who: string }, viewer: string | null, owner: string): boolean {
  return Boolean(viewer) && (viewer === owner || viewer === note.who);
}
