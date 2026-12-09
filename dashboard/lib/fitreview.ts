// The team's fit ratings of calls (Shaun's round, spec FR1 to FR3, PRO-898): the three choices, now given in the Decide
// menu (sitewide v2, CV4), the week's counts and the ratings the fit score contradicts, which Fit settings lists under
// Disagreements to review (AV4). The Fit review page that asked for them one call at a time is gone (AV5). No imports, so
// `node --test` can load it directly.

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

/** The week's ratings as a line for Disagreements to review (AV4). */
export function weekLine(counts: Record<FitChoice, number>): string {
  if (!counts.good_fit && !counts.not_a_fit && !counts.unsure) return "No rating this week yet.";
  return `This week: ${counts.good_fit} good fit, ${counts.not_a_fit} not a fit, ${counts.unsure} unsure.`;
}
