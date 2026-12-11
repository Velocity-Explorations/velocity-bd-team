// Every query the dashboard runs. The SQL follows docs/LEDGER_SCHEMA.md; counts are cast to
// int and rates to float8 because Postgres returns bigint and numeric, which arrive as strings.

import type { TransactionSql } from "postgres";
import { sql } from "./db";
import { CLOSED_PATTERN, PAGE_SIZE, portalOptions, type CallState, type PortalOption, type Sort } from "./filters";
import type { FitColumns } from "./fit";
import type { CallTag, EvidenceCall, JudgeRow, RatingRow, TagRow as FitTagRow } from "./fitratings";
import { buildFitRows } from "./fitratings";
import type { JudgeFilter, Judgment } from "./judges";
import type { RankingRow } from "./ranking";
import { BLOCKER_MAX, isStage, nextStage, REVIEW_STAGES, stageBefore, stageLabel } from "./stages";
import type { TagOption, TagRow } from "./tags";
import { portalOf, sameLink, type Added } from "./addcall";
import { isoNow } from "./format";
import type { RequestChoice } from "./requests";
import type { DecidedCall, DecisionRow, JudgmentRow } from "./scoreboard";
import { escapeLike, noteLine, withoutTypedNote, writeNoteLine } from "./text";
import { alreadySaved, isDecision, keepsCallDecision, planDecision, unsurePlan, type Decision, type Vote } from "./values";
import { parseTop } from "./brief";
import type { PickRow } from "./toppicks";
import type { AskMessage } from "./ask";
import { mayRemove } from "./material";
import { draftMode, modeLabel, modeStops, needsOwner, type Mode } from "./modes";
import type { SuggestionRow } from "./suggest";
import { WATCH } from "./listing";
import type { ProfileFields } from "./profile";
import { pushDate, RESULTS, resultWord, startRefusal, workerReadiness, type ProposalCall } from "./proposals";
import { livePhases, typicalTimes, type LiveStep, type QueueItem, type Typical } from "./progress";
import type { FolderFile } from "./callfiles";
import { DESCRIPTION_READ } from "./description";
import { STALE_MS } from "./runs";
import { DUE_SOON_DAYS, NEW_DAYS, type CallView, type QuickFilter } from "./views";
import { finalGate, type ScanJob, type ScanRow } from "./slop";
import type { PastWorkItem } from "./pastwork";
import { present } from "./schema";
import { cacheMs, forget, remember } from "./remember";
import {
  changeCounts,
  decidedLine,
  isAhead,
  NO_GO_STEPS,
  openChangesReason,
  parseJson,
  REVIEWERS,
  stepInfo,
  STEPS,
  type ChangeRow,
  type StepRow,
} from "./workspace";

// ------------------------------------------------------------------------------ calls

export type QueueRow = {
  id: string;
  portal: string;
  title: string | null;
  url: string | null;
  type: string | null;
  department: string | null;
  naics_code: string | null;
  set_aside: string | null;
  ai_verdict: string;
  ai_reasoning: string | null;
  ai_summary: string | null;
  due_date: string | null;
  days_left: number | null;
  description: string | null;
  match_tier: string | null;
  first_seen_at: string;
  extra: string | null;
  human_status: string | null;
  human_notes: string | null;
} & FitColumns;

/** The filter panel's choices (lib/filters.ts). No portals ticked means every portal; no tag, any tag. */
export type PanelFilters = { portals: string[]; state: CallState; sort: Sort; judges: JudgeFilter; tag: string };

type Db = ReturnType<typeof sql>;
/** A transaction from db.begin, for the helpers that write inside one. */
type Tx = TransactionSql<Record<string, never>>;

/** How long the slow-changing reads below are kept (remember.ts). */
function keepFor(): number {
  return cacheMs(process.env);
}

/** The panel's portal and open-or-closed conditions, appended after a WHERE. */
function panelWhere(db: Db, f: PanelFilters) {
  return db`
    ${f.portals.length ? db`AND portal IN ${db(f.portals)}` : db``}
    ${f.state === "open" ? db`AND ${openWhere(db)}` : db``}
    ${f.state === "closed" ? db`AND ${closedWhere(db)}` : db``}
    ${f.judges === "disagree" ? db`AND ${newestVerdict(db, "claude")} <> ${newestVerdict(db, "grok")}` : db``}
    ${f.judges === "agree" ? db`AND ${newestVerdict(db, "claude")} = ${newestVerdict(db, "grok")}` : db``}
    ${f.tag ? tagWhere(db, f.tag) : db``}`;
}

/**
 * The bar's tag (PRO-929, David, 7 Dec 2026): a listing name matches the call's kind, calls.listing, where a call with
 * no kind yet counts as a call; any other tag matches what any source tagged the call.
 */
function tagWhere(db: Db, tag: string) {
  if (tag === "Call") return db`AND (listing IS NULL OR listing = 'Call')`;
  if (WATCH.includes(tag)) return db`AND listing = ${tag}`;
  return db`AND EXISTS (SELECT 1 FROM call_tags AS t WHERE t.call_id = calls.id AND t.tag = ${tag})`;
}

/** One judge's newest verdict on the outer query's call (judgments table); NULL when it has not judged. */
function newestVerdict(db: Db, judge: string) {
  return db`(SELECT j.verdict FROM judgments AS j WHERE j.call_id = calls.id AND j.judge = ${judge} ORDER BY j.id DESC LIMIT 1)`;
}

/**
 * A call is closed when its portal flagged it closed (any extra key ending in _closed set true) or its deadline has passed
 * (David, 18 Nov 2026: a closed call stays in the ledger and on All calls, but leaves the Top 10, Needs review and the
 * Open filter). A call with no deadline, or one the dashboard cannot read, is open unless flagged. Fragments, so never
 * awaited.
 */
function openWhere(db: Db | Tx) {
  return (db as Db)`((extra IS NULL OR extra !~ ${CLOSED_PATTERN}) AND (${dueDate(db)} IS NULL OR ${dueDate(db)} >= CURRENT_DATE))`;
}

function closedWhere(db: Db | Tx) {
  return (db as Db)`(extra ~ ${CLOSED_PATTERN} OR ${dueDate(db)} < CURRENT_DATE)`;
}

/** due_date as a date, from either shape the portals write: "27 OCT 2026 : 21:59 MDT" or "2026-10-27". */
function dueDate(db: Db | Tx) {
  return (db as Db)`CASE
      WHEN due_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}' THEN to_date(substring(due_date from 1 for 10), 'YYYY-MM-DD')
      WHEN due_date ~ '^[0-9]{1,2} [A-Za-z]{3} [0-9]{4}'
        THEN to_date(substring(due_date from '^[0-9]{1,2} [A-Za-z]{3} [0-9]{4}'), 'DD Mon YYYY')
    END`;
}

/**
 * The column a header sorts by (PRO-558), then newest first. Closing soonest puts upcoming deadlines
 * first, then undated calls, then past ones. Verdict, tier, decision and filter sort by rank: yes,
 * tight, pursue and kept come first. Under the disagree filter, calls where one judge said yes and
 * the other no come first whatever the sort.
 */
function panelOrder(db: Db, f: { sort: Sort; judges: JudgeFilter }) {
  const conflictsFirst = f.judges === "disagree"
    ? db`(${newestVerdict(db, "claude")} IN ('yes', 'no') AND ${newestVerdict(db, "grok")} IN ('yes', 'no')) IS NOT TRUE,`
    : db``;
  const dir = f.sort.dir === "desc" ? db`DESC` : db`ASC`;
  switch (f.sort.key) {
    case "due":
      return f.sort.dir === "asc"
        ? db`ORDER BY ${conflictsFirst} (${dueDate(db)} < CURRENT_DATE) IS TRUE, ${dueDate(db)} ASC NULLS LAST, first_seen_at DESC, id`
        : db`ORDER BY ${conflictsFirst} ${dueDate(db)} DESC NULLS LAST, first_seen_at DESC, id`;
    case "fit":
      return db`ORDER BY ${conflictsFirst} fit_score ${dir} NULLS LAST, (${dueDate(db)} < CURRENT_DATE) IS TRUE, ${dueDate(db)} ASC NULLS LAST, first_seen_at DESC, id`;
    case "title":
      return db`ORDER BY ${conflictsFirst} lower(title) ${dir} NULLS LAST, first_seen_at DESC, id`;
    case "verdict":
      return db`ORDER BY ${conflictsFirst} CASE ai_verdict WHEN 'yes' THEN 0 WHEN 'maybe' THEN 1 WHEN 'no' THEN 2 ELSE 3 END ${dir},
                first_seen_at DESC, id`;
    case "tier":
      return db`ORDER BY ${conflictsFirst} CASE match_tier WHEN 'tight' THEN 0 WHEN 'broad' THEN 1 ELSE 2 END ${dir}, first_seen_at DESC, id`;
    case "decision":
      return db`ORDER BY ${conflictsFirst} CASE human_status WHEN 'pursue' THEN 0 WHEN 'submitted' THEN 1 WHEN 'not_relevant' THEN 2
                WHEN 'dismissed' THEN 3 ELSE 4 END ${dir}, first_seen_at DESC, id`;
    case "filter":
      return db`ORDER BY ${conflictsFirst} CASE filter_result WHEN 'kept' THEN 0 WHEN 'pending' THEN 1 WHEN 'rejected' THEN 2 ELSE 3 END ${dir},
                first_seen_at DESC, id`;
    default:
      return db`ORDER BY ${conflictsFirst} first_seen_at ${dir}, id`;
  }
}

/** True when a column exists; a migration may not be applied to this database yet. Once found, remembered (schema.ts). */
async function hasColumn(db: Db, table: string, column: string): Promise<boolean> {
  return present(`${table}.${column}`, async () => {
    const [row] = await db<{ present: boolean }[]>`
      SELECT EXISTS (SELECT 1 FROM information_schema.columns
                     WHERE table_schema = current_schema() AND table_name = ${table} AND column_name = ${column}) AS present`;
    return Boolean(row?.present);
  });
}

/** Claude's executive summary of each call (migration 009), or NULL before the migration is applied. A fragment, so
 *  never awaited: awaiting it would run it. */
function summaryColumn(db: Db, present: boolean) {
  return present ? db`ai_summary` : db`NULL::text AS ai_summary`;
}

/** Each call's fit score (migration 013), or NULLs before the migration is applied. A fragment, so never awaited. */
/** The score's columns and the call's kind of listing (migration 015), or NULLs where the migration is not applied. */
function fitColumns(db: Db, present: boolean, listing: boolean) {
  const score = present
    ? db`fit_score, fit_band, fit_why, matched_keywords`
    : db`NULL::int AS fit_score, NULL::text AS fit_band, NULL::text AS fit_why, matched_keywords`;   // matched_keywords: Why this score
  return listing ? db`${score}, listing` : db`${score}, NULL::text AS listing`;
}

/** Whether calls carry their kind of listing: migration 015 is applied. */
export async function hasListing(): Promise<boolean> {
  return hasColumn(sql(), "calls", "listing");
}

/** Whether calls can be scored and sorted by fit: migration 013 is applied. */
export async function hasFitScore(): Promise<boolean> {
  return hasColumn(sql(), "calls", "fit_score");
}

/** What the Fit ratings page shows; null before migration 013. Kept for a minute apart from the ratings themselves, which
 *  a change on the page must show at once. */
export async function fitRatingInputs(): Promise<{ ratings: RatingRow[]; tags: FitTagRow[]; calls: EvidenceCall[]; callTags: CallTag[]; judges: JudgeRow[] } | null> {
  const db = sql();
  if (!(await hasFitScore())) return null;
  const changedBy = (await hasColumn(db, "fit_ratings", "changed_by")) ? db`changed_by` : db`NULL::text AS changed_by`;
  const [ratings, evidence] = await Promise.all([
    db<RatingRow[]>`SELECT key, section, name, rating, note, loaded_at, ${changedBy} FROM fit_ratings`,
    remember("fit-evidence", keepFor(), readFitEvidence),
  ]);
  return { ratings: [...ratings], ...evidence };
}

async function readFitEvidence() {
  const db = sql();
  const [tags, calls, callTags, judges] = await Promise.all([
    db<FitTagRow[]>`SELECT name, tag_group, covers FROM tag_list ORDER BY position`,
    db<EvidenceCall[]>`SELECT id, title, url, type, naics_code, matched_keywords, human_status FROM calls`,
    db<CallTag[]>`SELECT DISTINCT call_id, tag FROM call_tags`,
    db<JudgeRow[]>`SELECT call_id, judge, verdict, main_work FROM judgments ORDER BY id`,
  ]);
  return { tags: [...tags], calls: [...calls], callTags: [...callTags], judges: [...judges] };
}

/** Fit settings' card (sitewide v2, AV1): how many tags and codes nobody has rated yet; null before migration 013. */
export function fitUnratedCount(): Promise<number | null> {
  return remember("fit-unrated", keepFor(), async () => {
    const inputs = await fitRatingInputs();
    return inputs ? buildFitRows(inputs).filter((row) => !row.rating).length : null;
  });
}

/** How many ratings there are, for Automation's card; null before migration 013. */
export function fitRatingCount(): Promise<number | null> {
  return remember("fit-count", keepFor(), async () => {
    const db = sql();
    if (!(await hasFitScore())) return null;
    const [row] = await db<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM fit_ratings`;
    return row?.n ?? 0;
  });
}

/** Open, undecided calls by fit band, and the newest job that scored them again; null before migration 013. */
export async function fitOverview(): Promise<{ bands: Record<string, number>; job: { state: string; finished_at: string | null } | null } | null> {
  const db = sql();
  if (!(await hasFitScore())) return null;
  const [bands, jobs] = await Promise.all([
    db<{ fit_band: string; n: number }[]>`
      SELECT fit_band, COUNT(*)::int AS n FROM calls
      WHERE filter_result = 'kept' AND human_status IS NULL AND fit_band IS NOT NULL AND ${openWhere(db)}
      GROUP BY fit_band`,
    db<{ state: string; finished_at: string | null }[]>`
      SELECT state, finished_at FROM worker_jobs WHERE kind = 'fit_scores' ORDER BY id DESC LIMIT 1`,
  ]);
  return { bands: Object.fromEntries(bands.map((b) => [b.fit_band, b.n])), job: jobs[0] ?? null };
}

/**
 * Keep a person's rating of one tag, keyword or NAICS code, or clear it (rating null), and ask the worker to score every
 * call again, unless a job is already waiting: one that has started may have read the old rating, so another is queued.
 */
export async function saveFitRating(input: { key: string; section: string; name: string; rating: string | null; note: string; by: string }): Promise<void> {
  const db = sql();
  const withBy = await hasColumn(db, "fit_ratings", "changed_by");
  const now = isoNow();
  await db.begin(async (tx) => {
    if (input.rating === null) {
      await tx`DELETE FROM fit_ratings WHERE key = ${input.key}`;
    } else if (withBy) {
      await tx`
        INSERT INTO fit_ratings (key, section, name, rating, note, loaded_at, changed_by)
        VALUES (${input.key}, ${input.section}, ${input.name}, ${input.rating}, ${input.note || null}, ${now}, ${input.by})
        ON CONFLICT (key) DO UPDATE SET rating = EXCLUDED.rating, note = EXCLUDED.note, loaded_at = EXCLUDED.loaded_at, changed_by = EXCLUDED.changed_by`;
    } else {
      await tx`
        INSERT INTO fit_ratings (key, section, name, rating, note, loaded_at)
        VALUES (${input.key}, ${input.section}, ${input.name}, ${input.rating}, ${input.note || null}, ${now})
        ON CONFLICT (key) DO UPDATE SET rating = EXCLUDED.rating, note = EXCLUDED.note, loaded_at = EXCLUDED.loaded_at`;
    }
    const [waiting] = await tx`SELECT 1 FROM worker_jobs WHERE kind = 'fit_scores' AND state = 'queued'`;
    if (!waiting) {
      await tx`
        INSERT INTO worker_jobs (kind, pursuit_id, payload, state, requested_by, requested_at, updated_at)
        VALUES ('fit_scores', NULL, NULL, 'queued', ${input.by}, ${now}, ${now})`;
    }
  });
  forget("fit-count");
  forget("fit-unrated");
}

/** True when a ledger table exists; a migration may not be applied to this database yet. Once found, remembered. */
async function hasTable(db: Db, name: string): Promise<boolean> {
  return present(name, async () => {
    const [row] = await db<{ present: boolean }[]>`SELECT to_regclass(${name}::text) IS NOT NULL AS present`;
    return Boolean(row?.present);
  });
}

/**
 * The calls waiting for a decision: rated yes or maybe and kept by the keyword filter. Per person
 * (`perPerson`, with the names one person's decisions are recorded under): the calls that person
 * has not decided. Otherwise: the calls nobody has decided.
 */
function waitingWhere(db: Db, perPerson: boolean, waitingFor: string[] | null) {
  return db`ai_verdict IN ('yes', 'maybe')
      AND filter_result = 'kept'
      AND ${openWhere(db)}
      AND ${perPerson
        ? db`NOT EXISTS (SELECT 1 FROM decisions AS d WHERE d.call_id = calls.id AND d.decided_by IN ${db(waitingFor ?? [])})`
        : db`human_status IS NULL`}`;
}

/**
 * The calls someone held for the team (Unsure, David 16 Nov 2026): nobody has decided them, and at least one person's
 * newest vote on them is Unsure. Whatever the judges said, since anyone may be unsure of any call.
 */
function heldWhere(db: Db) {
  return db`human_status IS NULL
      AND ${openWhere(db)}
      AND EXISTS (SELECT 1 FROM decisions AS d WHERE d.call_id = calls.id AND d.status = 'unsure'
                  AND d.id = (SELECT MAX(n.id) FROM decisions AS n WHERE n.call_id = d.call_id AND n.decided_by = d.decided_by))`;
}

/** Umbrellas and announcements are not rated, so they are not waiting (David, 16 Nov 2026); no kind yet counts as a call. */
function ratedKindWhere(db: Db, kinds: boolean) {
  return kinds ? db`AND (listing IS NULL OR listing NOT IN ${db(WATCH)})` : db``;
}

/** A deadline from today through the next DUE_SOON_DAYS days. */
function dueSoon(db: Db) {
  return db`${dueDate(db)} BETWEEN CURRENT_DATE AND CURRENT_DATE + ${DUE_SOON_DAYS}::int`;
}

/** The bar's filters alone (portals, tag, open or closed): what view card counts follow (VC2). */
export type BarFilters = Pick<PanelFilters, "portals" | "state" | "tag">;

function barOnly(f: BarFilters): PanelFilters {
  return { portals: f.portals, state: f.state, tag: f.tag, judges: "", sort: { key: "seen", dir: "desc" } };
}

/** The header menus' keyword searches (PRO-572): words in the title, the description or Claude's reason. */
export type Keywords = { q?: string; desc?: string; why?: string };

function keywordWhere(db: Db, f: Keywords) {
  return db`
    ${f.q ? db`AND title ILIKE ${`%${escapeLike(f.q)}%`}` : db``}
    ${f.desc ? db`AND description ILIKE ${`%${escapeLike(f.desc)}%`}` : db``}
    ${f.why ? db`AND ai_reasoning ILIKE ${`%${escapeLike(f.why)}%`}` : db``}`;
}

/** A piece of SQL from the tagged template, spliced into another query. */
type Fragment = ReturnType<typeof keywordWhere>;

/**
 * The calls a per-row read covers: their ids, or one page of a list as a subquery (callsPage, queuePage), so the read
 * runs beside the page's own query instead of waiting for its rows, a round trip of about 60 ms saved.
 */
export type CallIds = string[] | { page: (db: Db) => Fragment };

/** What follows `call_id IN`: the ids, or the page's subquery; null when there is nothing to read. */
function idsIn(db: Db, ids: CallIds) {
  if (Array.isArray(ids)) return ids.length ? db(ids) : null;
  return ids.page(db);
}

/**
 * The triage backlog, newest first unless sorted otherwise. With `waitingFor` (the names one
 * person's decisions are recorded under, while everyone decides every call): the calls that
 * person has not decided. Otherwise, and before migration 004: the calls nobody has decided,
 * the "Triage backlog" query in LEDGER_SCHEMA.md. A call a later keyword change dropped leaves it.
 * Views narrow it (PRO-571): Due soon to those closing within DUE_SOON_DAYS, New this week to those
 * first seen in the last NEW_DAYS; the judges views through `judges`. Top 10 lists `ids`, decided or
 * not, in the database's order: the page puts them in the brief's. One page of `limit` rows from
 * `offset`, with the view's total.
 */
export async function reviewQueue(
  f: QueueFilters,
  waitingFor: string[] | null,
  page: { limit: number; offset: number } = { limit: PAGE_SIZE, offset: 0 },
): Promise<{ rows: QueueRow[]; total: number; perPerson: boolean }> {
  const db = sql();
  const perPerson = Boolean(waitingFor?.length) && (await hasTable(db, "decisions"));
  if (f.view === "top10" && !f.ids?.length) return { rows: [], total: 0, perPerson };
  const summary = summaryColumn(db, await hasColumn(db, "calls", "ai_summary"));
  const kinds = await hasListing();
  const fit = fitColumns(db, await hasFitScore(), kinds);
  const [count, rows] = await Promise.all([
    db<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM calls ${queueWhere(db, f, perPerson, waitingFor, kinds)}`,
    db<QueueRow[]>`
      SELECT id, portal, title, url, type, department, naics_code, set_aside, ai_verdict, ai_reasoning, ${summary}, due_date,
             (${dueDate(db)} - CURRENT_DATE)::int AS days_left, left(description, ${DESCRIPTION_READ}::int) AS description,
             match_tier, first_seen_at, extra, human_status, human_notes, ${fit}
      FROM calls ${queueWhere(db, f, perPerson, waitingFor, kinds)}
      ${panelOrder(db, f)}
      LIMIT ${page.limit} OFFSET ${page.offset}`,
  ]);
  return { rows: [...rows], total: count[0]?.n ?? 0, perPerson };
}

export type QueueFilters = PanelFilters & Keywords & {
  verdict: string; tier: string; view?: CallView; ids?: string[];
  quick?: readonly QuickFilter[];   // Due soon and New this week (the judges ones come in as `judges`), sitewide v2 SV4
};

/** The quick filters Due soon and New this week as SQL; Judges agree and disagree narrow through panelWhere's judges. */
function quickWhere(db: Db, quick: readonly QuickFilter[] | undefined) {
  return db`
    ${quick?.includes("due-soon") ? db`AND ${dueSoon(db)}` : db``}
    ${quick?.includes("new") ? db`AND first_seen_at >= ${newSince()}` : db``}`;
}

/** The queue's WHERE: the view's calls under the bar's and the headers' filters. */
function queueWhere(db: Db, f: QueueFilters, perPerson: boolean, waitingFor: string[] | null, kinds: boolean) {
  return db`
    WHERE ${f.view === "top10" ? db`id IN ${db(f.ids ?? [])}` : f.view === "unsure" ? heldWhere(db) : waitingWhere(db, perPerson, waitingFor)}
      ${f.view === "top10" || f.view === "unsure" ? db`` : ratedKindWhere(db, kinds)}
      ${quickWhere(db, f.quick)}
      ${f.verdict ? db`AND ai_verdict = ${f.verdict}` : db``}
      ${f.tier ? db`AND match_tier = ${f.tier}` : db``}
      ${keywordWhere(db, f)}
      ${panelWhere(db, f)}`;
}

/** The ids on one page of the queue, as reviewQueue orders and cuts it, for the per-row reads beside it (CallIds). */
export async function queuePage(f: QueueFilters, waitingFor: string[] | null, page: { limit: number; offset: number }): Promise<CallIds> {
  if (f.view === "top10") return f.ids ?? [];
  const perPerson = Boolean(waitingFor?.length) && (await hasTable(sql(), "decisions"));
  const kinds = await hasListing();
  return {
    page: (db) => db`(SELECT id FROM calls ${queueWhere(db, f, perPerson, waitingFor, kinds)} ${panelOrder(db, f)}
                      LIMIT ${page.limit} OFFSET ${page.offset})`,
  };
}

/** The first-seen time from which a call is New this week. */
function newSince(now: Date = new Date()): string {
  return isoNow(new Date(now.getTime() - NEW_DAYS * 24 * 3600 * 1000));
}

/** A view's quick filter counts (SV4): each under the bar's filters alone, not narrowed by the others. */
export type QuickCounts = { "due-soon": number; new: number; "judges-agree": number; "judges-disagree": number };

export type QueueCounts = {
  waiting: number; dueSoon: number; yes: number; agree: number; disagree: number; fresh: number; unsure: number;
  held: QuickCounts;   // the Unsure view's quick filter counts
};

/** The four quick filter counts as SELECT columns over the outer query's calls. */
function quickColumns(db: Db) {
  return db`COUNT(*) FILTER (WHERE ${dueSoon(db)})::int AS due_soon,
           COUNT(*) FILTER (WHERE first_seen_at >= ${newSince()})::int AS fresh,
           COUNT(*) FILTER (WHERE ${newestVerdict(db, "claude")} = ${newestVerdict(db, "grok")})::int AS agree,
           COUNT(*) FILTER (WHERE ${newestVerdict(db, "claude")} <> ${newestVerdict(db, "grok")})::int AS disagree`;
}

type QuickRow = { due_soon: number; fresh: number; agree: number; disagree: number };

function quickCounts(row: Partial<QuickRow> | undefined): QuickCounts {
  return { "due-soon": row?.due_soon ?? 0, new: row?.fresh ?? 0, "judges-agree": row?.agree ?? 0, "judges-disagree": row?.disagree ?? 0 };
}

/**
 * The waiting calls' view counts under the bar's filters (VC2); the column filters do not narrow them:
 * all of them, Due soon, yes, Judges agree, Judges disagree and New this week; and the calls held Unsure.
 */
export async function queueCounts(f: BarFilters, waitingFor: string[] | null): Promise<QueueCounts> {
  const db = sql();
  const history = await hasTable(db, "decisions");
  const perPerson = Boolean(waitingFor?.length) && history;
  const kinds = await hasListing();
  const held = history
    ? db<(QuickRow & { n: number })[]>`SELECT COUNT(*)::int AS n, ${quickColumns(db)} FROM calls WHERE ${heldWhere(db)} ${panelWhere(db, barOnly(f))}`
    : Promise.resolve([{ n: 0, due_soon: 0, fresh: 0, agree: 0, disagree: 0 }]);
  const [[row], [unsure]] = await Promise.all([db<{ waiting: number; due_soon: number; yes: number; agree: number; disagree: number; fresh: number }[]>`
    SELECT COUNT(*)::int AS waiting,
           COUNT(*) FILTER (WHERE ${dueSoon(db)})::int AS due_soon,
           COUNT(*) FILTER (WHERE ai_verdict = 'yes')::int AS yes,
           COUNT(*) FILTER (WHERE ${newestVerdict(db, "claude")} = ${newestVerdict(db, "grok")})::int AS agree,
           COUNT(*) FILTER (WHERE ${newestVerdict(db, "claude")} <> ${newestVerdict(db, "grok")})::int AS disagree,
           COUNT(*) FILTER (WHERE first_seen_at >= ${newSince()})::int AS fresh
    FROM calls
    WHERE ${waitingWhere(db, perPerson, waitingFor)}
      ${ratedKindWhere(db, kinds)}
      ${panelWhere(db, barOnly(f))}`, held]);
  return {
    waiting: row?.waiting ?? 0, dueSoon: row?.due_soon ?? 0, yes: row?.yes ?? 0,
    agree: row?.agree ?? 0, disagree: row?.disagree ?? 0, fresh: row?.fresh ?? 0, unsure: unsure?.n ?? 0, held: quickCounts(unsure),
  };
}

/** All calls' quick filter counts under the bar's filters (SV4). */
export async function callQuickCounts(f: BarFilters): Promise<QuickCounts> {
  const db = sql();
  const [row] = await db<QuickRow[]>`SELECT ${quickColumns(db)} FROM calls WHERE TRUE ${panelWhere(db, barOnly(f))}`;
  return quickCounts(row);
}


/** All calls' quick-filter counts under every filter in force but the quick filters themselves (PRO-952): the bar, the
 *  header menus (Verdict, Decision, Filter result) and the keyword searches, so a pill counts the rows it would show. */
export async function callsQuickCounts(f: CallFilters): Promise<QuickCounts> {
  const db = sql();
  const [row] = await db<QuickRow[]>`SELECT ${quickColumns(db)} FROM calls ${callsWhere(db, { ...f, quick: [] })}`;
  return quickCounts(row);
}

/** All calls' count under the bar's filters, for its card. */
export async function countCalls(f: BarFilters): Promise<number> {
  const db = sql();
  const [row] = await db<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM calls WHERE TRUE ${panelWhere(db, barOnly(f))}`;
  return row?.n ?? 0;
}

/** Workspace steps ready for their owner, among these names (the viewer's), on pursuits being worked. */
export async function countStepsReadyFor(names: string[]): Promise<number> {
  if (names.length === 0) return 0;
  const db = sql();
  if (!(await hasTable(db, "pursuits"))) return 0;
  const [row] = await db<{ n: number }[]>`
    SELECT COUNT(*)::int AS n
    FROM pursuit_steps AS s JOIN pursuits AS p ON p.id = s.pursuit_id
    WHERE s.state = 'ready' AND p.state = 'working' AND p.owner IN ${db(names)}`;
  return row?.n ?? 0;
}

export type TopTenRow = {
  id: string;
  portal: string;
  title: string | null;
  url: string | null;
  due_date: string | null;
  days_left: number | null;
  description: string | null;
  ai_summary: string | null;
  extra: string | null;
  ai_verdict: string | null;
  ai_reasoning: string | null;
  human_status: string | null;
  human_by: string | null;
  human_at: string | null;
  type: string | null;
} & FitColumns;

/** A call's whole text as its scanner keeps it, "" when it has none, or null when there is no such call (PRO-961). */
export async function callText(id: string): Promise<string | null> {
  const [row] = await sql()<{ description: string | null }[]>`SELECT description FROM calls WHERE id = ${id}`;
  return row ? row.description ?? "" : null;
}

/** Home's Top 10 rows for these calls, as the ledger has them now; the caller keeps the order. */
export async function topTenRows(ids: string[]): Promise<TopTenRow[]> {
  if (ids.length === 0) return [];
  const db = sql();
  const summary = summaryColumn(db, await hasColumn(db, "calls", "ai_summary"));
  const fit = fitColumns(db, await hasFitScore(), await hasListing());
  const rows = await db<TopTenRow[]>`
    SELECT id, portal, title, url, due_date, (${dueDate(db)} - CURRENT_DATE)::int AS days_left,
           left(description, ${DESCRIPTION_READ}::int) AS description, ${summary},
           extra, ai_verdict, ai_reasoning, human_status, human_by, human_at, type, ${fit}
    FROM calls WHERE id IN ${db(ids)}`;
  return [...rows];
}

/**
 * The live ranking Home shows before the first Monday brief (H2): open calls nobody has decided, rated yes or maybe and
 * kept and not ruled out. A yes from both judges first, then a yes from one; inside each, what closes within 60 days,
 * then the highest fit score, the nearest deadline and the newest. The same order as RANKING in assistant/tools.py.
 * With `watch`, the umbrellas and announcements (none before migration 015); otherwise the calls to respond to now.
 */
export async function liveTopTen(watch = false): Promise<string[]> {
  const db = sql();
  const [scored, kinds] = await Promise.all([hasFitScore(), hasListing()]);
  if (watch && !kinds) return [];
  const rows = await db<{ id: string }[]>`
    SELECT id FROM calls
    WHERE ${waitingWhere(db, false, null)}
      ${scored ? db`AND fit_band IS DISTINCT FROM 'ruled out'` : db``}
      ${kinds ? (watch ? db`AND listing IN ${db(WATCH)}` : db`AND (listing IS NULL OR listing NOT IN ${db(WATCH)})`) : db``}
    ORDER BY CASE ai_verdict WHEN 'yes' THEN 1 ELSE 0 END
               + COALESCE((SELECT CASE j.verdict WHEN 'yes' THEN 1 ELSE 0 END FROM judgments j WHERE j.call_id = calls.id AND j.judge = 'grok' ORDER BY j.id DESC LIMIT 1), 0) DESC,
             CASE WHEN ${dueDate(db)} <= CURRENT_DATE + 60 THEN 0 ELSE 1 END,
             ${scored ? db`fit_score DESC NULLS LAST,` : db``} ${dueDate(db)} ASC NULLS LAST, first_seen_at DESC, id
    LIMIT 10`;
  return rows.map((r) => r.id);
}

/** This week's Top 10 and top 10 to watch: the newest Monday brief's, in its order, or the live ranking before the first
 *  brief (H2), and for a brief written before the watch list began. One query for the newest week's ranking. */
/** This week's Top 10: the ids, the list to watch, the brief's week, when it was made and the rule it ranked by. */
export type TopTen = { ids: string[]; watch: string[]; week: string | null; madeAt: string | null; rankedBy: string };

export function topTenIds(): Promise<TopTen> {
  return remember("top10", keepFor(), readTopTenIds);
}

async function readTopTenIds(): Promise<TopTen> {
  let newest: { week_of: string; body: string | null; created_at: string } | undefined;
  try {
    [newest] = await sql()<{ week_of: string; body: string | null; created_at: string }[]>`
      SELECT week_of, body, created_at FROM briefs WHERE portal IS NULL AND week_of = (SELECT MAX(week_of) FROM briefs)
      ORDER BY id DESC LIMIT 1`;
  } catch {
    newest = undefined;   // briefs table missing (migration 005)
  }
  const top = newest ? parseTop(newest.body) : null;
  if (newest && top) {
    const watch = top.watch ? top.watch.map((c) => c.id) : await liveTopTen(true);
    const picked = top.top.map((c) => c.id);
    // A pick that has closed since the brief leaves the list; the ranks close up (David, 18 Nov 2026).
    const open = await openAmong([...picked, ...watch]);
    return { ids: picked.filter((id) => open.has(id)), watch: watch.filter((id) => open.has(id)), week: newest.week_of,
      madeAt: newest.created_at, rankedBy: top.rankedBy };
  }
  const [ids, watch] = await Promise.all([liveTopTen(), liveTopTen(true)]);
  return { ids, watch, week: null, madeAt: null, rankedBy: "" };
}

/** A call as Calls, Top 10's live ranking reads it (spec RK1 to RK6, PRO-893): lib/ranking.ts's row, with what a row shows. */
export type RankingCall = RankingRow & {
  portal: string;
  title: string | null;
  url: string | null;
  department: string | null;
  due_date: string | null;
  fit_why: string | null;
  extra: string | null;
};

/**
 * The calls the live ranking reads: every open call with a fit score, with its days left, whether it has a pursuit and
 * whether its portal flagged it closed. lib/ranking.ts decides the pool from them (RK1); decided calls come along so
 * this week's pursued count can be read (RK6).
 */
export async function rankingCandidates(f: { portals?: string[]; tag?: string } = {}): Promise<RankingCall[]> {
  const db = sql();
  const drafts = await hasTable(db, "pursuits");
  return db<RankingCall[]>`
    SELECT id, portal, title, url, type, department, due_date, (${dueDate(db)} - CURRENT_DATE)::int AS days_left,
           fit_score, fit_band, fit_why, listing, human_status, human_at, first_seen_at, extra,
           ${drafts ? db`EXISTS (SELECT 1 FROM pursuits WHERE pursuits.call_id = calls.id)` : db`false`} AS has_pursuit,
           (extra ~ ${CLOSED_PATTERN}) IS TRUE AS flagged_closed
    FROM calls
    WHERE fit_score IS NOT NULL AND ${openWhere(db)}
      ${f.portals?.length ? db`AND portal IN ${db(f.portals)}` : db``}
      ${f.tag ? tagWhere(db, f.tag) : db``}`;
}

/** Which of these calls the person has noted something on about their rank (RK5); none before migration 023. */
export async function rankFeedbackFrom(by: string, ids: string[]): Promise<Set<string>> {
  const db = sql();
  if (!ids.length || !(await hasTable(db, "call_feedback"))) return new Set();
  const rows = await db<{ call_id: string }[]>`
    SELECT call_id FROM call_feedback WHERE kind = 'rank' AND given_by = ${by} AND call_id IN ${db(ids)}`;
  return new Set(rows.map((r) => r.call_id));
}

/**
 * Keep one person's note on a call's rank (RK5, migration 023): one per call and person, so a second note replaces the
 * first, dated to the week it was given (week_of, a Monday). The weekly review of the fit ratings reads them.
 */
export async function saveRankFeedback(input: { callId: string; by: string; note: string; weekOf: string }):
    Promise<{ ok: true; title: string } | { ok: false; reason: string }> {
  const db = sql();
  if (!(await hasTable(db, "call_feedback"))) return { ok: false, reason: "Feedback is not set up yet (migration 023)." };
  const [call] = await db<{ title: string | null }[]>`SELECT title FROM calls WHERE id = ${input.callId}`;
  if (!call) return { ok: false, reason: "That call is not in the ledger." };
  await db`
    INSERT INTO call_feedback (call_id, given_by, kind, rating, note, week_of, given_at)
    VALUES (${input.callId}, ${input.by}, 'rank', NULL, ${input.note}, ${input.weekOf}, ${isoNow()})
    ON CONFLICT (call_id, given_by, kind) DO UPDATE SET note = excluded.note, week_of = excluded.week_of, given_at = excluded.given_at`;
  return { ok: true, title: call.title || input.callId };
}

// ------------------------------------------------------------- fit ratings of calls (Shaun's round, FR1 to FR3, PRO-898; Decide since CV4)

export type FitReviewRating = { call_id: string; given_by: string; rating: string; note: string | null; given_at: string };

export type WeekFitRating = FitReviewRating & {
  title: string | null;
  url: string | null;
  fit_score: number | null;
  fit_band: string | null;
  fit_why: string | null;
};

/** Fit settings' Disagreements to review (sitewide v2, AV4): every fit rating given in the last 7 days, on any call (the
 *  Decide menu takes them now, CV4), with the call's title, link and fit; newest first. */
export async function fitRatingsThisWeek(now: Date = new Date()): Promise<WeekFitRating[]> {
  const db = sql();
  if (!(await hasTable(db, "call_feedback")) || !(await hasFitScore())) return [];
  const rows = await db<WeekFitRating[]>`
    SELECT f.call_id, f.given_by, f.rating, f.note, f.given_at, c.title, c.url, c.fit_score, c.fit_band, c.fit_why
    FROM call_feedback AS f JOIN calls AS c ON c.id = f.call_id
    WHERE f.kind = 'fit' AND f.given_at >= ${newSince(now)}
    ORDER BY f.given_at DESC, f.id DESC`;
  return [...rows];
}

/** FR2: everyone's fit ratings on these calls (call_feedback, kind fit; migration 023), newest first. */
export async function fitReviewRatingsOn(ids: string[]): Promise<FitReviewRating[]> {
  const db = sql();
  if (!ids.length || !(await hasTable(db, "call_feedback"))) return [];
  const rows = await db<FitReviewRating[]>`
    SELECT call_id, given_by, rating, note, given_at FROM call_feedback
    WHERE kind = 'fit' AND call_id IN ${db(ids)}
    ORDER BY given_at DESC, id DESC`;
  return [...rows];
}

/**
 * Keep one person's fit rating on a call (FR1, migration 023): one per call and person, so rating again replaces it, dated
 * to the week it was given (week_of, a Monday). The weekly review of the fit ratings reads them; no score changes.
 */
export async function saveFitReview(input: { callId: string; by: string; rating: string; note: string; weekOf: string }):
    Promise<{ ok: true; title: string } | { ok: false; reason: string }> {
  const db = sql();
  if (!(await hasTable(db, "call_feedback"))) return { ok: false, reason: "Fit review is not set up yet (migration 023)." };
  const [call] = await db<{ title: string | null }[]>`SELECT title FROM calls WHERE id = ${input.callId}`;
  if (!call) return { ok: false, reason: "That call is not in the ledger." };
  await db`
    INSERT INTO call_feedback (call_id, given_by, kind, rating, note, week_of, given_at)
    VALUES (${input.callId}, ${input.by}, 'fit', ${input.rating}, ${input.note}, ${input.weekOf}, ${isoNow()})
    ON CONFLICT (call_id, given_by, kind) DO UPDATE
      SET rating = excluded.rating, note = excluded.note, week_of = excluded.week_of, given_at = excluded.given_at`;
  return { ok: true, title: call.title || input.callId };
}

/** Which of these calls are open (openWhere): in the ledger, not flagged closed, and not past their deadline. */
async function openAmong(ids: string[]): Promise<Set<string>> {
  if (!ids.length) return new Set();
  const db = sql();
  const rows = await db<{ id: string }[]>`SELECT id FROM calls WHERE id IN ${db(ids)} AND ${openWhere(db)}`;
  return new Set(rows.map((r) => r.id));
}

/** "New calls this week" from LEDGER_SCHEMA.md, as a count. */
export async function newThisWeek(): Promise<number> {
  const cutoff = isoNow(new Date(Date.now() - 7 * 24 * 3600 * 1000));
  const [row] = await sql()<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM calls WHERE first_seen_at >= ${cutoff}`;
  return row?.n ?? 0;
}

/** Every portal that has completed a real scan or has calls, with its number of stored calls (PRO-563). */
export function portals(): Promise<PortalOption[]> {
  return remember("portals", keepFor(), readPortals);
}

async function readPortals(): Promise<PortalOption[]> {
  const [scanned, counts] = await Promise.all([
    sql()<{ portal: string }[]>`SELECT DISTINCT portal FROM runs WHERE portal IS NOT NULL AND dry_run = 0`,
    sql()<{ portal: string; calls: number }[]>`SELECT portal, COUNT(*)::int AS calls FROM calls WHERE portal IS NOT NULL GROUP BY portal`,
  ]);
  return portalOptions(scanned.map((r) => r.portal), [...counts]);
}

/**
 * Each judge's newest judgment on these calls, by call id. Empty when the judgments table is not
 * there yet (migration 003): the pages then show the review's verdict alone.
 */
export async function latestJudgments(callIds: CallIds): Promise<Map<string, Judgment[]>> {
  const byCall = new Map<string, Judgment[]>();
  try {
    const db = sql();
    const ids = idsIn(db, callIds);
    if (!ids) return byCall;
    const found = await db<(Judgment & { call_id: string })[]>`
      SELECT DISTINCT ON (call_id, judge) call_id, judge, model, verdict, reasoning, rated_at
      FROM judgments
      WHERE call_id IN ${ids}
      ORDER BY call_id, judge, id DESC`;
    for (const { call_id, ...judgment } of found) {
      byCall.set(call_id, [...(byCall.get(call_id) ?? []), judgment]);
    }
  } catch {
    // judgments table missing: nothing to add
  }
  return byCall;
}

/** "Judge agreement" from LEDGER_SCHEMA.md: calls both judges rated, and how many verdicts match. */
export function judgeAgreement(): Promise<{ both: number; agree: number } | null> {
  return remember("agreement", keepFor(), readJudgeAgreement);
}

async function readJudgeAgreement(): Promise<{ both: number; agree: number } | null> {
  try {
    const [row] = await sql()<{ both_judged: number; agree: number }[]>`
      SELECT COUNT(*)::int AS both_judged,
             COALESCE(SUM(CASE WHEN c.verdict = g.verdict THEN 1 ELSE 0 END), 0)::int AS agree
      FROM judgments AS c
      JOIN judgments AS g ON g.call_id = c.call_id AND g.judge = 'grok'
      WHERE c.judge = 'claude'
        AND c.id = (SELECT MAX(id) FROM judgments WHERE call_id = c.call_id AND judge = 'claude')
        AND g.id = (SELECT MAX(id) FROM judgments WHERE call_id = g.call_id AND judge = 'grok')`;
    return { both: row?.both_judged ?? 0, agree: row?.agree ?? 0 };
  } catch {
    return null;   // judgments table missing (migration 003)
  }
}

export type CallFilters = PanelFilters & Keywords & { filterResult: string; verdict: string; status: string; quick?: readonly QuickFilter[] };

export type CallRow = {
  id: string;
  portal: string;
  title: string | null;
  url: string | null;
  type: string | null;
  department: string | null;
  naics_code: string | null;
  set_aside: string | null;
  due_date: string | null;
  days_left: number | null;
  description: string | null;
  filter_result: string;
  filter_reason: string | null;
  match_tier: string | null;
  ai_verdict: string | null;
  ai_reasoning: string | null;
  ai_summary: string | null;
  human_status: string | null;
  human_by: string | null;
  human_at: string | null;
  human_notes: string | null;
  first_seen_at: string;
  extra: string | null;
} & FitColumns;

/** One page of All calls: `limit` rows from `offset`, and how many calls the filters leave. */
export async function listCalls(f: CallFilters, limit = PAGE_SIZE, offset = 0): Promise<{ rows: CallRow[]; total: number }> {
  const db = sql();
  const summary = summaryColumn(db, await hasColumn(db, "calls", "ai_summary"));
  const fit = fitColumns(db, await hasFitScore(), await hasListing());
  const [count, rows] = await Promise.all([
    db<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM calls ${callsWhere(db, f)}`,
    db<CallRow[]>`
      SELECT id, portal, title, url, type, department, naics_code, set_aside, ${summary}, due_date,
             (${dueDate(db)} - CURRENT_DATE)::int AS days_left, left(description, ${DESCRIPTION_READ}::int) AS description,
             filter_result, filter_reason, match_tier,
             ai_verdict, ai_reasoning, human_status, human_by, human_at, human_notes, first_seen_at, extra, ${fit}
      FROM calls ${callsWhere(db, f)}
      ${panelOrder(db, f)}
      LIMIT ${limit} OFFSET ${offset}`,
  ]);
  return { rows: [...rows], total: count[0]?.n ?? 0 };
}

/** All calls' WHERE: the bar's and the headers' filters. */
function callsWhere(db: Db, f: CallFilters) {
  return db`
    WHERE TRUE
      ${f.filterResult ? db`AND filter_result = ${f.filterResult}` : db``}
      ${f.verdict === "none" ? db`AND ai_verdict IS NULL` : f.verdict ? db`AND ai_verdict = ${f.verdict}` : db``}
      ${f.status === "none" ? db`AND human_status IS NULL` : f.status === "unsure" ? db`AND ${heldWhere(db)}`
        : f.status ? db`AND human_status = ${f.status}` : db``}
      ${quickWhere(db, f.quick)}
      ${keywordWhere(db, f)}
      ${panelWhere(db, f)}`;
}

/** The ids on one page of All calls, as listCalls orders and cuts it, for the per-row reads beside it (CallIds). */
export function callsPage(f: CallFilters, limit = PAGE_SIZE, offset = 0): CallIds {
  return { page: (db) => db`(SELECT id FROM calls ${callsWhere(db, f)} ${panelOrder(db, f)} LIMIT ${limit} OFFSET ${offset})` };
}

export type DecideResult =
  | { ok: true; title: string; plan: "decide" | "add" | "note" | "clear" | "already"; callStatus: Decision | null }
  | { ok: false; reason: string };

/**
 * A person tags a call's kind of listing (David, 16 Nov 2026): Umbrella from the Decide menu's "Umbrella announcement
 * only", or Call from "This is a call". Kept in call_tags under source "team" (migration 021), which listing_of reads
 * first, so the next run keeps it; calls.listing changes at once, so the call leaves or rejoins Needs review now.
 */
export async function setTeamListing(input: { id: string; listing: "Umbrella" | "Call" }): Promise<{ ok: true; title: string } | { ok: false; reason: string }> {
  const db = sql();
  if (!(await hasListing())) return { ok: false, reason: "Listing kinds need migration 015." };
  const now = isoNow();
  const result = await db.begin(async (tx) => {
    const [call] = await tx<{ title: string | null }[]>`SELECT title FROM calls WHERE id = ${input.id} FOR UPDATE`;
    if (!call) return { ok: false as const, reason: "That call is no longer in the ledger." };
    await tx`DELETE FROM call_tags WHERE call_id = ${input.id} AND source = 'team' AND tag IN ${tx(["Call", ...WATCH])}`;
    await tx`INSERT INTO call_tags (call_id, tag, source, tagged_at) VALUES (${input.id}, ${input.listing}, 'team', ${now})`;
    await tx`UPDATE calls SET listing = ${input.listing}, updated_at = ${now} WHERE id = ${input.id}`;
    return { ok: true as const, title: call.title ?? input.id };
  });
  if (result.ok) forget("top10");
  return result;
}

/**
 * The dashboard's one write, and since 2026-10-17 the only place decisions are made:
 * human_status, human_by, human_at, plus an optional note appended in append_note()'s
 * format, and a row in `decisions` (migration 004) so every person's decision is kept.
 * Choosing the decision a call already has, when it is someone else's, adds yours without
 * changing the call; so does any decision with `keepCallDecision` (the review queue while
 * everyone decides every call) once the call has someone else's (keepsCallDecision). Otherwise `expected` is the decision
 * the page showed; if the call changed since (another tab, another person), nothing is
 * written and the reason says what it is now. `aliases` are the names the person's earlier
 * decisions are recorded under. `typed` is what the note box held when the decision's note
 * includes it: the box saved it already (saveNote), so the decision's line takes that line's place.
 * Unsure (migration 020) is a vote only: it never becomes the call's decision, and when the call's decision was the
 * person's own it takes it off the call ("clear"), which then waits for the team again (unsurePlan).
 * Choosing the vote the person already has, with no note, writes nothing and says so ("already"), even from a page that
 * had not reloaded since the first choice: a double click is never refused (alreadySaved, Task 1, 18 Nov 2026).
 */
export async function decideCall(input: {
  id: string;
  status: Vote;
  expected: Decision | null;
  keepCallDecision: boolean;
  by: string;
  aliases: string[];
  note: string;
  typed?: string;
}): Promise<DecideResult> {
  const db = sql();
  const history = await hasTable(db, "decisions");
  const drafts = (input.status === "submitted" || input.status === "unsure") && (await hasTable(db, "pursuits"));
  if (input.status === "unsure" && !history) return { ok: false, reason: "Unsure needs the decisions table (migration 004)." };
  const now = isoNow();
  const line = noteLine(now, input.by, input.note) || null;
  const result = await db.begin(async (tx): Promise<DecideResult> => {
    const [call] = await tx<{ title: string | null; human_status: string | null; human_by: string | null; human_notes: string | null }[]>`
      SELECT title, human_status, human_by, human_notes FROM calls WHERE id = ${input.id} FOR UPDATE`;
    if (!call) return { ok: false, reason: "That call is no longer in the ledger." };
    // The person's newest decision under any of their names, read after the lock: a second click that waited on the first
    // sees the vote the first saved (Task 1, 18 Nov 2026).
    const [latest] = history && input.aliases.length > 0
      ? await tx<{ status: string }[]>`
          SELECT status FROM decisions WHERE call_id = ${input.id} AND decided_by IN ${tx(input.aliases)} ORDER BY id DESC LIMIT 1`
      : [];
    const mine = latest?.status ?? null;
    if (drafts) {
      // A call whose draft is under way is marked submitted at its Submit gate, which records the confirmation (P7).
      const [working] = await tx`SELECT 1 FROM pursuits WHERE call_id = ${input.id} AND state = 'working'`;
      if (working) {
        return {
          ok: false,
          reason: input.status === "unsure"
            ? "This call has a draft under way: settle it at the draft's go/no-go gate in its workspace."
            : "This call has a draft under way: mark it submitted at the Submit gate in its workspace.",
        };
      }
    }
    const current = isDecision(call.human_status) ? call.human_status : null;
    const keep = keepsCallDecision(input.keepCallDecision, history, call.human_by, input.aliases);
    if (history && alreadySaved({ chosen: input.status, mine, current, keep, note: input.note })) {
      return { ok: true, title: call.title ?? input.id, plan: "already", callStatus: current };
    }
    if (current !== input.expected && !keep) {
      return {
        ok: false,
        reason: current
          ? `It was changed meanwhile to ${current} by ${call.human_by}. Nothing saved; reload and try again.`
          : "Its decision was cleared meanwhile. Nothing saved; reload and try again.",
      };
    }
    const own = current !== null && call.human_by !== null && input.aliases.includes(call.human_by);
    const plan = input.status === "unsure"
      ? unsurePlan({ mine, note: input.note, own })
      : planDecision(current, input.status, input.note, history ? mine : current, keep);
    if (plan === "noop") return { ok: false, reason: "Nothing to save: choose a different decision or add a note." };
    // The row is locked, so the notes read above are the ones this writes over.
    const kept = line && input.typed ? withoutTypedNote(call.human_notes, input.by, input.typed) : call.human_notes;
    const notes = line ? (kept ? `${kept}\n${line}` : line) : kept;
    await tx`
      UPDATE calls
      SET ${plan === "decide" ? tx`human_status = ${input.status}, human_by = ${input.by}, human_at = ${now},` : tx``}
          ${plan === "clear" ? tx`human_status = NULL, human_by = NULL, human_at = NULL,` : tx``}
          updated_at = ${now},
          human_notes = ${notes}
      WHERE id = ${input.id}`;
    if (history && plan !== "note") {
      await tx`
        INSERT INTO decisions (call_id, decided_by, status, note, decided_at)
        VALUES (${input.id}, ${input.by}, ${input.status}, ${input.note.trim() || null}, ${now})`;
    }
    const callStatus = plan === "decide" && isDecision(input.status) ? input.status : plan === "clear" ? null : current;
    return { ok: true, title: call.title ?? input.id, plan, callStatus };
  });
  if (result.ok) forget("top10");   // before the first brief, the live Top 10 leaves out decided calls
  return result;
}

export type NoteResult = { ok: true; at: string | null } | { ok: false; reason: string };

/**
 * A save from a call's note box (David, 16 Nov 2026): the note goes on human_notes under the person signed in, with
 * no decision and nothing else on the call changed. `at` is the stamp an earlier save from the same box returned, so
 * the box edits its own line rather than adding another (writeNoteLine). The result's `at` is the line's stamp, or
 * null once the box is empty.
 */
export async function saveNote(input: { id: string; by: string; at: string | null; text: string }): Promise<NoteResult> {
  const db = sql();
  const now = isoNow();
  return db.begin(async (tx): Promise<NoteResult> => {
    const [call] = await tx<{ human_notes: string | null }[]>`SELECT human_notes FROM calls WHERE id = ${input.id} FOR UPDATE`;
    if (!call) return { ok: false, reason: "That call is no longer in the ledger." };
    const next = writeNoteLine(call.human_notes, input.at, input.by, input.text, now);
    if (next.notes !== call.human_notes) {
      await tx`UPDATE calls SET human_notes = ${next.notes}, updated_at = ${now} WHERE id = ${input.id}`;
    }
    return { ok: true, at: next.at };
  });
}

// ------------------------------------------------------------------ tags

/** Every tag on these calls, with who set it and its group and place in the list (call_tags and
 *  tag_list, migrations 006 and 007); empty before those tables exist. */
export async function tagsOn(callIds: CallIds): Promise<TagRow[]> {
  try {
    const db = sql();
    const ids = idsIn(db, callIds);
    if (!ids) return [];
    const rows = await db<TagRow[]>`
      SELECT t.call_id, t.tag, t.source, l.tag_group, l.position
      FROM call_tags AS t LEFT JOIN tag_list AS l ON l.name = t.tag
      WHERE t.call_id IN ${ids}
      ORDER BY t.id`;
    return [...rows];
  } catch {
    return [];   // call_tags or tag_list missing
  }
}

/** The tag list, in order, for the Tag filter; empty before migration 007. */
export function tagOptions(): Promise<TagOption[]> {
  return remember("tags", keepFor(), readTagOptions);
}

async function readTagOptions(): Promise<TagOption[]> {
  try {
    const rows = await sql()<TagOption[]>`SELECT name, tag_group, covers FROM tag_list ORDER BY position`;
    return [...rows];
  } catch {
    return [];
  }
}

// ------------------------------------------------------------------ decisions, judges

/** Every decision on these calls, oldest first (migration 004); empty before that table exists. */
export async function decisionsOn(callIds: CallIds): Promise<DecisionRow[]> {
  try {
    const db = sql();
    const ids = idsIn(db, callIds);
    if (!ids) return [];
    const rows = await db<DecisionRow[]>`
      SELECT call_id, decided_by, status, decided_at, note FROM decisions WHERE call_id IN ${ids} ORDER BY id`;
    return [...rows];
  } catch {
    return [];   // decisions table missing (migration 004)
  }
}

export type JudgeRecord = { judge: string; decided: number; matches: number; misses: number; false_alarms: number };

/** "Judge scoreboard" from LEDGER_SCHEMA.md, unchanged, wrapped only to cast its numbers. Null before migration 004. */
export async function judgeRecords(): Promise<JudgeRecord[] | null> {
  try {
    const rows = await sql()<JudgeRecord[]>`
      SELECT judge, decided::int AS decided, matches::int AS matches, misses::int AS misses,
             false_alarms::int AS false_alarms
      FROM (
        SELECT j.judge,
               COUNT(*) AS decided,
               SUM(CASE WHEN (j.verdict = 'yes' AND c.human_status IN ('pursue', 'submitted'))
                          OR (j.verdict = 'no' AND c.human_status IN ('not_relevant', 'dismissed')) THEN 1 ELSE 0 END) AS matches,
               SUM(CASE WHEN j.verdict = 'no' AND c.human_status IN ('pursue', 'submitted') THEN 1 ELSE 0 END) AS misses,
               SUM(CASE WHEN j.verdict = 'yes' AND c.human_status IN ('not_relevant', 'dismissed') THEN 1 ELSE 0 END) AS false_alarms
        FROM calls AS c
        JOIN judgments AS j ON j.call_id = c.id
        WHERE c.human_status IS NOT NULL
          AND j.id = (SELECT MAX(e.id) FROM judgments AS e
                      WHERE e.call_id = c.id AND e.judge = j.judge
                        AND e.rated_at < COALESCE((SELECT MIN(d.decided_at) FROM decisions AS d WHERE d.call_id = c.id AND d.status <> 'unsure'),
                                                  c.human_at))
        GROUP BY j.judge
        ORDER BY j.judge
      ) AS records
      ORDER BY judge`;
    return [...rows];
  } catch {
    return null;   // decisions table missing (migration 004)
  }
}

/**
 * What the judges page scores per person: every decision, the judgments on decided calls, and
 * each decided call with the time it was first decided. Null before migration 004.
 */
export async function scoreboardRows(): Promise<{ decisions: DecisionRow[]; judgments: JudgmentRow[]; calls: DecidedCall[] } | null> {
  try {
    const db = sql();
    const [decisions, judgments, calls] = await Promise.all([
      db<DecisionRow[]>`SELECT call_id, decided_by, status, decided_at FROM decisions ORDER BY id`,
      db<JudgmentRow[]>`
        SELECT j.call_id, j.judge, j.verdict, j.rated_at
        FROM judgments AS j
        WHERE EXISTS (SELECT 1 FROM decisions AS d WHERE d.call_id = j.call_id AND d.status <> 'unsure')
        ORDER BY j.id`,
      db<DecidedCall[]>`
        SELECT c.id, c.title, c.url, c.human_status AS status,
               COALESCE((SELECT MIN(d.decided_at) FROM decisions AS d WHERE d.call_id = c.id AND d.status <> 'unsure'), c.human_at) AS decided_at
        FROM calls AS c
        WHERE c.human_status IS NOT NULL
        ORDER BY 5 DESC, c.id`,
    ]);
    return { decisions: [...decisions], judgments: [...judgments], calls: [...calls] };
  } catch {
    return null;   // decisions table missing (migration 004)
  }
}

// ------------------------------------------------------------------------- Monday brief

export type BriefRow = { week_of: string; portal: string | null; body: string; written_by: string; created_at: string };

/** Weeks that have a Monday brief, newest first; null before migration 005. */
export async function briefWeeks(limit = 26): Promise<string[] | null> {
  try {
    const rows = await sql()<{ week_of: string }[]>`
      SELECT DISTINCT week_of FROM briefs ORDER BY week_of DESC LIMIT ${limit}`;
    return rows.map((r) => r.week_of);
  } catch {
    return null;   // briefs table missing (migration 005)
  }
}

/** One week's brief rows, in the order they were written; body is the JSON the Monday job stored. */
export async function briefRows(week: string): Promise<BriefRow[]> {
  const rows = await sql()<BriefRow[]>`
    SELECT week_of, portal, body, written_by, created_at FROM briefs WHERE week_of = ${week} ORDER BY id`;
  return [...rows];
}

export type CallDecision = { status: string | null; by: string | null; at: string | null };

/** The decision each of these calls has now, by call id. */
export async function currentDecisions(ids: string[]): Promise<Map<string, CallDecision>> {
  const found = new Map<string, CallDecision>();
  if (ids.length === 0) return found;
  const db = sql();
  const rows = await db<{ id: string; human_status: string | null; human_by: string | null; human_at: string | null }[]>`
    SELECT id, human_status, human_by, human_at FROM calls WHERE id IN ${db(ids)}`;
  for (const r of rows) found.set(r.id, { status: r.human_status, by: r.human_by, at: r.human_at });
  return found;
}

// -------------------------------------------------------------------- change requests

export type RequestRow = {
  id: number;
  kind: string;
  portal: string | null;
  call_id: string | null;
  summary: string;
  reason: string | null;
  preview: string | null;
  status: string;
  requested_by: string;
  requested_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string | null;
  applied_at: string | null;
  result: string | null;
};

const REQUEST_COLUMNS = [
  "id", "kind", "portal", "call_id", "summary", "reason", "preview", "status", "requested_by", "requested_at",
  "decided_by", "decided_at", "decision_note", "applied_at", "result",
];

/** Requests waiting for a person to approve or reject them, oldest first. */
export async function waitingRequests(): Promise<RequestRow[]> {
  const db = sql();
  const rows = await db<RequestRow[]>`
    SELECT ${db(REQUEST_COLUMNS)} FROM change_requests WHERE status = 'proposed' ORDER BY id`;
  return [...rows];
}

/** Requests already decided, newest first. */
export async function decidedRequests(limit = 50): Promise<RequestRow[]> {
  const db = sql();
  const rows = await db<RequestRow[]>`
    SELECT ${db(REQUEST_COLUMNS)} FROM change_requests WHERE status <> 'proposed' ORDER BY id DESC LIMIT ${limit}`;
  return [...rows];
}

/** How many requests have been decided, for the Decided requests card. */
export async function countDecidedRequests(): Promise<number> {
  try {
    const [row] = await sql()<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM change_requests WHERE status <> 'proposed'`;
    return row?.n ?? 0;
  } catch {
    return 0;
  }
}

/** How many requests wait for a decision; null when the table is not there yet (migration 002 not applied). */
export function countWaitingRequests(): Promise<number | null> {
  return remember("requests", keepFor(), readCountWaitingRequests);
}

async function readCountWaitingRequests(): Promise<number | null> {
  try {
    const [row] = await sql()<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM change_requests WHERE status = 'proposed'`;
    return row?.n ?? 0;
  } catch {
    return null;
  }
}

export type DecideRequestResult = { ok: true; summary: string } | { ok: false; reason: string };

/**
 * Approve or reject a proposed request, the equivalent of decide_request() in Python.
 * Guarded on status = 'proposed', so a request is decided once; the scan machine carries
 * out approved requests (run.py --apply-requests).
 */
export async function decideRequest(input: {
  id: number;
  choice: RequestChoice;
  by: string;
  note: string;
}): Promise<DecideRequestResult> {
  const db = sql();
  const now = isoNow();
  const status = input.choice === "approve" ? "approved" : "rejected";
  const updated = await db<{ summary: string }[]>`
    UPDATE change_requests
    SET status = ${status}, decided_by = ${input.by}, decided_at = ${now},
        decision_note = ${input.note.trim() || null}, updated_at = ${now}
    WHERE id = ${input.id} AND status = 'proposed'
    RETURNING summary`;
  if (updated.length === 1) {
    forget("requests");   // the Automation chip counts the requests waiting
    return { ok: true, summary: updated[0].summary };
  }
  const [existing] = await db<{ status: string; decided_by: string | null }[]>`
    SELECT status, decided_by FROM change_requests WHERE id = ${input.id}`;
  if (!existing) return { ok: false, reason: `There is no request #${input.id}.` };
  return {
    ok: false,
    reason: `Request #${input.id} was already ${existing.status}${existing.decided_by ? ` by ${existing.decided_by}` : ""}. Nothing saved.`,
  };
}

// ------------------------------------------------------------------------------- runs

export type RunRow = {
  id: number;
  component: string;
  portal: string | null;
  started_at: string;
  finished_at: string | null;
  status: string;
  stage_counts: string | null;
  error: string | null;
  log_path: string | null;
  dry_run: number;
};

/** The newest real scan that completed, for the Scans card and Home's status line. */
export async function lastCompletedRun(): Promise<RunRow | null> {
  const [row] = await sql()<RunRow[]>`
    SELECT id, component, portal, started_at, finished_at, status, stage_counts, error, log_path, dry_run
    FROM runs WHERE status = 'completed' AND dry_run = 0 ORDER BY id DESC LIMIT 1`;
  return row ?? null;
}

/** How many real scans have run (dry runs left out), for the Scans card. */
export async function countRuns(): Promise<number> {
  const [row] = await sql()<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM runs WHERE dry_run = 0`;
  return row?.n ?? 0;
}

/** Scans' filters (PRO-573): portals (none means every one), Scan problems only, and the Started sort. */
export type RunFilters = { portals?: string[]; problems?: boolean; dir?: "asc" | "desc" };

/** Runs that failed, timed out, or still say running two hours after they started (lib/runs.ts). */
function problemWhere(db: Db) {
  const staleBefore = isoNow(new Date(Date.now() - STALE_MS));
  return db`(status IN ('error', 'skipped_timeout') OR (status = 'running' AND finished_at IS NULL AND started_at < ${staleBefore}))`;
}

export async function listRuns(limit = 100, f: RunFilters = {}): Promise<RunRow[]> {
  const db = sql();
  const rows = await db<RunRow[]>`
    SELECT id, component, portal, started_at, finished_at, status, stage_counts, error, log_path, dry_run
    FROM runs
    WHERE TRUE
      ${f.portals?.length ? db`AND portal IN ${db(f.portals)}` : db``}
      ${f.problems ? db`AND ${problemWhere(db)}` : db``}
    ORDER BY started_at ${f.dir === "asc" ? db`ASC` : db`DESC`}, id ${f.dir === "asc" ? db`ASC` : db`DESC`}
    LIMIT ${limit}`;
  return [...rows];
}

/** How many real scans failed, timed out or never finished, for the Scan problems card. */
export async function countProblemRuns(since?: Date): Promise<number> {
  const db = sql();
  const [row] = await db<{ n: number }[]>`
    SELECT COUNT(*)::int AS n FROM runs
    WHERE dry_run = 0 AND ${problemWhere(db)} ${since ? db`AND started_at >= ${isoNow(since)}` : db``}`;
  return row?.n ?? 0;
}

/** The portals that have runs, for Scans' Portals filter. */
export async function runPortals(): Promise<string[]> {
  const rows = await sql()<{ portal: string }[]>`SELECT DISTINCT portal FROM runs WHERE portal IS NOT NULL ORDER BY portal`;
  return rows.map((r) => r.portal);
}

export async function runLogPath(id: number): Promise<string | null> {
  const [row] = await sql()<{ log_path: string | null }[]>`SELECT log_path FROM runs WHERE id = ${id}`;
  return row?.log_path ?? null;
}

// -------------------------------------------------------------------------- proposals

export type ProposalRow = {
  submission_id: string;
  title: string | null;
  portal: string | null;
  agency: string | null;
  type: string | null;
  submitted_date: string | null;
  outcome: string | null;
  strength_rating: number | null;
  use_as_exemplar: number;
  drive_link: string | null;
};

/** The Proposal Register's submissions, newest first, optionally from some portals only. */
export async function listProposals(portals: string[] = [], dir: "asc" | "desc" = "desc"): Promise<ProposalRow[]> {
  const db = sql();
  const rows = await db<ProposalRow[]>`
    SELECT submission_id, title, portal, agency, type, submitted_date, outcome, strength_rating,
           use_as_exemplar, drive_link
    FROM proposals
    ${portals.length ? db`WHERE portal IN ${db(portals)}` : db``}
    ORDER BY submitted_date ${dir === "asc" ? db`ASC` : db`DESC`} NULLS LAST, submission_id`;
  return [...rows];
}

export type WinRate = { portal: string | null; won: number; decided: number; win_rate_pct: number | null };

/** "Win rate by portal" from LEDGER_SCHEMA.md, unchanged, wrapped only to cast its numbers. */
export async function winRateByPortal(): Promise<WinRate[]> {
  const rows = await sql()<WinRate[]>`
    SELECT portal, won::int AS won, decided::int AS decided, win_rate_pct::float8 AS win_rate_pct
    FROM (
      SELECT portal,
             SUM(CASE WHEN outcome = 'won' THEN 1 ELSE 0 END) AS won,
             SUM(CASE WHEN outcome IN ('won', 'lost') THEN 1 ELSE 0 END) AS decided,
             ROUND(100.0 * SUM(CASE WHEN outcome = 'won' THEN 1 ELSE 0 END)
                   / NULLIF(SUM(CASE WHEN outcome IN ('won', 'lost') THEN 1 ELSE 0 END), 0), 1) AS win_rate_pct
      FROM proposals
      GROUP BY portal
    ) AS rates
    ORDER BY decided DESC, portal`;
  return [...rows];
}

// ------------------------------------------------------------------------------ pursuits

/**
 * Every pursued, drafting or submitted call under the bar's filters, with its pursuit if it has one
 * and the state of the pursuit's current step (PRO-575). lib/proposals.ts sorts them into the views.
 * The result is expected 90 days after the deadline unless Discovery found a date.
 */
export async function proposalCalls(f: BarFilters): Promise<ProposalCall[]> {
  const db = sql();
  // The call's kind of listing (migration 015): an umbrella or an announcement cannot be drafted (PRO-922).
  const listing = (await hasListing()) ? db`calls.listing` : db`NULL::text AS listing`;
  if (!(await hasTable(db, "pursuits"))) {
    const rows = await db<ProposalCall[]>`
      SELECT calls.id, portal, title, url, type, department, naics_code, set_aside, due_date,
             (${dueDate(db)} - CURRENT_DATE)::int AS days_left, to_char(${dueDate(db)} + 90, 'YYYY-MM-DD') AS default_result_by,
             extra, ${listing}, ai_verdict, ai_reasoning, human_status, human_by, human_at,
             NULL::int AS pursuit_id, NULL AS owner, NULL AS pursuit_state, NULL AS current_step, NULL AS step_state,
             NULL AS drive_folder_id, NULL AS submitted_at, NULL AS submitted_by, NULL AS confirmation_number,
             NULL AS result_expected_by, NULL AS result_expected_source, NULL AS result, NULL AS result_at,
             NULL AS debrief, NULL AS next_time, NULL AS review_stage, NULL AS blocker,
             NULL AS pursuit_created_at, NULL AS submission_id
      FROM calls
      WHERE human_status IN ('pursue', 'submitted') ${panelWhere(db, barOnly(f))}`;
    return [...rows];
  }
  const staged = await hasColumn(db, "pursuits", "review_stage");   // migration 023 (RS1)
  const phased = await hasColumn(db, "pursuit_steps", "phase");   // migration 024 (PRO-927)
  const rows = await db<ProposalCall[]>`
    SELECT calls.id, calls.portal, calls.title, calls.url, calls.type, calls.department, calls.naics_code, calls.set_aside,
           calls.due_date, (${dueDate(db)} - CURRENT_DATE)::int AS days_left,
           to_char(${dueDate(db)} + 90, 'YYYY-MM-DD') AS default_result_by,
           calls.extra, ${listing}, calls.ai_verdict, calls.ai_reasoning, calls.human_status, calls.human_by, calls.human_at,
           p.id AS pursuit_id, p.owner, p.state AS pursuit_state, p.current_step, s.state AS step_state, p.drive_folder_id,
           p.submitted_at, p.submitted_by, p.confirmation_number, p.result_expected_by, p.result_expected_source,
           p.result, p.result_at, p.debrief, p.next_time, p.created_at AS pursuit_created_at, p.submission_id,
           ${staged ? db`p.review_stage, p.blocker` : db`NULL AS review_stage, NULL AS blocker`}
           , ${(await hasFitScore()) ? db`calls.fit_score, calls.fit_band, calls.fit_why` : db`NULL::int AS fit_score, NULL AS fit_band, NULL AS fit_why`}
           , ${phased ? db`s.phase AS step_phase, s.phase_index AS step_phase_index, s.phase_count AS step_phase_count`
             : db`NULL AS step_phase, NULL AS step_phase_index, NULL AS step_phase_count`}
    FROM calls
    LEFT JOIN pursuits AS p ON p.call_id = calls.id
    LEFT JOIN pursuit_steps AS s
      ON s.id = (SELECT MAX(x.id) FROM pursuit_steps AS x WHERE x.pursuit_id = p.id AND x.step = p.current_step)
    WHERE (calls.human_status IN ('pursue', 'submitted') OR p.id IS NOT NULL)
      ${panelWhere(db, barOnly(f))}`;
  return [...rows];
}

/** The worker's newest heartbeat (PRO-576), or null when it has never run or migration 008 is missing. */
export function workerStatus(): Promise<{ name: string; seen_at: string; state: string } | null> {
  return remember("worker", keepFor(), readWorkerStatus);
}

async function readWorkerStatus(): Promise<{ name: string; seen_at: string; state: string } | null> {
  const db = sql();
  if (!(await hasTable(db, "workers"))) return null;
  // The Writer's worker only: Ask Grok's assistant beats in the same table, under its own name.
  const [row] = await db<{ name: string; seen_at: string; state: string }[]>`
    SELECT name, seen_at, state FROM workers WHERE name = 'worker' ORDER BY seen_at DESC LIMIT 1`;
  return row ?? null;
}

/** What the workspace's live view reads (PRO-927): the draft's steps with their progress, every step waiting for the
 *  worker or being worked in any draft being worked, the usual times, and the worker's state, all read fresh. */
export type LiveWorkspace = {
  now: string;
  steps: LiveStep[];
  queue: QueueItem[];
  typical: Typical;
  worker: { readiness: string; seenAt: string | null };
};

export async function liveWorkspace(callId: string): Promise<LiveWorkspace | null> {
  const db = sql();
  if (!(await hasTable(db, "pursuits"))) return null;
  const [pursuit] = await db<{ id: number }[]>`SELECT id FROM pursuits WHERE call_id = ${callId}`;
  if (!pursuit) return null;
  const progress = await hasColumn(db, "pursuit_steps", "phase");   // migration 024
  // The finished phases ride along too, so What Claude is doing stays current between reloads (layout v2, WV13); the
  // polling itself is PRO-927's, unchanged.
  const columns = progress
    ? db`phase, phase_index, phase_count, phase_at, spent_usd, phases`
    : db`NULL::text AS phase, NULL::int AS phase_index, NULL::int AS phase_count, NULL::text AS phase_at, NULL::real AS spent_usd, NULL::text AS phases`;
  const [steps, queue, finished, worker] = await Promise.all([
    db<LiveStep[]>`SELECT id, step, state, queued_at, started_at, ${columns} FROM pursuit_steps WHERE pursuit_id = ${pursuit.id} ORDER BY id`,
    db<QueueItem[]>`
      SELECT s.id, s.step, s.state, s.started_at FROM pursuit_steps AS s JOIN pursuits AS p ON p.id = s.pursuit_id
      WHERE s.state IN ('queued', 'working') AND p.state = 'working' ORDER BY s.id`,
    db<{ step: string; started_at: string; finished_at: string; phases: string | null }[]>`
      SELECT step, started_at, finished_at, ${progress ? db`phases` : db`NULL::text AS phases`} FROM pursuit_steps
      WHERE state IN ('ready', 'approved') AND started_at IS NOT NULL AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 300`,
    readWorkerStatus(),
  ]);
  const now = new Date();
  return {
    now: now.toISOString(),
    steps: steps.map((s) => ({ ...s, spent_usd: s.spent_usd === null ? null : Number(s.spent_usd), phases: livePhases(s.phases) })),
    queue: [...queue],
    typical: typicalTimes([...finished]),
    worker: { readiness: workerReadiness(worker, now), seenAt: worker?.seen_at ?? null },
  };
}

/** The running steps of these drafts, with the typical times their percent is estimated from (Home's Drafting card,
 *  sitewide v2 HV3; lib/progress.ts stepProgress). */
export async function workingSteps(callIds: string[]): Promise<{ steps: (LiveStep & { call_id: string })[]; typical: Typical }> {
  const db = sql();
  const empty = { steps: [], typical: typicalTimes([]) };
  if (!callIds.length || !(await hasTable(db, "pursuits")) || !(await hasColumn(db, "pursuit_steps", "phase"))) return empty;
  const [steps, finished] = await Promise.all([
    db<(LiveStep & { call_id: string })[]>`
      SELECT s.id, s.step, s.state, s.queued_at, s.started_at, s.phase, s.phase_index, s.phase_count, s.phase_at, s.spent_usd, s.phases, p.call_id
      FROM pursuit_steps AS s JOIN pursuits AS p ON p.id = s.pursuit_id
      WHERE p.call_id IN ${db(callIds)} AND s.state = 'working' AND p.state = 'working'`,
    db<{ step: string; started_at: string; finished_at: string; phases: string | null }[]>`
      SELECT step, started_at, finished_at, phases FROM pursuit_steps
      WHERE state IN ('ready', 'approved') AND started_at IS NOT NULL AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 300`,
  ]);
  return { steps: steps.map((s) => ({ ...s, spent_usd: s.spent_usd === null ? null : Number(s.spent_usd) })), typical: typicalTimes([...finished]) };
}

// ------------------------------------------------------------------ Ask Grok (David, 7 Nov 2026)

/** Whether Ask Grok is set up: migration 016 is applied. */
export async function hasChat(): Promise<boolean> {
  return hasTable(sql(), "chat_messages");
}

/** One person's Ask Grok thread, the newest unless one is named: its questions in order (the last 50) and when the
 *  assistant was last seen. A person reads only what they asked, under any of their names. */
export async function chatThread(names: string[], thread: string | null): Promise<{ thread: string | null; messages: AskMessage[]; seenAt: string | null }> {
  const db = sql();
  if (!names.length || !(await hasChat())) return { thread: null, messages: [], seenAt: null };
  let id = thread;
  if (!id) {
    const [newest] = await db<{ thread_id: string }[]>`
      SELECT thread_id FROM chat_messages WHERE asked_by IN ${db(names)} ORDER BY id DESC LIMIT 1`;
    id = newest?.thread_id ?? null;
  }
  const [messages, seen] = await Promise.all([
    id
      ? db<AskMessage[]>`
          SELECT id, question, state, answer, sources, tools, model, cost_usd, asked_at, answered_at FROM chat_messages
          WHERE thread_id = ${id} AND asked_by IN ${db(names)} ORDER BY id DESC LIMIT 50`
      : Promise.resolve([] as AskMessage[]),
    db<{ seen_at: string }[]>`SELECT seen_at FROM workers WHERE name = 'assistant'`,
  ]);
  return { thread: id, messages: [...messages].reverse().map((m) => ({ ...m, cost_usd: m.cost_usd === null ? null : Number(m.cost_usd) })), seenAt: seen[0]?.seen_at ?? null };
}

/** Whether this person already has a question waiting: one at a time each. */
export async function questionWaiting(names: string[]): Promise<boolean> {
  if (!names.length) return false;
  const db = sql();
  const [row] = await db<{ n: number }[]>`
    SELECT COUNT(*)::int AS n FROM chat_messages WHERE asked_by IN ${db(names)} AND state IN ('queued', 'working')`;
  return (row?.n ?? 0) > 0;
}

/** Whether Start the draft can suggest: migration 017 is applied. */
export async function hasSuggestions(): Promise<boolean> {
  return hasTable(sql(), "draft_suggestions");
}

/** A call's newest suggestion request, whatever its state, and when the assistant was last seen. */
export async function latestSuggestion(callId: string): Promise<{ row: SuggestionRow | null; seenAt: string | null }> {
  const db = sql();
  if (!(await hasSuggestions())) return { row: null, seenAt: null };
  const [[row], seen] = await Promise.all([
    db<SuggestionRow[]>`
      SELECT id, state, suggestion, note, answered_at FROM draft_suggestions WHERE call_id = ${callId} ORDER BY id DESC LIMIT 1`,
    db<{ seen_at: string }[]>`SELECT seen_at FROM workers WHERE name = 'assistant'`,
  ]);
  return { row: row ?? null, seenAt: seen[0]?.seen_at ?? null };
}

export type AddResult = { ok: true; title: string; seenAt: string | null } | { ok: false; there: { id: string; title: string } };

/**
 * A call a person added (PRO-985), written as a portal's adapter writes one: kept, since the person already said it is worth
 * judging, under a completed run of its own whose component ends in _manual, so Health's scans leave it out. Then a job for
 * both judges, which Ask Grok's assistant takes (run.py, judge_added). One that is listed already is found by its id, its
 * title on the same portal, or its link when only one call has it (DSIP's topic search is the link of many).
 */
export async function addCall(id: string, call: Added, by: string): Promise<AddResult> {
  const db = sql();
  const portal = portalOf(call.url, call.title)?.portal ?? call.portal;
  return db.begin(async (tx): Promise<AddResult> => {
    await tx`SELECT pg_advisory_xact_lock(985)`;   // two people adding the same call at once: the second finds the first's
    const [there] = await tx<{ id: string; title: string | null }[]>`
      SELECT id, title FROM calls
      WHERE id = ${id} OR (LOWER(portal) = LOWER(${portal}) AND LOWER(REGEXP_REPLACE(TRIM(title), '\\s+', ' ', 'g')) = LOWER(${call.title}))
      ORDER BY (id = ${id}) DESC LIMIT 1`;
    if (there) return { ok: false, there: { id: there.id, title: there.title ?? there.id } };
    if (call.url) {
      const host = sameLink(call.url).split(/[/?]/)[0];
      const linked = (await tx<{ id: string; title: string | null; url: string }[]>`SELECT id, title, url FROM calls WHERE url ILIKE ${`%${escapeLike(host)}%`}`)
        .filter((row) => sameLink(row.url) === sameLink(call.url));
      if (linked.length === 1) return { ok: false, there: { id: linked[0].id, title: linked[0].title ?? linked[0].id } };
    }
    const now = isoNow();
    const extra = JSON.stringify({ manual_added_by: by, manual_added_at: now, manual_no_deadline: !call.due });
    const [run] = await tx<{ id: number }[]>`
      INSERT INTO runs (component, portal, started_at, finished_at, status, stage_counts, dry_run)
      VALUES ('dashboard_manual', ${portal}, ${now}, ${now}, 'completed', ${JSON.stringify({ added: 1 })}, 0) RETURNING id`;
    await tx`
      INSERT INTO calls (id, portal, title, type, department, naics_code, set_aside, posted_date, due_date, description, url, source_type, extra,
                         first_seen_at, last_seen_at, first_run_id, last_run_id, filter_result, updated_at)
      VALUES (${id}, ${portal}, ${call.title}, ${call.type}, ${call.agency}, '', '', '', ${call.due}, ${call.text}, ${call.url}, 'manual', ${extra},
              ${now}, ${now}, ${run.id}, ${run.id}, 'kept', ${now})`;
    await tx`
      INSERT INTO worker_jobs (kind, pursuit_id, payload, state, requested_by, requested_at, updated_at)
      VALUES ('judge_call', NULL, ${JSON.stringify({ call_id: id })}, 'queued', ${by}, ${now}, ${now})`;
    const [seen] = await tx<{ seen_at: string }[]>`SELECT seen_at FROM workers WHERE name = 'assistant'`;
    return { ok: true, title: call.title, seenAt: seen?.seen_at ?? null };
  }) as Promise<AddResult>;
}

/** Whether a call is in the ledger. */
export async function callExists(callId: string): Promise<boolean> {
  const [row] = await sql()<{ n: number }[]>`SELECT COUNT(*)::int AS n FROM calls WHERE id = ${callId}`;
  return (row?.n ?? 0) > 0;
}

/** A request for a call's suggestion; the one already waiting for that call, if any. */
export async function askSuggestion(callId: string, by: string): Promise<number> {
  const db = sql();
  return db.begin(async (tx) => {
    const [waiting] = await tx<{ id: number }[]>`
      SELECT id FROM draft_suggestions WHERE call_id = ${callId} AND state IN ('queued', 'working') ORDER BY id LIMIT 1`;
    if (waiting) return Number(waiting.id);
    const [row] = await tx<{ id: number }[]>`
      INSERT INTO draft_suggestions (call_id, asked_by, state, asked_at) VALUES (${callId}, ${by}, 'queued', ${isoNow()}) RETURNING id`;
    return Number(row.id);
  });
}

/** A question for run.py --assistant to answer; its id. */
export async function askQuestion(thread: string, by: string, question: string, page: string | null): Promise<number> {
  const [row] = await sql()<{ id: number }[]>`
    INSERT INTO chat_messages (thread_id, asked_by, page, question, state, asked_at)
    VALUES (${thread}, ${by}, ${page}, ${question}, 'queued', ${isoNow()}) RETURNING id`;
  return Number(row.id);
}

/** A call's draft as its badge and the Decide cell show it (DB1 to DB3, Q17). */
export type DraftInfo = {
  call_id: string;
  owner: string;
  pursuit_state: string;
  current_step: string | null;
  step_state: string | null;
  drive_folder_id: string | null;
  submitted_at: string | null;
  submitted_by: string | null;
  result_expected_by: string | null;
};

/** The drafts of these calls, by call id; empty before migration 008. */
export async function draftsFor(callIds: CallIds): Promise<Map<string, DraftInfo>> {
  const found = new Map<string, DraftInfo>();
  const db = sql();
  const ids = idsIn(db, callIds);
  if (!ids || !(await hasTable(db, "pursuits"))) return found;
  const rows = await db<DraftInfo[]>`
    SELECT p.call_id, p.owner, p.state AS pursuit_state, p.current_step, s.state AS step_state, p.drive_folder_id,
           p.submitted_at, p.submitted_by, p.result_expected_by
    FROM pursuits AS p
    LEFT JOIN pursuit_steps AS s
      ON s.id = (SELECT MAX(x.id) FROM pursuit_steps AS x WHERE x.pursuit_id = p.id AND x.step = p.current_step)
    WHERE p.call_id IN ${ids}`;
  for (const row of rows) found.set(row.call_id, row);
  return found;
}

export type StartResult = { ok: true; title: string } | { ok: false; reason: string };

/**
 * Start the draft (P6, PRO-576): the pursuit, its Discovery step queued for the worker, and the first
 * line of its history, in one transaction, as ledger/queries.py's start_pursuit writes them. Refused
 * with the reason (startRefusal) for a second draft, an umbrella or an announcement (PRO-922), a call
 * marked Not relevant or not pursued, a closed call (flagged by its portal, or past its deadline,
 * PRO-923), one whose solicitation the worker cannot read, or before the worker has ever run.
 */
export async function startPursuit(input: {
  callId: string;
  owner: string;
  format: string;
  mode: Mode;
  direction: string;
  collaborators: string[];
  buildsOn?: string[];
}): Promise<StartResult> {
  const db = sql();
  if (!(await hasTable(db, "pursuits"))) return { ok: false, reason: "Drafting needs ledger migration 008." };
  const readiness = workerReadiness(await workerStatus(), new Date());
  const kinds = await hasListing();   // migration 015: an umbrella or an announcement is refused (PRO-922)
  const now = isoNow();
  return db.begin(async (tx): Promise<StartResult> => {
    // days_left as the lists count it: a call past its deadline is closed (PRO-923).
    const [call] = await tx<{ human_status: string | null; extra: string | null; listing: string | null; days_left: number | null; title: string | null }[]>`
      SELECT human_status, extra, ${kinds ? tx`listing` : tx`NULL::text AS listing`}, (${dueDate(tx)} - CURRENT_DATE)::int AS days_left, title
      FROM calls WHERE id = ${input.callId} FOR UPDATE`;
    if (!call) return { ok: false, reason: "That call is no longer in the ledger." };
    const [held] = await tx<{ owner: string; created_at: string }[]>`SELECT owner, created_at FROM pursuits WHERE call_id = ${input.callId}`;
    const refusal = startRefusal(call, held ?? null, readiness);
    if (refusal) return { ok: false, reason: refusal };
    // Past work to build on, from the Proposal Library's index; an id the index does not hold is left out (phase 6b).
    const chosen = input.buildsOn?.length
      ? await tx<{ id: string; name: string }[]>`SELECT id, name FROM drive_items WHERE id IN ${tx(input.buildsOn)} ORDER BY name`
      : [];
    const [pursuit] = await tx<{ id: number }[]>`
      INSERT INTO pursuits (call_id, owner, collaborators, format, mode, direction, builds_on, current_step, state, created_at, updated_at)
      VALUES (${input.callId}, ${input.owner}, ${input.collaborators.length ? JSON.stringify(input.collaborators) : null},
              ${input.format}, ${input.mode}, ${input.direction.trim() || null},
              ${chosen.length ? JSON.stringify(chosen.map((c) => ({ id: c.id, name: c.name }))) : null}, 'discovery', 'working', ${now}, ${now})
      RETURNING id`;
    const [step] = await tx<{ id: number }[]>`
      INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, queued_at, updated_at)
      VALUES (${pursuit.id}, 'discovery', 1, 'queued', ${input.owner}, ${now}, ${now})
      RETURNING id`;
    await tx`
      INSERT INTO pursuit_events (pursuit_id, step_id, at, who, kind, text)
      VALUES (${pursuit.id}, ${step.id}, ${now}, ${input.owner}, 'started', ${`Started the draft: ${input.format}, ${modeLabel(input.mode)}`})`;
    return { ok: true, title: call.title ?? input.callId };
  });
}

// ------------------------------------------------------------------------------- profiles

export type ProfileRow = {
  name: string;
  display_name: string | null;
  initials: string | null;
  opens: string;
  default_filters: string | null;
  time_zone: string | null;
  /** The top bar's theme (migration 019); null follows the default. */
  bar_theme: string | null;
  updated_at: string;
};

/** Every saved profile, by name (PRO-574); empty before migration 008. */
export function allProfiles(): Promise<Map<string, ProfileRow>> {
  return remember("profiles", keepFor(), readAllProfiles);
}

async function readAllProfiles(): Promise<Map<string, ProfileRow>> {
  const db = sql();
  if (!(await hasTable(db, "profiles"))) return new Map();
  const theme = (await hasColumn(db, "profiles", "bar_theme")) ? db`bar_theme` : db`NULL::text AS bar_theme`;
  const rows = await db<ProfileRow[]>`
    SELECT name, display_name, initials, opens, default_filters, time_zone, ${theme}, updated_at FROM profiles`;
  return new Map(rows.map((r) => [r.name, r]));
}

/** Profile settings' Save: one row per person, replaced whole. */
export async function saveProfile(name: string, f: ProfileFields): Promise<void> {
  const now = isoNow();
  const db = sql();
  const filters = f.default_filters ? JSON.stringify(f.default_filters) : null;
  if (await hasColumn(db, "profiles", "bar_theme")) {
    await db`
      INSERT INTO profiles (name, display_name, initials, opens, default_filters, time_zone, bar_theme, updated_at)
      VALUES (${name}, ${f.display_name}, ${f.initials}, ${f.opens}, ${filters}, ${f.time_zone}, ${f.bar_theme}, ${now})
      ON CONFLICT (name) DO UPDATE SET
        display_name = EXCLUDED.display_name, initials = EXCLUDED.initials, opens = EXCLUDED.opens,
        default_filters = EXCLUDED.default_filters, time_zone = EXCLUDED.time_zone, bar_theme = EXCLUDED.bar_theme,
        updated_at = EXCLUDED.updated_at`;
  } else {   // before migration 019 the theme is not kept
    await db`
      INSERT INTO profiles (name, display_name, initials, opens, default_filters, time_zone, updated_at)
      VALUES (${name}, ${f.display_name}, ${f.initials}, ${f.opens}, ${filters}, ${f.time_zone}, ${now})
      ON CONFLICT (name) DO UPDATE SET
        display_name = EXCLUDED.display_name, initials = EXCLUDED.initials, opens = EXCLUDED.opens,
        default_filters = EXCLUDED.default_filters, time_zone = EXCLUDED.time_zone, updated_at = EXCLUDED.updated_at`;
  }
  forget("profiles");
}

/** Profile settings' Reset to defaults: the person's row goes, so every default applies. */
export async function deleteProfile(name: string): Promise<void> {
  await sql()`DELETE FROM profiles WHERE name = ${name}`;
  forget("profiles");
}

/** When each person's picture was set, by name, without the pictures themselves (David, 9 Nov 2026); empty before migration 018. */
export function pictureStamps(): Promise<Map<string, string>> {
  return remember("pictures", keepFor(), async () => {
    const db = sql();
    if (!(await hasTable(db, "profile_pictures"))) return new Map();
    const rows = await db<{ name: string; updated_at: string }[]>`SELECT name, updated_at FROM profile_pictures`;
    return new Map(rows.map((r) => [r.name, r.updated_at]));
  });
}

/** One person's picture, as stored, or null. */
export async function readPicture(name: string): Promise<{ picture: string; content_type: string; updated_at: string } | null> {
  const db = sql();
  if (!(await hasTable(db, "profile_pictures"))) return null;
  const [row] = await db<{ picture: string; content_type: string; updated_at: string }[]>`
    SELECT picture, content_type, updated_at FROM profile_pictures WHERE name = ${name}`;
  return row ?? null;
}

/** Profile settings' picture: the person's one picture, replaced whole. */
export async function savePicture(name: string, picture: string, contentType: string): Promise<void> {
  await sql()`
    INSERT INTO profile_pictures (name, picture, content_type, updated_at)
    VALUES (${name}, ${picture}, ${contentType}, ${isoNow()})
    ON CONFLICT (name) DO UPDATE SET picture = EXCLUDED.picture, content_type = EXCLUDED.content_type, updated_at = EXCLUDED.updated_at`;
  forget("pictures");
}

/** Profile settings' Remove: the initials show again. */
export async function deletePicture(name: string): Promise<void> {
  await sql()`DELETE FROM profile_pictures WHERE name = ${name}`;
  forget("pictures");
}

// ----------------------------------------------------------------- the proposal workspace

/** A pursuit as the workspace shows it (pursuits, migration 008). */
export type PursuitRow = {
  id: number;
  call_id: string;
  owner: string;
  review_stage?: string | null;   // migration 023 (RS1)
  blocker?: string | null;
  collaborators: string | null;
  format: string | null;
  approval_mode: string;
  mode?: string | null;   // migration 025 (PRO-969); read it with draftMode
  direction: string | null;
  builds_on: string | null;
  drive_folder_id: string | null;
  drive_folder_name: string | null;
  current_step: string;
  state: string;
  target_dates: string | null;
  cost_usd: number;
  budget_usd: number;
  submitted_at: string | null;
  submitted_by: string | null;
  confirmation_number: string | null;
  result_expected_by: string | null;
  result_expected_source: string | null;
  result: string | null;
  result_at: string | null;
  result_by: string | null;
  debrief: string | null;
  next_time: string | null;
  created_at: string;
  updated_at: string;
};

export type EventRow = { id: number; step_id: number | null; at: string; who: string; kind: string; text: string };

export type ChecklistRow = {
  id: number;
  part: string;
  position: number;
  text: string;
  source: string | null;
  owner: string | null;
  due_date: string | null;
  origin: string;
  done: number;
  done_by: string | null;
  done_at: string | null;
};

export type WorkspaceCall = {
  id: string;
  portal: string;
  title: string | null;
  url: string | null;
  type: string | null;
  department: string | null;
  due_date: string | null;
  days_left: number | null;
  human_status: string | null;
  extra?: string | null;   // the portal's details as the scan saved them: Discovery lists the attachments it names (PRO-957)
};

export type Workspace = {
  call: WorkspaceCall;
  pursuit: PursuitRow | null;
  steps: StepRow[];
  events: EventRow[];
  checklist: ChecklistRow[];
  changes: ChangeRow[];
  scan: ScanRow | null;
  job: ScanJob | null;
  folder: FolderFile[];   // the call's files in the draft's 00_solicitation, as the idle worker last saw them (PRO-959)
  edits: EditsRow[];      // what people changed in its drafts' Word files, as the worker read them (PRO-983)
};

/** The changes a check read from a draft's Word file (slop_scans.result_json.edits). */
export type EditsRow = { id: number; scanned_at: string; edits: unknown };

/**
 * A call, its pursuit, every attempt at every step, the history newest first, the checklist (PW1), the reviewers'
 * changes (PW12), the newest AI slop check of its drafts (PW20) and the newest Check again (PW22).
 */
export async function workspace(callId: string): Promise<Workspace | null> {
  const db = sql();
  const [call] = await db<WorkspaceCall[]>`
    SELECT id, portal, title, url, type, department, due_date, (${dueDate(db)} - CURRENT_DATE)::int AS days_left, human_status,
           extra
    FROM calls WHERE id = ${callId}`;
  if (!call) return null;
  const empty: Workspace = { call, pursuit: null, steps: [], events: [], checklist: [], changes: [], scan: null, job: null, folder: [], edits: [] };
  if (!(await hasTable(db, "pursuits"))) return empty;
  const [pursuit] = await db<PursuitRow[]>`SELECT * FROM pursuits WHERE call_id = ${callId}`;
  if (!pursuit) return empty;
  const indexed = Boolean(pursuit.drive_folder_name) && (await hasTable(db, "drive_items"));
  const [steps, events, checklist, changes, scans, jobs, folder, edits] = await Promise.all([
    db<StepRow[]>`SELECT * FROM pursuit_steps WHERE pursuit_id = ${pursuit.id} ORDER BY id`,
    db<EventRow[]>`SELECT id, step_id, at, who, kind, text FROM pursuit_events WHERE pursuit_id = ${pursuit.id} ORDER BY id DESC`,
    db<ChecklistRow[]>`SELECT * FROM checklist_items WHERE pursuit_id = ${pursuit.id} ORDER BY position, id`,
    db<ChangeRow[]>`
      SELECT c.* FROM step_changes c JOIN pursuit_steps s ON s.id = c.step_id
      WHERE s.pursuit_id = ${pursuit.id} ORDER BY c.id`,
    db<ScanRow[]>`SELECT * FROM slop_scans WHERE pursuit_id = ${pursuit.id} ORDER BY id DESC LIMIT 1`,
    db<ScanJob[]>`
      SELECT id, state, requested_by, requested_at, started_at, finished_at, result FROM worker_jobs
      WHERE pursuit_id = ${pursuit.id} AND kind = 'slop_scan' ORDER BY id DESC LIMIT 1`,
    indexed ? db<FolderFile[]>`
      SELECT id, name, web_link, modified_at, indexed_at FROM drive_items
      WHERE starts_with(path, ${`${pursuit.drive_folder_name}/00_solicitation/`}) ORDER BY name` : [],
    db<EditsRow[]>`
      SELECT id, scanned_at, result_json::jsonb -> 'edits' AS edits FROM slop_scans
      WHERE pursuit_id = ${pursuit.id} AND result_json LIKE ${'%"edits":%'} ORDER BY id DESC`,
  ]);
  return {
    call, pursuit, steps: [...steps], events: [...events], checklist: [...checklist], changes: [...changes],
    scan: scans[0] ?? null, job: jobs[0] ?? null, folder: [...folder], edits: [...edits],
  };
}

export type WorkspaceResult = { ok: true; notice: string } | { ok: false; reason: string };

/** A step's name in history: its label, with the attempt after the first (as ledger/queries.py writes it). */
function stepName(r: { step: string; attempt: number }): string {
  const label = stepInfo(r.step)?.label ?? r.step;
  return r.attempt > 1 ? `${label} (attempt ${r.attempt})` : label;
}

/** What a step is now, for the sentence that says a page left open saved nothing. */
const NOW_WORDS: Record<string, string> = {
  queued: "queued for the worker", working: "being worked", ready: "waiting for a decision", approved: "done",
  changes_asked: "being redone", failed: "failed", blocked: "past the budget cap", stopped: "stopped", skipped: "skipped",
};

function staleReason(r: StepRow): string {
  return `This step changed since the page loaded: it is ${NOW_WORDS[r.state] ?? r.state} now. Nothing saved; reload to see it.`;
}

/** The next attempt at a step, queued for the worker, and the pursuit's current step (ledger/queries.py `_queue_step`). */
async function queueStep(tx: Tx, pursuitId: number, step: string, by: string, note: string | null, now: string): Promise<number> {
  const [last] = await tx<{ n: number | null }[]>`
    SELECT MAX(attempt) AS n FROM pursuit_steps WHERE pursuit_id = ${pursuitId} AND step = ${step}`;
  const [row] = await tx<{ id: number }[]>`
    INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, request_note, queued_at, updated_at)
    VALUES (${pursuitId}, ${step}, ${Number(last?.n ?? 0) + 1}, 'queued', ${by}, ${note}, ${now}, ${now})
    RETURNING id`;
  await tx`UPDATE pursuits SET current_step = ${step}, updated_at = ${now} WHERE id = ${pursuitId}`;
  return row.id;
}

async function addEvent(tx: Tx, pursuitId: number, who: string, kind: string, text: string, stepId: number | null, now: string) {
  await tx`
    INSERT INTO pursuit_events (pursuit_id, step_id, at, who, kind, text)
    VALUES (${pursuitId}, ${stepId}, ${now}, ${who}, ${kind}, ${text})`;
}

function withNote(text: string, note: string): string {
  return note.trim() ? `${text}: ${note.trim()}` : text;
}

/**
 * Approve and continue (PW4), or Go and Go with conditions at the gate (PW10): ready -> approved, and the
 * next step queued for the worker. Each condition joins the checklist as an item the owner owns. Guarded by
 * the step's state and the updated_at the page showed, and the pursuit still being worked.
 */
export async function approveStep(input: {
  stepId: number;
  by: string;
  expected: string;
  decision?: string;
  note?: string;
  conditions?: string[];
  direction?: string;
}): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [r] = await tx<StepRow[]>`SELECT * FROM pursuit_steps WHERE id = ${input.stepId} FOR UPDATE`;
    if (!r) return { ok: false, reason: "That step is no longer in the ledger." };
    const at = STEPS.findIndex((s) => s.name === r.step);
    const following = STEPS[at + 1]?.name;
    if (!following || r.step === "submit") return { ok: false, reason: "Submit is recorded with Mark submitted." };
    const chosen = r.step === "go_no_go" ? (input.decision === "go_with_conditions" ? "go_with_conditions" : "go") : "approved";
    const conditions = (input.conditions ?? []).map((c) => c.trim()).filter(Boolean);
    if (chosen === "go_with_conditions" && conditions.length === 0) {
      return { ok: false, reason: "Go with conditions needs at least one condition, one per line." };
    }
    let decided = "";
    if (r.step === "reviews") {
      const counts = changeCounts(await tx<{ state: string }[]>`SELECT state FROM step_changes WHERE step_id = ${r.id} FOR UPDATE`);
      const open = openChangesReason(counts.proposed);
      if (open) return { ok: false, reason: open };
      decided = decidedLine(counts);
    }
    if (r.step === "final") {
      // Final checks is approved once the newest scan of the final version says Ready (PW13, PW21).
      const [scan] = await tx<ScanRow[]>`SELECT * FROM slop_scans WHERE pursuit_id = ${r.pursuit_id} ORDER BY id DESC LIMIT 1`;
      const notReady = finalGate(scan ?? null);
      if (notReady) return { ok: false, reason: notReady };
    }
    const now = isoNow();
    const note = (input.note ?? "").trim();
    const done = await tx`
      UPDATE pursuit_steps SET state = 'approved', decision = ${chosen}, decided_by = ${input.by}, decided_at = ${now},
             decision_note = ${note || (conditions.length ? conditions.join("\n") : null)}, updated_at = ${now}
      WHERE id = ${input.stepId} AND state = 'ready' AND updated_at = ${input.expected}
        AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
      RETURNING id`;
    if (done.length !== 1) return { ok: false, reason: staleReason(r) };
    const direction = (input.direction ?? "").trim().slice(0, 2000);
    if (direction && r.step === "alignment") {
      // Alignment carries the direction forward (PW8): the owner's, the Writer's angle, or a new one.
      const [current] = await tx<{ direction: string | null }[]>`SELECT direction FROM pursuits WHERE id = ${r.pursuit_id}`;
      if ((current?.direction ?? "").trim() !== direction) {
        await tx`UPDATE pursuits SET direction = ${direction}, updated_at = ${now} WHERE id = ${r.pursuit_id}`;
        await addEvent(tx, r.pursuit_id, input.by, "direction", `Direction: ${direction}`, r.id, now);
      }
    }
    await queueStep(tx, r.pursuit_id, following, input.by, null, now);
    if (chosen === "go_with_conditions") {
      const [last] = await tx<{ n: number | null }[]>`SELECT MAX(position) AS n FROM checklist_items WHERE pursuit_id = ${r.pursuit_id}`;
      let position = Number(last?.n ?? -1) + 1;
      for (const condition of conditions) {
        await tx`
          INSERT INTO checklist_items (pursuit_id, part, position, text, source, owner, due_date, origin, done, created_at, updated_at)
          VALUES (${r.pursuit_id}, 'inputs', ${position++}, ${condition}, 'Go with conditions', ${input.by}, NULL, 'condition', 0, ${now}, ${now})`;
      }
    }
    const text = chosen === "approved" ? withNote(`${stepName(r)} approved${decided ? `: ${decided}` : ""}`, note)
      : chosen === "go" ? withNote("Go", note) : `Go with conditions: ${conditions.join("; ")}`;
    await addEvent(tx, r.pursuit_id, input.by, chosen, text, r.id, now);
    const next = stepInfo(following)?.label ?? following;
    if (decided) return { ok: true, notice: `Approved with ${decided}. ${next} is queued for the worker.` };
    return { ok: true, notice: chosen === "approved" ? `Approved. ${next} is queued for the worker.`
      : `${chosen === "go" ? "Go" : "Go with conditions"} recorded. ${next} is queued for the worker.` };
  });
}

/** Ask for changes (PW4): ready -> changes_asked, and the step queued again with the note for the worker. */
export async function askChanges(input: { stepId: number; by: string; expected: string; note: string }): Promise<WorkspaceResult> {
  const note = input.note.trim();
  if (!note) return { ok: false, reason: "Say what to change: the note goes to Claude with the step." };
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [r] = await tx<StepRow[]>`SELECT * FROM pursuit_steps WHERE id = ${input.stepId} FOR UPDATE`;
    if (!r) return { ok: false, reason: "That step is no longer in the ledger." };
    const now = isoNow();
    const done = await tx`
      UPDATE pursuit_steps SET state = 'changes_asked', decision = 'changes_asked', decided_by = ${input.by}, decided_at = ${now},
             decision_note = ${note}, updated_at = ${now}
      WHERE id = ${input.stepId} AND state = 'ready' AND updated_at = ${input.expected}
        AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
      RETURNING id`;
    if (done.length !== 1) return { ok: false, reason: staleReason(r) };
    await queueStep(tx, r.pursuit_id, r.step, input.by, note, now);
    await addEvent(tx, r.pursuit_id, input.by, "changes_asked", `Asked for changes to ${stepName(r)}: ${note}`, r.id, now);
    return { ok: true, notice: `Asked for changes. ${stepInfo(r.step)?.label ?? r.step} is queued again for the worker.` };
  });
}

/**
 * Send a draft back to a step it has passed (PRO-976), as ledger/queries.py's send_back writes it: the attempt that waits
 * is closed as sent back, the step is queued again with the note, and the review stage returns to the last gate before
 * it. Guarded by the attempt the page showed waiting; refused while the worker has a step.
 */
export async function sendBack(input: { pursuitId: number; step: string; by: string; note: string; waitingId: number }): Promise<WorkspaceResult> {
  const note = input.note.trim();
  const to = stepInfo(input.step);
  if (!to || to.name === "submit") return { ok: false, reason: "Choose the step the draft goes back to." };
  if (!note) return { ok: false, reason: "Say why it goes back: the note goes to the Writer with the step." };
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    if (!isAhead(pursuit.current_step, to.name)) return { ok: false, reason: `The draft has not passed ${to.label}.` };
    const [passed] = await tx<{ id: number }[]>`
      SELECT id FROM pursuit_steps WHERE pursuit_id = ${pursuit.id} AND step = ${to.name} AND state = 'approved' LIMIT 1`;
    if (!passed) return { ok: false, reason: `The draft has not passed ${to.label}.` };
    const [waiting] = await tx<StepRow[]>`
      SELECT * FROM pursuit_steps WHERE pursuit_id = ${pursuit.id} AND step = ${pursuit.current_step} ORDER BY id DESC LIMIT 1 FOR UPDATE`;
    if (!waiting || waiting.id !== input.waitingId) return { ok: false, reason: "The draft has moved since the page loaded. Nothing saved; reload to see it." };
    const closed = await tx`
      UPDATE pursuit_steps SET state = CASE WHEN state = 'ready' THEN 'changes_asked' ELSE state END, decision = 'sent_back',
             decided_by = ${input.by}, decided_at = ${now}, decision_note = ${note}, updated_at = ${now}
      WHERE id = ${waiting.id} AND state IN ('ready', 'failed', 'blocked') AND decision IS NULL
      RETURNING id`;
    if (closed.length !== 1) return { ok: false, reason: staleReason(waiting) };
    const redo = await queueStep(tx, pursuit.id, to.name, input.by, note, now);
    await addEvent(tx, pursuit.id, input.by, "sent_back", `Sent back to ${to.label}: ${note}`, redo, now);
    const stage = stageBefore(to.name, STEPS.map((s) => s.name));
    const was = pursuit.review_stage ?? null;
    if (isStage(was) && (stage === null || REVIEW_STAGES.indexOf(was) > REVIEW_STAGES.indexOf(stage))) {
      await tx`UPDATE pursuits SET review_stage = ${stage}, updated_at = ${now} WHERE id = ${pursuit.id}`;
      await addEvent(tx, pursuit.id, input.by, "stage", stage ? `Review stage: ${stageLabel(stage)}` : "Review stage cleared", null, now);
    }
    return { ok: true, notice: `Sent back to ${to.label}. It is queued for the worker.` };
  });
}

async function retryIn(tx: Tx, r: StepRow, by: string, now: string): Promise<boolean> {
  const done = await tx`
    UPDATE pursuit_steps SET decision = 'retried', decided_by = ${by}, decided_at = ${now}, updated_at = ${now}
    WHERE id = ${r.id} AND state IN ('failed', 'blocked') AND decision IS NULL
      AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
    RETURNING id`;
  if (done.length !== 1) return false;
  const redo = await queueStep(tx, r.pursuit_id, r.step, by, r.request_note, now);   // a redo keeps its note (PRO-969)
  await addEvent(tx, r.pursuit_id, by, "retried", `Retried ${stepInfo(r.step)?.label ?? r.step}`, redo, now);
  return true;
}

/** Retry a failed or blocked attempt as a new one (PW15, PW19); the old attempt keeps its error. */
export async function retryStep(input: { stepId: number; by: string }): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [r] = await tx<StepRow[]>`SELECT * FROM pursuit_steps WHERE id = ${input.stepId} FOR UPDATE`;
    if (!r) return { ok: false, reason: "That step is no longer in the ledger." };
    if (!(await retryIn(tx, r, input.by, isoNow()))) return { ok: false, reason: staleReason(r) };
    return { ok: true, notice: `${stepInfo(r.step)?.label ?? r.step} is queued again for the worker.` };
  });
}

/**
 * Stop here, no-go (PW4, steps 1 to 4) or No-go at the gate (PW10): the step stops with the reason and the
 * pursuit becomes no_go. The caller then records the call as Not relevant (P7).
 */
export async function noGoStep(input: { stepId: number; by: string; expected: string; note: string }): Promise<WorkspaceResult> {
  const note = input.note.trim();
  if (!note) return { ok: false, reason: "No-go needs the reason, and what would change the answer." };
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [r] = await tx<StepRow[]>`SELECT * FROM pursuit_steps WHERE id = ${input.stepId} FOR UPDATE`;
    if (!r) return { ok: false, reason: "That step is no longer in the ledger." };
    if (![...NO_GO_STEPS, "go_no_go"].includes(r.step)) return { ok: false, reason: "No-go is offered on steps 1 to 4 and the gate." };
    const now = isoNow();
    const done = await tx`
      UPDATE pursuit_steps SET state = 'stopped', decision = 'no_go', decided_by = ${input.by}, decided_at = ${now},
             decision_note = ${note}, updated_at = ${now}
      WHERE id = ${input.stepId} AND state = 'ready' AND updated_at = ${input.expected}
        AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
      RETURNING id`;
    if (done.length !== 1) return { ok: false, reason: staleReason(r) };
    await tx`UPDATE pursuits SET state = 'no_go', updated_at = ${now} WHERE id = ${r.pursuit_id} AND state = 'working'`;
    await addEvent(tx, r.pursuit_id, input.by, "no_go", `No-go at ${stepName(r)}: ${note}`, r.id, now);
    return { ok: true, notice: "No-go recorded." };
  });
}

/** Raise the cap (PW19): a higher budget, and the step that reached it queued again. */
export async function raiseCap(input: { pursuitId: number; by: string; budget: number }): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const now = isoNow();
    const raised = await tx<{ current_step: string }[]>`
      UPDATE pursuits SET budget_usd = ${input.budget}, updated_at = ${now}
      WHERE id = ${input.pursuitId} AND state = 'working' AND budget_usd < ${input.budget}
      RETURNING current_step`;
    if (raised.length !== 1) return { ok: false, reason: "The cap is already that high, or the draft is no longer being worked." };
    await addEvent(tx, input.pursuitId, input.by, "budget", `Raised the cap to $${input.budget.toFixed(2)}`, null, now);
    const [blocked] = await tx<StepRow[]>`
      SELECT * FROM pursuit_steps WHERE pursuit_id = ${input.pursuitId} AND state = 'blocked' AND decision IS NULL
      ORDER BY id DESC LIMIT 1`;
    const again = blocked ? await retryIn(tx, blocked, input.by, now) : false;
    return { ok: true, notice: `The cap is $${input.budget.toFixed(2)}.${again ? " The step is queued again for the worker." : ""}` };
  });
}

/** Add material (PW4, PW24): a note or a link for Claude, kept in the history; the worker reads it. */
export async function addMaterial(input: { pursuitId: number; who: string; text: string; stepId: number | null }): Promise<WorkspaceResult> {
  const text = input.text.trim();
  if (!text) return { ok: false, reason: "Add the material first: a note, or a link to a page or file." };
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [pursuit] = await tx<{ state: string }[]>`SELECT state FROM pursuits WHERE id = ${input.pursuitId}`;
    if (pursuit?.state !== "working") return { ok: false, reason: "This draft is no longer being worked." };
    await addEvent(tx, input.pursuitId, input.who, "material", text, input.stepId, isoNow());
    return { ok: true, notice: "Material added. It is listed under the steps, and the Writer reads it from the next step on." };
  });
}

/**
 * Take a note or link off the material the worker reads (PRO-971), as ledger/queries.py's remove_material writes it: its
 * line stays in the history under another kind, and another says who removed it.
 */
export async function removeMaterial(input: { pursuitId: number; eventId: number; by: string }): Promise<WorkspaceResult> {
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    const [note] = await tx<EventRow[]>`
      SELECT id, step_id, at, who, kind, text FROM pursuit_events
      WHERE id = ${input.eventId} AND pursuit_id = ${pursuit.id} AND kind = 'material' FOR UPDATE`;
    if (!note) return { ok: false, reason: "That note was removed already." };
    if (!mayRemove(note, input.by, pursuit.owner)) return { ok: false, reason: `Only ${note.who}, who added it, and the owner can remove that note.` };
    await tx`UPDATE pursuit_events SET kind = 'material_off' WHERE id = ${note.id}`;
    await addEvent(tx, pursuit.id, input.by, "material_removed", `Removed added material: ${note.text}`, note.step_id, now);
    return { ok: true, notice: "Removed. The Writer no longer reads it, and the history keeps it." };
  });
}

/** Tick or untick a checklist item (PW9, PW24), guarded on the state the person saw. */
export async function tickChecklist(input: { itemId: number; by: string; done: boolean; expectedDone: boolean }): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const now = isoNow();
    const [item] = await tx<{ pursuit_id: number; text: string }[]>`
      UPDATE checklist_items SET done = ${input.done ? 1 : 0}, done_by = ${input.done ? input.by : null},
             done_at = ${input.done ? now : null}, updated_at = ${now}
      WHERE id = ${input.itemId} AND done = ${input.expectedDone ? 1 : 0}
        AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
      RETURNING pursuit_id, text`;
    if (!item) return { ok: false, reason: "That item changed since the page loaded. Nothing saved; reload to see it." };
    await addEvent(tx, item.pursuit_id, input.by, "checklist", `${input.done ? "Ticked" : "Unticked"}: ${item.text}`, null, now);
    return { ok: true, notice: `${input.done ? "Ticked" : "Unticked"}: ${item.text}` };
  });
}

/** A pursuit's own edits (PW8, PW11, PW24), each only while it is worked; the direction and the past work only until the Outline is approved. */
async function editPursuit(
  pursuitId: number,
  apply: (tx: Tx, pursuit: PursuitRow, now: string) => Promise<WorkspaceResult>,
  lockedToo = false,
): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [pursuit] = await tx<PursuitRow[]>`SELECT * FROM pursuits WHERE id = ${pursuitId} FOR UPDATE`;
    if (pursuit?.state !== "working") return { ok: false, reason: "This draft is no longer being worked." };
    if (lockedToo) {
      const [approved] = await tx`SELECT 1 FROM pursuit_steps WHERE pursuit_id = ${pursuitId} AND step = 'outline' AND state = 'approved'`;
      if (approved) return { ok: false, reason: "The Outline is approved, so the direction and the past work are locked." };
    }
    return apply(tx, pursuit, isoNow());
  });
}

/** The direction that carries forward (PW8, PW11): set at Alignment, changeable until the Outline is approved. */
export async function setDirection(input: { pursuitId: number; by: string; direction: string }): Promise<WorkspaceResult> {
  const direction = input.direction.trim().slice(0, 2000);
  if (!direction) return { ok: false, reason: "Write the direction first." };
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    if ((pursuit.direction ?? "").trim() === direction) return { ok: true, notice: "The direction is unchanged." };
    await tx`UPDATE pursuits SET direction = ${direction}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "direction", `Direction: ${direction}`, null, now);
    return { ok: true, notice: "Direction saved. It carries forward to the Outline and the draft." };
  }, true);
}

/**
 * How far the draft runs before it stops for its owner (PRO-969), changed at any step, as ledger/queries.py's set_mode
 * writes it. The worker reads the mode before it takes a step, so it goes on by itself from a step already waiting that
 * the new mode does not stop at; the notice says so.
 */
export async function setMode(input: { pursuitId: number; by: string; mode: Mode }): Promise<WorkspaceResult> {
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    const current = draftMode(pursuit);
    const label = modeLabel(input.mode);
    if (current === input.mode) return { ok: true, notice: `This draft is in ${label} already.` };
    await tx`UPDATE pursuits SET mode = ${input.mode}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "mode", `Mode: ${label}, was ${modeLabel(current)}`, null, now);
    const [waiting] = await tx<StepRow[]>`
      SELECT * FROM pursuit_steps WHERE pursuit_id = ${pursuit.id} AND step = ${pursuit.current_step} AND state = 'ready' ORDER BY id DESC LIMIT 1`;
    if (waiting && !needsOwner(waiting, input.mode)) {
      return { ok: true, notice: `${label}. The worker approves ${stepInfo(waiting.step)?.label ?? waiting.step} and goes on, within about 20 seconds.` };
    }
    return { ok: true, notice: `${label}. ${modeStops(input.mode)}.` };
  });
}

/**
 * Move a draft's review stage one gate on (RS1, RS2, PRO-895), from the stage the page showed (`expected`, null before
 * the first gate). A page that is out of date moves nothing. Each move adds a history line, as ledger/queries.py's
 * set_review_stage does.
 */
export async function setReviewStage(input: { pursuitId: number; by: string; expected: string | null; stage: string }): Promise<WorkspaceResult> {
  if (!isStage(input.stage)) return { ok: false, reason: "Choose a stage first." };
  if (nextStage(input.expected) !== input.stage) return { ok: false, reason: "A draft moves one stage at a time." };
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    const current = pursuit.review_stage ?? null;
    if (current !== input.expected) {
      return { ok: false, reason: `The stage changed meanwhile: it is now ${stageLabel(current)}. Nothing was saved.` };
    }
    await tx`UPDATE pursuits SET review_stage = ${input.stage}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "stage", `Review stage: ${stageLabel(input.stage)}`, null, now);
    return { ok: true, notice: `${stageLabel(input.stage)}: the draft moved on.` };
  });
}

/** Set or clear a draft's next blocker (RS1): free text up to BLOCKER_MAX characters, blank clears it. */
export async function setBlocker(input: { pursuitId: number; by: string; text: string }): Promise<WorkspaceResult> {
  const blocker = input.text.trim() || null;
  if (blocker && blocker.length > BLOCKER_MAX) return { ok: false, reason: `A blocker is at most ${BLOCKER_MAX} characters.` };
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    if ((pursuit.blocker ?? null) === blocker) return { ok: true, notice: "The blocker is unchanged." };
    await tx`UPDATE pursuits SET blocker = ${blocker}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "blocker", blocker ? `Next blocker: ${blocker}` : "Next blocker cleared", null, now);
    return { ok: true, notice: blocker ? `Next blocker saved: ${blocker}` : "Next blocker cleared." };
  });
}

/**
 * Stop a draft (RS2): the pursuit closes and counts as started, not finished. Steps waiting for the worker or the owner
 * stop at once; a working step is left to the worker, which stops at its next phase boundary, as ledger/queries.py's
 * close_pursuit does.
 */
export async function closePursuit(input: { pursuitId: number; by: string }): Promise<WorkspaceResult> {
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    await tx`UPDATE pursuits SET state = 'closed', updated_at = ${now} WHERE id = ${pursuit.id} AND state = 'working'`;
    await tx`UPDATE pursuit_steps SET state = 'stopped', updated_at = ${now}
             WHERE pursuit_id = ${pursuit.id} AND state IN ('queued', 'ready', 'blocked')`;
    await addEvent(tx, pursuit.id, input.by, "closed", "Closed", null, now);
    return { ok: true, notice: "Stopped. It counts as started, not finished." };
  });
}

/** Past work to build on (PW11, PW24): added by name or link, or removed, until the Outline is approved. */
export async function changeBuildsOn(input: { pursuitId: number; by: string; add?: string; addId?: string; remove?: string }): Promise<WorkspaceResult> {
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    const items = parseJson<{ id?: string | null; name: string }[]>(pursuit.builds_on, []).filter((item) => item && item.name);
    let add = (input.add ?? "").trim().slice(0, 300);
    let addId: string | null = null;
    if (input.addId) {
      // Chosen from the Proposal Library's index (phase 6b).
      const [found] = await tx<{ id: string; name: string }[]>`SELECT id, name FROM drive_items WHERE id = ${input.addId}`;
      if (!found) return { ok: false, reason: "That item is no longer in the Proposal Library's index. Refresh the list." };
      [add, addId] = [found.name, found.id];
    }
    let text: string;
    if (add) {
      if (items.some((item) => item.name === add || (addId && item.id === addId))) return { ok: false, reason: "That past work is listed already." };
      items.push({ id: addId, name: add });
      text = `Added past work: ${add}`;
    } else {
      const at = items.findIndex((item) => item.name === input.remove);
      if (at < 0) return { ok: false, reason: "That past work is no longer listed." };
      text = `Removed past work: ${items[at].name}`;
      items.splice(at, 1);
    }
    await tx`UPDATE pursuits SET builds_on = ${items.length ? JSON.stringify(items) : null}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "builds_on", text, null, now);
    return { ok: true, notice: text };
  }, true);
}

/** Who works with the owner (PW24): only the owner changes the list. */
export async function setCollaborators(input: { pursuitId: number; by: string; names: string[] }): Promise<WorkspaceResult> {
  return editPursuit(input.pursuitId, async (tx, pursuit, now) => {
    const names = [...new Set(input.names)].filter((name) => name !== pursuit.owner);
    await tx`UPDATE pursuits SET collaborators = ${names.length ? JSON.stringify(names) : null}, updated_at = ${now} WHERE id = ${pursuit.id}`;
    const text = names.length ? `Working with: ${names.join(", ")}` : "Working alone";
    await addEvent(tx, pursuit.id, input.by, "collaborators", text, null, now);
    return { ok: true, notice: text };
  });
}

// ----------------------------------------------------------------- Reviews and the AI slop check (phase 8b)

const DECISIONS = ["accepted", "rejected", "edited"] as const;
export type ChangeDecision = (typeof DECISIONS)[number];

export function isChangeDecision(value: string): value is ChangeDecision {
  return (DECISIONS as readonly string[]).includes(value);
}

function reviewerName(code: string): string {
  return REVIEWERS.find((r) => r.code === code)?.name ?? code;
}

const CHANGE_STALE = "That change was decided already, or the reviews have moved on. Nothing saved; reload to see it.";

/**
 * Accept, reject or edit one reviewer's change (PW12), guarded on it still being proposed, its Reviews attempt
 * still ready and the pursuit still worked. Final checks puts the accepted and edited changes into the next numbered draft.
 */
export async function decideChange(input: {
  pursuitId: number;
  changeId: number;
  by: string;
  decision: ChangeDecision;
  editedText?: string;
}): Promise<WorkspaceResult> {
  const edited = (input.editedText ?? "").trim();
  if (input.decision === "edited" && !edited) return { ok: false, reason: "Write your version of the change first, or accept it as it is." };
  const now = isoNow();
  const [row] = await sql()<{ section: string | null }[]>`
    UPDATE step_changes SET state = ${input.decision}, edited_text = ${input.decision === "edited" ? edited : null},
           decided_by = ${input.by}, decided_at = ${now}
    WHERE id = ${input.changeId} AND state = 'proposed'
      AND step_id IN (SELECT s.id FROM pursuit_steps s JOIN pursuits p ON p.id = s.pursuit_id
                      WHERE s.pursuit_id = ${input.pursuitId} AND s.step = 'reviews' AND s.state = 'ready' AND p.state = 'working')
    RETURNING section`;
  if (!row) return { ok: false, reason: CHANGE_STALE };
  const where = row.section ? ` to ${row.section}` : "";
  return { ok: true, notice: `${input.decision === "accepted" ? "Accepted" : input.decision === "rejected" ? "Rejected" : "Edited"} the change${where}.` };
}

/** Undo a decision while Reviews is still ready (PW12): the change is proposed again. Guarded on the decision shown. */
export async function undoChange(input: { pursuitId: number; changeId: number; expected: string }): Promise<WorkspaceResult> {
  if (!isChangeDecision(input.expected)) return { ok: false, reason: CHANGE_STALE };
  const [row] = await sql()<{ section: string | null }[]>`
    UPDATE step_changes SET state = 'proposed', edited_text = NULL, decided_by = NULL, decided_at = NULL
    WHERE id = ${input.changeId} AND state = ${input.expected}
      AND step_id IN (SELECT s.id FROM pursuit_steps s JOIN pursuits p ON p.id = s.pursuit_id
                      WHERE s.pursuit_id = ${input.pursuitId} AND s.step = 'reviews' AND s.state = 'ready' AND p.state = 'working')
    RETURNING section`;
  if (!row) return { ok: false, reason: CHANGE_STALE };
  return { ok: true, notice: `The change${row.section ? ` to ${row.section}` : ""} is back to decide.` };
}

/** Accept all of one reviewer's changes still to decide (PW12). */
export async function acceptAllChanges(input: { pursuitId: number; stepId: number; reviewer: string; by: string }): Promise<WorkspaceResult> {
  const now = isoNow();
  const rows = await sql()`
    UPDATE step_changes SET state = 'accepted', decided_by = ${input.by}, decided_at = ${now}
    WHERE step_id = ${input.stepId} AND reviewer = ${input.reviewer} AND state = 'proposed'
      AND step_id IN (SELECT s.id FROM pursuit_steps s JOIN pursuits p ON p.id = s.pursuit_id
                      WHERE s.pursuit_id = ${input.pursuitId} AND s.step = 'reviews' AND s.state = 'ready' AND p.state = 'working')
    RETURNING id`;
  const who = reviewerName(input.reviewer);
  if (!rows.length) return { ok: false, reason: `${who}: nothing is left to decide. Reload to see the changes.` };
  return { ok: true, notice: `${who}: accepted ${rows.length} ${rows.length === 1 ? "change" : "changes"}.` };
}

/**
 * Check again (PW22): a scan of the newest draft, queued for the worker, which runs it when no step is waiting.
 * One at a time per pursuit; the page keeps the last result until the new one is saved.
 */
export async function checkAgain(input: { pursuitId: number; by: string }): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [pursuit] = await tx<{ state: string }[]>`SELECT state FROM pursuits WHERE id = ${input.pursuitId} FOR UPDATE`;
    if (pursuit?.state !== "working") return { ok: false, reason: "This draft is no longer being worked." };
    const [waiting] = await tx`
      SELECT 1 FROM worker_jobs WHERE pursuit_id = ${input.pursuitId} AND kind = 'slop_scan' AND state IN ('queued', 'working')`;
    if (waiting) return { ok: false, reason: "Check again is already waiting for the worker." };
    const now = isoNow();
    await tx`
      INSERT INTO worker_jobs (kind, pursuit_id, payload, state, requested_by, requested_at, updated_at)
      VALUES ('slop_scan', ${input.pursuitId}, NULL, 'queued', ${input.by}, ${now}, ${now})`;
    await addEvent(tx, input.pursuitId, input.by, "check_again", "Asked for the AI slop check again", null, now);
    return { ok: true, notice: "Check again is queued. The worker scans the newest draft when no step is waiting." };
  });
}

// ----------------------------------------------------------------- the Submit gate and after (phase 9b)

/**
 * Mark submitted (PW14, P7): the Submit gate's step is done and the pursuit waits in Submitted and waiting, with
 * who submitted it and when, the confirmation number and the result expected by date. A form left open while the
 * call's decision changed writes nothing and says what the call is now (C8). The caller then records the call's
 * decision as Submitted.
 */
export async function markSubmitted(input: {
  stepId: number;
  by: string;
  expected: string;
  expectedCall: string | null;
  confirmation: string;
  submittedAt: string;
  resultBy: string;
  resultSource: string;
}): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [r] = await tx<StepRow[]>`SELECT * FROM pursuit_steps WHERE id = ${input.stepId} FOR UPDATE`;
    if (!r || r.step !== "submit") return { ok: false, reason: "Mark submitted is on the Submit gate." };
    const [call] = await tx<{ human_status: string | null; human_by: string | null }[]>`
      SELECT c.human_status, c.human_by FROM calls c JOIN pursuits p ON p.call_id = c.id WHERE p.id = ${r.pursuit_id} FOR UPDATE OF c`;
    const current = call?.human_status ?? null;
    if (current !== input.expectedCall) {
      return {
        ok: false,
        reason: `The call's decision changed since the page loaded: it is ${current ? `${current.replace(/_/g, " ")}${call?.human_by ? `, by ${call.human_by}` : ""}` : "undecided"} now. Nothing saved; reload to see it.`,
      };
    }
    const now = isoNow();
    const confirmation = input.confirmation.trim() || null;
    const done = await tx`
      UPDATE pursuit_steps SET state = 'approved', decision = 'submitted', decided_by = ${input.by}, decided_at = ${now},
             decision_note = ${confirmation}, updated_at = ${now}
      WHERE id = ${input.stepId} AND state = 'ready' AND updated_at = ${input.expected}
        AND pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')
      RETURNING id`;
    if (done.length !== 1) return { ok: false, reason: staleReason(r) };
    await tx`
      UPDATE pursuits SET state = 'submitted', submitted_at = ${input.submittedAt}, submitted_by = ${input.by},
             confirmation_number = ${confirmation}, result_expected_by = ${input.resultBy},
             result_expected_source = ${input.resultSource || null}, updated_at = ${now}
      WHERE id = ${r.pursuit_id}`;
    await addEvent(tx, r.pursuit_id, input.by, "submitted",
      `Marked submitted${confirmation ? `, confirmation ${confirmation}` : ""}; result expected by ${input.resultBy}`, r.id, now);
    return { ok: true, notice: "Marked submitted. It waits in Submitted and waiting until the result is recorded." };
  });
}

/** A submitted call's pursuit; a call marked Submitted outside the workspace gets one here, so its result can be kept (P4). */
async function submittedPursuit(tx: Tx, callId: string, by: string): Promise<PursuitRow | null> {
  const [found] = await tx<PursuitRow[]>`SELECT * FROM pursuits WHERE call_id = ${callId} FOR UPDATE`;
  if (found) return found.state === "submitted" ? found : null;
  const [call] = await tx<{ human_status: string | null; human_by: string | null; human_at: string | null }[]>`
    SELECT human_status, human_by, human_at FROM calls WHERE id = ${callId} FOR UPDATE`;
  if (call?.human_status !== "submitted") return null;
  const now = isoNow();
  const [made] = await tx<PursuitRow[]>`
    INSERT INTO pursuits (call_id, owner, current_step, state, submitted_at, submitted_by, created_at, updated_at)
    VALUES (${callId}, ${call.human_by ?? by}, 'submit', 'submitted', ${call.human_at}, ${call.human_by}, ${now}, ${now})
    RETURNING *`;
  await addEvent(tx, made.id, by, "submitted", "Submitted outside the workspace; its result is kept here", null, now);
  return made;
}

/** No news yet (P4): the result expected by date moves on, guarded on the date the page showed. */
export async function noNewsYet(input: { callId: string; by: string; shown: string; days: number }): Promise<WorkspaceResult> {
  if (input.days !== 30 && input.days !== 60) return { ok: false, reason: "Choose 30 or 60 days." };
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const pursuit = await submittedPursuit(tx, input.callId, input.by);
    if (!pursuit || pursuit.result) return { ok: false, reason: "This call is no longer waiting on a result. Reload to see it." };
    const [row] = await tx<{ current: string | null }[]>`
      SELECT COALESCE(p.result_expected_by, to_char(${dueDate(tx)} + 90, 'YYYY-MM-DD')) AS current
      FROM pursuits p JOIN calls ON calls.id = p.call_id WHERE p.id = ${pursuit.id}`;
    const current = row?.current ?? null;
    if (current !== (input.shown || null)) {
      return { ok: false, reason: `The expected date changed since the page loaded: it is ${current ?? "not set"} now. Nothing saved; reload to see it.` };
    }
    const now = isoNow();
    const moved = pushDate(current ?? now.slice(0, 10), input.days);
    await tx`
      UPDATE pursuits SET result_expected_by = ${moved}, result_expected_source = ${`No news yet on ${now.slice(0, 10)}, moved ${input.days} days on`},
             updated_at = ${now}
      WHERE id = ${pursuit.id}`;
    await addEvent(tx, pursuit.id, input.by, "no_news", `No news yet: the result is now expected by ${moved}`, null, now);
    return { ok: true, notice: `No news yet: the result is now expected by ${moved}.` };
  });
}

/** Record result (P4): won, lost, withdrawn or cancelled by the agency, with an optional debrief and a note for next time. */
export async function recordResult(input: { callId: string; by: string; result: string; debrief: string; nextTime: string }): Promise<WorkspaceResult> {
  if (!RESULTS.some((r) => r.value === input.result)) return { ok: false, reason: "Choose Won, Lost, Withdrawn or Cancelled by the agency." };
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const pursuit = await submittedPursuit(tx, input.callId, input.by);
    if (!pursuit) return { ok: false, reason: "This call is no longer waiting on a result. Reload to see it." };
    const now = isoNow();
    const done = await tx`
      UPDATE pursuits SET result = ${input.result}, result_at = ${now}, result_by = ${input.by},
             debrief = ${input.debrief.trim() || null}, next_time = ${input.nextTime.trim() || null}, updated_at = ${now}
      WHERE id = ${pursuit.id} AND result IS NULL
      RETURNING id`;
    if (done.length !== 1) return { ok: false, reason: "A result was recorded meanwhile. Nothing saved; reload to see it." };
    await addEvent(tx, pursuit.id, input.by, "result", `Result: ${resultWord(input.result)}${input.debrief.trim() ? `. Debrief: ${input.debrief.trim()}` : ""}`,
      null, now);
    const follow = input.result === "lost" ? " Ask for a debrief: agencies usually allow only a short window." : "";
    return { ok: true, notice: `Recorded: ${resultWord(input.result)}. The call is in Results.${follow}` };
  });
}

// ----------------------------------------------------------------- the Proposal Library's index (phase 6b)

/** Past work the worker indexed from the Proposal Library (drive_items), and when it last did. */
export function pastWork(): Promise<{ items: PastWorkItem[]; indexedAt: string | null }> {
  return remember("pastwork", keepFor(), readPastWork);
}

async function readPastWork(): Promise<{ items: PastWorkItem[]; indexedAt: string | null }> {
  const db = sql();
  if (!(await hasTable(db, "drive_items"))) return { items: [], indexedAt: null };
  // The files in the drafts' own 00_solicitation folders are listed apart, and looked at far more often (PRO-959)
  const library = db`(path IS NULL OR path NOT LIKE '%/00_solicitation/%')`;
  const items = await db<PastWorkItem[]>`SELECT id, name, path, mime, web_link, modified_at FROM drive_items WHERE ${library} ORDER BY path, id`;
  const [last] = await db<{ at: string | null }[]>`SELECT MAX(indexed_at) AS at FROM drive_items WHERE ${library}`;
  return { items: [...items], indexedAt: last?.at ?? null };
}

/** Refresh the list: a Drive refresh job for the worker, one at a time. */
export async function refreshLibrary(input: { by: string }): Promise<WorkspaceResult> {
  const db = sql();
  return db.begin(async (tx): Promise<WorkspaceResult> => {
    const [waiting] = await tx`SELECT 1 FROM worker_jobs WHERE kind = 'drive_refresh' AND state IN ('queued', 'working')`;
    if (waiting) return { ok: false, reason: "A refresh of the Proposal Library is already waiting for the worker." };
    const now = isoNow();
    await tx`
      INSERT INTO worker_jobs (kind, pursuit_id, payload, state, requested_by, requested_at, updated_at)
      VALUES ('drive_refresh', NULL, NULL, 'queued', ${input.by}, ${now}, ${now})`;
    return { ok: true, notice: "The worker refreshes the Proposal Library's list when no step is waiting." };
  });
}

// ----------------------------------------------------------------- the Top 10's picks, rated (Task 5, 18 Nov 2026)

/** Whether picks can be rated: migration 022 is applied. */
export async function hasTopRatings(): Promise<boolean> {
  return hasTable(sql(), "top10_ratings");
}

/** Every rating of the picks in these weeks' Top 10s. */
export async function topPickRatings(weeks: string[]): Promise<PickRow[]> {
  if (!weeks.length || !(await hasTopRatings())) return [];
  const rows = await sql()<PickRow[]>`
    SELECT week_of, call_id, rated_by, rating, comment, rated_at FROM top10_ratings WHERE week_of IN ${sql()(weeks)} ORDER BY id`;
  return [...rows];
}

/** The weeks whose Top 10 picks someone rated, newest first (Home took ratings until 2 Dec 2026, H5), for the briefs'
 *  Pick ratings (sitewide v2, AV6). */
export async function ratedPickWeeks(limit = 8): Promise<string[]> {
  if (!(await hasTopRatings())) return [];
  const rows = await sql()<{ week_of: string }[]>`
    SELECT DISTINCT week_of FROM top10_ratings ORDER BY week_of DESC LIMIT ${limit}`;
  return rows.map((r) => r.week_of);
}

// ----------------------------------------------------------------- each portal's newest scan (Task 6, 18 Nov 2026)

/**
 * Each portal's newest scan that wrote to the ledger, one row per portal by name: dry runs and calls added by hand
 * (component `<slug>_manual`) are left out.
 */
export async function latestPortalRuns(): Promise<RunRow[]> {
  const db = sql();
  const rows = await db<RunRow[]>`
    SELECT DISTINCT ON (portal) id, component, portal, started_at, finished_at, status, stage_counts, error, log_path, dry_run
    FROM runs
    WHERE portal IS NOT NULL AND dry_run = 0 AND RIGHT(component, 7) <> '_manual'
    ORDER BY portal, started_at DESC, id DESC`;
  return [...rows].sort((a, b) => (a.portal ?? "").localeCompare(b.portal ?? ""));
}

/** How many of these calls each portal holds, by the portal's name: this week's Top 10 by portal. */
export async function portalsOf(ids: string[]): Promise<Map<string, number>> {
  if (!ids.length) return new Map();
  const rows = await sql()<{ portal: string; n: number }[]>`
    SELECT portal, COUNT(*)::int AS n FROM calls WHERE id IN ${sql()(ids)} GROUP BY portal`;
  return new Map(rows.map((r) => [r.portal, r.n]));
}
