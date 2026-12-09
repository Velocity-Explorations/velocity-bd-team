// Calls, Top 10 as a live ranking by fit score (Shaun's round, spec RK1 to RK3 and RK6, PRO-893): which calls are in
// the pool, the type groups, the order, Show top and this week's pool counts. The Monday brief and /brief keep their
// own frozen Top 10. No imports, so `node --test` can load it directly.

/** One call as the ranking reads it; lib/queries.ts rankingCandidates() fills it, with the display fields beside. */
export type RankingRow = {
  id: string;
  type: string | null;
  fit_score: number | null;
  fit_band: string | null;       // strong, possible, weak or ruled out
  human_status: string | null;   // the team's decision: pursue, not_relevant, submitted or dismissed
  human_at: string | null;
  has_pursuit: boolean;
  listing: string | null;        // Call, Umbrella or Announcement; NULL counts as a call
  days_left: number | null;      // NULL when the deadline is unknown
  flagged_closed: boolean;       // the portal flagged it closed
  first_seen_at: string;
};

export type TypeGroup = "proposals" | "rfis" | "events";
export type RankTab = TypeGroup | "all";

export const RANK_TABS: { key: RankTab; label: string }[] = [
  { key: "proposals", label: "Proposals" },
  { key: "rfis", label: "RFIs" },
  { key: "events", label: "Events" },
  { key: "all", label: "All" },
];

/**
 * RK2: the portal's type, as written, to its group. David's interim mapping (2 Dec 2026), which Shaun refines: edit
 * this table. Types not listed, among them presolicitations, special notices and the SBIR and STTR cycles, are in no
 * group and rank under All only.
 */
export const TYPE_GROUPS: Record<string, TypeGroup> = {
  solicitation: "proposals",
  "sbir phase i": "proposals",
  "sbir direct to phase ii": "proposals",
  "sttr phase i": "proposals",
  "sttr direct to phase ii": "proposals",
  "sbir/sttr solicitation": "proposals",
  sbir: "proposals",
  sttr: "proposals",
  "ota prototype": "proposals",
  ota: "proposals",
  "ota opportunity": "proposals",   // NSTXL's own type for its OTA calls (PRO-951)
  "far acquisition": "proposals",
  challenge: "proposals",
  rfp: "proposals",
  cso: "proposals",
  baa: "proposals",
  rfi: "rfis",
  "sources sought": "rfis",
  "market research": "rfis",
  "industry day": "events",
  webinar: "events",
  conference: "events",
  event: "events",
};

export function typeGroup(type: string | null | undefined): TypeGroup | null {
  return TYPE_GROUPS[(type ?? "").trim().replace(/\s+/g, " ").toLowerCase()] ?? null;
}

/** RK1: a call leaves the pool on its closing day (David, 8 Dec 2026, A1 of the sitewide v2 package, in place of Shaun's
 *  7 days): one with this many days left or fewer is out. */
export const DROP_DAYS = 0;

export type PoolExclusion = "closed" | "no fit score" | "ruled out" | "decided" | "has a draft" | "not a call" | "closes today";

function notACall(row: Pick<RankingRow, "listing">): boolean {
  return row.listing === "Umbrella" || row.listing === "Announcement";
}

/**
 * RK1: why a call is out of the pool, or null when it is in. The pool is every call that is open (its portal has not
 * flagged it closed and its deadline has not passed), has a fit score that does not rule it out (David, 2 Dec 2026),
 * has no team decision and no pursuit, is a call rather than an umbrella or announcement, and has not reached its
 * closing day. A call with no deadline stays in.
 */
export function poolExclusion(row: RankingRow): PoolExclusion | null {
  if (row.flagged_closed || (row.days_left !== null && row.days_left < 0)) return "closed";
  if (row.fit_score === null) return "no fit score";
  if (row.fit_band === "ruled out") return "ruled out";
  if (row.human_status) return "decided";
  if (row.has_pursuit) return "has a draft";
  if (notACall(row)) return "not a call";
  if (row.days_left !== null && row.days_left <= DROP_DAYS) return "closes today";
  return null;
}

/** RK3: fit score, highest first; then the nearest deadline (no deadline after any date); then the newest; then the id. */
export function compareRank(a: RankingRow, b: RankingRow): number {
  const fit = (b.fit_score ?? -1) - (a.fit_score ?? -1);
  if (fit) return fit;
  const due = (a.days_left ?? Number.POSITIVE_INFINITY) - (b.days_left ?? Number.POSITIVE_INFINITY);
  if (due && Number.isFinite(due)) return due;
  if (a.days_left === null && b.days_left !== null) return 1;
  if (b.days_left === null && a.days_left !== null) return -1;
  const seen = Date.parse(b.first_seen_at) - Date.parse(a.first_seen_at);
  if (seen) return seen;
  return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
}

/** RK3: the pool's calls in a tab, in rank order, numbered from 1. */
export function rankPool<T extends RankingRow>(rows: T[], tab: RankTab): (T & { rank: number })[] {
  return rows
    .filter((row) => poolExclusion(row) === null && (tab === "all" || typeGroup(row.type) === tab))
    .sort(compareRank)
    .map((row, at) => ({ ...row, rank: at + 1 }));
}

/** RK3: the first N of a tab. */
export function topRanked<T extends RankingRow>(rows: T[], tab: RankTab, n: number): (T & { rank: number })[] {
  return rankPool(rows, tab).slice(0, n);
}

/** The candidates Top 10's quick filters keep (sitewide v2, CV2): Due soon, closing within `soonDays`; New this week,
 *  first seen since `since`. */
export function withRankQuick<T extends RankingRow>(rows: T[], quick: readonly string[], at: { soonDays: number; since: string }): T[] {
  return rows.filter((row) => (!quick.includes("due-soon") || (row.days_left !== null && row.days_left >= 0 && row.days_left <= at.soonDays))
    && (!quick.includes("new") || row.first_seen_at >= at.since));
}

/** RK2: how many of the pool's calls each tab holds. */
export function groupCounts(rows: RankingRow[]): Record<RankTab, number> {
  const counts: Record<RankTab, number> = { proposals: 0, rfis: 0, events: 0, all: 0 };
  for (const row of rows) {
    if (poolExclusion(row) !== null) continue;
    counts.all += 1;
    const group = typeGroup(row.type);
    if (group) counts[group] += 1;
  }
  return counts;
}

/** RK3: Show top's choices, kept in the address as ?top=. */
export const SHOW_TOP = [5, 10, 15, 20] as const;
export const DEFAULT_TOP = 10;

export function pickTop(value: string | null | undefined): number {
  const n = Number(value);
  return (SHOW_TOP as readonly number[]).includes(n) ? n : DEFAULT_TOP;
}

const TAB_NOUNS: Record<RankTab, [string, string]> = {
  proposals: ["proposal", "proposals"],
  rfis: ["RFI", "RFIs"],
  events: ["event", "events"],
  all: ["open call", "open calls"],
};

/** RK3: the filter bar's line, for example "Top 10 of 32 proposals, ranked by fit". */
export function rankSummary(shown: number, total: number, tab: RankTab): string {
  const [one, many] = TAB_NOUNS[tab];
  if (total === 0) return `No ${many} to rank`;
  return `Top ${shown} of ${total} ${total === 1 ? one : many}, ranked by fit`;
}

/** RK6: how the rank is built, in words, under the table. Each line says what lib/ranking.ts does. */
export const HOW_THE_RANK_IS_BUILT = [
  "The pool is every open call nobody has decided or started a draft for, last week's included. Umbrellas, announcements and calls the fit score rules out stay out.",
  "A call leaves the pool on its closing day.",
  "Calls rank by fit score, highest first, then the nearest deadline, then the newest. The fit score runs from 0 to 100 and is built from the fit ratings in Automation.",
  "Proposals, RFIs and Events group the calls by type; All ranks every call in the pool.",
  `Show top sets how many show; ${DEFAULT_TOP} is the default.`,
];

/** The most a note on a call's rank holds, as the ledger's call_feedback allows. */
export const RANK_FEEDBACK_MAX = 2000;

/** The tab from the address (?group=), Proposals by default. */
export function pickGroup(value: string | null | undefined): RankTab {
  return RANK_TABS.some((t) => t.key === value) ? (value as RankTab) : "proposals";
}

export type Week = { day: string; instant: string; daysIn: number };

function zoneParts(instant: Date, timeZone: string): { year: number; month: number; day: number; hour: number; minute: number; second: number; weekday: string } {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    second: "2-digit", weekday: "short",
  }).formatToParts(instant);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  return { year: +get("year"), month: +get("month"), day: +get("day"), hour: +get("hour"), minute: +get("minute"),
    second: +get("second"), weekday: get("weekday") };
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/**
 * RK6: the week a moment falls in, weeks starting on Monday in the dashboard's time zone: the Monday's date, the moment
 * that Monday began, and how many days into the week the moment is (0 on Monday).
 */
export function weekStart(now: Date, timeZone: string): Week {
  const local = zoneParts(now, timeZone);
  const daysIn = Math.max(0, WEEKDAYS.indexOf(local.weekday));
  const monday = new Date(Date.UTC(local.year, local.month - 1, local.day - daysIn));
  const day = monday.toISOString().slice(0, 10);
  // Local midnight on that Monday, found from the zone's offset at that moment.
  const atMidnight = zoneParts(monday, timeZone);
  const offset = Date.UTC(atMidnight.year, atMidnight.month - 1, atMidnight.day, atMidnight.hour, atMidnight.minute, atMidnight.second)
    - monday.getTime();
  return { day, instant: new Date(monday.getTime() - offset).toISOString(), daysIn };
}

export type PoolCounts = { carriedOver: number; fresh: number; closed: number; pursued: number };

/**
 * RK6: this week's pool, over the last 7 days as the New this week card counts them (`since`, an instant; David,
 * 2 Dec 2026: the weekly scan runs Sunday night, so a week from Monday would count its calls as carried over). New: in
 * the pool and first seen since then. Carried over: in the pool and first seen before. Closed: every call that would
 * be in the pool but has reached its closing day (A1, in place of 7 days before it). Pursued: a call pursued since then.
 */
export function poolCounts(rows: RankingRow[], since: string): PoolCounts {
  const start = Date.parse(since);
  const counts: PoolCounts = { carriedOver: 0, fresh: 0, closed: 0, pursued: 0 };
  for (const row of rows) {
    const out = poolExclusion(row);
    if (out === null) {
      if (Date.parse(row.first_seen_at) >= start) counts.fresh += 1;
      else counts.carriedOver += 1;
    } else if (out === "closes today") {
      counts.closed += 1;   // it left on its closing day
    }
    if (row.human_status === "pursue" && row.human_at && Date.parse(row.human_at) >= start && !notACall(row)) counts.pursued += 1;
  }
  return counts;
}

export type BandShare = { band: "strong" | "possible" | "weak"; count: number; share: number };

/** Home's Qualified pipeline (H2, PRO-899): the proposals by fit band and each band's share of them, for the fit bar. A
 *  ruled out call is not in the pool (RK1). */
export function bandMix(rows: { fit_band: string | null }[]): BandShare[] {
  const bands = ["strong", "possible", "weak"] as const;
  const counts = bands.map((band) => rows.filter((r) => r.fit_band === band).length);
  const total = counts.reduce((sum, n) => sum + n, 0);
  return bands.map((band, i) => ({ band, count: counts[i], share: total ? counts[i] / total : 0 }));
}
