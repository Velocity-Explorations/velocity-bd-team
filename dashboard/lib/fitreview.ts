// Automation, Fit review (Shaun's round, spec FR1 to FR3, PRO-898): the three choices, the week's queue one call at a
// time, the viewer's progress, the week's counts and the ratings the fit score contradicts. The queue is the calls first
// seen in the last 7 days, kept by the filter, with a fit score (David, 2 Dec 2026: the weekly scan runs Sunday night, so a
// week from Monday held none). No imports, so `node --test` can load it directly.

export type FitChoice = "good_fit" | "not_a_fit" | "unsure";

export const FIT_CHOICES: { value: FitChoice; label: string; tone: string }[] = [
  { value: "good_fit", label: "Good fit", tone: "good" },
  { value: "not_a_fit", label: "Not a fit", tone: "bad" },
  { value: "unsure", label: "Unsure", tone: "warn" },
];

/** The most a reason holds, as the ledger's call_feedback note allows. */
export const FIT_NOTE_MAX = 2000;

export function isFitChoice(value: string): value is FitChoice {
  return FIT_CHOICES.some((c) => c.value === value);
}

/** A choice as a word in a sentence or badge: "good fit". */
export function choiceLabel(value: string): string {
  return FIT_CHOICES.find((c) => c.value === value)?.label.toLowerCase() ?? value;
}

/** Why a rating cannot be saved, or null when it can: one of the three choices and a reason within the ledger's limit. */
export function checkRating(rating: string, note: string): string | null {
  if (!isFitChoice(rating)) return "Choose Good fit, Not a fit or Unsure first.";
  if (!note.trim()) return "Say why in a few words first.";
  if (note.trim().length > FIT_NOTE_MAX) return `The reason is at most ${FIT_NOTE_MAX.toLocaleString("en-US")} characters.`;
  return null;
}

/** The call to show: the one asked for when it is in the queue (a rated one opens to change it), else the first the viewer
 *  has not rated; null when none is left. */
export function currentCall(queue: string[], mine: Set<string>, asked: string | null | undefined): string | null {
  if (asked && queue.includes(asked)) return asked;
  return queue.find((id) => !mine.has(id)) ?? null;
}

/** Where Skip and Save and next go: the next call the viewer has not rated after this one, round to the start, never this
 *  one again; null when no other is left. */
export function nextUnrated(queue: string[], mine: Set<string>, current: string): string | null {
  const at = queue.indexOf(current);
  const order = at < 0 ? queue : [...queue.slice(at + 1), ...queue.slice(0, at)];
  return order.find((id) => id !== current && !mine.has(id)) ?? null;
}

/** The viewer's progress through the queue. */
export function progress(queue: string[], mine: Set<string>): { rated: number; toGo: number; total: number } {
  const rated = queue.filter((id) => mine.has(id)).length;
  return { rated, toGo: queue.length - rated, total: queue.length };
}

/** A call's place in the queue, counting from 1; 0 when it is not in it. */
export function place(queue: string[], id: string): number {
  return queue.indexOf(id) + 1;
}

/** FR2: the week's ratings by choice. */
export function weekCounts(ratings: { rating: string }[]): Record<FitChoice, number> {
  const count = (value: FitChoice) => ratings.filter((r) => r.rating === value).length;
  return { good_fit: count("good_fit"), not_a_fit: count("not_a_fit"), unsure: count("unsure") };
}

/** FR2: a rating the fit score contradicts: Good fit on a weak or ruled out call, or Not a fit on a strong one. */
export function disagrees(rating: string, band: string | null): boolean {
  return (rating === "good_fit" && (band === "weak" || band === "ruled out")) || (rating === "not_a_fit" && band === "strong");
}

/** FR2: the disagreements among the week's ratings, newest first. They feed the weekly review; nothing changes a score. */
export function disagreements<T extends { call_id: string; rating: string; given_at: string }>(ratings: T[], bandOf: (id: string) => string | null): T[] {
  return ratings.filter((r) => disagrees(r.rating, bandOf(r.call_id))).sort((a, b) => b.given_at.localeCompare(a.given_at));
}

/** The notice after a rating is saved. */
export function ratedNotice(title: string, rating: string): string {
  return `Saved: ${title}, ${choiceLabel(rating)}.`;
}
