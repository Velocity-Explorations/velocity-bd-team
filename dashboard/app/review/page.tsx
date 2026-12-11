import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { CallCell, DescriptionCell, DueCell, VotesCell } from "@/components/CallCells";
import { DecideCell } from "@/components/DecideCell";
import { DraftBadge } from "@/components/DraftBadge";
import { FilterBar } from "@/components/FilterBar";
import { AddCall } from "@/components/AddCall";
import { HeaderCell } from "@/components/HeaderCell";
import { RankingTable } from "@/components/RankingTable";
import { ReasonsPanel } from "@/components/RowPanels";
import { preloadShell, Shell } from "@/components/Shell";
import { ShowTop } from "@/components/ShowTop";
import { ViewCards } from "@/components/ViewCards";
import { Flash, InfoTip, InsetCards, PageLinks } from "@/components/bits";
import { shows } from "@/lib/columns";
import { asksReason, rowAnchor, yourVote } from "@/lib/decide";
import { callDetails, deadlineNote } from "@/lib/details";
import { detailSources } from "@/lib/description";
import {
  filterHref, PAGE_SIZE, pageHref, pager, pickMany, pickPage, pickSort, pickState, sortChoices, sortLink, sortParams, stateParam, withoutFilter,
  type Chip, type Params, type Sort,
} from "@/lib/filters";
import { formatDue, formatTime } from "@/lib/format";
import { dayMonth } from "@/lib/home";
import { verdictsFor, type JudgeFilter } from "@/lib/judges";
import { aliasesFor, displayPerson } from "@/lib/people";
import {
  countCalls,
  decisionsOn,
  draftsFor,
  fitReviewRatingsOn,
  latestJudgments,
  portals,
  queueCounts,
  queuePage,
  rankFeedbackFrom,
  rankingCandidates,
  reviewQueue,
  tagOptions,
  tagsOn,
  topTenIds,
  hasFitScore,
} from "@/lib/queries";
import {
  DEFAULT_TOP, groupCounts, HOW_THE_RANK_IS_BUILT, pickGroup, pickTop, poolCounts, RANK_TABS, rankPool, rankSummary, topRanked, withRankQuick,
} from "@/lib/ranking";
import { votesByCall, type DecisionRow } from "@/lib/scoreboard";
import { defaultsRedirect, drafting, labeler, timeZone } from "@/lib/me";
import { draftBlock, draftFormat } from "@/lib/proposals";
import { hiddenColumns, queueMode } from "@/lib/settings";
import { tagsByCall } from "@/lib/tags";
import { firstParam, notesByPerson, votedHref } from "@/lib/text";
import { pickAllowed } from "@/lib/values";
import {
  callViewCards, DUE_SOON_DAYS, NEW_DAYS, pickCallView, pickQuick, QUICK_LABELS, quickJudges, quickPills, VIEW_LABELS, VIEW_QUICK, type CallView,
  type QuickFilter,
} from "@/lib/views";
import { allowlist, currentViewer } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Needs review" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** With Due soon on, closing soonest first, as the Due soon view did. */
const DUE_SORT: Sort = { key: "due", dir: "asc" };

const VERDICT_CHOICES = [
  { value: "", label: "Yes and maybe" },
  { value: "yes", label: "Yes" },
  { value: "maybe", label: "Maybe" },
];

/** What an empty view says (Q11). */
function emptyTitle(view: CallView, filtered: boolean, perPerson: boolean): string {
  if (filtered) return "No calls match these filters.";
  switch (view) {
    case "unsure":
      return "Nobody is holding a call as unsure.";
    case "top10":
      return "Nothing to rank yet.";
    default:
      return perPerson ? "Nothing waiting for you." : "Nothing waiting for a decision.";
  }
}

/**
 * Needs review and Unsure (PRO-570, PRO-571, PRO-572): the calls waiting for the viewer, and those held for the team;
 * since sitewide v2 (SV4, CV1) Due soon, New this week, Judges agree and Judges disagree are quick filters on both. Top 10 is the live ranking by fit score (Shaun's round, RK1 to RK6, PRO-894),
 * with its own tabs, table and cards; the Monday brief and /brief keep the brief's frozen ten.
 */
export default async function NeedsReviewPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("calls");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const withDefaults = await defaultsRedirect("/review", sp);
  if (withDefaults) redirect(withDefaults);
  const voted = firstParam(sp.voted, 300);   // the call just voted on, for the notice's link
  const view = pickCallView(sp.view);
  const quick = pickQuick(sp.quick, VIEW_QUICK[view]);
  const scored = await hasFitScore();
  const viewSort: Sort | undefined = quick.includes("due-soon") ? DUE_SORT
    : view === "needs-review" && scored ? { key: "fit", dir: "desc" } : undefined;   // best fit first (David, 6 Nov)
  const [portalList, tagChoices, top] = await Promise.all([portals(), tagOptions(), topTenIds()]);
  const filters = {
    view,
    ids: top.ids,
    portals: pickMany(sp.portal, portalList.map((p) => p.name)),
    state: pickState(sp.state, sp.open),
    sort: pickSort(sp.sort, sp.dir, scored ? ["fit", "seen", "due", "title", "verdict"] : ["seen", "due", "title", "verdict"], viewSort),
    judges: quickJudges(quick) as JudgeFilter,
    quick,
    verdict: pickAllowed(sp.verdict, ["yes", "maybe"] as const),
    tier: pickAllowed(sp.tier, ["tight", "broad"] as const),
    tag: pickAllowed(sp.tag, tagChoices.map((t) => t.name)),
    q: firstParam(sp.q, 120),
    desc: firstParam(sp.desc, 120),
    why: firstParam(sp.why, 120),
  };
  // The view as link params: every bar control, header and decision keeps the rest of it.
  const columnParams: Params = {
    quick,
    verdict: filters.verdict,
    tier: filters.tier,
    q: filters.q,
    desc: filters.desc,
    why: filters.why,
    ...sortParams(filters.sort, viewSort),
  };
  // Open is the page's default (PRO-923), so it stays out of the links and does not count as a filter.
  const barParams: Params = { portal: filters.portals, state: stateParam(filters.state), tag: filters.tag };
  const params: Params = { view: view === "needs-review" ? "" : view, ...barParams, ...columnParams };

  // While everyone decides every call, the queue is the viewer's own: the calls they have not decided.
  const users = allowlist();
  const viewer = await currentViewer();
  const waitingFor = queueMode() === "each" && viewer ? aliasesFor(viewer, users) : null;
  const now = Date.now();
  const tz = await timeZone();

  /** Calls' view cards: the Top 10 card counts the live ranking's first ten proposals and names its pool (RK3). */
  const cardsOf = (input: { counts: Awaited<ReturnType<typeof queueCounts>>; total: number; perPerson: boolean; groups: ReturnType<typeof groupCounts> }) =>
    callViewCards({
      current: view,
      params: barParams,
      counts: {
        "needs-review": input.counts.waiting,
        unsure: input.counts.unsure,
        top10: Math.min(DEFAULT_TOP, input.groups.proposals),
        all: input.total,
      },
      perPerson: input.perPerson,
      pool: input.groups.all,
    });
  /** The filters in force as chips (SV4): each with the view's address without it. */
  const chipsFor = (base: string, at: Params): Chip[] => [
    ...filters.portals.map((p) => ({ kind: "Portal", value: p, href: withoutFilter(base, at, "portal", p) })),
    ...(filters.tag ? [{ kind: "Tag", value: filters.tag, href: withoutFilter(base, at, "tag") }] : []),
    ...(filters.state !== "open" && view !== "top10" ? [{ kind: "Calls", value: filters.state, href: withoutFilter(base, at, "state") }] : []),
    ...(filters.verdict ? [{ kind: "Verdict", value: filters.verdict, href: withoutFilter(base, at, "verdict") }] : []),
    ...(filters.tier ? [{ kind: "Tier", value: filters.tier, href: withoutFilter(base, at, "tier") }] : []),
    ...quick.map((q) => ({ kind: "Quick filter", value: QUICK_LABELS[q], href: withoutFilter(base, at, "quick", q) })),
    ...(filters.q ? [{ kind: "Search", value: filters.q, href: withoutFilter(base, at, "q") }] : []),
    ...(filters.desc ? [{ kind: "Description", value: filters.desc, href: withoutFilter(base, at, "desc") }] : []),
    ...(filters.why ? [{ kind: "AI reason", value: filters.why, href: withoutFilter(base, at, "why") }] : []),
  ];
  const flash = <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} link={voted ? { href: votedHref(voted), label: "See everyone's votes on All calls" } : null} />;

  if (view === "top10") {
    // Calls, Top 10: the live ranking (RK1 to RK6). The pool holds open calls only, so the bar has no Open or closed.
    const [counts, total, candidates] = await Promise.all([
      queueCounts(filters, waitingFor),
      countCalls(filters),
      rankingCandidates({ portals: filters.portals, tag: filters.tag }),
    ]);
    const tab = pickGroup(firstParam(sp.group, 20));
    const topN = pickTop(firstParam(sp.top, 4));
    const at = { soonDays: DUE_SOON_DAYS, since: new Date(now - NEW_DAYS * 24 * 3600 * 1000).toISOString() };
    const quickPool = withRankQuick(candidates, quick, at);   // the quick filters narrow the ranking (CV2)
    const groups = groupCounts(quickPool);
    const shown = topRanked(quickPool, tab, topN);
    const pool = poolCounts(candidates, new Date(now - NEW_DAYS * 24 * 3600 * 1000).toISOString());   // New this week's window
    const feedbackFrom = viewer ? await rankFeedbackFrom(viewer, shown.map((r) => r.id)) : new Set<string>();
    const rankParams: Params = {
      view: "top10", portal: filters.portals, tag: filters.tag, group: tab === "proposals" ? "" : tab, top: topN === DEFAULT_TOP ? "" : String(topN), quick,
    };
    const here = filterHref("/review", rankParams);
    const feedbackOpen = firstParam(sp.feedback, 300);
    const chips = chipsFor("/review", rankParams);
    const filtered = chips.length > 0;
    const clearTop = filterHref("/review", { view: "top10", group: rankParams.group, top: rankParams.top });
    const kept: [string, string][] = [["view", "top10"], ...(tab === "proposals" ? [] : [["group", tab] as [string, string]]),
      ...filters.portals.map((p) => ["portal", p] as [string, string]), ...(filters.tag ? [["tag", filters.tag] as [string, string]] : []),
      ...quick.map((q) => ["quick", q] as [string, string])];
    const pills = quickPills("/review", rankParams, quick, VIEW_QUICK.top10,
      Object.fromEntries(VIEW_QUICK.top10.map((q) => [q, rankPool(withRankQuick(candidates, [q], at), tab).length])) as Partial<Record<QuickFilter, number>>);
    const kinds = (
      <nav className="segmented" aria-label="Call type">
        {RANK_TABS.map((t) => (
          <a key={t.key} href={filterHref("/review", { ...rankParams, group: t.key === "proposals" ? "" : t.key })}
            className={t.key === tab ? "active" : undefined} aria-current={t.key === tab ? "page" : undefined}>
            <span className="seg-name">{t.label}</span>
            <span className="seg-count">{groups[t.key]}</span>
          </a>
        ))}
      </nav>
    );
    return (
      <Shell section="calls">
        <h1 className="sr-only">{VIEW_LABELS[view]}</h1>
        <ViewCards label="Calls views" cards={cardsOf({ counts, total, perPerson: waitingFor !== null, groups: groupCounts(candidates) })} />
        {flash}
        <p className="top-note muted">
          Ranked by fit across every open call nobody has decided, carried over and new. A call leaves the ranking on its closing day.
          <InfoTip label="How the rank is built" text={HOW_THE_RANK_IS_BUILT.map((line) => `\u2022 ${line}`).join("\n")} />
        </p>
        <FilterBar
          action="/review"
          params={rankParams}
          portals={portalList}
          selected={filters.portals}
          tags={tagChoices}
          tag={filters.tag}
          state="open"
          controls={<ShowTop action="/review" kept={kept} top={topN} />}
          switcher={kinds}
          quick={pills}
          chips={chips}
          clearHref={clearTop}
          summary={rankSummary(shown.length, groups[tab], tab)}
          settings={false}
        />
        <section>
          {shown.length === 0 ? (
            <div className="empty">
              <p className="title">{emptyTitle(view, filtered, false)}</p>
              <p className="muted">
                The ranking holds open calls with a fit score that nobody has decided, until their closing day.{" "}
                {filtered ? <a href={clearTop}>Clear all</a> : <>New calls join it after each scan.</>}
              </p>
            </div>
          ) : (
            <RankingTable
              rows={shown}
              newSince={at.since}
              feedbackFrom={feedbackFrom}
              feedbackOpen={feedbackOpen}
              returnTo={here}
              feedbackHref={(id) => `${filterHref("/review", { ...rankParams, feedback: id })}#${rowAnchor(id)}`}
              closeHref={feedbackOpen ? `${here}#${rowAnchor(feedbackOpen)}` : here}
              tz={tz}
            />
          )}
        </section>
        <div className="home-panels rank-cards">
          <section className="content-card" aria-labelledby="rank-pool">
            <h2 id="rank-pool" className="content-card__label">This week&apos;s pool</h2>
            <div className="content-card__body">
              <InsetCards items={[   // SV5; no view lists exactly these, so none is a link
                { key: "carried", value: pool.carriedOver, label: "Carried over" },
                { key: "new", value: pool.fresh, label: "New this week" },
                { key: "closed", value: pool.closed, label: "Closed", line: "left on their closing day" },
                { key: "pursued", value: pool.pursued, label: "Pursued" },
              ]} />
              <p className="muted pool-window">The last {NEW_DAYS} days, as New this week counts them.</p>
            </div>
          </section>
        </div>
      </Shell>
    );
  }

  const page = pickPage(sp.page);
  const limits = { limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE };
  const onPage = await queuePage(filters, waitingFor, limits);   // the per-row reads run beside the rows, not after them
  const [queue, counts, total, candidates, judged, decisions, tagRows, drafts, { readiness }] = await Promise.all([
    reviewQueue(filters, waitingFor, limits),
    queueCounts(filters, waitingFor),
    countCalls(filters),
    rankingCandidates({ portals: filters.portals, tag: filters.tag }),
    latestJudgments(onPage),
    decisionsOn(onPage),
    tagsOn(onPage),
    draftsFor(onPage),
    drafting(),
  ]);
  const { perPerson } = queue;
  const pages = pager("/review", params, page, queue.total);
  // A page past the last (decisions emptied it since the link was made) opens the last, keeping the notice.
  if (page > pages.pages) {
    redirect(pageHref("/review", { ...params, notice: firstParam(sp.notice, 300), error: firstParam(sp.error, 300), voted }, pages.pages));
  }
  const rows = queue.rows;
  const tagsFor = tagsByCall(tagRows);
  const votes = votesByCall(decisions, (by) => displayPerson(by, users));   // by the name decisions are recorded under
  const label = await labeler();
  const nameOf = (by: string | null) => label(displayPerson(by, users));
  const show = shows(await hiddenColumns(), "queue");   // the columns chosen in Table settings
  // The viewer's last fit rating on each call, checked in its Decide menu (CV4).
  const mine = new Set(viewer ? aliasesFor(viewer, users) : []);
  const lastFit = new Map<string, string>();
  for (const rating of await fitReviewRatingsOn(rows.map((r) => r.id))) {   // newest first
    if (mine.has(rating.given_by) && !lastFit.has(rating.call_id)) lastFit.set(rating.call_id, rating.rating);
  }
  // Unsure's Held by (CV5): whoever's newest vote on the call is Unsure, when, and their note.
  const held = new Map<string, { person: string; at: string; note: string | null }[]>();
  if (view === "unsure") {
    const newest = new Map<string, Map<string, DecisionRow>>();
    for (const d of decisions) newest.set(d.call_id, (newest.get(d.call_id) ?? new Map<string, DecisionRow>()).set(d.decided_by, d));
    for (const [callId, people] of newest) {
      held.set(callId, [...people.values()].filter((d) => d.status === "unsure")
        .map((d) => ({ person: nameOf(d.decided_by), at: d.decided_at, note: d.note ?? null })));
    }
  }
  const returnTo = pageHref("/review", params, page);   // a decision comes back to this page
  const chips = chipsFor("/review", params);
  const filtered = chips.length > 0;
  const order = sp.sort !== undefined ? "" : quick.includes("due-soon") ? ", closing soonest first" : viewSort?.key === "fit" ? ", best fit first" : ", newest first";
  const viewHome = view === "needs-review" ? "/review" : `/review?view=${view}`;
  const quickCounts = view === "unsure" ? counts.held
    : { "due-soon": counts.dueSoon, new: counts.fresh, "judges-agree": counts.agree, "judges-disagree": counts.disagree };
  const colSpan = 2 + ["votes", "description", "reason", "due", "seen"].filter((key) => show(key) || (key === "seen" && view === "unsure")).length;
  const search = (name: "q" | "desc" | "why", placeholder: string) => ({ action: "/review", name, value: filters[name], params, placeholder });

  return (
    <Shell section="calls">
      <h1 className="sr-only">{VIEW_LABELS[view]}</h1>
      <ViewCards label="Calls views" cards={cardsOf({ counts, total, perPerson, groups: groupCounts(candidates) })} />

      {flash}

      <FilterBar
        action="/review"
        params={params}
        portals={portalList}
        selected={filters.portals}
        tags={tagChoices}
        tag={filters.tag}
        state={filters.state}
        menus={[{ label: "Verdict", param: "verdict", choices: VERDICT_CHOICES, value: filters.verdict }]}
        quick={quickPills("/review", params, quick, VIEW_QUICK[view], quickCounts)}
        chips={chips}
        clearHref={viewHome}
        summary={`${pages.pages > 1 ? `${pages.from} to ${pages.to} of ${pages.total} calls` : `${pages.total} ${pages.total === 1 ? "call" : "calls"}`}${order}`}
        add={<AddCall canAdd={Boolean(viewer)} />}
      />

      <section>
        {rows.length === 0 ? (
          <div className="empty">
            <p className="title">{emptyTitle(view, filtered, perPerson)}</p>
            <p className="muted">
              {view === "unsure"
                ? "Choose Unsure in a call's Decide menu to hold it for the team; deciding it takes it off this list."
                : <>New yes and maybe calls land here after each scan.{" "}
                  {perPerson
                    ? "A call leaves your list when you decide it and stays on everyone else's until they do."
                    : "Deciding takes a call off this list."}</>}{" "}
              {filtered ? <a href={viewHome}>Clear all</a> : <>Change a call&apos;s decision on <a href="/calls">All calls</a>.</>}
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="calls-table">
              <thead>
                <tr>
                  <HeaderCell
                    label="Call"
                    sort={sortLink("/review", params, filters.sort, "title", viewSort)}
                    menu={{
                      sorts: sortChoices("/review", params, filters.sort, "title", viewSort),
                      search: search("q", "Search titles, Enter to apply"),
                      active: Boolean(filters.q),
                    }}
                  />
                  {show("votes") ? (
                    <HeaderCell
                      label="Votes"
                      sort={sortLink("/review", params, filters.sort, "verdict", viewSort)}
                      menu={{
                        sorts: [...(scored ? sortChoices("/review", params, filters.sort, "fit", viewSort) : []), ...sortChoices("/review", params, filters.sort, "verdict", viewSort)],
                        hide: { page: "queue", key: "votes" },
                      }}
                    />
                  ) : null}
                  {show("description") ? (
                    <HeaderCell
                      label="Summary description"
                      className="wide"
                      menu={{ search: search("desc", "Search descriptions, Enter to apply"), active: Boolean(filters.desc), hide: { page: "queue", key: "description" } }}
                    />
                  ) : null}
                  {show("reason") ? (
                    <HeaderCell
                      label="AI reason"
                      className="wide"
                      menu={{ search: search("why", "Search reasons, Enter to apply"), active: Boolean(filters.why), hide: { page: "queue", key: "reason" } }}
                    />
                  ) : null}
                  {show("due") ? (
                    <HeaderCell
                      label="Due"
                      sort={sortLink("/review", params, filters.sort, "due", viewSort)}
                      menu={{ sorts: sortChoices("/review", params, filters.sort, "due", viewSort), hide: { page: "queue", key: "due" } }}
                    />
                  ) : null}
                  {show("seen") || view === "unsure" ? (
                    <HeaderCell
                      label={view === "unsure" ? "Held by" : "First seen"}
                      sort={view === "unsure" ? undefined : sortLink("/review", params, filters.sort, "seen", viewSort)}
                      menu={view === "unsure" ? { hide: { page: "queue", key: "seen" } }
                        : { sorts: sortChoices("/review", params, filters.sort, "seen", viewSort), hide: { page: "queue", key: "seen" } }}
                    />
                  ) : null}
                  <HeaderCell label="Decide" className="decide" />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const callVotes = votes.get(r.id) ?? [];
                  const notes = notesByPerson(r.human_notes, nameOf);   // each person's notes, shown beside their vote
                  const verdicts = verdictsFor(judged.get(r.id), r.ai_verdict, r.ai_reasoning);
                  const rank = top.ids.indexOf(r.id);   // its place in the Monday brief's Top 10, if it has one
                  const draft = drafts.get(r.id);
                  return [
                    <tr key={r.id} id={rowAnchor(r.id)} data-call-id={r.id}>
                      <CallCell
                        row={r}
                        tags={show("tags") ? (tagsFor.get(r.id) ?? []) : []}
                        details={show("details")}
                        reason={show("reason") ? r.ai_reasoning : null}
                        topRank={rank >= 0 ? rank + 1 : undefined}
                        draft={draft ? <DraftBadge draft={draft} nameOf={nameOf} /> : null}
                      />
                      {show("votes") ? (
                        <VotesCell
                          callId={r.id}
                          verdicts={verdicts}
                          votes={perPerson ? callVotes.map((v) => ({ ...v, person: label(v.person) })) : null}
                          notes={notes}
                          tz={tz}
                          fit={r}
                        />
                      ) : null}
                      {show("description") ? <DescriptionCell portal={r.portal} description={r.description} extra={r.extra} summary={r.ai_summary} /> : null}
                      {show("reason") ? <td className="reason wide">{r.ai_reasoning ?? ""}</td> : null}
                      {show("due") ? <DueCell due={r.due_date} daysLeft={r.days_left} extra={r.extra} tz={tz} /> : null}
                      {show("seen") || view === "unsure" ? (   // Held by shows on Unsure whatever First seen's setting (CV5)
                        view === "unsure" ? (
                          <td className="held-by">
                            {(held.get(r.id) ?? []).map((h) => (
                              <div key={h.person} className="held">
                                <span className="who">{h.person}</span>
                                <span className="meta when">{formatTime(h.at, tz)}</span>
                                {h.note ? <p className="held-note">{h.note}</p> : null}
                              </div>
                            ))}
                          </td>
                        ) : <td className="when">{formatTime(r.first_seen_at, tz)}</td>
                      ) : null}
                      <DecideCell
                        call={r}
                        mode="waiting"
                        viewer={viewer}
                        yours={yourVote(callVotes, viewer)}
                        eligible
                        decidedBy=""
                        returnTo={returnTo}
                        keep={perPerson || Boolean(r.human_status)}
                        note={show("note")}
                        tz={tz}
                        draft={draft}
                        drafting={readiness !== "not set up"}
                        start={{ portal: r.portal, due: formatDue(r.due_date, tz), format: draftFormat(r.type), block: draftBlock(r) }}
                        askReason={asksReason(r.ai_verdict)}
                        rateFit
                        fit={lastFit.get(r.id) ?? null}
                      />
                    </tr>,
                    <ReasonsPanel
                      key={`reasons-${r.id}`}
                      callId={r.id}
                      colSpan={colSpan}
                      verdicts={verdicts}
                      sources={detailSources(callDetails(r), deadlineNote(r.extra))}
                      fit={r}
                      rank={rank >= 0 ? { place: rank + 1, daysLeft: r.days_left } : null}
                      open={false}
                    />,
                  ];
                })}
              </tbody>
            </table>
          </div>
        )}
        <PageLinks pager={pages} />
      </section>
    </Shell>
  );
}
