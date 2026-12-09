// Proposals, Results' measures (Shaun's round, spec OC1 and OC2, PRO-896): each submission's result in words, the
// periods, win rate, submission rate, started not finished, waiting on a result, the result filter, and submitted and
// won by calendar quarter. The definitions are David's (2 Dec 2026). No imports, so `node --test` can load it directly.

export type ResultWord =
  | "waiting" | "no answer" | "won" | "lost" | "withdrawn" | "cancelled by the agency" | "no award" | "not submitted";

/** A Register row with no outcome counts as no answer this many days after it went in (David, 2 Dec 2026). */
export const NO_ANSWER_DAYS = 90;

/** One submission on Results, recorded here (a pursuit or a call marked Submitted) or in the Proposal Register. */
export type Submission = {
  key: string;
  title: string;
  portal: string | null;
  type: string | null;
  submitted: string | null;   // YYYY-MM-DD, the day it went in
  result: ResultWord;
  source: "here" | "register";
};

function addDays(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86_400_000);
}

const RECORDED: Record<string, ResultWord> = { won: "won", lost: "lost", withdrawn: "withdrawn", cancelled_by_agency: "cancelled by the agency" };

const OUTCOMES: Record<string, ResultWord> = {
  won: "won", lost: "lost", no_award: "no award", withdrawn: "withdrawn", not_submitted: "not submitted", pending: "waiting", shortlisted: "waiting",
};

/**
 * A result recorded here (Record result, P4) is its own word. Without one, a pursuit filed in the Register takes the
 * Register's outcome when it has one; otherwise it is waiting until its expected date, then no answer.
 */
export function pursuitResult(input: { result: string | null; expectedBy: string | null; registerOutcome?: string | null }, today: string): ResultWord {
  if (input.result) return RECORDED[input.result] ?? "waiting";
  if (input.registerOutcome) return OUTCOMES[input.registerOutcome] ?? "waiting";
  return input.expectedBy && input.expectedBy < today ? "no answer" : "waiting";
}

/** A Register row keeps its outcome's word; with none, waiting for 90 days after it went in, then no answer (undated: no answer). */
export function registerResult(input: { outcome: string | null; submitted: string | null }, today: string): ResultWord {
  if (input.outcome) return OUTCOMES[input.outcome] ?? "waiting";
  if (!input.submitted) return "no answer";
  return daysBetween(input.submitted, today) >= NO_ANSWER_DAYS ? "no answer" : "waiting";
}

/** A Register date as a day, "2026-03-14", or null when the Register holds no day for it (it then shows under All time only). */
export function dayOf(value: string | null | undefined): string | null {
  const found = /^(\d{4}-\d{2}-\d{2})/.exec((value ?? "").trim());
  return found ? found[1] : null;
}

/** A Register row filed from a pursuit recorded here is that same submission: Results lists and counts it once, as the pursuit. */
export function withoutFiled<T extends { submission_id: string }>(register: T[], filed: (string | null)[]): T[] {
  const ids = new Set(filed.filter((id): id is string => Boolean(id)));
  return register.filter((r) => !ids.has(r.submission_id));
}

/** Newest first by the day each went in, or oldest first; undated ones last either way, then by key. */
export function sortSubmissions<T extends Pick<Submission, "submitted" | "key">>(rows: T[], dir: "asc" | "desc"): T[] {
  return [...rows].sort((a, b) => {
    if (a.submitted !== b.submitted) {
      if (a.submitted === null) return 1;
      if (b.submitted === null) return -1;
      return dir === "asc" ? a.submitted.localeCompare(b.submitted) : b.submitted.localeCompare(a.submitted);
    }
    return a.key.localeCompare(b.key);
  });
}

export type Period = "12m" | "90d" | "fy" | "all";

/** The US federal fiscal year a day falls in: 1 Oct to 30 Sep, named by the year it ends (FY27 starts 1 Oct 2026). */
export function fiscalYear(today: string): { label: string; start: string; end: string } {
  const year = Number(today.slice(0, 4));
  const month = Number(today.slice(5, 7));
  const ends = month >= 10 ? year + 1 : year;
  return { label: `FY${String(ends).slice(2)}`, start: `${ends - 1}-10-01`, end: `${ends}-09-30` };
}

export function periodChoices(today: string): { key: Period; label: string }[] {
  return [
    { key: "12m", label: "Last 12 months" },
    { key: "90d", label: "Last 90 days" },
    { key: "fy", label: fiscalYear(today).label },
    { key: "all", label: "All time" },
  ];
}

/** The period from the address (?period=), the last 12 months by default. */
export function pickPeriod(value: string | null | undefined): Period {
  return value === "90d" || value === "fy" || value === "all" || value === "12m" ? value : "12m";
}

/** The first day a period holds; null for all time. */
export function periodStart(period: Period, today: string): string | null {
  if (period === "all") return null;
  if (period === "90d") return addDays(today, -90);
  if (period === "fy") return fiscalYear(today).start;
  const d = new Date(`${today}T00:00:00Z`);
  d.setUTCFullYear(d.getUTCFullYear() - 1);
  return d.toISOString().slice(0, 10);
}

/** Whether a day falls in a period, both ends included; an undated submission falls under All time only. */
export function inPeriod(day: string | null, start: string | null, today: string): boolean {
  if (start === null) return true;
  return day !== null && day >= start && day <= today;
}

export type Measures = {
  won: number;
  lost: number;
  winRate: number | null;          // won over won plus lost; no answer does not count as lost (David, 2 Dec 2026)
  started: number;                 // drafts started in the period
  submitted: number;               // of those, the ones submitted
  submissionRate: number | null;
  stopped: number;                 // of those, the ones closed with Stop (a no-go does not count)
  waiting: number;                 // submissions in the period still waiting on a result
};

/** OC1: the measures for a period, from its submissions and the drafts started in it. */
export function measures(rows: Submission[], drafts: { created: string; state: string }[], start: string | null, today: string): Measures {
  const held = rows.filter((r) => inPeriod(r.submitted, start, today));
  const won = held.filter((r) => r.result === "won").length;
  const lost = held.filter((r) => r.result === "lost").length;
  const begun = drafts.filter((d) => inPeriod(d.created, start, today));
  const submitted = begun.filter((d) => d.state === "submitted").length;
  return {
    won,
    lost,
    winRate: won + lost ? won / (won + lost) : null,
    started: begun.length,
    submitted,
    submissionRate: begun.length ? submitted / begun.length : null,
    stopped: begun.filter((d) => d.state === "closed").length,
    waiting: held.filter((r) => r.result === "waiting").length,
  };
}

/** A rate as a percent with one decimal, or n/a when nothing is decided. */
export function percent(rate: number | null): string {
  return rate === null ? "n/a" : `${Math.round(100 * rate)}%`;   // whole percents everywhere (sitewide v2, SV6)
}

export const RESULT_FILTERS = [
  { key: "all", label: "All" },
  { key: "waiting", label: "Waiting" },
  { key: "no-answer", label: "No answer" },
  { key: "lost", label: "Lost" },
  { key: "won", label: "Won" },
] as const;

export type ResultFilter = (typeof RESULT_FILTERS)[number]["key"];

/** The result filter from the address (?result=), All by default. */
export function pickResult(value: string | null | undefined): ResultFilter {
  return RESULT_FILTERS.some((f) => f.key === value) ? (value as ResultFilter) : "all";
}

export function byResult<T extends Pick<Submission, "result">>(rows: T[], filter: ResultFilter): T[] {
  if (filter === "all") return rows;
  const word: ResultWord = filter === "no-answer" ? "no answer" : filter;
  return rows.filter((r) => r.result === word);
}

/** How many of the rows each result filter holds. */
export function resultCounts(rows: Pick<Submission, "result">[]): Record<ResultFilter, number> {
  const count = (word: ResultWord) => rows.filter((r) => r.result === word).length;
  return { all: rows.length, waiting: count("waiting"), "no-answer": count("no answer"), lost: count("lost"), won: count("won") };
}

/** A result's badge tone; the word is always written beside it. */
export function resultTone(word: ResultWord): string {
  if (word === "won") return "approve";   // SV1: green only for a win
  if (word === "lost") return "ink-2";
  if (word === "waiting") return "ink";
  return "ink-3";                         // no answer, no award, withdrawn and the rest
}

export type Quarter = { quarter: number; submitted: number; won: number };

/** OC2: submitted and won by calendar quarter in one year (A26), by the day each went in. */
export function quarters(rows: Submission[], year: number): Quarter[] {
  const out: Quarter[] = [1, 2, 3, 4].map((quarter) => ({ quarter, submitted: 0, won: 0 }));
  for (const r of rows) {
    if (!r.submitted || Number(r.submitted.slice(0, 4)) !== year) continue;
    const q = out[Math.floor((Number(r.submitted.slice(5, 7)) - 1) / 3)];
    q.submitted += 1;
    if (r.result === "won") q.won += 1;
  }
  return out;
}

/** OC1: how these are counted, in words on the page. */
export const HOW_COUNTED = [
  "Win rate: won over won plus lost, from results recorded here and the Proposal Register's outcomes. No answer is not counted as lost.",
  "Submission rate: drafts submitted over drafts started in the period, counted from the day each draft started.",
  "Started, not finished: drafts closed with Stop. A no-go at the gate is not counted.",
  `No answer: a submission past its result expected by date with no result, or a Register row with no outcome ${NO_ANSWER_DAYS} days after it went in.`,
  "The period counts submissions by the day they went in. The chart uses calendar quarters.",
  "No dollar figures until the ledger holds a value for each submission.",
];

/** Home's results card (H2, PRO-899): how many went in during the period, leaving out Register rows never submitted. */
export function submittedLine(rows: Pick<Submission, "submitted" | "result">[], period: Period, today: string): string {
  const start = periodStart(period, today);
  const count = rows.filter((r) => r.result !== "not submitted" && inPeriod(r.submitted, start, today)).length;
  const when = period === "all" ? ", all time"
    : period === "fy" ? ` in ${fiscalYear(today).label}`
    : period === "90d" ? " in the last 90 days" : " in the last 12 months";
  return `${count} submitted${when}.`;
}

/** The Proposal Register's portal codes (library/register.py PORTALS) as Calls names the portals (PRO-952). */
export const REGISTER_PORTALS: Record<string, string> = {
  "vulcan-sof": "Vulcan SOF", "ssc-front-door": "SSC Front Door", "sam-gov": "SAM.gov", nstxl: "NSTXL", diu: "DIU", afwerx: "AFWERX",
  iarpa: "IARPA", "space-force": "Space Force", "doe-sbir": "DOE SBIR", "bidnet-co": "BidNet Colorado", "bidnet-fl": "BidNet Florida",
  dsip: "DSIP", apfit: "APFIT", xtech: "xTech", antx: "ANTX", tencap: "TENCAP", sofwerx: "SOFWERX", sparx: "SPARX",
  "nasa-sbir": "NASA SBIR", "dhs-sbir": "DHS SBIR", piee: "PIEE", tacfi: "TACFI", other: "Other",
};

/** The Register's type codes (library/register.py TYPES) in words (PRO-952). */
export const REGISTER_TYPES: Record<string, string> = {
  sbir_1: "SBIR Phase I", sbir_2: "SBIR Phase II", sbir_3: "SBIR Phase III", sttr: "STTR", rfi: "RFI", white_paper: "White paper",
  baa: "BAA", pitch: "Pitch", rfp: "RFP", ota: "OTA", exercise: "Exercise", commercial: "Commercial", other: "Other",
};

/** A Register row's portal as Calls names it; a name, or a code the list lacks, stays as it is. */
export function registerPortal(code: string | null | undefined): string | null {
  return code ? REGISTER_PORTALS[code] ?? code : null;
}

/** A Register row's type in words; anything else stays as it is. */
export function registerType(code: string | null | undefined): string | null {
  return code ? REGISTER_TYPES[code] ?? code : null;
}

/** A portal's name back to the Register's code, for the Portals filter; a name with no code stays as it is. */
export function registerSlug(name: string): string {
  return Object.entries(REGISTER_PORTALS).find(([, shown]) => shown === name)?.[0] ?? name;
}

/** Results lists decided submissions (PV6): not one still waiting, and not a Register row that was never submitted. */
export function isDecided(word: ResultWord): boolean {
  return word !== "waiting" && word !== "not submitted";
}

/** A Register submission waiting on a result (PRO-952): expected 90 days after it went in, and how long it has waited. */
export function registerWaiting(submitted: string | null, today: string): { expected: string | null; days: number | null } {
  if (!submitted) return { expected: null, days: null };
  const expected = new Date(Date.parse(`${submitted}T00:00:00Z`) + NO_ANSWER_DAYS * 86_400_000).toISOString().slice(0, 10);
  return { expected, days: daysBetween(submitted, today) };
}
