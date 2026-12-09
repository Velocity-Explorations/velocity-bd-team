import { ChevronDown } from "lucide-react";
import { decide } from "@/app/actions";
import { StateWord } from "@/components/bits";
import { CallNote } from "@/components/CallNote";
import { DecideButton, DecideLabel, DecideOutcome } from "@/components/DecideControls";
import { decideLabel, dueLine, dueSoon, NOT_RELEVANT_REASONS, type VoteLike } from "@/lib/decide";
import { FIT_CHOICES } from "@/lib/fitreview";
import { listingChoice } from "@/lib/listing";
import { formatTime } from "@/lib/format";
import { stepLabel } from "@/lib/proposals";
import type { DraftInfo } from "@/lib/queries";
import { DECISIONS, isDecision, isVote, STATUS_LABELS, wordTone } from "@/lib/values";

/**
 * Where the cell sits: `waiting`, the queue's views that hold only calls waiting for the viewer;
 * `mixed`, Top 10, which holds calls decided or not; `all`, All calls, which also shows the call's own
 * decision with who made it and when.
 */
export type DecideMode = "waiting" | "mixed" | "all";

/**
 * The Decide cell (Q9, Q14, PRO-572). The Decide menu lists Pursue, Not relevant, Submitted and
 * Dismiss, each with its tone square and word; choosing one records it at once, with the note when
 * Add a note holds one. The note saves itself as it is typed, decision or not (CallNote, David,
 * 16 Nov 2026). Pursue and start the draft waits for the proposal workspace (P8). Where the
 * view mixes calls you have and have not decided, the cell says which: needs your decision (with
 * when it is due, within 14 days) or You: and your decision. The button carries the accent border
 * on a call waiting for you, and reads Decide, Change or Add yours. A pursued call with no draft shows
 * Start the draft; one with a draft, Open workspace with its current step (Q17, PRO-576). On a page without the Start
 * the draft dialog (Home), `startIn` names the page that has it, and Start the draft opens it there. With `askReason`
 * (a call Claude rated yes or maybe), Not relevant opens its reasons, and the one chosen becomes the decision's note,
 * which the judges learn from (David, 5 Nov). While a choice saves, the button says Saving and the menu's choices are
 * disabled; the page then comes back to the row, where the cell says Saved, Already saved or why not (Task 1, 18 Nov 2026).
 */
export function DecideCell({ call, mode, viewer, yours, eligible, decidedBy, returnTo, keep, note, tz, draft, drafting, start, startIn, askReason, rateFit, fit }: {
  call: { id: string; title: string | null; human_status: string | null; human_at?: string | null; days_left: number | null; listing?: string | null };
  mode: DecideMode;
  viewer: string | null;
  yours: VoteLike | null;
  eligible: boolean;
  decidedBy: string;
  returnTo: string;
  keep: boolean;
  note: boolean;
  tz: string;
  draft?: DraftInfo | null;
  drafting: boolean;
  start: { portal: string; due: string; format: string; block: string | null };
  startIn?: string;
  askReason?: boolean;
  rateFit?: boolean;      // Fit for Velocity in the menu (sitewide v2, CV4): Needs review, Unsure and All calls
  fit?: string | null;    // the viewer's last fit rating on this call
}) {
  const label = mode === "waiting" ? "Decide" : decideLabel({ yours, callStatus: call.human_status });
  const waitingForYou = mode === "waiting" || (Boolean(viewer) && eligible && !yours);
  const due = dueLine(call.days_left);
  return (
    <td className="decide">
      {mode === "all" ? (
        <div className="call-decision">
          <StateWord value={call.human_status} empty="undecided" />
          {call.human_status ? (
            <div className="meta">
              <span>{decidedBy}</span>
              <span className="when">{formatTime(call.human_at, tz)}</span>
            </div>
          ) : null}
        </div>
      ) : null}
      {mode !== "waiting" && viewer && yours ? (
        <div className="your-status">
          <span className={`state-word tone-${wordTone(yours.status)}`}>You: {isVote(yours.status) ? STATUS_LABELS[yours.status] : yours.status}</span>
          <div className="meta when">{formatTime(yours.decided_at, tz)}</div>
        </div>
      ) : null}
      {mode !== "waiting" && waitingForYou ? (
        <div className="your-status">
          <span className="badge tone-grey">needs your decision</span>
          {due ? <div className={dueSoon(call.days_left) ? "due-line soon" : "due-line"}>{due}</div> : null}
        </div>
      ) : null}
      <form action={decide} className="decide-form">
        <input type="hidden" name="id" value={call.id} />
        <input type="hidden" name="expected" value={isDecision(call.human_status) ? call.human_status : ""} />
        {keep ? <input type="hidden" name="keep" value="1" /> : null}
        <input type="hidden" name="return_to" value={returnTo} />
        <details className="menu decide-menu">
          <summary className={waitingForYou ? "btn decide-button needs-you" : "btn decide-button"}>
            <DecideLabel label={label} />
            <span className="sr-only"> on {call.title || call.id}</span>
            <ChevronDown aria-hidden="true" />
          </summary>
          <div className="menu-body">
            {rateFit ? (
              <fieldset className="decide-fit">
                <legend className="menu-title">Fit for Velocity</legend>
                <input type="hidden" name="fit_was" value={fit ?? ""} />
                <div className="fit-toggles">
                  {FIT_CHOICES.map((c) => (
                    <label key={c.value} className="fit-toggle">
                      <input type="radio" name="fit" value={c.value} defaultChecked={fit === c.value} />
                      <span>{c.label}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
            ) : null}
            {DECISIONS.map((d) =>
              d.value === "not_relevant" && askReason ? (
                <details key={d.value} className="reason-menu">
                  <summary className="menu-item">
                    <span className="sq" aria-hidden="true" />
                    {d.label}
                    <ChevronDown aria-hidden="true" />
                  </summary>
                  <div className="reason-body">
                    <p className="hint">Why is it not for Velocity? The judges learn from it.</p>
                    {NOT_RELEVANT_REASONS.map((r) => (
                      <DecideButton key={r.key} value={`not_relevant:${r.key}`} className="menu-item">
                        {r.label}
                      </DecideButton>
                    ))}
                    <input type="text" name="reason_text" maxLength={300} placeholder="Another reason" aria-label={`Another reason ${call.title || call.id} is not relevant`} />
                    <DecideButton value="not_relevant:other" className="menu-item">
                      Save another reason
                    </DecideButton>
                  </div>
                </details>
              ) : (
                <DecideButton key={d.value} value={d.value} className="menu-item">
                  <span className="sq" aria-hidden="true" />
                  {d.label}
                </DecideButton>
              ),
            )}
            {draft ? null : (
              <DecideButton value="pursue_draft" className="menu-item tone-good" disabled={!drafting || Boolean(start.block)}>
                <span className="sq" aria-hidden="true" />
                Pursue and start the draft
              </DecideButton>
            )}
            <DecideButton value={listingChoice(call.listing).value} className="menu-item menu-listing">
              <span className="sq" aria-hidden="true" />
              {listingChoice(call.listing).label}
            </DecideButton>
            <p className="hint">
              {rateFit ? "Set the fit first if you rate it: choosing a decision records both, with Add a note's words. " : ""}
              {draft || (drafting && !start.block)
                ? "Choosing records it at once."
                : !drafting
                  ? "Choosing records it at once. Drafting is not set up yet, so Start the draft waits for it."
                  : `Choosing records it at once. Cannot draft: ${start.block}.`}
            </p>
          </div>
        </details>
        <DecideOutcome callId={call.id} />
        {draft ? (
          <div className="draft-action">
            <a className="btn" href={`/proposals/${encodeURIComponent(call.id)}`}>
              Open workspace
            </a>
            <div className="meta">{stepLabel(draft.current_step)}</div>
          </div>
        ) : call.human_status === "pursue" && start.block ? (
          <div className="draft-action meta">Cannot draft: {start.block}</div>
        ) : call.human_status === "pursue" && startIn ? (
          <div className="draft-action">
            <a className="btn fn-approve" href={`${startIn}?start=${encodeURIComponent(call.id)}`}>
              Start the draft
            </a>
          </div>
        ) : call.human_status === "pursue" ? (
          <div className="draft-action">
            <button
              type="button"
              className="fn-approve"
              data-start-draft={call.id}
              data-title={call.title || call.id}
              data-portal={start.portal}
              data-due={start.due}
              data-format={start.format}
            >
              Start the draft
            </button>
          </div>
        ) : null}
        {note ? (
          <details className="add-note">
            <summary className="btn-text">Add a note</summary>
            <CallNote callId={call.id} title={call.title || call.id} />
          </details>
        ) : null}
      </form>
    </td>
  );
}
