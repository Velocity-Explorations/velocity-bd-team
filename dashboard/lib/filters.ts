// The filters and sort shared by the review queue and All calls: the filter bar (portals, tag, open
// or closed) and the column headers (sort, and each column's own filter). No imports, so
// `node --test` can load it directly.

export type CallState = "open" | "closed" | "all";
export type SortKey = "seen" | "due" | "title" | "verdict" | "tier" | "decision" | "filter" | "fit";
export type SortDir = "asc" | "desc";
export type Sort = { key: SortKey; dir: SortDir };
export type Params = Record<string, string | readonly string[]>;

/** Each column's first direction: newest first, closing soonest, A to Z, yes before no, tight
 *  before broad, pursue first, kept first, best fit first. */
const NATURAL: Record<SortKey, SortDir> = {
  seen: "desc", due: "asc", title: "asc", verdict: "asc", tier: "asc", decision: "asc", filter: "asc", fit: "desc",
};
export const SORT_KEYS = Object.keys(NATURAL) as SortKey[];
const DEFAULT_SORT: Sort = { key: "seen", dir: "desc" };

/**
 * A key ending in "_closed" set to true in calls.extra, the flag isClosed() reads, as a
 * regular expression both Postgres and JavaScript accept. Python's json.dumps writes ": ".
 */
export const CLOSED_PATTERN = '"[A-Za-z0-9_]+_closed": *true';

export type PortalOption = { name: string; calls: number };

/**
 * The Portals menu: every portal that has scanned, plus any with calls, by name, each with its
 * number of stored calls. A portal that scanned but had nothing open shows with 0 (PRO-563).
 */
export function portalOptions(scanned: readonly string[], counts: readonly { portal: string; calls: number }[]): PortalOption[] {
  const byName = new Map<string, number>();
  for (const name of scanned) if (name.trim()) byName.set(name.trim(), 0);
  for (const { portal, calls } of counts) if (portal.trim()) byName.set(portal.trim(), calls);
  return [...byName].map(([name, calls]) => ({ name, calls })).sort((a, b) => a.name.localeCompare(b.name));
}

/** Every known value of a repeated search param (?portal=a&portal=b), trimmed, once each. */
export function pickMany(raw: string | string[] | undefined, known: readonly string[], max = 50): string[] {
  const values = (Array.isArray(raw) ? raw : raw === undefined ? [] : [raw]).map((v) => v.trim());
  const picked: string[] = [];
  for (const value of values) {
    if (value && known.includes(value) && !picked.includes(value)) picked.push(value);
    if (picked.length >= max) break;
  }
  return picked;
}

/**
 * Open, closed or all calls. With none in the address, the page's default (PRO-923, David, 7 Dec 2026: closed calls
 * are groomed out of the lists): Open on Calls and Needs review, All on Proposals, whose Submitted and Results views
 * hold calls past their deadline. `legacyOpen` keeps links from before the panel (?open=1) working.
 */
export function pickState(state: string | string[] | undefined, legacyOpen?: string | string[] | undefined,
                          fallback: CallState = "open"): CallState {
  const value = Array.isArray(state) ? state[0] : state;
  if (value === "open" || value === "closed" || value === "all") return value;
  const legacy = Array.isArray(legacyOpen) ? legacyOpen[0] : legacyOpen;
  return legacy === "1" ? "open" : fallback;
}

/** The state as a link parameter: empty for the page's default, so links stay short and Reset returns to it. */
export function stateParam(state: CallState, fallback: CallState = "open"): string {
  return state === fallback ? "" : state;
}

/** The column to sort by and its direction; the view's default (newest first, unless the view has its
 *  own, such as Due soon's closing soonest) unless a column this page has is asked for. */
export function pickSort(raw: string | string[] | undefined, rawDir: string | string[] | undefined,
                         allowed: readonly SortKey[] = SORT_KEYS, fallback: Sort = DEFAULT_SORT): Sort {
  const value = Array.isArray(raw) ? raw[0] : raw;
  const key = SORT_KEYS.find((k) => k === value && allowed.includes(k));
  if (!key) return { ...fallback };
  const dir = Array.isArray(rawDir) ? rawDir[0] : rawDir;
  return { key, dir: dir === "asc" || dir === "desc" ? dir : NATURAL[key] };
}

/** What a column's header sorts by when clicked: its own sort reversed, or that column from its start. */
export function nextSort(current: Sort, key: SortKey): Sort {
  if (current.key === key) return { key, dir: current.dir === "asc" ? "desc" : "asc" };
  return { key, dir: NATURAL[key] };
}

/** The sort as link params, leaving out the view's default and a column's natural direction. */
export function sortParams(sort: Sort, fallback: Sort = DEFAULT_SORT): { sort: string; dir: string } {
  if (sort.key === fallback.key && sort.dir === fallback.dir) return { sort: "", dir: "" };
  return { sort: sort.key, dir: sort.dir === NATURAL[sort.key] ? "" : sort.dir };
}

/** Each column's two sorts in words, its natural direction first. */
const SORT_WORDS: Record<SortKey, Record<SortDir, string>> = {
  title: { asc: "A to Z", desc: "Z to A" },
  due: { asc: "closing soonest first", desc: "closing latest first" },
  seen: { desc: "newest first", asc: "oldest first" },
  verdict: { asc: "yes first", desc: "no first" },
  tier: { asc: "tight first", desc: "broad first" },
  decision: { asc: "pursue first", desc: "dismissed first" },
  filter: { asc: "kept first", desc: "rejected first" },
  fit: { desc: "best fit first", asc: "weakest fit first" },
};

/** A header menu's sort items (PRO-572): the column's natural direction first, the one in force marked. */
export function sortChoices(base: string, params: Params, current: Sort, key: SortKey, fallback: Sort = DEFAULT_SORT): MenuItem[] {
  const first = NATURAL[key];
  const dirs: SortDir[] = first === "asc" ? ["asc", "desc"] : ["desc", "asc"];
  return dirs.map((dir) => ({
    label: `Sort ${SORT_WORDS[key][dir]}`,
    href: filterHref(base, { ...params, ...sortParams({ key, dir }, fallback) }),
    active: current.key === key && current.dir === dir,
  }));
}

/** A header's sort link: this view, sorted by the column (or reversed when it already is). `dir` is
 *  the column's direction now when it is the sort, else the one a click starts with. */
export function sortLink(base: string, params: Params, current: Sort, key: SortKey,
                         fallback: Sort = DEFAULT_SORT): { href: string; active: boolean; dir: SortDir } {
  const active = current.key === key;
  return { href: filterHref(base, { ...params, ...sortParams(nextSort(current, key), fallback) }), active, dir: active ? current.dir : NATURAL[key] };
}

export type Choice = { value: string; label: string };
export type MenuItem = { label: string; href: string; active: boolean };

/** Whether the judges agree, in the Claude / Grok header's menu. */
export const JUDGE_CHOICES: Choice[] = [
  { value: "", label: "Any" },
  { value: "agree", label: "Claude and Grok agree" },
  { value: "disagree", label: "Claude and Grok disagree" },
];

/** A filter menu: one link per choice, each this view with only that filter changed. */
export function choiceLinks(base: string, params: Params, param: string, choices: Choice[], current: string): MenuItem[] {
  return choices.map((c) => ({ label: c.label, href: filterHref(base, { ...params, [param]: c.value }), active: c.value === current }));
}

/** A link to `base` with these params; list values repeat their key, and empty values are left out. */
export function filterHref(base: string, params: Record<string, string | readonly string[] | null | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const item of typeof value === "string" ? [value] : (value ?? [])) {
      if (item) query.append(key, item);
    }
  }
  const text = query.toString();
  return text ? `${base}?${text}` : base;
}

/** A filter in force, shown under the filter row (sitewide v2, SV4): what it is, its value, and the view without it. */
export type Chip = { kind: string; value: string; href: string };

/** A chip's x: this view without one filter, `key` cleared, or for a repeated param only `value` taken out. */
export function withoutFilter(base: string, params: Params, key: string, value?: string): string {
  const current = params[key];
  const next = value === undefined || typeof current === "string" ? "" : (current ?? []).filter((item) => item !== value);
  return filterHref(base, { ...params, [key]: next });
}

/**
 * Calls on one page of All calls and Needs review (David's choice, 4 Nov 2026). 200 rows made a 4 MB page that took
 * the server two to three seconds to build and the browser more to read; 100 make about 2 MB.
 */
export const PAGE_SIZE = 100;

/** ?page= as a whole number from 1; anything else is the first page. */
export function pickPage(raw: string | string[] | undefined): number {
  const value = (Array.isArray(raw) ? raw[0] : raw)?.trim() ?? "";
  const page = /^[0-9]{1,5}$/.test(value) ? Number(value) : 1;
  return page >= 1 && page <= 10000 ? page : 1;
}

/** A link to one page of this view; the first page carries no page param. */
export function pageHref(base: string, params: Params, page: number): string {
  return filterHref(base, page > 1 ? { ...params, page: String(page) } : params);
}

/** Where one page sits in its list: rows `from` to `to` of `total`, and links to the pages either side. */
export type Pager = {
  page: number;
  pages: number;
  from: number;
  to: number;
  total: number;
  prev: string | null;
  next: string | null;
  nextCount: number;
};

export function pager(base: string, params: Params, page: number, total: number, size = PAGE_SIZE): Pager {
  const pages = Math.max(1, Math.ceil(total / size));
  const to = Math.min(total, page * size);
  return {
    page,
    pages,
    from: total === 0 ? 0 : Math.min(total, (page - 1) * size + 1),
    to,
    total,
    prev: page > 1 ? pageHref(base, params, Math.min(page - 1, pages)) : null,
    next: page < pages ? pageHref(base, params, page + 1) : null,
    nextCount: page < pages ? Math.min(size, total - to) : 0,
  };
}

/** The bar's count: "Showing 51 to 100 of 412", or "Showing 12 of 12" when one page holds them all. */
export function showing(p: Pager): string {
  return p.pages > 1 ? `Showing ${p.from} to ${p.to} of ${p.total}` : `Showing ${p.total} of ${p.total}`;
}
