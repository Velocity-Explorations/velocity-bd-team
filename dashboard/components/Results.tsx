import { HeaderCell } from "@/components/HeaderCell";
import { PortalLogo } from "@/components/PortalLogo";
import { localDay } from "@/lib/format";
import {
  dayOf, percent, pursuitResult, registerPortal, registerResult, registerType, resultTone, withoutFiled, type Measures, type Quarter,
  type Submission,
} from "@/lib/outcomes";
import { resultExpected, sortIntoViews, type ProposalCall } from "@/lib/proposals";
import type { ProposalRow, WinRate } from "@/lib/queries";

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
      key: p.submission_id, title: p.title || p.submission_id, portal: registerPortal(p.portal), type: registerType(p.type),
      submitted: dayOf(p.submitted_date),
      result: registerResult({ outcome: p.outcome, submitted: dayOf(p.submitted_date) }, day), source: "register" as const, reg: p,
    })),
  ];
}

/** OC1: every draft with the day it started, for the submission rate and started, not finished. */
export function draftsStarted(rows: ProposalCall[], tz: string): { created: string; state: string }[] {
  return rows.filter((r) => r.pursuit_id !== null).map((r) => ({ created: localDay(r.pursuit_created_at, tz), state: r.pursuit_state ?? "" }));
}

/** This period's three measures as house cards (PV6): Win rate, Submission rate and Not finished, whole percents. */
export function ResultCards({ m }: { m: Measures }) {
  const card = (label: string, value: string, line: string) => (
    <div className="vt-card" key={label}>
      <span className="vt-card__label">{label}</span>
      <span className="vt-card__number">{value}</span>
      <span className="vt-card__description">{line}</span>
    </div>
  );
  return (
    <div className="vt-card-row result-cards">
      {card("Win rate", percent(m.winRate), `${m.won} won of ${m.won + m.lost} decided`)}
      {card("Submission rate", percent(m.submissionRate), `${m.submitted} submitted of ${m.started} started`)}
      {card("Not finished", String(m.stopped), "drafts closed with Stop")}
    </div>
  );
}

/** Win rate by portal, all time (PV6, C4): the chosen portals or all first, then each portal with something decided, its
 *  bar, whole percent and "N of M"; portals with nothing decided are left out, and a line says so. */
export function WinRates({ all, rates }: { all: { label: string; won: number; decided: number }; rates: WinRate[] }) {
  const shown = rates.filter((r) => r.decided > 0);
  const left = rates.length - shown.length;
  const row = (key: string, label: string, won: number, decided: number) => {
    const rate = decided ? Math.round((100 * won) / decided) : null;
    return (
      <tr key={key}>
        <th scope="row">{label}</th>
        <td className="rate-bar" aria-hidden="true"><span style={{ width: `${rate ?? 0}%` }} /></td>
        <td className="num">{rate === null ? "n/a" : `${rate}%`}</td>
        <td className="num muted">{won} of {decided}</td>
      </tr>
    );
  };
  return (
    <section className="content-card win-rate-card" aria-labelledby="win-rates-title">
      <h2 id="win-rates-title" className="content-card__label">Win rate by portal, all time</h2>
      <div className="content-card__body">
        <table className="win-rates">
          <tbody>
            {row("all", all.label, all.won, all.decided)}
            {shown.map((r) => row(r.portal ?? "none", registerPortal(r.portal) ?? "no portal", r.won, r.decided))}
          </tbody>
        </table>
        {left ? <p className="muted win-rates-note">{left} {left === 1 ? "portal" : "portals"} with nothing decided left out.</p> : null}
      </div>
    </section>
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
/** OC2: each submission in the period with its result in words, newest first unless the Submitted column is turned. */
export function ResultsTable({ rows, sort }: { rows: Listed[]; sort: { href: string; active: boolean; dir: "asc" | "desc" } }) {
  return (
    <div className="table-wrap">
      <table className="proposals-table results-table">
        <thead>
          <tr>
            <th>Submission</th>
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
                <div className="call-with-logo">
                  {s.portal ? <PortalLogo portal={s.portal} /> : null}
                  <div className="call-body">
                {s.reg?.drive_link && !s.call ? (
                  <a href={s.reg.drive_link} target="_blank" rel="noreferrer">{s.title}</a>
                ) : (
                  s.title
                )}
                <div className="meta">{[s.portal, s.reg?.agency].filter(Boolean).join(" \u00b7 ")}</div>
                {s.call?.debrief ? <div className="meta">Debrief: {s.call.debrief}</div> : null}
                {s.call?.next_time ? <div className="meta">Next time: {s.call.next_time}</div> : null}
                {s.reg && !s.call ? (
                  <div className="meta">
                    <code>{s.reg.submission_id}</code>
                  </div>
                ) : null}
                  </div>
                </div>
              </td>
              <td className="type">{s.type ? <span className="tag type">{s.type}</span> : null}</td>
              <td className="when">{s.submitted ?? <span className="muted">no date</span>}</td>
              <td className="result">
                <span className={`state-word tone-${resultTone(s.result)}`}>{s.result}</span>
              </td>
              <td className="num strength">{s.reg?.strength_rating == null ? "" : `${s.reg.strength_rating}/5`}</td>
              <td className="muted">{s.reg?.use_as_exemplar ? "yes" : s.reg ? "no" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
