import type { Metadata } from "next";
import { ChevronDown } from "lucide-react";
import { AutomationCards } from "@/components/AutomationCards";
import { HeaderCell } from "@/components/HeaderCell";
import { PortalLogo } from "@/components/PortalLogo";
import { ReviewHash } from "@/components/ReviewHash";
import { preloadShell, Shell } from "@/components/Shell";
import { Fold, InfoTip, StateWord, TitleLink } from "@/components/bits";
import { filterHref, pickMany } from "@/lib/filters";
import { formatAgo, formatDuration, formatTime, parseStageCounts } from "@/lib/format";
import { shortWhen } from "@/lib/home";
import { agreementText, JUDGES, matchPercent } from "@/lib/judges";
import { timeZone } from "@/lib/me";
import { displayPerson } from "@/lib/people";
import {
  countProblemRuns, judgeAgreement, judgeRecords, latestPortalRuns, listRuns, portalsOf, runPortals, scoreboardRows, topTenIds,
} from "@/lib/queries";
import { isProblem, isStale, pickRunsSort, pickRunsView, portalScan, portalsScanned } from "@/lib/runs";
import { judgedMisses, peopleAgreement, peopleSplit, personRecords, votesByCall } from "@/lib/scoreboard";
import { firstParam } from "@/lib/text";
import { isDecision, STATUS_LABELS } from "@/lib/values";
import { allowlist } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Health" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const JUDGE_KEYS = JUDGES.map((j) => j.key);
const LABEL: Record<string, string> = Object.fromEntries(JUDGES.map((j) => [j.key, j.label]));
const WEEK_MS = 7 * 24 * 3600 * 1000;

/** What a scan's flag says in color (SV1): a failure red, a portal gone quiet orange, the rest grey. */
const FLAG_TONES = { bad: "conflict", warn: "caution", grey: "ink-3" } as const;

/** How each measure is counted, behind the heading's ⓘ (AV3, C2, C3; SV7). */
const HOW_MEASURED = [
  "Portals scanned: portals whose newest scan completed within the last 8 days, of every portal with a scan. The scan runs weekly, Sunday night; dry runs, calls added by hand and paused portals are left out.",
  "Scan problems: runs that failed, timed out, read no calls from a portal that had some, or never recorded a finish, started in the last 7 days. A run still saying running two hours after it started counts as a problem.",
  "Claude matches the team: of the decided calls Claude judged, how many it called as the team decided. Pursue and submitted count as yes, not relevant and dismissed as no.",
  "A verdict counts only if the judge gave it before anyone decided the call, because decided calls become examples in the judges' prompt.",
  "Claude and Grok agree: of the calls both judged, how many got the same verdict.",
  "Latest scan by portal: each portal's newest scan, what it read, and how many of this week's Top 10 came from it. A portal with nothing open finds nothing too, so found nothing is a look, not a failure.",
];

function pct(part: number, whole: number): string {
  return whole ? `${Math.round((100 * part) / whole)}%` : "n/a";
}

function count(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** A run's stage counts, separated by " · " (AV3). */
function Counts({ text }: { text: string | null }) {
  const counts = parseStageCounts(text);
  if (!counts.length) return null;
  return (
    <span className="counts">
      {counts.map(([key, value], i) => (
        <span key={key}>
          {i ? " · " : ""}
          <strong>{value}</strong> {key}
        </span>
      ))}
    </span>
  );
}

/**
 * Automation, Health (sitewide v2, AV3): can we trust what the dashboard shows? Four measures (portals scanned cleanly in
 * the last day, scan problems in the last 7 days, Claude's match with the team, Claude and Grok's agreement), each portal's
 * newest scan, then folds for the run history (All runs or Problems, with the Portals filter and the Started sort) and the
 * judges' sections the Judges page had. /runs and /judges answer permanent redirects here (lib/moved.ts).
 */
export default async function HealthPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("automation");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const view = pickRunsView(sp.runs);
  const known = await runPortals();
  const portals = pickMany(sp.portal, known);
  const dir = pickRunsSort(sp.dir);
  const historyOpen = sp.runs !== undefined || portals.length > 0 || sp.dir !== undefined;
  const now = new Date();
  const [allRuns, problemRuns, byPortal, top, problems, records, rows, agreement, tz] = await Promise.all([
    listRuns(100, { portals, dir }),
    listRuns(100, { portals, problems: true, dir }),
    latestPortalRuns(),
    topTenIds(),
    countProblemRuns(new Date(now.getTime() - WEEK_MS)),
    judgeRecords(),
    scoreboardRows(),
    judgeAgreement(),
    timeZone(),
  ]);
  const topByPortal = await portalsOf(top.ids);
  const runs = view === "problems" ? problemRuns : allRuns;
  const params = { runs: view, portal: portals, dir: dir === "asc" ? "asc" : "" };
  const chosen = portals.length === 0 ? "All" : portals.length === 1 ? portals[0] : `${portals.length} chosen`;
  const scans = portalsScanned(byPortal, now);
  const claude = records?.find((r) => r.judge === "claude");
  const claudeMatch = matchPercent(records, "claude");
  const grokMatch = matchPercent(records, "grok");
  const users = allowlist();
  const name = (by: string) => displayPerson(by, users);
  const card = (label: string, value: string, line: string, tone?: "conflict") => (
    <div className="vt-card" key={label}>
      <span className="vt-card__label">{label}</span>
      <span className={tone ? `vt-card__number vt-card__number--${tone}` : "vt-card__number"}>{value}</span>
      <span className="vt-card__description">{line}</span>
    </div>
  );

  return (
    <Shell section="automation">
      <AutomationCards current="health" />
      <ReviewHash prefix="" />
      <h1 className="ws-heading health-head">
        Can we trust what the dashboard shows?
        <InfoTip label="How each measure is counted" text={HOW_MEASURED.map((line) => `• ${line}`).join("\n")} />
      </h1>
      <div className="vt-card-row health-cards">
        {card("Portals scanned", scans.total ? `${scans.clean} of ${scans.total}` : "none", scans.total ? "ran cleanly in the last 8 days" : "no scans yet")}
        {card("Scan problems", String(problems), "failed or timed out, last 7 days", problems ? "conflict" : undefined)}
        {card("Claude matches the team", claudeMatch === null ? "none" : `${claudeMatch}%`,
          claudeMatch === null || !claude
            ? "no decided call judged yet"
            : `${claude.matches} of ${claude.decided} decided calls${grokMatch === null ? "" : `; Grok ${grokMatch}%`}`)}
        {card("Claude and Grok agree", agreement && agreement.both ? pct(agreement.agree, agreement.both) : "none",
          agreement && agreement.both ? `${agreement.agree} of ${agreement.both} calls both judged` : "no call both judged yet")}
      </div>

      {byPortal.length ? (
        <section className="content-card portal-scans" aria-label="Latest scan by portal">
          <p className="content-card__label">
            <span>Latest scan by portal</span>
          </p>
          <div className="content-card__body">
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Portal</th>
                    <th>Last scan</th>
                    <th>Status</th>
                    <th className="num">Fetched</th>
                    <th className="num">Filtered</th>
                    <th className="num">Reviewed</th>
                    <th className="num">New</th>
                    <th className="num">In this week&apos;s Top 10</th>
                    <th>Look at</th>
                  </tr>
                </thead>
                <tbody>
                  {byPortal.map((run) => {
                    const line = portalScan({ ...run, portal: run.portal ?? run.component }, now);
                    const shown = (n: number | null) => (n === null ? <span className="muted">none</span> : n);
                    return (
                      <tr key={run.id} data-portal={run.portal ?? run.component}>
                        <td>
                          <span className="portal-cell">
                            <PortalLogo portal={run.portal ?? run.component} />
                            {run.portal ?? run.component}
                          </span>
                        </td>
                        <td className="when nowrap" title={formatAgo(run.started_at, now)}>{shortWhen(run.started_at, tz)}</td>
                        <td>
                          <StateWord value={isStale(run, now) ? "error" : run.status} />
                        </td>
                        <td className="num">{shown(line.fetched)}</td>
                        <td className="num">{shown(line.filtered)}</td>
                        <td className="num">{shown(line.reviewed)}</td>
                        <td className="num">{shown(line.added)}</td>
                        <td className="num">{topByPortal.get(run.portal ?? "") ?? 0}</td>
                        <td className="look-at">
                          {line.flag ? <span className={`state-word tone-${FLAG_TONES[line.tone]}`}>{line.flag}</span> : <span className="muted">nothing</span>}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      ) : null}

      <Fold id="runs" name="Run history" open={historyOpen}
        hint={`${count(allRuns.length, "run", "runs")}, ${count(problemRuns.length, "problem", "problems")}`}>
        <div className="filter-bar" role="search" aria-label="Run history filters">
          <details className="menu" data-apply-on-close="">
            <summary>
              Portals: {chosen}
              <ChevronDown aria-hidden="true" />
            </summary>
            <div className="menu-body">
              <form action="/health#runs">
                <input type="hidden" name="runs" value={view} />
                {dir === "asc" ? <input type="hidden" name="dir" value="asc" /> : null}
                {known.map((portal) => (
                  <label key={portal} className="check">
                    <input type="checkbox" name="portal" value={portal} defaultChecked={portals.includes(portal)} /> {portal}
                  </label>
                ))}
                <p className="hint">None ticked shows every portal. Applies when this menu closes.</p>
                <button type="submit" className="btn-primary">
                  Apply
                </button>
              </form>
            </div>
          </details>
          <nav className="segmented" aria-label="Runs">
            {([["all", "All runs", allRuns.length], ["problems", "Problems", problemRuns.length]] as const).map(([key, label, n]) => (
              <a key={key} href={`${filterHref("/health", { ...params, runs: key })}#runs`} className={view === key ? "active" : undefined}
                aria-current={view === key ? "page" : undefined}>
                <span className="seg-name">{label}</span>
                <span className="seg-count">{n}</span>
              </a>
            ))}
          </nav>
          <p className="muted bar-lead">
            {view === "problems"
              ? "Runs that failed, timed out, or never recorded a finish."
              : "Scan history from the runs table. A run still running after two hours is flagged."}
          </p>
          <p className="bar-count">
            {count(runs.length, "run", "runs")}, {dir === "asc" ? "oldest first" : "newest first"}
          </p>
        </div>
        {runs.length === 0 ? (
          <div className="empty">
            <p className="title">{view === "problems" ? "No scan problems." : "No runs recorded yet."}</p>
            <p className="muted">
              {view === "problems" ? "Every recorded scan completed. " : "Each pipeline run (python run.py) adds a row here. "}
              {portals.length ? <a href={`${filterHref("/health", { runs: view })}#runs`}>Clear filters</a> : null}
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Run</th>
                  <th>Portal</th>
                  <th>Status</th>
                  <HeaderCell
                    label="Started"
                    tableSettings={false}
                    sort={{ href: `${filterHref("/health", { ...params, dir: dir === "asc" ? "" : "asc" })}#runs`, active: true, dir }}
                  />
                  <th>Finished</th>
                  <th>Took</th>
                  <th>Stage counts</th>
                  <th>Error</th>
                  <th>Log</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.id} className={isProblem(run, now) ? "problem" : undefined}>
                    <td className="num">
                      #{run.id}
                      {run.dry_run ? (
                        <div className="meta">
                          <span className="badge tone-grey">dry run</span>
                        </div>
                      ) : null}
                    </td>
                    <td className="nowrap">
                      <span className="portal-with-logo">
                        {run.portal ? <PortalLogo portal={run.portal} small /> : null}
                        {run.portal ?? run.component}
                      </span>
                    </td>
                    <td>
                      <StateWord value={isStale(run, now) ? "error" : run.status} />
                      {isStale(run, now) ? <div className="meta">no finish recorded</div> : null}
                    </td>
                    <td className="when">{formatTime(run.started_at, tz)}</td>
                    <td className="when">{formatTime(run.finished_at, tz)}</td>
                    <td className="num">{formatDuration(run.started_at, run.finished_at)}</td>
                    <td>
                      <Counts text={run.stage_counts} />
                    </td>
                    <td className="reason">{run.error ? <span className="error-text" title={run.error}>{run.error.slice(0, 160)}</span> : null}</td>
                    <td>{run.log_path ? <a href={`/runs/${run.id}/log`}>log</a> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Fold>

      {records === null || rows === null ? (
        <div className="empty" id="judges">
          <p className="title">The judges&apos; scoreboard needs migration 004.</p>
          <p className="muted">
            Run <code>python -m ledger.migrate</code> against the live database, then reload this page.
          </p>
        </div>
      ) : (
        <Judges records={records} rows={rows} name={name} agreement={agreement} />
      )}
    </Shell>
  );
}

/** The Judges page's sections as folds (AV3): every table and line it had, each in a card of its own. */
function Judges({
  records,
  rows,
  name,
  agreement,
}: {
  records: NonNullable<Awaited<ReturnType<typeof judgeRecords>>>;
  rows: NonNullable<Awaited<ReturnType<typeof scoreboardRows>>>;
  name: (by: string) => string;
  agreement: Awaited<ReturnType<typeof judgeAgreement>>;
}) {
  const people = personRecords(rows.decisions, rows.judgments, JUDGE_KEYS, name);
  const pairs = peopleAgreement(rows.decisions, name);
  const decided = new Map(rows.calls.map((c) => [c.id, c]));
  const splits = [...votesByCall(rows.decisions, name)].filter(([, votes]) => peopleSplit(votes));
  const misses = new Map<string, { title: string | null; url: string | null; judges: string[] }>();
  for (const m of judgedMisses(rows.calls, rows.judgments, JUDGE_KEYS)) {
    const entry = misses.get(m.id) ?? { title: m.title, url: m.url, judges: [] };
    entry.judges.push(LABEL[m.judge] ?? m.judge);
    misses.set(m.id, entry);
  }

  return (
    <>
      <Fold id="judges" className="judges-fold" name="Judges against the team's decisions" hint="matches, misses, false alarms">
        <p className="muted">
          How Claude and Grok compare with your decisions. Pursue and submitted count as yes, not relevant and dismissed as no.
          A verdict counts only if the judge gave it before anyone decided the call, because decided calls become examples in
          the judges&apos; prompt.
          {agreement && agreement.both ? ` ${agreementText(agreement.both, agreement.agree)}` : ""}
        </p>
        {records.length === 0 ? (
          <p className="muted">No decided call has a verdict from before its decision yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="judge-records">
              <thead>
                <tr>
                  <th>Judge</th>
                  <th>Matched</th>
                  <th className="num">Misses</th>
                  <th className="num">False alarms</th>
                  <th className="num">Maybe</th>
                </tr>
              </thead>
              <tbody>
                {records.map((r) => (
                  <tr key={r.judge} data-judge={r.judge}>
                    <td>{LABEL[r.judge] ?? r.judge}</td>
                    <td className="num">
                      <strong>{pct(r.matches, r.decided)}</strong> <span className="muted">{r.matches} of {r.decided}</span>
                    </td>
                    <td className="num">{r.misses}</td>
                    <td className="num">{r.false_alarms}</td>
                    <td className="num">{r.decided - r.matches - r.misses - r.false_alarms}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="muted">A miss is a no on a call the team pursued. A false alarm is a yes on a call the team passed on.</p>
      </Fold>

      <Fold className="judges-fold" name="By person" hint={count(people.length, "person", "people")}>
        {people.length === 0 ? (
          <p className="muted">Nobody has decided a call yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Person</th>
                  <th className="num">Calls decided</th>
                  {JUDGES.map((j) => (
                    <th key={j.key} className="num">{j.label} matched</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {people.map((p) => (
                  <tr key={p.person}>
                    <td>{p.person}</td>
                    <td className="num">{p.decided}</td>
                    {JUDGES.map((j) => {
                      const s = p.withJudge[j.key];
                      return (
                        <td key={j.key} className="num">
                          {s.judged ? `${s.matches} of ${s.judged} (${pct(s.matches, s.judged)})` : "none judged in time"}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Fold>

      <Fold className="judges-fold" name="Between people" hint="how often two people decide alike">
        {people.length < 2 ? (
          <p className="muted">
            Only one person has decided calls so far. Everyone listed in DASHBOARD_USERS keeps their own decisions, and they are
            compared here once two people have decided the same call.
          </p>
        ) : pairs.length === 0 ? (
          <p className="muted">
            No call has decisions from two people yet. On All calls, use &quot;add yours&quot; on a call someone else decided.
          </p>
        ) : (
          <ul>
            {pairs.map((p) => (
              <li key={`${p.a}|${p.b}`}>
                {p.a} and {p.b} both decided {count(p.shared, "call", "calls")} and agree on {p.agree} ({pct(p.agree, p.shared)}).
              </li>
            ))}
          </ul>
        )}
      </Fold>

      <Fold className="judges-fold" name="Calls where people disagree" hint={String(splits.length)}>
        {splits.length === 0 ? (
          <p className="muted">None so far.</p>
        ) : (
          <ul>
            {splits.map(([id, votes]) => (
              <li key={id}>
                <TitleLink title={decided.get(id)?.title ?? null} url={decided.get(id)?.url ?? null} fallback={id} />{" "}
                <span className="muted">
                  ({votes.map((v) => `${v.person}: ${isDecision(v.status) ? STATUS_LABELS[v.status] : v.status}`).join(", ")})
                </span>
              </li>
            ))}
          </ul>
        )}
      </Fold>

      <Fold className="judges-fold" name="Pursued calls a judge said no to" hint={String(misses.size)} hintTone={misses.size ? "caution" : undefined}
        open={misses.size > 0}>
        {misses.size === 0 ? (
          <p className="muted">None so far.</p>
        ) : (
          <ul>
            {[...misses].map(([id, m]) => (
              <li key={id}>
                <TitleLink title={m.title} url={m.url} fallback={id} />{" "}
                <span className="muted">({m.judges.join(" and ")} said no)</span>
              </li>
            ))}
          </ul>
        )}
      </Fold>
    </>
  );
}
