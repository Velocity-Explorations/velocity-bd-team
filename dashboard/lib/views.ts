// The view cards each section opens on (PRO-570, PRO-571): Calls' three views and All calls (sitewide v2, CV1), and
// Automation's pages. Switching cards keeps the bar's portal, tag and open or closed filters and drops the sort, the
// menus and the quick filters (N6). Calls' Due soon, New this week, Judges agree and Judges disagree are quick filters
// since sitewide v2 (SV4, CV1): toggles in the filter row, combinable, kept in the address as repeated ?quick=. No
// imports, so `node --test` can load it directly.

export type CallView = "needs-review" | "unsure" | "top10";
export type CallCard = CallView | "all";
export type AutomationPage = "fit-review" | "requests" | "decided" | "runs" | "problems" | "judges" | "fit" | "reviews";

/** One card: its band, number and line, where it goes, whether it is the open view, and whether it opens another page
 *  (SV3: only such a card carries an arrow). */
export type ViewCard = {
  key: string;
  label: string;
  count: number | string;
  description: string;
  href: string;
  current: boolean;
  needsYou: boolean;
  opens?: boolean;
};

const CALL_VIEWS: CallView[] = ["needs-review", "unsure", "top10"];

export const VIEW_LABELS: Record<CallCard, string> = {
  "needs-review": "Needs review",
  unsure: "Unsure",
  top10: "Top 10",
  all: "All calls",
};

/** The bar's filters, which every card keeps. */
const KEPT = ["portal", "tag", "state"] as const;

/** Days ahead that make a waiting call Due soon. */
export const DUE_SOON_DAYS = 14;
/** Days back that make a waiting call New this week. */
export const NEW_DAYS = 7;

/** The view on /review; the old views (?view=due-soon and the rest) redirect to Needs review's quick filters (lib/moved.ts). */
export function pickCallView(raw: string | string[] | undefined): CallView {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return CALL_VIEWS.includes(value as CallView) ? (value as CallView) : "needs-review";
}

export type QuickFilter = "due-soon" | "new" | "judges-agree" | "judges-disagree";

export const QUICK_LABELS: Record<QuickFilter, string> = {
  "due-soon": "Due soon",
  new: "New this week",
  "judges-agree": "Judges agree",
  "judges-disagree": "Judges disagree",
};

const EVERY_QUICK: QuickFilter[] = ["due-soon", "new", "judges-agree", "judges-disagree"];

/** The quick filters each Calls view offers, in the row's order (CV2). */
export const VIEW_QUICK: Record<CallCard, QuickFilter[]> = {
  "needs-review": EVERY_QUICK,
  unsure: EVERY_QUICK,
  top10: ["due-soon", "new"],
  all: EVERY_QUICK,
};

/** The quick filters in the address that this view offers, in its order, once each; Judges agree and Judges disagree
 *  cannot both hold, so the first named of them wins. */
export function pickQuick(raw: string | string[] | undefined, allowed: readonly QuickFilter[]): QuickFilter[] {
  const asked = (Array.isArray(raw) ? raw : raw === undefined ? [] : [raw]).map((value) => value.trim());
  const judges = asked.find((value) => value === "judges-agree" || value === "judges-disagree");
  return allowed.filter((quick) => asked.includes(quick) && (!quick.startsWith("judges-") || quick === judges));
}

/** The judges filter the quick filters set: agree, disagree or none. */
export function quickJudges(quick: readonly QuickFilter[]): "" | "agree" | "disagree" {
  if (quick.includes("judges-agree")) return "agree";
  if (quick.includes("judges-disagree")) return "disagree";
  return "";
}

/** The quick filters after pressing `key`: off when it was on, else on (the other judges one off), in the view's order. */
export function toggleQuick(quick: readonly QuickFilter[], key: QuickFilter, allowed: readonly QuickFilter[]): QuickFilter[] {
  const next = quick.includes(key)
    ? quick.filter((q) => q !== key)
    : [...quick.filter((q) => !(key.startsWith("judges-") && q.startsWith("judges-"))), key];
  return allowed.filter((q) => next.includes(q));
}

/** One quick filter in the row (SV4): its words and count, whether it is on, and the address that toggles it. */
export type QuickPill = { key: string; label: string; count: number; pressed: boolean; href: string };

export function quickPills(base: string, params: Record<string, string | readonly string[]>, quick: readonly QuickFilter[],
                           allowed: readonly QuickFilter[], counts: Partial<Record<QuickFilter, number>>): QuickPill[] {
  return allowed.map((key) => ({
    key,
    label: QUICK_LABELS[key],
    count: counts[key] ?? 0,
    pressed: quick.includes(key),
    href: withParams(base, { ...params, quick: toggleQuick(quick, key, allowed) }),
  }));
}

/** A link to `base` with these params; list values repeat their key, and empty values are left out. */
function withParams(base: string, params: Record<string, string | readonly string[]>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of typeof value === "string" ? [value] : value) {
      if (item) query.append(key, item);
    }
  }
  const text = query.toString();
  return text ? `${base}?${text}` : base;
}

function href(base: string, view: string | null, params: Record<string, string | readonly string[]>): string {
  const query = new URLSearchParams();
  if (view) query.append("view", view);
  for (const key of KEPT) {
    const value = params[key];
    for (const item of typeof value === "string" ? [value] : (value ?? [])) {
      if (item) query.append(key, item);
    }
  }
  const text = query.toString();
  return text ? `${base}?${text}` : base;
}

/**
 * Calls' cards in order (CV1): Needs review (the count that needs the viewer), Unsure (the calls someone held for the
 * team, David 16 Nov 2026), Top 10 and All calls, the one on a page of its own. `current` null leaves none pressed.
 */
export function callViewCards(input: {
  current: CallCard | null;
  params: Record<string, string | readonly string[]>;
  counts: Record<CallCard, number>;
  perPerson: boolean;
  pool: number;   // the live ranking's pool under the bar's filters (RK1)
}): ViewCard[] {
  const lines: Record<CallCard, string> = {
    "needs-review": input.perPerson ? "every call waiting for you" : "nobody has decided these",
    unsure: "held for the team to settle",
    top10: input.pool
      ? `ranked across ${input.pool} open ${input.pool === 1 ? "call" : "calls"} nobody has decided`
      : "no open call to rank yet",   // the live ranking (Shaun's round, RK3)
    all: "every call scanned, rejects too",
  };
  return ([...CALL_VIEWS, "all"] as CallCard[]).map((key) => ({
    key,
    label: VIEW_LABELS[key],
    count: input.counts[key],
    description: lines[key],
    href: key === "all" ? href("/calls", null, input.params) : href("/review", key === "needs-review" ? null : key, input.params),
    current: input.current === key,
    needsYou: key === "needs-review",
    opens: key === "all",
  }));
}

/**
 * The Scans card's line (Task 3, 18 Nov 2026): the last scan's time on a line of its own, so a narrow card wraps between
 * the words and never inside the date, which it broke at a hyphen at 1024px.
 */
export function lastRunLine(finished: string): string {
  return finished ? `last completed\n${finished}` : "none completed yet";
}

/** Automation's cards (PRO-573): Fit review first (FR3, 2 Dec 2026), then Fit ratings, where the section opens (David,
 *  9 Nov 2026), Top 10 reviews, Agent update requests (the count that needs the viewer), Decided requests, Scans, Scan
 *  problems and Judges agree. */
export function automationCards(input: {
  current: AutomationPage;
  waiting: number;
  kinds: string;
  decided: number;
  runs: number;
  lastRun: string;
  problems: number;
  agree: { both: number; agree: number } | null;
  ratings: number | null;
  reviews?: { ratings: number; people: number } | null;
  review?: { rated: number; total: number; viewer: boolean } | null;   // Fit review: the viewer's ratings of this week's new calls
}): ViewCard[] {
  const reviews = input.reviews;
  const review = input.review ?? { rated: 0, total: 0, viewer: false };
  const { agree } = input;
  const card = (key: AutomationPage, label: string, href: string, count: number | string, description: string, needsYou = false): ViewCard =>
    ({ key, label, href, count, description, current: input.current === key, needsYou });
  return [
    // FR3 (2 Dec 2026): Fit review comes first; the section still opens on Fit ratings (N1).
    card("fit-review", "Fit review", "/fit-review", review.viewer || !review.total ? review.rated : review.total,
      !review.total ? "no new call this week" : review.viewer ? `rated of ${review.total} new this week` : "new this week, to rate"),
    card("fit", "Fit ratings", "/fit", input.ratings ?? "none", input.ratings ? "what every call's fit score is built from" : "nothing rated yet"),
    // Task 5, 18 Nov 2026; past weeks only since Home stopped taking pick ratings (H5, FR3, 2 Dec 2026).
    card("reviews", "Top 10 reviews", "/top10-reviews", reviews?.ratings || "none",
      reviews?.ratings ? `past weeks' picks rated, by ${reviews.people} ${reviews.people === 1 ? "person" : "people"}` : "no pick was rated"),
    card("requests", "Agent update requests", "/requests", input.waiting, input.waiting ? input.kinds : "nothing waiting", true),
    card("decided", "Decided requests", "/requests?view=decided", input.decided, input.decided ? "the last 50, with their result" : "none decided yet"),
    card("runs", "Scans", "/runs", input.runs, input.runs ? input.lastRun : "no scans yet"),
    card("problems", "Scan problems", "/runs?view=problems", input.problems, input.problems ? "timeouts and errors" : "no timeouts or errors"),
    card(
      "judges",
      "Judges agree",
      "/judges",
      agree && agree.both ? `${Math.round((100 * agree.agree) / agree.both)}%` : "none",
      agree && agree.both ? `${agree.agree} of ${agree.both} calls` : "no call judged by both yet",
    ),
  ];
}
