import type { Metadata } from "next";
import { saveFitRatingAction } from "@/app/actions";
import { AutomationCards } from "@/components/AutomationCards";
import { FitFind } from "@/components/FitFind";
import { FitNote } from "@/components/FitNote";
import { FitSlider } from "@/components/FitSlider";
import { PersonName } from "@/components/PersonName";
import { preloadShell, Shell } from "@/components/Shell";
import { TopTabs } from "@/components/TopTabs";
import { Flash, StateWord } from "@/components/bits";
import { arrangeFitRows, buildFitRows, FIT_POSSIBLE, FIT_STRONG, FIT_VALUES, FIT_WEIGHTS, pickFitSort, SECTIONS, SLIDER, type FitRow, type FitSort, type Mix } from "@/lib/fitratings";
import { formatTime } from "@/lib/format";
import { timeZone } from "@/lib/me";
import { fitOverview, fitRatingInputs } from "@/lib/queries";
import { firstParam } from "@/lib/text";
import { STATUS_LABELS, isDecision } from "@/lib/values";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Fit ratings" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const BANDS = ["strong", "possible", "weak", "ruled out"];

export default async function FitRatingsPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("automation");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const [inputs, overview, tz] = await Promise.all([fitRatingInputs(), fitOverview(), timeZone()]);
  const rows = inputs ? buildFitRows(inputs) : [];
  const unrated = rows.filter((r) => !r.rating).length;
  const query = firstParam(sp.q, 100);   // find and sort the rows (Task 3, 18 Nov 2026)
  const sort = pickFitSort(firstParam(sp.sort, 20));
  const bands = overview ? BANDS.filter((b) => overview.bands[b]).map((b) => `${overview.bands[b]} ${b}`).join(", ") : "";
  const job = overview?.job;
  const status = [   // the scores' status, at the end of the lead (David, 9 Nov 2026)
    bands ? `Open calls now: ${bands}.` : "",
    job && (job.state === "queued" || job.state === "working")
      ? "Scoring again with the latest ratings, done within about a minute."
      : job?.finished_at
        ? `Scores last updated ${formatTime(job.finished_at, tz)}; a change here updates them within about a minute.`
        : "A change here updates the scores within about a minute.",
    inputs && rows.length && !unrated ? "Everything is rated." : "",
  ].filter(Boolean).join(" ");

  return (
    <Shell section="automation">
      <h1 className="sr-only">Fit ratings</h1>
      <AutomationCards current="fit" />
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      <div className="lead-line">
        <p className="muted">
          How well each tag, keyword and NAICS code fits Velocity. Every call&apos;s fit score is built from these, with its
          primary focus (the work that is most of what the buyer wants) counting most, and anything not rated counts as
          Neutral. Slide a rating from Never to Core: it saves when you let go, Clear sets it back to not rated, and a note
          saves as you type. {status}
        </p>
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
          <ul className="fit-scale" aria-label="The rating scale">
            {SLIDER.map((s) => (
              <li key={s.key} className={`tone-${s.tone}`}>
                <b>{s.label}{s.points ? <span>{s.points}</span> : null}</b>
                {s.means}
              </li>
            ))}
          </ul>
          <FitRules />
          <FitFind query={query} sort={sort} />
          <TopTabs
            param="section"
            label="Fit rating sections"
            className="fit-tabs"
            initial={firstParam(sp.section, 20)}
            tabs={SECTIONS.map((s) => {   // one section at a time (David, 9 Nov 2026)
              const own = arrangeFitRows(rows.filter((r) => r.section === s.key), query, sort);
              const open = own.filter((r) => !r.rating).length;
              return {
                key: s.key,
                label: s.label,
                count: own.length,
                badge: open ? <span className="badge tone-accent">{open} not rated</span> : undefined,   // a not rated count: yellow (SV1)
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
 * How the fit score works (David, 18 Nov 2026), so anyone can review the rules: the weights, how each part reads the
 * ratings, the bands, what rules a call out and the caps. The numbers come from FIT_WEIGHTS, FIT_VALUES and the cutoffs,
 * which tests/test_fit.py holds equal to review/fit.py's.
 */
function FitRules() {
  const v = FIT_VALUES;
  return (
    <details className="fit-rules">
      <summary>How the fit score works</summary>
      <div className="fit-rules-body">
        <p>
          Each call scores 0 to 100. Every part counts the rating of what the call holds (Core {v.core}, Good {v.good},
          Neutral {v.neutral}, Poor {v.poor}, Never {v.never}) times the part&apos;s weight, so the primary focus counts
          most. Anything nobody rated counts as Neutral, so a call with nothing rated scores {FIT_POSSIBLE}.
        </p>
        <div className="table-wrap">
          <table className="fit-weights">
            <thead>
              <tr>
                <th>Part</th>
                <th className="num">Weight</th>
                <th>What it takes from the call</th>
              </tr>
            </thead>
            <tbody>
              {FIT_WEIGHTS.map((w) => (
                <tr key={w.key}>
                  <td>{w.part}</td>
                  <td className="num">{w.percent}%</td>
                  <td>{w.takes}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <ul>
          <li>
            <strong>Bands:</strong> strong is {FIT_STRONG} and up, possible is {FIT_POSSIBLE} to {FIT_STRONG - 1}, and weak is
            below {FIT_POSSIBLE}.
          </li>
          <li>
            <strong>Ruled out (score 0):</strong> a Never on the call&apos;s primary focus (only when every judge&apos;s choice is
            rated Never), on its type, or on its NAICS code. A Never on a customer, an access tag or a keyword only lowers
            the score.
          </li>
          <li>
            <strong>Caps:</strong> when both judges say no, the score stops at {FIT_POSSIBLE - 1}, weak, since a verdict reads
            the whole call. A Direct to Phase II topic stops at {FIT_STRONG - 1}, possible: it is open only with Phase I-level
            work Velocity did itself.
          </li>
          <li>
            <strong>No score yet:</strong> until a judge names the call&apos;s primary focus.
          </li>
          <li>
            Each call&apos;s reasons panel shows its own parts under Why this score. The Top 10 ranks the judges&apos; yeses
            first, then what closes within 60 days, then this score.
          </li>
        </ul>
      </div>
    </details>
  );
}
