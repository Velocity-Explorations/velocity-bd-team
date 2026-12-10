import { localDay } from "@/lib/format";
import { draftMode, needsOwner } from "@/lib/modes";
import { needsYou } from "@/lib/needs";
import { openNow, type OpenPlaceholder, type ScanRow } from "@/lib/slop";
import type { ChecklistRow, PursuitRow, WorkspaceCall } from "@/lib/queries";
import { gateRowsAfter, stageLabel } from "@/lib/stages";
import { changeCounts, draftOnDrive, gateResult, latestReport, latestSteps, parseJson, RECOMMENDATIONS, shortDay, stepInfo, stillOpen, type ChangeRow, type StepRow } from "@/lib/workspace";

/**
 * What a draft that has stopped needs from its owner, at the top of the card it stopped at (PRO-974, David, 10 Dec 2026): why
 * it stopped, what to decide, what to supply, the next tasks with their dates, and what is still wrong after the rounds of
 * fixes. Nothing while the worker has the draft or goes on by itself, nor when there is no more to say than the header's
 * Your call.
 */
export function NeedsYou({ call, pursuit, row, steps, checklist, changes, scan, owner, label, tz }: {
  call: WorkspaceCall;
  pursuit: PursuitRow;
  row: StepRow;
  steps: StepRow[];
  checklist: ChecklistRow[];
  changes: ChangeRow[];
  scan: ScanRow | null;
  owner: boolean;
  label: (name: string) => string;
  tz: string;
}) {
  const mode = draftMode(pursuit);
  const stopped = row.state === "ready" ? needsOwner(row, mode) : (row.state === "failed" || row.state === "blocked") && row.decision === null;
  if (pursuit.state !== "working" || row.step !== pursuit.current_step || !stopped) return null;
  const content = parseJson<Record<string, unknown>>(row.content, {});
  const gate = gateRowsAfter(row.step).at(-1);
  const result = gate ? gateResult(gate, content) : null;
  const final = latestSteps(steps).get("final");
  const found = parseJson<{ placeholders?: OpenPlaceholder[] }>(final?.content ?? null, {}).placeholders;
  const left = final && Array.isArray(found) ? openNow(found, scan, final.finished_at) : null;   // what people filled in since counts (PRO-983)
  const needs = needsYou({
    step: { name: row.step, label: stepInfo(row.step)?.label ?? row.step, state: row.state, error: row.error },
    gate: gate && result ? { name: stageLabel(gate), word: result.word, unread: result.unread } : null,
    brief: RECOMMENDATIONS[String(content.recommendation)] ?? null, mode, budget: Number(pursuit.budget_usd), proposed: changeCounts(changes).proposed, open: stillOpen(steps, left), checklist,
    submitBy: parseJson<{ submit_by?: string }>(pursuit.target_dates, {}).submit_by ?? null, due: call.due_date, today: localDay(new Date().toISOString(), tz),
  });
  if (!needs.supply.length && !needs.wrong.items.length && !needs.tasks.items.length) return null;
  const marked = final?.content ? "final" : "draft";   // where the placeholders are listed
  const report = latestReport(steps);
  const file = draftOnDrive(steps);
  return (
    <section className="ws-needs" aria-label={owner ? "Needs you" : "Needs its owner"}>
      <h3>{owner ? "Needs you" : `Needs ${label(pursuit.owner)}`}</h3>
      <p className="ws-needs-why">{needs.why}</p>
      <dl>
        <dt>Decide</dt>
        <dd>{needs.decide.join(" ")}</dd>
        {needs.supply.length ? (
          <>
            <dt>Supply</dt>
            <dd>
              {needs.supply.join(", ")}, each marked in the draft. <a href={`?step=${marked}`}>See where</a>
              {file ? <>. Type them into <a href={file.link} target="_blank" rel="noreferrer">its Word file on Drive</a>: the worker reads what you save there.</> : null}
            </dd>
          </>
        ) : null}
        {needs.tasks.items.length ? (
          <>
            <dt>Do next</dt>
            <dd>
              <ul>
                {needs.tasks.items.map((task) => (
                  <li key={task.id}>
                    <span className="ws-needs-text">{task.text}</span>
                    <span className={`ws-needs-who${task.late ? " late" : ""}`}>
                      {[task.who ? label(task.who) : "", task.due ? `${task.late ? "late, was due" : "by"} ${shortDay(task.due, tz)}` : ""].filter(Boolean).join(", ")}
                    </span>
                  </li>
                ))}
              </ul>
              {needs.tasks.more ? <button type="button" className="btn-text" data-panel="ws-checklist" aria-expanded="false">{needs.tasks.more} more on the checklist</button> : null}
            </dd>
          </>
        ) : null}
        {needs.wrong.items.length ? (
          <>
            <dt>Still wrong</dt>
            <dd>
              <ul>{needs.wrong.items.map((line, i) => <li key={i}><span className="ws-needs-text">{line}</span></li>)}</ul>
              {needs.wrong.more ? (report ? <a href={`?step=${row.step}&view=review`}>{needs.wrong.more} more in the Color Team Review</a>
                : <a href="?step=reviews">{needs.wrong.more} more in Reviews</a>) : null}
            </dd>
          </>
        ) : null}
        {needs.dates.length ? (
          <>
            <dt>Dates</dt>
            <dd>{needs.dates.map((d) => `${d.label} ${shortDay(d.date, tz)}`).join(", ")}</dd>
          </>
        ) : null}
      </dl>
    </section>
  );
}
