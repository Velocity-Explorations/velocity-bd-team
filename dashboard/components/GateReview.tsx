import { ChevronRight } from "lucide-react";
import type { ReactNode } from "react";
import { formatTime } from "@/lib/format";
import { duration } from "@/lib/progress";
import { stageLabel, type ReviewStage } from "@/lib/stages";
import { checkSaid, deficiencyList, gateFiles, gateResult, gateSpend, shortDay, waitingOn, type StepRow } from "@/lib/workspace";

type Content = Record<string, unknown>;
type Check = { name: string; pass: boolean; evidence: string; before?: unknown; after?: unknown };

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function list<T = Record<string, unknown>>(value: unknown): T[] {
  return Array.isArray(value) ? (value.filter((v) => v && typeof v === "object") as T[]) : [];
}

function strings(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((v): v is string => typeof v === "string" && Boolean(v.trim())) : [];
}

/** What a gate checked against and each check, when its review names them (layout v2, assumption A1, PRO-934). */
function RulesAndChecks({ review }: { review: Content }) {
  const rules = text(review.rules);
  const checks = list<Check>(review.checks).filter((c) => typeof c.name === "string" && typeof c.pass === "boolean");
  const cut = list(review.cut).length;   // the Blue team's alone
  return (
    <>
      {rules ? <p className="gate-rules"><span className="ws-heading">Rules applied</span> {rules}</p> : null}
      {checks.length ? (
        <>
          <h4 className="ws-heading">Checks</h4>
          <ul className="gate-checks">
            {checks.map((check, i) => {
              const { ok, line } = checkSaid(check, cut);
              return (
                <li key={i}>
                  <span className={`ws-word${ok ? "" : " tone-conflict"}`}>{ok ? "pass" : "fail"}</span>
                  <span className="gate-check-name">{check.name}</span>
                  <span className="gate-check-evidence">
                    {line ? <span className="gate-check-counts">{line[0].toUpperCase() + line.slice(1)}.</span> : null}
                    {text(check.evidence)}
                  </span>
                </li>
              );
            })}
          </ul>
        </>
      ) : null}
    </>
  );
}

/** What a person must give, decide or do about a finding no change to the text can fix (PRO-973). */
function ForAPerson({ what }: { what: string | undefined }) {
  return what ? <span className="gate-person"><span className="ws-word">for a person</span> {what}</span> : null;
}

/** Each gate's findings, as the worker saved them (WV15). */
function Findings({ gate, content }: { gate: ReviewStage; content: Content }): ReactNode {
  const block = (key: string) => (content[key] && typeof content[key] === "object" ? (content[key] as Content) : {});
  switch (gate) {
    case "blue": {
      const review = block("blue_team");
      const kept = list(review.themes);
      const cut = list(review.cut);
      const verdict = gateResult("blue", content);
      return (
        <>
          {verdict ? <p className="gate-rules"><span className="ws-heading">Verdict</span> {verdict.word[0].toUpperCase() + verdict.word.slice(1)}. {verdict.line}.</p> : null}
          <RulesAndChecks review={review} />
          <h4 className="ws-heading">Kept</h4>
          {kept.length ? (
            <ul className="gate-list">
              {kept.map((t, i) => <li key={i}><strong>{text(t.theme)}</strong> Scores under {text(t.factor) || "no factor named"}. {text(t.evidence) ? `Evidence: ${text(t.evidence)}.` : ""}</li>)}
            </ul>
          ) : <p className="gate-none">None.</p>}
          <h4 className="ws-heading">Cut</h4>
          {cut.length ? (
            <ul className="gate-list problems">
              {cut.map((t, i) => <li key={i}><strong>{text(t.theme)}</strong> {text(t.why) || "No reason given."}</li>)}
            </ul>
          ) : <p className="gate-none">None.</p>}
        </>
      );
    }
    case "pink": {
      const review = block("pink_team");
      const gaps = list(review.gaps);
      return (
        <>
          <RulesAndChecks review={review} />
          <h4 className="ws-heading">Gaps</h4>
          {gaps.length ? (
            <ul className="gate-list problems">
              {gaps.map((g, i) => (
                <li key={i}>
                  <strong>{text(g.requirement)}</strong> Belongs in {text(g.section) || "no section named"}. {text(g.why)}
                  <ForAPerson what={text(g.person)} />
                </li>
              ))}
            </ul>
          ) : <p className="gate-none">None.</p>}
        </>
      );
    }
    case "red": {
      const scored = list(content.passes).filter((p) => p.status === "done" && list(p.ratings).length);
      return (
        <>
          {scored.map((pass, i) => (
            <div key={i} className="gate-evaluator">
              <h4 className="ws-heading">{text(pass.reviewer) || `Evaluator ${i + 1}`}</h4>
              <RulesAndChecks review={pass} />
              <dl className="gate-factors">
                {list(pass.ratings).map((r, j) => {
                  const deficiencies = deficiencyList(r.deficiencies);
                  const waits = waitingOn(r.waiting);
                  return (
                    <div key={j}>
                      <dt>{text(r.criterion)}: {text(r.rating)}</dt>
                      <dd>
                        {text(r.strengths) ? <p><strong>Strengths.</strong> {text(r.strengths)}</p> : null}
                        {text(r.weaknesses) ? <p><strong>Weaknesses.</strong> {text(r.weaknesses)}</p> : null}
                        {deficiencies.length ? (
                          <div className="problems">
                            <strong>Deficiencies, disqualifying until fixed</strong>
                            <ul className="gate-list">{deficiencies.map((d, k) => <li key={k}>{d}<ForAPerson what={waits.get(d)} /></li>)}</ul>
                          </div>
                        ) : null}
                        {text(r.risks) ? <p><strong>Risks.</strong> {text(r.risks)}</p> : null}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            </div>
          ))}
        </>
      );
    }
    case "gold": {
      const review = block("gold_team");
      const reasons = strings(review.reasons);
      const blockers = strings(review.blockers);
      const waits = waitingOn(review.waiting);
      return (
        <>
          <RulesAndChecks review={review} />
          <h4 className="ws-heading">Reasons</h4>
          {reasons.length ? <ul className="gate-list">{reasons.map((r, i) => <li key={i}>{r}</li>)}</ul> : <p className="gate-none">None given.</p>}
          {blockers.length ? (
            <>
              <h4 className="ws-heading">Blockers</h4>
              <ul className="gate-list problems">{blockers.map((b, i) => <li key={i}>{b}<ForAPerson what={waits.get(b)} /></li>)}</ul>
            </>
          ) : null}
        </>
      );
    }
    case "white_glove": {
      const review = block("white_glove");
      const findings = list(review.findings);
      return (
        <>
          <RulesAndChecks review={review} />
          <h4 className="ws-heading">To fix</h4>
          {findings.length ? (
            <ul className="gate-list problems">
              {findings.map((f, i) => <li key={i}><strong>{text(f.item)}</strong> {text(f.fix)}</li>)}
            </ul>
          ) : <p className="gate-none">Nothing to fix before submitting.</p>}
        </>
      );
    }
    default:
      return null;
  }
}

/**
 * A color team gate's review on its step's card (layout v2, WV15): one row, a native details so it works without
 * script. Closed, the gate's diamond, its name and verdict, its one-line result and Show review; open, what it checked
 * against and its checks when it names them, what it found, and a footer with when it ran, its time and spend from its
 * own phases (assumption A7), and the saved review in Drive. A gate that found problems starts open (B7). Null when the
 * step's content holds no review from the gate.
 */
export function GateReview({ gate, row, content, tz }: { gate: ReviewStage; row: StepRow; content: Content; tz: string }) {
  const result = gateResult(gate, content);
  if (!result) return null;
  const name = stageLabel(gate);
  const spend = gateSpend(gate, (row as StepRow & { phases?: string | null }).phases ?? null);
  const files = gateFiles(gate, row.files);
  const when = row.finished_at ? `${shortDay(row.finished_at, tz)}, ${formatTime(row.finished_at, tz).slice(11, 16)}` : "";
  const agent = gate === "red" ? `the ${name} agents` : `the ${name} agent`;
  return (
    <details id={`review-${gate.replace("_", "-")}`} className={`gate-review gate-${gate.replace("_", "-")}`} open={result.problems > 0 || undefined}>
      <summary>
        <span className="gate-review-verdict">
          <span className="dia" aria-hidden="true" />
          {name}: {result.word}
        </span>
        <span className="gate-review-line">{result.line}</span>
        <span className="gate-review-toggle">
          <span className="show">Show review</span>
          <span className="hide">Hide review</span>
          <ChevronRight aria-hidden="true" />
        </span>
      </summary>
      <div className="gate-review-body">
        <Findings gate={gate} content={content} />
        <div className="gate-review-foot">
          <span>
            Reviewed{when ? ` ${when},` : ""} by {agent}.{spend ? ` ${duration(spend.seconds)}, $${spend.cost.toFixed(2)}.` : ""}
          </span>
          <span className="gate-review-files">
            {files.map((file) => file.link ? (
              <a key={file.name} className="btn ws-outline" href={file.link} target="_blank" rel="noreferrer">
                <img src="/logos/google-drive.png" alt="" width={14} height={13} />
                {gate === "red" ? `Read the ${file.name.split(", ").slice(1).join(", ") || file.name} review in Drive` : "Read the full review in Drive"}
              </a>
            ) : (
              <span key={file.name} className="meta">On the scan PC: data/drafting/pursuits/{file.word ?? file.local ?? ""}</span>
            ))}
          </span>
        </div>
      </div>
    </details>
  );
}

/** Which gates a step's card shows reviews for, in order (WV15): the Gold team follows the Red team in Reviews. */
export const CARD_GATES: Record<string, ReviewStage[]> = {
  alignment: ["blue"],
  outline: ["pink"],
  reviews: ["red", "gold"],
  final: ["white_glove"],
};

/** A step's gate reviews near the top of its card, after the purpose and the files, before its own screen (WV15). */
export function GateReviews({ row, content, tz }: { row: StepRow; content: Content; tz: string }) {
  const gates = CARD_GATES[row.step] ?? [];
  if (!gates.length) return null;
  return <>{gates.map((gate) => <GateReview key={gate} gate={gate} row={row} content={content} tz={tz} />)}</>;
}

