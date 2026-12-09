import { FolderOpen } from "lucide-react";
import { moveStageAction, noNewsYetAction, recordResultAction, stopDraftAction } from "@/app/actions";
import { AutoSelect } from "@/components/AutoSelect";
import { BlockerField } from "@/components/BlockerField";
import { CallCell, DueCell } from "@/components/CallCells";
import { DraftBadge } from "@/components/DraftBadge";
import { FilterBar } from "@/components/FilterBar";
import { HeaderCell } from "@/components/HeaderCell";
import { draftsStarted, HowCounted, listSubmissions, QuarterChart, ResultsTable, ResultTiles } from "@/components/Results";
import { preloadShell, Shell } from "@/components/Shell";
import { ViewCards } from "@/components/ViewCards";
import { Flash, Verdict } from "@/components/bits";
import { filterHref, pickMany, pickState, stateParam, withoutFilter, type Chip, type Params } from "@/lib/filters";
import { formatDue, formatTime, localDay } from "@/lib/format";
import { dayMonth } from "@/lib/home";
import { verdictsFor, type Verdicts } from "@/lib/judges";
import { drafting, labeler, timeZone } from "@/lib/me";
import {
  byResult, inPeriod, measures, periodChoices, periodStart, pickPeriod, pickResult, quarters, RESULT_FILTERS, resultCounts, sortSubmissions,
} from "@/lib/outcomes";
import { aliasesFor, displayPerson } from "@/lib/people";
import {
  CLOSING_DAYS,
  draftBlock,
  draftFormat,
  overdueCount,
  overdueFirst,
  type ProposalCall,
  proposalCards,
  type ProposalView,
  resultExpected,
  RESULTS,
  sortIntoViews,
  stepLabel,
  stepLine,
  stepStateWords,
  waitingDays,
  pickProposalQuick,
  PROPOSAL_QUICK,
  PROPOSAL_QUICK_LABELS,
  withQuick,
  yourTurnCount,
} from "@/lib/proposals";
import type { QuickPill } from "@/lib/views";
import { latestJudgments, listProposals, portals, proposalCalls, tagOptions, winRateByPortal, type DraftInfo } from "@/lib/queries";
import { rowAnchor } from "@/lib/decide";
import { nextStage, nextStageLabel, stageLabel, stageTrack } from "@/lib/stages";
import { firstParam } from "@/lib/text";
import { permissions } from "@/lib/workspace";
import { pickAllowed } from "@/lib/values";
import { allowlist, currentViewer } from "@/lib/viewer";

type SearchParams = Record<string, string | string[] | undefined>;

const TITLES: Record<ProposalView, string> = {
  "to-draft": "To draft",
  drafting: "Drafting",
  submitted: "Submitted and waiting",
  results: "Results",
};

const PATHS: Record<ProposalView, string> = {
  "to-draft": "/proposals",
  drafting: "/proposals",
  submitted: "/proposals/submitted",
  results: "/proposals/results",
};

/** Each view's key column and the direction it opens in (P1). */
const KEYS: Record<ProposalView, { label: string; first: "asc" | "desc" }> = {
  "to-draft": { label: "Due", first: "asc" },
  drafting: { label: "Due", first: "asc" },
  submitted: { label: "Waiting", first: "desc" },
  results: { label: "Submitted", first: "desc" },
};

function Judges({ verdicts }: { verdicts: Verdicts }) {
  return (
    <div className="judges">
      <div className="judge">
        <span className="who">Claude</span>
        <Verdict value={verdicts.claude?.verdict} empty="not reviewed" />
      </div>
      <div className="judge">
        <span className="who">Grok</span>
        <Verdict value={verdicts.grok?.verdict} empty="not yet" />
      </div>
    </div>
  );
}

/** The call's draft as the badge reads it (DB1, DB2), or null when it has none. */
function draftOf(r: ProposalCall): DraftInfo | null {
  if (r.pursuit_id === null || !r.pursuit_state) return null;
  return {
    call_id: r.id,
    owner: r.owner ?? "",
    pursuit_state: r.pursuit_state,
    current_step: r.current_step,
    step_state: r.step_state,
    drive_folder_id: r.drive_folder_id,
    submitted_at: r.submitted_at,
    submitted_by: r.submitted_by,
    result_expected_by: r.result_expected_by,
  };
}

function Empty({ view, filtered, clearHref }: { view: ProposalView; filtered: boolean; clearHref: string }) {
  const lines: Record<ProposalView, [string, string]> = {
    "to-draft": ["No proposals to draft", "Choose Pursue in a call's Decide menu and it shows here until it is submitted."],
    drafting: ["No draft under way.", "A draft shows here from Start the draft until it is submitted."],
    submitted: ["Nothing submitted is waiting on a result.", "A call shows here once it is marked Submitted, until its result is recorded."],
    results: ["No submissions yet.", "Submissions recorded here and the Proposal Register's show here, with the measures and win rate by portal."],
  };
  const [title, why] = lines[view];
  return (
    <div className="empty">
      <p className="title">{title}</p>
      <p className="muted">
        {why} {filtered ? <a href={clearHref}>Clear all</a> : null}
      </p>
    </div>
  );
}

/**
 * The Proposals section (P1 to P5, PRO-575): five view cards over the pursued, drafting and submitted
 * calls and the Proposal Register, the filter bar as on Calls, and each view's table with its key
 * column sortable. A pursued call with no draft offers Start the draft (P6, PRO-576); a call with a
 * draft shows its badge (DB1 to DB3).
 */
export async function ProposalsView({ view, sp }: { view: ProposalView; sp: SearchParams }) {
  preloadShell("proposals");   // the frame's queries run beside this page's
  const [portalList, tagChoices] = await Promise.all([portals(), tagOptions()]);
  const bar = {
    portals: pickMany(sp.portal, portalList.map((p) => p.name)),
    // All by default (PRO-923): Submitted and waiting and Results hold calls past their deadline by nature.
    state: pickState(sp.state, sp.open, "all"),
    tag: pickAllowed(sp.tag, tagChoices.map((t) => t.name)),
  };
  const key = KEYS[view];
  const dir = sp.dir === "asc" || sp.dir === "desc" ? sp.dir : key.first;
  const [rows, register, rates, tz, label, { readiness }, viewer] = await Promise.all([
    proposalCalls(bar),
    listProposals(bar.portals),
    winRateByPortal(),
    timeZone(),
    labeler(),
    drafting(),
    currentViewer(),
  ]);
  const views = sortIntoViews(rows);
  const users = allowlist();
  const names = viewer ? aliasesFor(viewer, users) : [];   // whose turn: the viewer's, under any name decisions use
  const quick = pickProposalQuick(sp.quick, view);
  const nameOf = (by: string | null) => label(displayPerson(by, users));
  const now = new Date();
  const today = now.toISOString().slice(0, 10);
  // Overdue results come first in Submitted and waiting (P4); a reversed sort is by waiting alone. Quick filters narrow it.
  const at = { today, names };
  const ordered = view === "submitted" ? overdueFirst(views.submitted, today) : views[view];
  const listed = withQuick(dir === key.first ? ordered : [...views[view]].reverse(), quick, at);
  const judged = await latestJudgments(listed.map((r) => r.id));
  // After Pursue and start the draft: the call to open the dialog for, when this view does not list it.
  const startId = firstParam(sp.start, 300);
  const startCall = startId && !listed.some((r) => r.id === startId)
    ? rows.find((r) => r.id === startId && r.human_status === "pursue" && r.pursuit_id === null && !draftBlock(r))
    : undefined;
  // Results (OC1, OC2): every submission once, recorded here or in the Register, by the day it went in in the team's zone.
  const day = localDay(now.toISOString(), tz);
  const submissions = listSubmissions(rows, register, tz, day);
  const won = submissions.filter((s) => s.result === "won").length;    // all time, as the Results card and All portals read
  const lost = submissions.filter((s) => s.result === "lost").length;
  const noAnswer = submissions.filter((s) => s.result === "no answer").length;
  const period = pickPeriod(firstParam(sp.period, 10));
  const resultFilter = pickResult(firstParam(sp.result, 20));
  const start = periodStart(period, day);
  const inThePeriod = submissions.filter((s) => inPeriod(s.submitted, start, day));
  const results = sortSubmissions(byResult(inThePeriod, resultFilter), dir);
  const drafts = draftsStarted(rows, tz);
  const barParams: Params = { portal: bar.portals, state: stateParam(bar.state, "all"), tag: bar.tag };
  const viewName = view === "drafting" ? view : "";
  const params: Params = {
    view: viewName, ...barParams, quick, dir: dir === key.first ? "" : dir,
    ...(view === "results" ? { period: period === "12m" ? "" : period, result: resultFilter === "all" ? "" : resultFilter } : {}),
  };
  const path = PATHS[view];
  const chips: Chip[] = [   // the filters in force (SV4)
    ...bar.portals.map((p) => ({ kind: "Portal", value: p, href: withoutFilter(path, params, "portal", p) })),
    ...(bar.tag ? [{ kind: "Tag", value: bar.tag, href: withoutFilter(path, params, "tag") }] : []),
    ...(bar.state !== "all" ? [{ kind: "Calls", value: bar.state, href: withoutFilter(path, params, "state") }] : []),
    ...quick.map((q) => ({ kind: "Quick filter", value: PROPOSAL_QUICK_LABELS[q], href: withoutFilter(path, params, "quick", q) })),
    ...(view === "results" && resultFilter !== "all"
      ? [{ kind: "Result", value: RESULT_FILTERS.find((f) => f.key === resultFilter)?.label ?? resultFilter, href: withoutFilter(path, params, "result") }]
      : []),
  ];
  const filtered = chips.length > 0;
  const clearHref = filterHref(path, { view: viewName });
  const pills: QuickPill[] = PROPOSAL_QUICK[view].map((q) => ({
    key: q,
    label: PROPOSAL_QUICK_LABELS[q],
    count: withQuick(views[view], [q], at).length,
    pressed: quick.includes(q),
    href: filterHref(path, { ...params, quick: quick.includes(q) ? quick.filter((x) => x !== q) : PROPOSAL_QUICK[view].filter((x) => x === q || quick.includes(x)) }),
  }));
  const returnTo = filterHref(path, params);   // a stage, blocker or Stop comes back to this view
  const shown = view === "results" ? results.length : listed.length;
  const kept = Object.entries(params).filter(([name]) => name !== "period")
    .flatMap(([name, value]) => (typeof value === "string" ? [value] : [...value]).filter(Boolean).map((v): [string, string] => [name, v]));
  const counts = resultCounts(inThePeriod);
  const sortHeader = {
    href: filterHref(path, { ...params, dir: dir === key.first ? (key.first === "asc" ? "desc" : "asc") : "" }),
    active: true,
    dir,
  } as const;

  return (
    <Shell section="proposals">
      <h1 className="sr-only">{TITLES[view]}</h1>
      <ViewCards
        label="Proposals views"
        cards={proposalCards({
          current: view,
          params: barParams,
          counts: {
            "to-draft": views["to-draft"].length,
            drafting: views.drafting.length,
            submitted: views.submitted.length,
            results: submissions.length,
          },
          yourTurn: yourTurnCount(views.drafting, names),
          longestWait: Math.max(0, ...views.submitted.map((r) => waitingDays(r, now))),
          overdue: overdueCount(views.submitted, today),
          results: { won, lost, noAnswer },
        })}
      />
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      {startCall ? (
        <button
          type="button"
          hidden
          data-start-draft={startCall.id}
          data-title={startCall.title || startCall.id}
          data-portal={startCall.portal}
          data-due={formatDue(startCall.due_date, tz)}
          data-format={draftFormat(startCall.type)}
        />
      ) : null}
      <FilterBar
        action={path}
        params={params}
        portals={portalList}
        selected={bar.portals}
        tags={tagChoices}
        tag={bar.tag}
        state={bar.state}
        defaultState="all"
        quick={pills}
        chips={chips}
        clearHref={clearHref}
        settings={false}
        summary={`${shown} ${view === "results" ? (shown === 1 ? "submission" : "submissions") : shown === 1 ? "call" : "calls"}`}
        controls={view === "results" ? (
          <AutoSelect action={path} kept={kept} name="period" label="Period" value={period} options={periodChoices(day)} className="period-select" />
        ) : undefined}
        afterSwitch={view === "results" ? (
          <>
            <nav className="segmented result-filter" aria-label="Result">
              {RESULT_FILTERS.map((f) => (
                <a key={f.key} href={filterHref(path, { ...params, result: f.key === "all" ? "" : f.key })}
                  className={f.key === resultFilter ? "active" : undefined} aria-current={f.key === resultFilter ? "page" : undefined}>
                  <span className="name">{f.label}</span>
                  <span className="count">{counts[f.key]}</span>
                </a>
              ))}
            </nav>
          </>
        ) : undefined}
      />

      {view === "results" && submissions.length ? <ResultTiles m={measures(submissions, drafts, start, day)} /> : null}

      {view === "results" && submissions.length ? (
        <div className="win-rates">
          <span className="win-rates-title">Win rate by portal, all time</span>
          <span>
            <strong>{bar.portals.length ? "Chosen portals" : "All portals"}</strong> {won + lost ? `${Math.round((100 * won) / (won + lost))}%` : "n/a"}
            <span className="muted"> {won} won of {won + lost} decided</span>
          </span>
          {rates
            .filter((r) => r.decided > 0)
            .map((r) => (
              <span key={r.portal ?? "none"}>
                <strong>{r.portal ?? "no portal"}</strong> {r.win_rate_pct === null ? "n/a" : `${Math.round(r.win_rate_pct)}%`}
                <span className="muted">
                  {" "}
                  {r.won} won of {r.decided} decided
                </span>
              </span>
            ))}
        </div>
      ) : null}

      {view === "results" ? (
        submissions.length === 0 ? (
          <Empty view={view} filtered={filtered} clearHref={clearHref} />
        ) : (
          <div className="with-side">
            <div className="main-col">
              {results.length ? (
                <ResultsTable rows={results} sort={sortHeader} />
              ) : (
                <div className="empty">
                  <p className="title">Nothing in this period with this result.</p>
                  <p className="muted">
                    <a href={filterHref(path, { ...params, period: "all", result: "" })}>Show all time</a>
                    {filtered ? <>, or <a href={clearHref}>clear filters</a></> : null}
                  </p>
                </div>
              )}
            </div>
            <aside className="side-col" aria-label="Submitted and won by quarter, and how these are counted">
              <section className="content-card chart-card">
                <div className="content-card__body">
                  <QuarterChart quarters={quarters(submissions, Number(day.slice(0, 4)))} year={Number(day.slice(0, 4))} />
                </div>
              </section>
              <HowCounted />
            </aside>
          </div>
        )
      ) : shown === 0 ? (
        <Empty view={view} filtered={filtered} clearHref={clearHref} />
      ) : (
        <div className="table-wrap">
          <table className="proposals-table">
            <thead>
              <tr>
                {view === "submitted" ? (
                  <>
                    <th>Call</th>
                    <th>Submitted by</th>
                    <th>Submitted</th>
                    <HeaderCell label="Waiting" tableSettings={false} sort={sortHeader} />
                    <th>Due</th>
                    <th>Claude / Grok</th>
                    <th>Result</th>
                  </>
                ) : (
                  <>
                    <th>Call</th>
                    <HeaderCell label="Due" tableSettings={false} sort={sortHeader} />
                    {view === "to-draft" ? <th>Claude / Grok</th> : <th>Where it stands</th>}
                    {view === "drafting" ? (
                      <>
                        <th className="stage">Stage</th>
                        <th className="blocker">Next blocker</th>
                      </>
                    ) : null}
                    <th>{view === "to-draft" ? "Pursued" : "Owner"}</th>
                    <th>{view === "drafting" ? "Open" : "Draft"}</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {view === "submitted" ? (
                listed.map((r) => {
                  const expected = resultExpected(r, today);
                  const days = waitingDays(r, now);
                  const draft = draftOf(r);
                  return (
                    <tr key={r.id} data-call-id={r.id}>
                      <CallCell row={r} tags={[]} details={false} reason={null} draft={draft ? <DraftBadge draft={draft} nameOf={nameOf} /> : null} />
                      <td>{nameOf(r.submitted_by ?? r.human_by)}</td>
                      <td className="when">{formatTime(r.submitted_at ?? r.human_at, tz)}</td>
                      <td className="num">
                        {days}
                        <div className="meta">{days === 1 ? "day waiting" : "days waiting"}</div>
                      </td>
                      <DueCell due={r.due_date} daysLeft={r.days_left} extra={r.extra} tz={tz} />
                      <td>
                        <Judges verdicts={verdictsFor(judged.get(r.id), r.ai_verdict, r.ai_reasoning)} />
                      </td>
                      <td>
                        {expected.date ? (
                          <span className="tip" title={expected.source} tabIndex={0}>
                            Result expected by {expected.date}
                          </span>
                        ) : (
                          <span className="muted">{expected.source}</span>
                        )}
                        {expected.overdue ? (
                          <div>
                            <span className="badge tone-warn">result overdue</span>
                          </div>
                        ) : null}
                        {r.confirmation_number ? <div className="meta">Confirmation {r.confirmation_number}</div> : null}
                        {viewer ? (
                          <div className="result-actions">
                            <details className="ws-more">
                              <summary className="btn fn-approve">Record result</summary>
                              <form action={recordResultAction} className="ws-more-form">
                                <input type="hidden" name="call_id" value={r.id} />
                                <fieldset className="field result-choices">
                                  <legend className="field-label">Result</legend>
                                  {RESULTS.map((choice) => (
                                    <label key={choice.value}>
                                      <input type="radio" name="result" value={choice.value} required /> {choice.label}
                                    </label>
                                  ))}
                                </fieldset>
                                <label className="field">
                                  <span className="field-label">Debrief, optional</span>
                                  <textarea name="debrief" rows={2} maxLength={2000} />
                                </label>
                                <label className="field">
                                  <span className="field-label">What to do differently next time, optional</span>
                                  <textarea name="next_time" rows={2} maxLength={2000} />
                                </label>
                                <p className="hint">Moves the call to Results; the next alignment check reads what to do differently.</p>
                                <button type="submit" className="btn fn-approve">Record result</button>
                              </form>
                            </details>
                            <details className="ws-more">
                              <summary className="btn">No news yet</summary>
                              <form action={noNewsYetAction} className="ws-more-form">
                                <input type="hidden" name="call_id" value={r.id} />
                                <input type="hidden" name="shown" value={expected.date ?? ""} />
                                <fieldset className="field result-choices">
                                  <legend className="field-label">Move the expected date on by</legend>
                                  <label><input type="radio" name="days" value="30" defaultChecked /> 30 days</label>
                                  <label><input type="radio" name="days" value="60" /> 60 days</label>
                                </fieldset>
                                <p className="hint">The history notes it.</p>
                                <button type="submit" className="btn">Push the date</button>
                              </form>
                            </details>
                          </div>
                        ) : null}
                      </td>
                    </tr>
                  );
                })
              ) : (
                listed.map((r) => {
                  const block = draftBlock(r);
                  const drive = r.drive_folder_id ? `https://drive.google.com/drive/folders/${encodeURIComponent(r.drive_folder_id)}` : null;
                  const draft = draftOf(r);
                  // Only the draft's owner moves its stage, edits its blocker or stops it (RS2, as PW17).
                  const mine = view === "drafting" && Boolean(r.pursuit_id) && Boolean(viewer) && permissions(viewer, r.owner ?? "", []).decide;
                  const next = nextStage(r.review_stage);
                  return (
                    <tr key={r.id} id={rowAnchor(r.id)} data-call-id={r.id}>
                      <CallCell row={r} tags={[]} details reason={null} draft={draft ? <DraftBadge draft={draft} nameOf={nameOf} /> : null} />
                      <DueCell due={r.due_date} daysLeft={r.days_left} extra={r.extra} tz={tz} />
                      {view === "to-draft" ? (
                        <td>
                          <Judges verdicts={verdictsFor(judged.get(r.id), r.ai_verdict, r.ai_reasoning)} />
                        </td>
                      ) : (
                        <td>
                          {r.pursuit_id ? (
                            <>
                              {stepLabel(r.current_step)}
                              <div className="meta">{stepLine(r, stepStateWords(r.step_state))}</div>
                            </>
                          ) : (
                            <span className="muted">to draft</span>
                          )}
                        </td>
                      )}
                      {view === "drafting" ? (
                        <>
                          <td className="stage">
                            <div className="stage-track" role="img" aria-label={`Review stage: ${stageLabel(r.review_stage)}`}>
                              {stageTrack(r.review_stage).map((g) => (
                                <span key={g.key} className={g.done ? "done" : undefined} title={g.label} />
                              ))}
                            </div>
                            <div className="stage-now">{stageLabel(r.review_stage)}</div>
                            {mine ? (
                              next ? (
                                <form action={moveStageAction} className="stage-move">
                                  <input type="hidden" name="call_id" value={r.id} />
                                  <input type="hidden" name="expected" value={r.review_stage ?? ""} />
                                  <input type="hidden" name="stage" value={next} />
                                  <input type="hidden" name="return_to" value={returnTo} />
                                  <button type="submit" className="btn">{nextStageLabel(r.review_stage)}</button>
                                </form>
                              ) : (
                                <a className="btn stage-move fn-approve" href={`/proposals/${encodeURIComponent(r.id)}?step=submit`}>Mark submitted</a>
                              )
                            ) : null}
                          </td>
                          <td className="blocker">
                            {mine ? (
                              <BlockerField callId={r.id} value={r.blocker ?? ""} returnTo={returnTo} title={r.title || r.id} />
                            ) : r.blocker ? (
                              r.blocker
                            ) : (
                              <span className="muted">none</span>
                            )}
                          </td>
                        </>
                      ) : null}
                      <td>
                        {view === "to-draft" || !r.pursuit_id ? (
                          <>
                            {nameOf(r.human_by)}
                            <div className="meta when">{formatTime(r.human_at, tz)}</div>
                          </>
                        ) : (
                          nameOf(r.owner)
                        )}
                      </td>
                      <td className="draft-cell">
                        {r.pursuit_id ? (
                          <div className="buttons">
                            <a className="btn" href={`/proposals/${encodeURIComponent(r.id)}`}>
                              Open workspace
                            </a>
                            {drive ? (
                              <a className="btn" href={drive} target="_blank" rel="noreferrer">
                                <FolderOpen aria-hidden="true" />
                                Open Drive folder
                              </a>
                            ) : null}
                            {mine ? (
                              <details className="menu stop-menu">
                                <summary className="btn btn-destructive">Stop</summary>
                                <div className="menu-body">
                                  <p>Stop this draft? It closes and counts as started, not finished. The workspace keeps its history.</p>
                                  <form action={stopDraftAction}>
                                    <input type="hidden" name="call_id" value={r.id} />
                                    <input type="hidden" name="return_to" value={returnTo} />
                                    <button type="submit" className="btn-destructive">Stop the draft</button>
                                  </form>
                                </div>
                              </details>
                            ) : null}
                          </div>
                        ) : block ? (
                          <span className="muted">Cannot draft: {block}</span>
                        ) : (
                          <>
                            <button
                              type="button"
                              className="fn-approve"
                              data-start-draft={r.id}
                              data-title={r.title || r.id}
                              data-portal={r.portal}
                              data-due={formatDue(r.due_date, tz)}
                              data-format={draftFormat(r.type)}
                            >
                              Start the draft
                            </button>
                            {readiness === "not set up" ? <div className="meta">Drafting is not set up yet.</div> : null}
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}
    </Shell>
  );
}
