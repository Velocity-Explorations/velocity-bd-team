// Home's three content cards (Shaun's round, option A, spec H1, H2 and VC3, PRO-899): Qualified pipeline, Drafting, and
// Submitted and results. Each reads the ledger live through the same rules as the view its band opens, and records
// nothing (H5).

import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";
import { AutoSelect } from "@/components/AutoSelect";
import { draftsStarted, listSubmissions } from "@/components/Results";
import { FitText, InsetCards } from "@/components/bits";
import { rowAnchor } from "@/lib/decide";
import { daysLeftText, nextDueLine, unpursuedLead } from "@/lib/home";
import {
  inPeriod, measures, percent, periodChoices, periodStart, resultCounts, resultTone, submittedLine, type Period, type ResultWord,
} from "@/lib/outcomes";
import { sortIntoViews, type ProposalCall } from "@/lib/proposals";
import type { ProposalRow, RankingCall } from "@/lib/queries";
import { bandMix, DROP_DAYS, groupCounts, rankPool } from "@/lib/ranking";
import { stageCounts, stageLabel, stageTrack } from "@/lib/stages";

/** A band as a class name: "ruled out" becomes ruled-out. The fit bar's parts take SV1's greys from it. */
function bandSlug(band: string): string {
  return band.replace(/\s+/g, "-");
}

/** A draft due within this many days wears a warning badge. */
const SOON_DAYS = 7;
/** At most this many drafts list on the card; the rest are counted. */
const DRAFTS_SHOWN = 5;

function HomeCard(props: { id: string; label: string; href: string; foot: ReactNode; more: { href: string; label: string }; children: ReactNode }) {
  return (
    <section className="content-card home-card" data-card={props.id} aria-labelledby={`home-${props.id}`}>
      <a className="content-card__label home-band" href={props.href}>
        <h2 id={`home-${props.id}`}>{props.label}</h2>
        <ArrowRight aria-hidden="true" />
      </a>
      <div className="content-card__body">{props.children}</div>
      <div className="home-foot">
        <span className="muted">{props.foot}</span>
        <a className="home-more" href={props.more.href}>
          {props.more.label}
          <ArrowRight aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}

/** H2: the ranking pool by type, the proposals' fit mix, and the first five proposals by rank (RK1 to RK3). */
export function PipelineCard({ candidates }: { candidates: RankingCall[] }) {
  const counts = groupCounts(candidates);
  const proposals = rankPool(candidates, "proposals");
  const mix = bandMix(proposals);
  const top = proposals.slice(0, 5);
  return (
    <HomeCard id="pipeline" label="Qualified pipeline" href="/review?view=top10"
      foot={`A call drops off ${DROP_DAYS} days before it closes.`} more={{ href: "/review?view=top10", label: "Top 10 in Calls" }}>
      <p className="home-headline">
        <b>{counts.all}</b> <span>open calls nobody has decided, ranked by fit</span>
      </p>
      <InsetCards items={[   // SV5: each opens Calls, Top 10 on its group
        { key: "proposals", value: counts.proposals, label: "Proposals", href: "/review?view=top10",
          open: `${counts.proposals} proposals, open them in Top 10` },
        { key: "rfis", value: counts.rfis, label: "RFIs", href: "/review?view=top10&group=rfis",
          open: `${counts.rfis} RFIs, open them in Top 10` },
        { key: "events", value: counts.events, label: "Events", href: "/review?view=top10&group=events",
          open: `${counts.events} events, open them in Top 10` },
      ]} />
      <p className="field-label home-sub">Proposal fit</p>
      <div className="home-fit">
        <div className="home-fit-bar" role="img" aria-label={`Proposals by fit: ${mix.map((b) => `${b.count} ${b.band}`).join(", ")}`}>
          {mix.filter((b) => b.count).map((b) => <span key={b.band} className={`fit-${bandSlug(b.band)}`} style={{ flexGrow: b.count }} />)}
        </div>
        <p className="home-fit-keys">
          {mix.map((b) => <span key={b.band} className={`badge fit-key fit-${bandSlug(b.band)}`}>{b.count} {b.band}</span>)}
        </p>
      </div>
      <p className="field-label home-sub">Top 5 proposals</p>
      {top.length ? (
        <ol className="home-top">
          {top.map((c) => (
            <li key={c.id} data-call-id={c.id}>
              <span className="rank">{c.rank}</span>
              <div className="home-top-call">
                <a className="home-title" href={`/review?view=top10#${rowAnchor(c.id)}`}>{c.title || c.id}</a>
                <div className="meta">
                  {c.portal}
                  {c.days_left !== null ? ` · ${daysLeftText(c.days_left)}` : ""}
                </div>
              </div>
              <FitText row={c} />
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">No open proposal to rank yet.</p>
      )}
    </HomeCard>
  );
}

/** H2: the drafts by review stage (RS1), each with its due date, stage and blocker, and the top-ranked proposals nobody
 *  has pursued. */
export function DraftingCard({ rows, candidates, nameOf }: { rows: ProposalCall[]; candidates: RankingCall[]; nameOf: (by: string | null) => string }) {
  const drafts = sortIntoViews(rows).drafting;
  const stages = stageCounts(drafts.map((r) => r.review_stage));
  const next = nextDueLine(drafts.map((r) => r.days_left));
  const shown = drafts.slice(0, DRAFTS_SHOWN);
  const unpursued = rankPool(candidates, "proposals").slice(0, 2);
  const lead = unpursuedLead(unpursued.length);
  return (
    <HomeCard id="drafting" label="Drafting" href="/proposals?view=drafting" foot="Stages are set by hand for now."
      more={{ href: "/proposals?view=drafting", label: "Drafting in Proposals" }}>
      <p className="home-headline">
        <b>{drafts.length}</b> <span>{drafts.length === 1 ? "draft" : "drafts"} started, not submitted{next ? ` · ${next}` : ""}</span>
      </p>
      {stages.length ? <InsetCards perRow={3} items={stages.map((s) => ({ key: s.key, value: s.count, label: s.label }))} /> : null}
      {shown.length ? (
        <ul className="home-drafts">
          {shown.map((r) => (
            <li key={r.id} data-call-id={r.id}>
              <div className="home-draft-head">
                <a className="home-title" href={`/proposals/${encodeURIComponent(r.id)}`}>{r.title || r.id}</a>
                {r.days_left === null ? null : r.days_left >= 0 && r.days_left <= SOON_DAYS ? (
                  <span className="badge tone-warn">{daysLeftText(r.days_left)}</span>
                ) : (
                  <span className="muted">{daysLeftText(r.days_left)}</span>
                )}
              </div>
              <div className="meta">
                {[r.portal, r.type, r.owner ? nameOf(r.owner) : null].filter(Boolean).join(" · ")}
              </div>
              <div className="stage-track" role="img" aria-label={`Review stage: ${stageLabel(r.review_stage)}`}>
                {stageTrack(r.review_stage).map((g) => <span key={g.key} className={g.done ? "done" : undefined} title={g.label} />)}
              </div>
              <div className="stage-now">{stageLabel(r.review_stage)}</div>
              {r.blocker ? (
                <p className="home-blocker">
                  <span className="muted">Blocker</span> {r.blocker}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">No draft under way.</p>
      )}
      {drafts.length > shown.length ? <p className="muted">and {drafts.length - shown.length} more in Proposals, Drafting</p> : null}
      {lead ? (
        <p className="home-note">
          <span className="notice-word">Note</span>{" "}
          <span>
            {lead}{" "}
            {unpursued.map((c, i) => (
              <span key={c.id}>
                {i ? " and " : ""}
                <a href={`/review?view=top10#${rowAnchor(c.id)}`}>{c.title || c.id}</a>
              </span>
            ))}
            .
          </span>
        </p>
      ) : null}
    </HomeCard>
  );
}

const RESULT_ROWS: { key: "waiting" | "no-answer" | "lost" | "won"; word: ResultWord }[] = [
  { key: "waiting", word: "waiting" },
  { key: "no-answer", word: "no answer" },
  { key: "lost", word: "lost" },
  { key: "won", word: "won" },
];

/** H2: the period's measures (OC1) and result counts (OC2), with the period menu and no dollar figure. */
export function ResultsCard({ rows, register, tz, day, period }: { rows: ProposalCall[]; register: ProposalRow[]; tz: string; day: string; period: Period }) {
  const submissions = listSubmissions(rows, register, tz, day);
  const start = periodStart(period, day);
  const m = measures(submissions, draftsStarted(rows, tz), start, day);
  const counts = resultCounts(submissions.filter((s) => inPeriod(s.submitted, start, day)));
  const results = (extra: Record<string, string>) => {
    const query = new URLSearchParams({ ...(period === "12m" ? {} : { period }), ...extra }).toString();
    return query ? `/proposals/results?${query}` : "/proposals/results";
  };
  return (
    <HomeCard id="results" label="Submitted and results" href="/proposals/results" foot={submittedLine(submissions, period, day)}
      more={{ href: results({}), label: "Results in Proposals" }}>
      <div className="home-headline-row">
        <p className="home-headline">
          <b>{percent(m.winRate)}</b> <span>win rate · {m.won} won of {m.won + m.lost} decided</span>
        </p>
        <AutoSelect action="/" kept={[]} name="period" label="Period" value={period} options={periodChoices(day)} className="period-select" />
      </div>
      <InsetCards perRow={2} items={[
        { key: "rate", value: percent(m.submissionRate), label: "Submission rate", line: `${m.submitted} of ${m.started} started` },
        { key: "stopped", value: m.stopped, label: "Started, not finished" },
        { key: "waiting", value: m.waiting, label: "Waiting on a result" },
        { key: "won", value: m.won, label: "Won" },
      ]} />
      <table className="home-results">
        <thead>
          <tr>
            <th scope="col">Result</th>
            <th scope="col" className="num">Submissions</th>
          </tr>
        </thead>
        <tbody>
          {RESULT_ROWS.map((r) => (
            <tr key={r.key}>
              <th scope="row">
                <a href={results({ result: r.key })}>
                  <span className={`state-word tone-${resultTone(r.word)}`}>{r.word}</span>
                </a>
              </th>
              <td className="num">{counts[r.key]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </HomeCard>
  );
}
