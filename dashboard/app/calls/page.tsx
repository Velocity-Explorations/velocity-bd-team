import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AddCall } from "@/components/AddCall";
import { CallCell, DescriptionCell, DueCell, VotesCell } from "@/components/CallCells";
import { DecideCell } from "@/components/DecideCell";
import { DraftBadge } from "@/components/DraftBadge";
import { FilterBar } from "@/components/FilterBar";
import { HeaderCell } from "@/components/HeaderCell";
import { ReasonsPanel } from "@/components/RowPanels";
import { preloadShell, Shell } from "@/components/Shell";
import { ViewCards } from "@/components/ViewCards";
import { Flash, PageLinks, StateWord } from "@/components/bits";
import { shows } from "@/lib/columns";
import { asksReason, rowAnchor, yourVote } from "@/lib/decide";
import { callDetails, deadlineNote } from "@/lib/details";
import { detailSources } from "@/lib/description";
import {
  PAGE_SIZE, pageHref, pager, pickMany, pickPage, pickSort, pickState, showing, sortChoices, sortLink, sortParams, stateParam, withoutFilter,
  type Chip, type Params,
} from "@/lib/filters";
import { formatDue, formatTime } from "@/lib/format";
import { dayMonth } from "@/lib/home";
import { verdictsFor, type JudgeFilter } from "@/lib/judges";
import { aliasesFor, displayPerson } from "@/lib/people";
import {
  callsQuickCounts,
  callsPage,
  rankingCandidates,
  decisionsOn,
  draftsFor,
  fitReviewRatingsOn,
  latestJudgments,
  listCalls,
  portals,
  queueCounts,
  tagOptions,
  tagsOn,
  topTenIds,
  type CallFilters,
  hasFitScore,
} from "@/lib/queries";
import { votesByCall } from "@/lib/scoreboard";
import { defaultsRedirect, drafting, labeler, timeZone } from "@/lib/me";
import { draftBlock, draftFormat } from "@/lib/proposals";
import { hiddenColumns, queueMode } from "@/lib/settings";
import { tagsByCall } from "@/lib/tags";
import { firstParam, notesByPerson } from "@/lib/text";
import { FILTER_RESULTS, HUMAN_STATUSES, pickAllowed, VERDICTS } from "@/lib/values";
import { DEFAULT_TOP, groupCounts } from "@/lib/ranking";
import { callViewCards, pickQuick, QUICK_LABELS, quickJudges, quickPills, VIEW_QUICK } from "@/lib/views";
import { allowlist, currentViewer } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "All calls" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const FILTER_CHOICES = [{ value: "", label: "Any" }, ...FILTER_RESULTS.map((v) => ({ value: v, label: v === "kept" ? "passed" : v }))];
const VERDICT_CHOICES = [{ value: "", label: "Any" }, ...VERDICTS.map((v) => ({ value: v, label: v })), { value: "none", label: "not reviewed" }];
/** The Decision menu (CV2): Unsure picks the calls someone holds as Unsure, as the Unsure view does. */
const STATUS_CHOICES = [
  { value: "", label: "Any" },
  { value: "none", label: "undecided" },
  { value: "pursue", label: "Pursue" },
  { value: "not_relevant", label: "Not relevant" },
  { value: "unsure", label: "Unsure" },
  { value: "submitted", label: "Submitted" },
  { value: "dismissed", label: "Dismissed" },
];

/**
 * All calls (PRO-571, PRO-572): every call the scanner has seen, the filter's rejects included, newest
 * first, PAGE_SIZE at a time. Its columns: Call, Filter, Votes, Description, AI reason, Due, First seen,
 * Decide. A decision here changes the call's (the newest wins), and every person's is kept.
 */
export default async function CallsPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("calls");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const withDefaults = await defaultsRedirect("/calls", sp);
  if (withDefaults) redirect(withDefaults);
  const [portalList, tagChoices, top, scored] = await Promise.all([portals(), tagOptions(), topTenIds(), hasFitScore()]);
  const quick = pickQuick(sp.quick, VIEW_QUICK.all);
  const filters: CallFilters = {
    portals: pickMany(sp.portal, portalList.map((p) => p.name)),
    state: pickState(sp.state, sp.open),
    sort: pickSort(sp.sort, sp.dir, scored ? ["fit", "seen", "due", "title", "verdict", "decision", "filter"] : ["seen", "due", "title", "verdict", "decision", "filter"]),
    judges: quickJudges(quick) as JudgeFilter,
    quick,
    filterResult: pickAllowed(sp.filter_result, FILTER_RESULTS),
    verdict: pickAllowed(sp.verdict, [...VERDICTS, "none"] as const),
    status: pickAllowed(sp.status, [...HUMAN_STATUSES, "none", "unsure"] as const),
    q: firstParam(sp.q, 120),
    desc: firstParam(sp.desc, 120),
    why: firstParam(sp.why, 120),
    tag: pickAllowed(sp.tag, tagChoices.map((t) => t.name)),
  };
  const viewer = await currentViewer();
  const users = allowlist();
  const waitingFor = queueMode() === "each" && viewer ? aliasesFor(viewer, users) : null;
  // The view as link params: every bar control, header and decision keeps the rest of it.
  // Open is the page's default (PRO-923), so it stays out of the links and does not count as a filter.
  const barParams: Params = { portal: filters.portals, state: stateParam(filters.state), tag: filters.tag };
  const params: Params = {
    q: filters.q ?? "",
    desc: filters.desc ?? "",
    why: filters.why ?? "",
    ...barParams,
    quick,
    filter_result: filters.filterResult,
    verdict: filters.verdict,
    status: filters.status,
    ...sortParams(filters.sort),
  };
  const page = pickPage(sp.page);
  const offset = (page - 1) * PAGE_SIZE;
  const onPage = callsPage(filters, PAGE_SIZE, offset);   // the per-row reads run beside the rows, not after them
  const [{ rows, total }, counts, candidates, quickCounts, judged, decisions, tagRows, drafts, { readiness }] = await Promise.all([
    listCalls(filters, PAGE_SIZE, offset),
    queueCounts(filters, waitingFor),
    rankingCandidates({ portals: filters.portals, tag: filters.tag }),
    callsQuickCounts(filters),
    latestJudgments(onPage),
    decisionsOn(onPage),
    tagsOn(onPage),
    draftsFor(onPage),
    drafting(),
  ]);
  const pages = pager("/calls", params, page, total);
  // A page past the last (the list shrank since the link was made) opens the last, keeping the notice.
  if (page > pages.pages) {
    redirect(pageHref("/calls", { ...params, notice: firstParam(sp.notice, 300), error: firstParam(sp.error, 300) }, pages.pages));
  }
  const tagsFor = tagsByCall(tagRows);
  // The viewer's last fit rating on each call, checked in its Decide menu (CV4).
  const mine = new Set(viewer ? aliasesFor(viewer, users) : []);
  const lastFit = new Map<string, string>();
  for (const rating of await fitReviewRatingsOn(rows.map((r) => r.id))) {   // newest first
    if (mine.has(rating.given_by) && !lastFit.has(rating.call_id)) lastFit.set(rating.call_id, rating.rating);
  }
  const tz = await timeZone();
  const show = shows(await hiddenColumns(), "calls");   // the columns chosen in Table settings
  const label = await labeler();
  const nameOf = (by: string | null) => label(displayPerson(by, users));
  const votes = votesByCall(decisions, (by) => displayPerson(by, users));   // by the name decisions are recorded under
  const choiceLabel = (choices: { value: string; label: string }[], value: string) => choices.find((c) => c.value === value)?.label ?? value;
  const chips: Chip[] = [   // the filters in force (SV4)
    ...filters.portals.map((p) => ({ kind: "Portal", value: p, href: withoutFilter("/calls", params, "portal", p) })),
    ...(filters.tag ? [{ kind: "Tag", value: filters.tag, href: withoutFilter("/calls", params, "tag") }] : []),
    ...(filters.state !== "open" ? [{ kind: "Calls", value: filters.state, href: withoutFilter("/calls", params, "state") }] : []),
    ...(filters.verdict ? [{ kind: "Verdict", value: choiceLabel(VERDICT_CHOICES, filters.verdict), href: withoutFilter("/calls", params, "verdict") }] : []),
    ...(filters.status ? [{ kind: "Decision", value: choiceLabel(STATUS_CHOICES, filters.status), href: withoutFilter("/calls", params, "status") }] : []),
    ...(filters.filterResult ? [{ kind: "Filter result", value: filters.filterResult, href: withoutFilter("/calls", params, "filter_result") }] : []),
    ...quick.map((q) => ({ kind: "Quick filter", value: QUICK_LABELS[q], href: withoutFilter("/calls", params, "quick", q) })),
    ...(filters.q ? [{ kind: "Search", value: filters.q, href: withoutFilter("/calls", params, "q") }] : []),
    ...(filters.desc ? [{ kind: "Description", value: filters.desc, href: withoutFilter("/calls", params, "desc") }] : []),
    ...(filters.why ? [{ kind: "AI reason", value: filters.why, href: withoutFilter("/calls", params, "why") }] : []),
  ];
  const filtered = chips.length > 0;
  const returnTo = pageHref("/calls", params, page);   // a decision comes back to this page
  const now = Date.now();
  const colSpan = 2 + ["filter", "votes", "description", "reason", "due", "seen"].filter((key) => show(key)).length;
  const search = (name: "q" | "desc" | "why", placeholder: string) => ({ action: "/calls", name, value: filters[name] ?? "", params, placeholder });

  return (
    <Shell section="calls">
      <h1 className="sr-only">All calls</h1>
      <ViewCards
        label="Calls views"
        cards={callViewCards({
          current: "all",
          params: barParams,
          counts: {
            "needs-review": counts.waiting,
            unsure: counts.unsure,
            top10: Math.min(DEFAULT_TOP, groupCounts(candidates).proposals),
            all: total,
          },
          perPerson: Boolean(waitingFor),
          pool: groupCounts(candidates).all,
        })}
      />

      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />

      <FilterBar
        action="/calls"
        params={params}
        portals={portalList}
        selected={filters.portals}
        tags={tagChoices}
        tag={filters.tag}
        state={filters.state}
        search={filters.q}
        menus={[
          { label: "Verdict", param: "verdict", choices: VERDICT_CHOICES, value: filters.verdict },
          { label: "Decision", param: "status", choices: STATUS_CHOICES, value: filters.status },
          { label: "Filter result", param: "filter_result", choices: FILTER_CHOICES, value: filters.filterResult },
        ]}
        quick={quickPills("/calls", params, quick, VIEW_QUICK.all, quickCounts)}
        chips={chips}
        clearHref="/calls"
        summary={showing(pages)}
        add={<AddCall canAdd={Boolean(viewer)} />}
      />

      <section>
        {rows.length === 0 ? (
          <div className="empty">
            <p className="title">{filtered ? "No calls match these filters." : "The ledger has no calls yet."}</p>
            <p className="muted">
              {filtered ? <a href="/calls">Clear all</a> : "Calls appear after the first scan (python run.py)."}
            </p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="calls-table">
              <thead>
                <tr>
                  <HeaderCell
                    label="Call"
                    sort={sortLink("/calls", params, filters.sort, "title")}
                    menu={{ sorts: sortChoices("/calls", params, filters.sort, "title"), search: search("q", "Search titles, Enter to apply"), active: Boolean(filters.q) }}
                  />
                  {show("filter") ? (
                    <HeaderCell
                      label="Filter"
                      sort={sortLink("/calls", params, filters.sort, "filter")}
                      menu={{
                        sorts: sortChoices("/calls", params, filters.sort, "filter"),
                        hide: { page: "calls", key: "filter" },
                      }}
                    />
                  ) : null}
                  {show("votes") ? (
                    <HeaderCell
                      label="Votes"
                      sort={sortLink("/calls", params, filters.sort, "verdict")}
                      menu={{
                        sorts: [...(scored ? sortChoices("/calls", params, filters.sort, "fit") : []), ...sortChoices("/calls", params, filters.sort, "verdict")],
                        hide: { page: "calls", key: "votes" },
                      }}
                    />
                  ) : null}
                  {show("description") ? (
                    <HeaderCell
                      label="Summary description"
                      className="wide"
                      menu={{ search: search("desc", "Search descriptions, Enter to apply"), active: Boolean(filters.desc), hide: { page: "calls", key: "description" } }}
                    />
                  ) : null}
                  {show("reason") ? (
                    <HeaderCell
                      label="AI reason"
                      className="wide"
                      menu={{ search: search("why", "Search reasons, Enter to apply"), active: Boolean(filters.why), hide: { page: "calls", key: "reason" } }}
                    />
                  ) : null}
                  {show("due") ? (
                    <HeaderCell
                      label="Due"
                      sort={sortLink("/calls", params, filters.sort, "due")}
                      menu={{ sorts: sortChoices("/calls", params, filters.sort, "due"), hide: { page: "calls", key: "due" } }}
                    />
                  ) : null}
                  {show("seen") ? (
                    <HeaderCell
                      label="First seen"
                      sort={sortLink("/calls", params, filters.sort, "seen")}
                      menu={{ sorts: sortChoices("/calls", params, filters.sort, "seen"), hide: { page: "calls", key: "seen" } }}
                    />
                  ) : null}
                  <HeaderCell
                    label="Decide"
                    className="decide"
                    sort={sortLink("/calls", params, filters.sort, "decision")}
                    menu={{
                      sorts: sortChoices("/calls", params, filters.sort, "decision"),
                    }}
                  />
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const notes = notesByPerson(r.human_notes, nameOf);   // each person's notes, shown beside their vote
                  const callVotes = votes.get(r.id) ?? [];
                  const verdicts = verdictsFor(judged.get(r.id), r.ai_verdict, r.ai_reasoning);
                  const rank = top.ids.indexOf(r.id);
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
                      {show("filter") ? (
                        <td>
                          <StateWord value={r.filter_result} />
                          {r.match_tier ? <div className="meta">{r.match_tier} tier</div> : null}
                          {r.filter_result === "rejected" && r.filter_reason ? <div className="meta">{r.filter_reason}</div> : null}
                        </td>
                      ) : null}
                      {show("votes") ? (
                        <VotesCell
                          callId={r.id}
                          verdicts={verdicts}
                          votes={callVotes.map((v) => ({ ...v, person: label(v.person) }))}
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
                        mode="all"
                        viewer={viewer}
                        yours={yourVote(callVotes, viewer)}
                        eligible={r.filter_result === "kept" && (r.ai_verdict === "yes" || r.ai_verdict === "maybe")}
                        decidedBy={nameOf(r.human_by)}
                        returnTo={returnTo}
                        keep={false}
                        note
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
