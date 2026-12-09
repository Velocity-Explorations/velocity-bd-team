// Home's three content cards (Shaun's round, option A, spec H1, H2 and VC3, PRO-899; sitewide v2, HV1 to HV5): Qualified
// pipeline, Drafting, and Submitted and results. Each heading is plain text; the footer link is the card's one way into
// its view. Each reads the ledger live through the same rules as that view, and records nothing (H5).

import { ArrowRight, FileText } from "lucide-react";
import type { ReactNode } from "react";
import { AutoSelect } from "@/components/AutoSelect";
import { draftsStarted, listSubmissions } from "@/components/Results";
import { Diamond, FitText, InfoTip, InsetCards } from "@/components/bits";
import { rowAnchor } from "@/lib/decide";
import { daysLeftText, draftTurn, homeStepLine, nextDueLine } from "@/lib/home";
import {
  inPeriod, measures, percent, periodChoices, periodStart, resultCounts, resultTone, submittedLine, type Period, type ResultWord,
} from "@/lib/outcomes";
import { sortIntoViews, stepLabel, type ProposalCall } from "@/lib/proposals";
import type { ProposalRow, RankingCall } from "@/lib/queries";
import { bandMix, groupCounts, HOW_THE_RANK_IS_BUILT, rankPool } from "@/lib/ranking";
import { gateTags } from "@/lib/stages";
import { stateWord, statusTag, type StepRow } from "@/lib/workspace";

/** A band as a class name: "ruled out" becomes ruled-out. The fit bar's parts take SV1's greys from it. */
function bandSlug(band: string): string {
  return band.replace(/\s+/g, "-");
}

/** Closing within this many days reads in orange (SV1). */
const SOON_DAYS = 7;
/** At most this many drafts list on the card; the rest are counted. */
export const DRAFTS_SHOWN = 5;

/** One Home card (HV1): a plain heading, the body, and a footer with its note (or the brief button) and its one link. */
function HomeCard(props: { id: string; label: string; foot: ReactNode; more: { href: string; label: string }; children: ReactNode }) {
  return (
    <section className="content-card home-card" data-card={props.id} aria-labelledby={`home-${props.id}`}>
      <div className="content-card__label home-band">
        <h2 id={`home-${props.id}`}>{props.label}</h2>
      </div>
      <div className="content-card__body">{props.children}</div>
      <div className="home-foot">
        <div className="home-foot-note">{props.foot}</div>
        <a className="home-more" href={props.more.href}>
          {props.more.label}
          <ArrowRight aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}

function DaysLeft({ days }: { days: number | null }) {
  if (days === null) return null;
  return <span className={days >= 0 && days <= SOON_DAYS ? "home-days soon" : "home-days"}>{daysLeftText(days)}</span>;
}

/** HV2: the pool by type (RK2), the proposals' fit mix, the first five proposals by rank (RK3), and when the last scan
 *  ran; This week's brief in the footer (A4, A5). */
export function PipelineCard({ candidates, updated }: { candidates: RankingCall[]; updated: { text: string; late: boolean } }) {
  const counts = groupCounts(candidates);
  const proposals = rankPool(candidates, "proposals");
  const mix = bandMix(proposals);
  const top = proposals.slice(0, 5);
  return (
    <HomeCard id="pipeline" label="Qualified pipeline" more={{ href: "/review?view=top10", label: "Top 10 in Calls" }}
      foot={(
        <a className="btn ws-outline home-brief" href="/brief">
          <FileText aria-hidden="true" />
          This week&apos;s brief
        </a>
      )}>
      <div className="home-headline-row">
        <p className="home-headline">
          <b>{counts.all}</b> <span>open calls nobody has decided, ranked by fit</span>
          <InfoTip label="How the rank is built" text={HOW_THE_RANK_IS_BUILT.map((line) => `\u2022 ${line}`).join("\n")} />
        </p>
        <a className={updated.late ? "home-updated late" : "home-updated"} href="/health">{updated.text}</a>
      </div>
      <InsetCards items={[   // SV5: each opens Calls, Top 10 on its group
        { key: "proposals", value: counts.proposals, label: "Proposals", line: "ranked by fit", href: "/review?view=top10",
          open: `${counts.proposals} proposals, open them in Top 10` },
        { key: "rfis", value: counts.rfis, label: "RFIs", line: "counted, not ranked", dim: true, href: "/review?view=top10&group=rfis",
          open: `${counts.rfis} RFIs, open them in Top 10` },
        { key: "events", value: counts.events, label: "Events", line: "counted, not ranked", dim: true, href: "/review?view=top10&group=events",
          open: `${counts.events} events, open them in Top 10` },
      ]} />
      <p className="field-label home-sub">Proposal fit</p>
      <div className="home-fit">
        <div className="home-fit-bar" role="img" aria-label={`Proposals by fit: ${mix.map((b) => `${b.count} ${b.band}`).join(", ")}`}>
          {mix.filter((b) => b.count).map((b) => <span key={b.band} className={`fit-${bandSlug(b.band)}`} style={{ flexGrow: b.count }} />)}
        </div>
        <p className="home-fit-keys">
          {mix.map((b) => <span key={b.band} className={`fit-key fit-${bandSlug(b.band)}`}>{b.count} {b.band}</span>)}
        </p>
      </div>
      <p className="field-label home-sub">Top 5 proposals</p>
      {top.length ? (
        <ol className="home-top">
          {top.map((c, i) => (
            <li key={c.id} data-call-id={c.id}>
              <span className="rank">{c.rank}</span>
              <div className="home-top-call">
                <a className="home-title" href={`/review?view=top10#${rowAnchor(c.id)}`}>{c.title || c.id}</a>
                <div className="meta">
                  {c.portal}
                  {c.days_left !== null ? <> · <DaysLeft days={c.days_left} /></> : null}
                  {i < 2 ? <span className="tag">not started</span> : null}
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

/** HV3: whose turn each draft is (C1: stateWord's words for the viewer), and the first five, soonest due, with their tag
 *  and step, the moving bar and percent while Claude works, the five built gates as diamonds, and the blocker. */
export function DraftingCard({ rows, names, progress, nameOf }: {
  rows: ProposalCall[];
  names: string[];
  progress: Record<string, number>;
  nameOf: (by: string | null) => string;
}) {
  const drafts = sortIntoViews(rows).drafting;
  const next = nextDueLine(drafts.map((r) => r.days_left));
  const shown = drafts.slice(0, DRAFTS_SHOWN);
  const turns = drafts.map((r) => draftTurn(r, names));
  const count = (turn: "you" | "claude" | "others") => turns.filter((t) => t === turn).length;
  const yours = count("you");
  return (
    <HomeCard id="drafting" label="Drafting" foot={<span className="muted">Diamonds: color team gates, filled when passed.</span>}
      more={{ href: "/proposals?view=drafting", label: "Drafting in Proposals" }}>
      <p className="home-headline">
        <b>{drafts.length}</b> <span>{drafts.length === 1 ? "draft" : "drafts"} started, not submitted{next ? ` · ${next}` : ""}</span>
      </p>
      <InsetCards items={[
        { key: "you", value: yours, label: "Your turn", accent: yours > 0, href: "/proposals?view=drafting&quick=your-turn",
          open: `${yours} ${yours === 1 ? "draft" : "drafts"} on your turn, open them in Drafting` },
        { key: "claude", value: count("claude"), label: "Claude working" },
        { key: "others", value: count("others"), label: "Waiting on others" },
      ]} />
      {shown.length ? (
        <ul className="home-drafts">
          {shown.map((r) => {
            const turn = draftTurn(r, names);
            const word = stateWord({ state: r.step_state } as StepRow, { viewerIsOwner: turn === "you", ownerLabel: nameOf(r.owner) });
            const tag = statusTag(word);
            const share = r.step_state === "working" ? progress[r.id] ?? null : null;
            const gates = gateTags(r.review_stage).filter((g) => g.state !== "not built");
            const passed = gates.filter((g) => g.state === "passed").length;
            return (
              <li key={r.id} data-call-id={r.id}>
                <div className="home-draft-head">
                  <a className="home-title" href={`/proposals/${encodeURIComponent(r.id)}`}>{r.title || r.id}</a>
                  <DaysLeft days={r.days_left} />
                </div>
                <div className="meta">
                  {[r.portal, r.type, r.owner ? nameOf(r.owner) : null].filter(Boolean).join(" · ")}
                </div>
                <div className="home-draft-state">
                  <span className={`ws-tag tone-${tag.tone}`}>{tag.text}</span>
                  <span className="home-step">{homeStepLine(stepLabel(r.current_step), turn, share)}</span>
                  {r.step_state === "working" ? (
                    <span className="home-bar" aria-hidden="true">
                      <span className="ws-working-fill" style={{ width: `${share ?? 100}%` }} />
                    </span>
                  ) : null}
                  <span className="home-gates" role="img" aria-label={`Color team gates: ${passed} of ${gates.length} passed`}>
                    {gates.map((g) => <Diamond key={g.key} gate={g.key} passed={g.state === "passed"} />)}
                  </span>
                </div>
                {r.blocker ? (
                  <p className="home-blocker">
                    <span className="muted">Blocker</span> {r.blocker}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="muted">No draft under way.</p>
      )}
      {drafts.length > shown.length ? <p className="muted">and {drafts.length - shown.length} more in Proposals, Drafting</p> : null}
    </HomeCard>
  );
}

const RESULT_ROWS: { key: "waiting" | "no-answer" | "lost" | "won"; label: string; word: ResultWord }[] = [
  { key: "waiting", label: "Waiting on a result", word: "waiting" },
  { key: "no-answer", label: "No answer", word: "no answer" },
  { key: "lost", label: "Lost", word: "lost" },
  { key: "won", label: "Won", word: "won" },
];

/** HV4: the period's win rate (won over won plus lost, A24), its submission rate and drafts not finished (OC1), and the
 *  results table (OC2), each row opening its view, with the period menu and no dollar figure. */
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
    <HomeCard id="results" label="Submitted and results" foot={<span className="muted">{submittedLine(submissions, period, day)}</span>}
      more={{ href: results({}), label: "Results in Proposals" }}>
      <div className="home-headline-row">
        <p className="home-headline">
          <b>{percent(m.winRate)}</b> <span>win rate · {m.won} won of {m.won + m.lost} decided</span>
        </p>
        <AutoSelect action="/" kept={[]} name="period" label="Period" value={period} options={periodChoices(day)} className="period-select" />
      </div>
      <InsetCards perRow={2} items={[
        { key: "rate", value: percent(m.submissionRate), label: "Submission rate", line: `${m.submitted} of ${m.started} started`,
          href: results({}), open: `Submission rate ${percent(m.submissionRate)}, open Results` },
        { key: "stopped", value: m.stopped, label: "Started, not finished", href: results({}), open: `${m.stopped} started, not finished, open Results` },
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
                <a href={r.key === "waiting" ? "/proposals/submitted" : results({ result: r.key })}>
                  <span className={`state-word tone-${resultTone(r.word)}`}>{r.label}</span>
                </a>
                {r.key === "no-answer" && counts["no-answer"] > 0 ? <span className="home-past-date">past the result date</span> : null}
              </th>
              <td className="num">{counts[r.key]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </HomeCard>
  );
}
