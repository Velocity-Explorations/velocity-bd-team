import { HeaderCell } from "@/components/HeaderCell";
import { localDay } from "@/lib/format";
import {
  dayOf, HOW_COUNTED, percent, pursuitResult, registerResult, resultTone, withoutFiled, type Measures, type Quarter, type Submission,
} from "@/lib/outcomes";
import { resultExpected, sortIntoViews, type ProposalCall } from "@/lib/proposals";
import type { ProposalRow } from "@/lib/queries";

/** One submission on Results, with the call it came from here or its Register row (a filed draft has both). */
export type Listed = Submission & { call?: ProposalCall; reg?: ProposalRow };

/**
 * OC2: every submission once, for Results and Home's results card: the calls submitted here, and the Register's rows; a
 * draft filed in the Register is listed as its pursuit, with the Register's strength and exemplar. Days are the team's
 * (`tz`); `day` is today there.
 */
export function listSubmissions(rows: ProposalCall[], register: ProposalRow[], tz: string, day: string): Listed[] {
  const views = sortIntoViews(rows);
  const here = [...views.submitted, ...views.results];
  const registered = new Map(register.map((p) => [p.submission_id, p]));
  return [
    ...here.map((r) => {
      const twin = r.submission_id ? registered.get(r.submission_id) : undefined;   // a filed draft's own Register row
      return {
        key: r.id, title: r.title || r.id, portal: r.portal, type: r.type, submitted: localDay(r.submitted_at ?? r.human_at, tz) || null,
        result: pursuitResult({ result: r.result, expectedBy: resultExpected(r, day).date, registerOutcome: twin?.outcome }, day),
        source: "here" as const, call: r, reg: twin,
      };
    }),
    ...withoutFiled(register, here.map((r) => r.submission_id)).map((p) => ({
      key: p.submission_id, title: p.title || p.submission_id, portal: p.portal, type: p.type, submitted: dayOf(p.submitted_date),
      result: registerResult({ outcome: p.outcome, submitted: dayOf(p.submitted_date) }, day), source: "register" as const, reg: p,
    })),
  ];
}

/** OC1: every draft with the day it started, for the submission rate and started, not finished. */
export function draftsStarted(rows: ProposalCall[], tz: string): { created: string; state: string }[] {
  return rows.filter((r) => r.pursuit_id !== null).map((r) => ({ created: localDay(r.pursuit_created_at, tz), state: r.pursuit_state ?? "" }));
}

function Tile({ label, value, line }: { label: string; value: string; line: string }) {
  return (
    <div className="tile">
      <div className="label">{label}</div>
      <div className="value num">{value}</div>
      <div className="tile-line muted">{line}</div>
    </div>
  );
}

/** OC1: the period's measures, counts only (no dollar figure until a value source exists). */
export function ResultTiles({ m }: { m: Measures }) {
  return (
    <div className="tiles result-tiles">
      <Tile label="Win rate" value={percent(m.winRate)} line={`${m.won} won of ${m.won + m.lost} decided`} />
      <Tile label="Submission rate" value={percent(m.submissionRate)} line={`${m.submitted} submitted of ${m.started} started`} />
      <Tile label="Started, not finished" value={String(m.stopped)} line="drafts closed with Stop" />
      <Tile label="Waiting on a result" value={String(m.waiting)} line="submitted, no result yet" />
      <Tile label="Won" value={String(m.won)} line="in this period" />
    </div>
  );
}

/** A bar's path with its top corners rounded and its foot square on the baseline. */
function bar(x: number, width: number, base: number, height: number): string {
  const r = Math.min(4, height, width / 2);
  const top = base - height;
  return `M${x},${base} V${top + r} Q${x},${top} ${x + r},${top} H${x + width - r} Q${x + width},${top} ${x + width},${top + r} V${base} Z`;
}

const CHART = { width: 320, height: 172, base: 136, tallest: 104, group: 80, bar: 20, gap: 2 };

/** OC2: submitted and won by calendar quarter in one year, two series in the chart tokens, each count labelled. */
export function QuarterChart({ quarters, year }: { quarters: Quarter[]; year: number }) {
  const most = Math.max(1, ...quarters.map((q) => q.submitted));
  const scale = (n: number) => (n === 0 ? 0 : Math.max(2, (CHART.tallest * n) / most));
  const caption = `Submitted and won by quarter, ${year}`;
  const nothing = quarters.every((q) => q.submitted === 0);
  return (
    <figure className="quarter-chart">
      <figcaption>{caption}</figcaption>
      <p className="legend">
        <span className="key"><i className="swatch submitted" aria-hidden="true" />Submitted</span>
        <span className="key"><i className="swatch won" aria-hidden="true" />Won</span>
      </p>
      <svg viewBox={`0 0 ${CHART.width} ${CHART.height}`} aria-hidden="true" focusable="false">
        <line className="baseline" x1="0" x2={CHART.width} y1={CHART.base} y2={CHART.base} />
        {quarters.map((q, i) => {
          const left = i * CHART.group + (CHART.group - 2 * CHART.bar - CHART.gap) / 2;
          const marks = [
            { key: "submitted", n: q.submitted, x: left },
            { key: "won", n: q.won, x: left + CHART.bar + CHART.gap },
          ];
          return (
            <g key={q.quarter}>
              <title>{`Q${q.quarter} ${year}: ${q.submitted} submitted, ${q.won} won`}</title>
              <rect className="hit" x={i * CHART.group} y="0" width={CHART.group} height={CHART.base} />
              {marks.map((mark) => (
                <g key={mark.key}>
                  {mark.n > 0 ? <path className={`bar ${mark.key}`} d={bar(mark.x, CHART.bar, CHART.base, scale(mark.n))} /> : null}
                  {mark.n > 0 ? (
                    <text className="count" x={mark.x + CHART.bar / 2} y={CHART.base - scale(mark.n) - 5} textAnchor="middle">{mark.n}</text>
                  ) : null}
                </g>
              ))}
              <text className="quarter" x={i * CHART.group + CHART.group / 2} y={CHART.base + 22} textAnchor="middle">Q{q.quarter}</text>
            </g>
          );
        })}
      </svg>
      {nothing ? <p className="muted">Nothing submitted in {year} yet.</p> : null}
      <table className="sr-only">
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Quarter</th>
            <th scope="col">Submitted</th>
            <th scope="col">Won</th>
          </tr>
        </thead>
        <tbody>
          {quarters.map((q) => (
            <tr key={q.quarter}>
              <th scope="row">Q{q.quarter}</th>
              <td>{q.submitted}</td>
              <td>{q.won}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

/** OC1: the rules, in words beside the measures. */
export function HowCounted() {
  return (
    <section className="content-card how-counted" aria-labelledby="how-counted">
      <h2 id="how-counted" className="content-card__label">How these are counted</h2>
      <div className="content-card__body">
        <ul>
          {HOW_COUNTED.map((rule) => <li key={rule}>{rule}</li>)}
        </ul>
      </div>
    </section>
  );
}

/** OC2: each submission in the period with its result in words, newest first unless the Submitted column is turned. */
export function ResultsTable({ rows, sort }: { rows: Listed[]; sort: { href: string; active: boolean; dir: "asc" | "desc" } }) {
  return (
    <div className="table-wrap">
      <table className="proposals-table results-table">
        <thead>
          <tr>
            <th>Submission</th>
            <th>Portal</th>
            <th>Type</th>
            <HeaderCell label="Submitted" tableSettings={false} sort={sort} />
            <th>Result</th>
            <th className="strength">Strength</th>
            <th>Exemplar</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={`${s.source}-${s.key}`} {...(s.call ? { "data-call-id": s.key } : { "data-submission-id": s.key })}>
              <td className="call">
                {s.reg?.drive_link && !s.call ? (
                  <a href={s.reg.drive_link} target="_blank" rel="noreferrer">{s.title}</a>
                ) : (
                  s.title
                )}
                {s.call?.debrief ? <div className="meta">Debrief: {s.call.debrief}</div> : null}
                {s.call?.next_time ? <div className="meta">Next time: {s.call.next_time}</div> : null}
                {s.reg && !s.call ? (
                  <div className="meta">
                    <code>{s.reg.submission_id}</code>
                    {s.reg.agency ? <span>{s.reg.agency}</span> : null}
                  </div>
                ) : null}
              </td>
              <td>{s.portal ?? ""}</td>
              <td>{s.type ?? ""}</td>
              <td className="when">{s.submitted ?? <span className="muted">no date</span>}</td>
              <td className="result">
                <span className={`state-word tone-${resultTone(s.result)}`}>{s.result}</span>
              </td>
              <td className="num strength">{s.reg?.strength_rating == null ? "" : `${s.reg.strength_rating}/5`}</td>
              <td>{s.reg?.use_as_exemplar ? <span className="badge tone-grey">exemplar</span> : s.reg ? "no" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
