import type { Metadata } from "next";
import { saveFitRatingAction } from "@/app/actions";
import { AutomationCards } from "@/components/AutomationCards";
import { FitFind } from "@/components/FitFind";
import { FitNote } from "@/components/FitNote";
import { FitSlider } from "@/components/FitSlider";
import { PersonName } from "@/components/PersonName";
import { preloadShell, Shell } from "@/components/Shell";
import { TopTabs } from "@/components/TopTabs";
import { FitText, Flash, Fold, InfoTip, StateWord, TitleLink } from "@/components/bits";
import { arrangeFitRows, buildFitRows, fitRulesLines, pickFitSort, scaleLine, SECTIONS, type FitRow, type FitSort, type Mix } from "@/lib/fitratings";
import { choiceLabel, disagreements, weekCounts, weekLine } from "@/lib/fitreview";
import { formatTime } from "@/lib/format";
import { labeler, timeZone } from "@/lib/me";
import { displayPerson } from "@/lib/people";
import { fitOverview, fitRatingInputs, fitRatingsThisWeek, type WeekFitRating } from "@/lib/queries";
import { firstParam } from "@/lib/text";
import { STATUS_LABELS, isDecision } from "@/lib/values";
import { allowlist } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Fit settings" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const BANDS = ["strong", "possible", "weak", "ruled out"];

export default async function FitRatingsPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("automation");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const [inputs, overview, tz, week, label] = await Promise.all([fitRatingInputs(), fitOverview(), timeZone(), fitRatingsThisWeek(), labeler()]);
  const rows = inputs ? buildFitRows(inputs) : [];
  const users = allowlist();
  const nameOf = (by: string) => label(displayPerson(by, users));
  const query = firstParam(sp.q, 100);   // find and sort the rows (Task 3, 18 Nov 2026)
  const sort = pickFitSort(firstParam(sp.sort, 20));
  const bands = overview ? BANDS.filter((b) => overview.bands[b]).map((b) => `${overview.bands[b]} ${b}`).join(", ") : "";
  const job = overview?.job;
  const status = job && (job.state === "queued" || job.state === "working")   // the scores' status, in the lead (David, 9 Nov 2026)
    ? "Scoring again with the latest ratings, done within about a minute."
    : job?.finished_at
      ? `Scores last updated ${formatTime(job.finished_at, tz)}; a change here updates them within about a minute.`
      : "A change here updates the scores within about a minute.";
  // The rest of the intro and the rules behind the heading's \u24d8 (sitewide v2, AV4; SV7).
  const intro = [
    "Every call's fit score is built from these, with its primary focus (the work that is most of what the buyer wants) counting most; anything not rated counts as Neutral.",
    "Slide a rating from Never to Core: it saves when you let go, Clear sets it back to not rated, and a note saves as you type.",
    ...(bands ? [`Open calls now: ${bands}.`] : []),
    ...fitRulesLines(),
  ];

  return (
    <Shell section="automation">
      <AutomationCards current="fit" />
      <h1 className="ws-heading fit-head">
        Fit settings
        <InfoTip label="How the fit score works" text={intro.map((line) => `\u2022 ${line}`).join("\n")} />
      </h1>
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      <div className="lead-line">
        <p className="muted">How well each tag, keyword and NAICS code fits Velocity. {status}</p>
      </div>

      {!inputs ? (
        <div className="empty">
          <p className="title">Fit ratings need migration 013.</p>
          <p className="muted">
            Run <code>python -m ledger.migrate</code> against the live database, then reload this page.
          </p>
        </div>
      ) : (
        <>
          <p className="fit-scale" aria-label="The rating scale">
            {scaleLine().map((s, i) => (
              <span key={s.label}>
                {i ? " \u00b7 " : ""}
                <b>{s.label}</b> {s.text}
              </span>
            ))}
          </p>
          <Disagreements ratings={week} nameOf={nameOf} />
          <FitFind query={query} sort={sort} />
          <TopTabs
            param="section"
            label="Fit rating sections"
            className="fit-tabs segmented-tabs"
            initial={firstParam(sp.section, 20)}
            tabs={SECTIONS.map((s) => {   // one section at a time (David, 9 Nov 2026)
              const own = arrangeFitRows(rows.filter((r) => r.section === s.key), query, sort);
              const open = own.filter((r) => !r.rating).length;
              return {
                key: s.key,
                label: s.label,
                count: own.length,
                badge: open ? <span className="ws-tag tone-accent">{open} not rated</span> : undefined,   // a small yellow tag (SV1, AV4)
                note: `Each rating counts ${s.question.charAt(0).toLowerCase()}${s.question.slice(1)}. ${s.hint ?? ""}`.trim(),
                panel: <FitSectionTable section={s} rows={own} tz={tz} query={query} sort={sort} />,
              };
            })}
          />
        </>
      )}
    </Shell>
  );
}

/** One section's table, the panel of its tab. */
function FitSectionTable({ section: s, rows, tz, query, sort }: {
  section: (typeof SECTIONS)[number];
  rows: FitRow[];
  tz: string;
  query: string;
  sort: FitSort;
}) {
  return (
    <section id={s.key} className="fit-section" aria-label={s.label}>
      <div className="table-wrap">
        <table className="fit-table">
          <thead>
            <tr>
              <th aria-sort={sort === "name" ? "ascending" : undefined}>
                <HeadHelp label={s.label} tip={`What is being rated, what it covers, and example calls. ${s.question}.`} />
              </th>
              <th className="fit-rating-col" aria-sort={sort === "rating" ? "descending" : undefined}>
                <HeadHelp label="Rating and note" tip={RATING_TIP} />
              </th>
              <th className="num" aria-sort={sort === "calls" ? "descending" : undefined}>
                <HeadHelp label="Calls" tip={s.key === "work" ? CALLS_WORK_TIP : CALLS_TIP} />
              </th>
              <th><HeadHelp label="Judges (yes, maybe, no)" tip={JUDGES_TIP} /></th>
              <th><HeadHelp label="Team" tip={TEAM_TIP} /></th>
            </tr>
          </thead>
          <tbody>
            {rows.length ? (
              rows.map((row) => <FitRatingRow key={row.key} row={row} tz={tz} focus={s.key === "work"} />)
            ) : (
              <tr className="fit-none">
                <td colSpan={5} className="muted">
                  {query ? `Nothing in ${s.label} matches “${query}”.` : `Nothing in ${s.label} yet.`}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const CALLS_TIP = "How many calls the keyword filter kept that carry this.";
const CALLS_WORK_TIP = "How many calls the keyword filter kept that carry this capability area, and below, how many of them a judge named it " +
  "the primary focus of: the work that is most of what the buyer wants. A Never rules a call out only when this is its primary focus.";
const JUDGES_TIP = "Claude's and Grok's newest verdicts on those calls: how many yes, maybe and no.";
const TEAM_TIP = "What the team decided on those calls: Pursue, Not relevant, Submitted or Dismissed.";
const RATING_TIP = "How well this fits Velocity, from Never to Core; every call's fit score is built from these. The rating saves " +
  "when you let go of the slider, and the note, which says why, saves as you type.";

/** A column header that explains itself on hover, or on keyboard focus through the TooltipController (David, 9 Nov 2026). */
function HeadHelp({ label, tip }: { label: string; tip: string }) {
  return (
    <span className="th-help" title={tip} tabIndex={0}>
      {label}
    </span>
  );
}

function FitRatingRow({ row, tz, focus }: { row: FitRow; tz: string; focus: boolean }) {
  return (
    <tr id={row.key}>
      <td className="fit-item">
        <span className="fit-name">{row.name}</span>
        {row.kind === "notice" ? <span className="badge tone-none">notice type</span> : null}
        {row.rating ? null : <span className="badge tone-grey">not rated</span>}
        {row.covers ? <div className="meta">{row.covers}</div> : null}
        {row.codes.length ? (
          <ul className="fit-codes">
            {row.codes.map((c) => <li key={c.code}><code>{c.code}</code> {c.title} <span className="muted">{c.calls}</span></li>)}
          </ul>
        ) : null}
        {row.examples.length ? (
          <details className="fit-examples">
            <summary>Examples</summary>
            <ul>
              {row.examples.map((x) => (
                <li key={x.id}>
                  {x.url ? <a href={x.url} target="_blank" rel="noreferrer">{x.title}</a> : x.title}
                  <span className="muted"> Claude {x.claude ?? "not yet"}, Grok {x.grok ?? "not yet"}</span>
                  {x.team ? <> <StateWord value={x.team} /></> : null}
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </td>
      <td>
        <form action={saveFitRatingAction} className="fit-form">
          <input type="hidden" name="key" value={row.key} />
          <input type="hidden" name="name" value={row.name} />
          <FitSlider fitKey={row.key} name={row.name} rating={row.rating} />
          <FitNote id={`note-${row.key}`} name={row.name} note={row.note} rated={Boolean(row.rating)} />
          {row.changedBy ? (
            <div className="meta">
              Changed by <PersonName by={row.changedBy}>{row.changedBy}</PersonName>{row.changedAt ? `, ${formatTime(row.changedAt, tz)}` : ""}
            </div>
          ) : null}
        </form>
      </td>
      <td className="num">
        {row.calls}
        {focus ? (
          <div className="fit-focus" title={`${row.mainWork ?? 0} of these ${row.calls} calls have this as their primary focus`}>
            <span className="fit-focus-bar" aria-hidden="true">
              <span style={{ width: `${row.calls ? Math.round((100 * (row.mainWork ?? 0)) / row.calls) : 0}%` }} />
            </span>
            <span className="meta">{row.mainWork ?? 0} as primary focus</span>
          </div>
        ) : null}
      </td>
      <td className="fit-judges">
        <MixLine who="Claude" mix={row.claude} />
        <MixLine who="Grok" mix={row.grok} />
      </td>
      <td className="fit-team">
        {row.team.length
          ? row.team.map(([status, n]) => <div key={status}>{n} {isDecision(status) ? STATUS_LABELS[status] : status}</div>)
          : <span className="muted">none yet</span>}
      </td>
    </tr>
  );
}

function MixLine({ who, mix }: { who: string; mix: Mix }) {
  const total = mix[0] + mix[1] + mix[2];
  return (
    <div className="fit-mix">
      <span className="who">{who}</span>
      <span className="nums">{mix[0]}, {mix[1]}, {mix[2]}</span>
      <span className={total ? "bar" : "bar empty"} role="img" aria-label={`${who}: ${mix[0]} yes, ${mix[1]} maybe, ${mix[2]} no`}>
        {mix.map((n, i) => (n ? <span key={i} className={`seg seg-${i}`} style={{ flexGrow: n }} /> : null))}
      </span>
    </div>
  );
}

/**
 * Disagreements to review (FR2; moved here from the Fit review page, sitewide v2, AV4): this week's fit ratings that the fit
 * score contradicts (Good fit on a weak or ruled out call, or Not a fit on a strong one), with the call, its fit, who rated
 * it what and the note, under the week's counts. The weekly review of the fit ratings reads them; nothing changes a score.
 */
function Disagreements({ ratings, nameOf }: { ratings: WeekFitRating[]; nameOf: (by: string) => string }) {
  const band = new Map(ratings.map((r) => [r.call_id, r.fit_band]));
  const against = disagreements(ratings, (id) => band.get(id) ?? null);
  return (
    <Fold className="fit-disagreements" name="Disagreements to review" hint={String(against.length)}>
      <p className="muted">
        A rating the fit score contradicts: good fit on a weak or ruled out call, or not a fit on a strong one. The ratings come
        from the Decide menu; the weekly review of the fit ratings reads them, and nothing changes a score on its own.
      </p>
      <p className="fit-week">{weekLine(weekCounts(ratings))}</p>
      {against.length ? (
        <ul className="fit-against">
          {against.map((r) => (
            <li key={`${r.call_id}-${r.given_by}`} data-call-id={r.call_id} data-person={r.given_by}>
              <TitleLink title={r.title} url={r.url} fallback={r.call_id} />
              <div className="meta">
                <FitText row={r} />
                <span>
                  {nameOf(r.given_by)}: {choiceLabel(r.rating)}
                </span>
              </div>
              {r.note ? <p className="muted">{r.note}</p> : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">None this week.</p>
      )}
    </Fold>
  );
}
