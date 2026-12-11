// Scans and Scan problems (PRO-573): which runs are problems, each run's headline, and the Started
// column's sort. No imports, so `node --test` can load it directly.

/** The portals nothing scans, and since when and why: each one's "paused" in its adapter (portals/<slug>/portal.py), which this
 *  repeats because the dashboard does not read the adapters. tests/test_pipeline.py holds the two together. */
export const PAUSED: Record<string, string> = {
  "Vulcan SOF": "since 11 Dec 2026, because its terms of use bar automated access",
};

type RunTimes = { status: string; started_at: string; finished_at: string | null };

/** How long a run may stay "running" before it counts as having died. */
export const STALE_MS = 2 * 60 * 60 * 1000;

/** A run still marked running two hours after it started: the process probably died. */
export function isStale(run: RunTimes, now: Date): boolean {
  return run.status === "running" && !run.finished_at && now.getTime() - new Date(run.started_at).getTime() > STALE_MS;
}

/** Scan problems: runs that failed, timed out, or never recorded a finish. */
export function isProblem(run: RunTimes, now: Date): boolean {
  return run.status === "error" || run.status === "skipped_timeout" || isStale(run, now);
}

/** The most recent run's headline in words. */
export function runHeadline(run: RunTimes, now: Date): string {
  if (isStale(run, now)) return "No finish recorded";
  switch (run.status) {
    case "completed":
      return "Completed";
    case "skipped_timeout":
      return "Fetch timed out and was skipped";
    case "error":
      return "Failed";
    case "running":
      return "Running now";
    default:
      return run.status;
  }
}

/** The Started column: newest first unless the address asks for oldest first. */
export function pickRunsSort(raw: string | string[] | undefined): "asc" | "desc" {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value === "asc" ? "asc" : "desc";
}

/** A week and a day: the scan runs every Sunday night, so a portal not scanned for longer has missed one. */
const SCAN_GAP_DAYS = 8;

type PortalRun = RunTimes & { portal: string; stage_counts: string | null; error?: string | null };

/** How the error of a scan that read no calls starts, where the one before read some (PRO-984): EMPTY in run.py. */
const EMPTY = "read no calls";

/**
 * A portal's newest scan in one line (Task 6, 18 Nov 2026): its counts, and what to look at. A failure, a timeout or a
 * run with no finish is bad; a scan running now, one that found nothing, or no scan for over a week is worth a look.
 * Nothing found is not always wrong (APFIT and Space Florida often have nothing open), so it is a look, not a failure; the
 * pipeline records one as failed when the portal's last scan that read calls says otherwise (PRO-984).
 */
export function portalScan(run: PortalRun, now: Date): {
  fetched: number | null; filtered: number | null; reviewed: number | null; added: number | null; flag: string; tone: "grey" | "warn" | "bad";
} {
  let counts: Record<string, unknown> = {};
  try {
    const parsed: unknown = JSON.parse(run.stage_counts ?? "{}");
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) counts = parsed as Record<string, unknown>;
  } catch {
    counts = {};
  }
  const num = (key: string): number | null => (typeof counts[key] === "number" ? (counts[key] as number) : null);
  const base = { fetched: num("fetched"), filtered: num("filtered"), reviewed: num("reviewed"), added: num("new") };
  const days = Math.floor((now.getTime() - new Date(run.started_at).getTime()) / (24 * 3600 * 1000));
  if (PAUSED[run.portal]) return { ...base, flag: `paused ${PAUSED[run.portal]}`, tone: "grey" };
  if (run.status === "error") return { ...base, flag: run.error?.startsWith(EMPTY) ? run.error.split(". ")[0] : "failed", tone: "bad" };
  if (run.status === "skipped_timeout") return { ...base, flag: "timed out", tone: "bad" };
  if (isStale(run, now)) return { ...base, flag: "no finish recorded", tone: "bad" };
  if (run.status === "running") return { ...base, flag: "running now", tone: "grey" };   // working is grey (SV1)
  if (base.fetched === 0) return { ...base, flag: "found nothing", tone: "grey" };
  if (days > SCAN_GAP_DAYS) return { ...base, flag: `no scan for ${days} days`, tone: "warn" };   // at risk: orange
  return { ...base, flag: "", tone: "grey" };
}

const DAY_MS = 24 * 3600 * 1000;

/** Health's Portals scanned (sitewide v2, AV3, C2): of each portal's newest scan, how many completed within the scan gap. C2
 *  said the last 24 hours, but the scan runs weekly (Sunday 22:00), so that read 0 six days a week; the gap is the 8 days
 *  after which a portal shows "no scan for N days" (9 Dec 2026). A paused portal is not one to scan. */
export function portalsScanned(latest: (RunTimes & { portal?: string | null })[], now: Date): { clean: number; total: number } {
  const scanned = latest.filter((run) => !PAUSED[run.portal ?? ""]);
  const clean = scanned.filter((run) => run.status === "completed" && now.getTime() - new Date(run.started_at).getTime() <= SCAN_GAP_DAYS * DAY_MS).length;
  return { clean, total: scanned.length };
}

/** The run history's switch on Health (AV3): every run, or only the problems. */
export function pickRunsView(raw: string | string[] | undefined): "all" | "problems" {
  const value = Array.isArray(raw) ? raw[0] : raw;
  return value === "problems" ? "problems" : "all";
}
