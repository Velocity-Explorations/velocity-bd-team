import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { CallCell, DescriptionCell, DueCell, VotesCell } from "@/components/CallCells";
import { DecideCell } from "@/components/DecideCell";
import { DraftBadge } from "@/components/DraftBadge";
import { FilterBar } from "@/components/FilterBar";
import { HeaderCell } from "@/components/HeaderCell";
import { RankingTable } from "@/components/RankingTable";
import { ReasonsPanel } from "@/components/RowPanels";
import { preloadShell, Shell } from "@/components/Shell";
import { ShowTop } from "@/components/ShowTop";
import { ViewCards } from "@/components/ViewCards";
import { Flash, PageLinks } from "@/components/bits";
import { shows } from "@/lib/columns";
import { asksReason, rowAnchor, yourVote } from "@/lib/decide";
import { callDetails, deadlineNote } from "@/lib/details";
import { detailSources } from "@/lib/description";
import {
  choiceLinks, filterHref, JUDGE_CHOICES, PAGE_SIZE, pageHref, pager, pickMany, pickPage, pickSort, pickState, sortChoices, sortLink, sortParams, stateParam,
  type Params, type Sort,
} from "@/lib/filters";
import { formatDue, formatTime } from "@/lib/format";
import { dayMonth } from "@/lib/home";
import { pickJudgeFilter, verdictsFor, type JudgeFilter } from "@/lib/judges";
import { aliasesFor, displayPerson } from "@/lib/people";
import {
  countCalls,
  decisionsOn,
  draftsFor,
  judgeAgreement,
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
  DEFAULT_TOP, groupCounts, HOW_THE_RANK_IS_BUILT, pickGroup, pickTop, poolCounts, RANK_TABS, rankSummary, topRanked,
} from "@/lib/ranking";
import { votesByCall } from "@/lib/scoreboard";
import { defaultsRedirect, drafting, labeler, timeZone } from "@/lib/me";
import { draftBlock, draftFormat } from "@/lib/proposals";
import { hiddenColumns, queueMode } from "@/lib/settings";
import { tagsByCall } from "@/lib/tags";
import { firstParam, notesByPerson, votedHref } from "@/lib/text";
import { pickAllowed } from "@/lib/values";
import { callViewCards, DUE_SOON_DAYS, NEW_DAYS, pickCallView, pressedCard, viewJudges, VIEW_LABELS, type CallView } from "@/lib/views";
import { allowlist, currentViewer } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Needs review" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/** A view's own first sort: Due soon closing soonest first; the rest newest first. */
const VIEW_SORTS: Partial<Record<CallView, Sort>> = { "due-soon": { key: "due", dir: "asc" } };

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
    case "due-soon":
      return `Nothing waiting closes in the next ${DUE_SOON_DAYS} days.`;
    case "judges-agree":
      return "No waiting call where Claude and Grok agree.";
    case "judges-disagree":
      return "No waiting call where Claude and Grok disagree.";
    case "new":
      return "Nothing new this week.";
    default:
      return perPerson ? "Nothing waiting for you." : "Nothing waiting for a decision.";
  }
}

/**
 * Needs review and its views (PRO-570, PRO-571, PRO-572): the calls waiting for the viewer, narrowed to Due soon, Judges
 * agree or disagree, or New this week. Top 10 is the live ranking by fit score (Shaun's round, RK1 to RK6, PRO-894),
 * with its own tabs, table and cards; the Monday brief and /brief keep the brief's frozen ten.
 */
export default async function NeedsReviewPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("calls");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const withDefaults = await defaultsRedirect("/review", sp);
  if (withDefaults) redirect(withDefaults);
  const voted = firstParam(sp.voted, 300);   // the call just voted on, for the notice's link
  const view = pickCallView(sp.view);
  const scored = await hasFitScore();
  const viewSort: Sort | undefined = view === "needs-review" && scored ? { key: "fit", dir: "desc" } : VIEW_SORTS[view];   // best fit first (David, 6 Nov)
  const [portalList, tagChoices, top] = await Promise.all([portals(), tagOptions(), topTenIds()]);
  const asked = pickJudgeFilter(sp.judges);
  const filters = {
    view,
    ids: top.ids,
    portals: pickMany(sp.portal, portalList.map((p) => p.name)),
    state: pickState(sp.state, sp.open),
    sort: pickSort(sp.sort, sp.dir, scored ? ["fit", "seen", "due", "title", "verdict"] : ["seen", "due", "title", "verdict"], viewSort),
    judges: viewJudges(view, asked) as JudgeFilter,
    verdict: pickAllowed(sp.verdict, ["yes", "maybe"] as const),
    tier: pickAllowed(sp.tier, ["tight", "broad"] as const),
    tag: pickAllowed(sp.tag, tagChoices.map((t) => t.name)),
    q: firstParam(sp.q, 120),
    desc: firstParam(sp.desc, 120),
    why: firstParam(sp.why, 120),
  };
  // The view as link params: every bar control, header and decision keeps the rest of it.
  const columnParams: Params = {
    judges: view === "judges-agree" || view === "judges-disagree" ? "" : filters.judges,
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
  const cardsOf = (input: { counts: Awaited<ReturnType<typeof queueCounts>>; total: number; perPerson: boolean; groups: ReturnType<typeof groupCounts>;
    agreement: Awaited<ReturnType<typeof judgeAgreement>>; pressed: ReturnType<typeof pressedCard> }) =>
    callViewCards({
      current: input.pressed,
      params: barParams,
      counts: {
        "needs-review": input.counts.waiting,
        unsure: input.counts.unsure,
        top10: Math.min(DEFAULT_TOP, input.groups.proposals),
        "due-soon": input.counts.dueSoon,
        "judges-agree": input.counts.agree,
        "judges-disagree": input.counts.disagree,
        new: input.counts.fresh,
        all: input.total,
      },
      perPerson: input.perPerson,
      dueBy: dayMonth(new Date(now + DUE_SOON_DAYS * 24 * 3600 * 1000), tz),
      newSince: dayMonth(new Date(now - NEW_DAYS * 24 * 3600 * 1000), tz),
      pool: input.groups.all,
      agree: input.agreement,
    });
  const flash = <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} link={voted ? { href: votedHref(voted), label: "See everyone's votes on All calls" } : null} />;

  if (view === "top10") {
    // Calls, Top 10: the live ranking (RK1 to RK6). The pool holds open calls only, so the bar has no Open or closed.
    const [counts, total, agreement, candidates] = await Promise.all([
      queueCounts(filters, waitingFor),
      countCalls(filters),
      judgeAgreement(),
      rankingCandidates({ portals: filters.portals, tag: filters.tag }),
    ]);
    const tab = pickGroup(firstParam(sp.group, 20));
    const topN = pickTop(firstParam(sp.top, 4));
    const groups = groupCounts(candidates);
    const shown = topRanked(candidates, tab, topN);
    const pool = poolCounts(candidates, new Date(now - NEW_DAYS * 24 * 3600 * 1000).toISOString());   // New this week's window
    const feedbackFrom = viewer ? await rankFeedbackFrom(viewer, shown.map((r) => r.id)) : new Set<string>();
    const rankParams: Params = {
      view: "top10", portal: filters.portals, tag: filters.tag, group: tab === "proposals" ? "" : tab, top: topN === DEFAULT_TOP ? "" : String(topN),
    };
    const here = filterHref("/review", rankParams);
    const feedbackOpen = firstParam(sp.feedback, 300);
    const filtered = filters.portals.length > 0 || Boolean(filters.tag);
    const kept: [string, string][] = [["view", "top10"], ...(tab === "proposals" ? [] : [["group", tab] as [string, string]]),
      ...filters.portals.map((p) => ["portal", p] as [string, string]), ...(filters.tag ? [["tag", filters.tag] as [string, string]] : [])];
    return (
      <Shell section="calls">
        <h1 className="sr-only">{VIEW_LABELS[view]}</h1>
        <ViewCards label="Calls views" cards={cardsOf({ counts, total, perPerson: waitingFor !== null, groups, agreement, pressed: "top10" })} />
        {flash}
        <nav className="top-tabs rank-tabs" aria-label="Call type">
          {RANK_TABS.map((t) => (
            <a key={t.key} className="top-tab" href={filterHref("/review", { ...rankParams, group: t.key === "proposals" ? "" : t.key })}
              aria-current={t.key === tab ? "page" : undefined}>
              <span className="top-tab-name">{t.label}</span>
              <span className="top-tab-count">{groups[t.key]}</span>
            </a>
          ))}
        </nav>
        <p className="top-note muted">
          Ranked across every open call nobody has decided, carried over and new. One fit score per call. A call drops off 7 days before it closes.
        </p>
        <FilterBar
          action="/review"
          params={rankParams}
          portals={portalList}
          selected={filters.portals}
          tags={tagChoices}
          tag={filters.tag}
          state="open"
          states={false}
          filtered={filtered}
          clearHref={filterHref("/review", { view: "top10", group: rankParams.group, top: rankParams.top })}
          summary={rankSummary(shown.length, groups[tab], tab)}
          settings={false}
          extra={<ShowTop action="/review" kept={kept} top={topN} />}
        />
        <section>
          {shown.length === 0 ? (
            <div className="empty">
              <p className="title">{emptyTitle(view, filtered, false)}</p>
              <p className="muted">
                The ranking holds open calls with a fit score that nobody has decided, more than 7 days from their deadline.{" "}
                {filtered ? <a href={filterHref("/review", { view: "top10" })}>Clear filters</a> : <>New calls join it after each scan.</>}
              </p>
            </div>
          ) : (
            <RankingTable
              rows={shown}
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
          <section className="content-card" aria-labelledby="rank-how">
            <h2 id="rank-how" className="content-card__label">How the rank is built</h2>
            <div className="content-card__body">
              <ul>
                {HOW_THE_RANK_IS_BUILT.map((line) => <li key={line}>{line}</li>)}
              </ul>
            </div>
          </section>
          <section className="content-card" aria-labelledby="rank-pool">
            <h2 id="rank-pool" className="content-card__label">This week&apos;s pool</h2>
            <div className="content-card__body">
              <div className="stat-cells four">
                <div><b>{pool.carriedOver}</b><span>carried over</span></div>
                <div><b>{pool.fresh}</b><span>new this week</span></div>
                <div><b>{pool.dropped}</b><span>dropped, inside 7 days</span></div>
                <div><b>{pool.pursued}</b><span>pursued</span></div>
              </div>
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
  const [queue, counts, total, candidates, agreement, judged, decisions, tagRows, drafts, { readiness }] = await Promise.all([
    reviewQueue(filters, waitingFor, limits),
    queueCounts(filters, waitingFor),
    countCalls(filters),
    rankingCandidates({ portals: filters.portals, tag: filters.tag }),
    judgeAgreement(),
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
  const returnTo = pageHref("/review", params, page);   // a decision comes back to this page
  const filtered = Object.values({ ...barParams, ...columnParams }).some((value) => value.length > 0);
  const order = sp.sort !== undefined ? "" : view === "due-soon" ? ", closing soonest first" : viewSort?.key === "fit" ? ", best fit first" : ", newest first";
  const viewHome = view === "needs-review" ? "/review" : `/review?view=${view}`;
  const keywords = Boolean(filters.q || filters.desc || filters.why);
  const pressed = keywords ? null : pressedCard(view, { judges: columnParams.judges as string, verdict: filters.verdict, tier: filters.tier });
  const colSpan = 2 + ["votes", "description", "reason", "due", "seen"].filter((key) => show(key)).length;
  const search = (name: "q" | "desc" | "why", placeholder: string) => ({ action: "/review", name, value: filters[name], params, placeholder });

  return (
    <Shell section="calls">
      <h1 className="sr-only">{VIEW_LABELS[view]}</h1>
      <ViewCards label="Calls views" cards={cardsOf({ counts, total, perPerson, groups: groupCounts(candidates), agreement, pressed })} />

      {flash}

      <FilterBar
        action="/review"
        params={params}
        portals={portalList}
        selected={filters.portals}
        tags={tagChoices}
        tag={filters.tag}
        state={filters.state}
        filtered={filtered}
        clearHref={viewHome}
        summary={`${pages.pages > 1 ? `${pages.from} to ${pages.to} of ${pages.total} calls` : `${pages.total} ${pages.total === 1 ? "call" : "calls"}`}${order}`}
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
              {filtered ? <a href={viewHome}>Clear filters</a> : <>Change a call&apos;s decision on <a href="/calls">All calls</a>.</>}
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
                        active: Boolean(filters.verdict || columnParams.judges),
                        groups: [
                          { title: "Claude's verdict", items: choiceLinks("/review", params, "verdict", VERDICT_CHOICES, filters.verdict) },
                          ...(view === "judges-agree" || view === "judges-disagree"
                            ? []
                            : [{ title: "Judges", items: choiceLinks("/review", params, "judges", JUDGE_CHOICES, filters.judges) }]),
                        ],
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
                  {show("seen") ? (
                    <HeaderCell
                      label="First seen"
                      sort={sortLink("/review", params, filters.sort, "seen", viewSort)}
                      menu={{ sorts: sortChoices("/review", params, filters.sort, "seen", viewSort), hide: { page: "queue", key: "seen" } }}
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
                      {show("seen") ? <td className="when">{formatTime(r.first_seen_at, tz)}</td> : null}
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
