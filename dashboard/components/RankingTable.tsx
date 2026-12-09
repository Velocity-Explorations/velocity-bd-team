import { EllipsisVertical } from "lucide-react";
import { decide, rankFeedbackAction } from "@/app/actions";
import { DueCell } from "@/components/CallCells";
import { DecideButton } from "@/components/DecideControls";
import { PortalLogo } from "@/components/PortalLogo";
import { FitText, TitleLink } from "@/components/bits";
import { rowAnchor } from "@/lib/decide";
import { fitReasons } from "@/lib/fit";
import type { RankingCall } from "@/lib/queries";
import { RANK_FEEDBACK_MAX } from "@/lib/ranking";

export type RankedCall = RankingCall & { rank: number; extra?: string | null };

/**
 * Calls, Top 10 as the live ranking (Shaun's round, RK4 and RK5, PRO-894): each row's rank, the call with its portal and
 * agency and its type, the deadline, one fit badge and the reasons behind the score. No verdicts, votes or Decide menu
 * here; Needs review and All calls keep them. Each row's options menu gives feedback on the rank (a note kept per call
 * and person), records Pursue (the call moves to Proposals, To draft) or opens the call on its portal.
 */
export function RankingTable({ rows, newSince, feedbackFrom, feedbackOpen, returnTo, feedbackHref, closeHref, tz }: {
  rows: RankedCall[];
  newSince?: string;   // first seen since this instant: a grey "new this week" tag (CV6)
  feedbackFrom: Set<string>;     // the calls the viewer has noted something on
  feedbackOpen: string;          // the call whose feedback box is open, from the address (?feedback=)
  returnTo: string;              // this view, for the menu's forms to come back to
  feedbackHref: (id: string) => string;
  closeHref: string;
  tz: string;
}) {
  return (
    <div className="table-wrap">
      <table className="calls-table ranking">
        <thead>
          <tr>
            <th className="rank" scope="col">#</th>
            <th scope="col">Call</th>
            <th className="due" scope="col">Due</th>
            <th className="fit" scope="col">Fit</th>
            <th className="reason" scope="col">Why it ranks here</th>
            <th className="opts" scope="col"><span className="sr-only">Options</span></th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const title = r.title || r.id;
            const reasons = fitReasons(r.fit_why);
            const open = feedbackOpen === r.id;
            return (
              <tr key={r.id} id={rowAnchor(r.id)} data-call-id={r.id} className={open ? "panel-open" : undefined}>
                <td className="rank num">{r.rank}</td>
                <td className="call">
                  <div className="call-with-logo">
                    <PortalLogo portal={r.portal} />
                    <div className="call-body">
                      <TitleLink title={r.title} url={r.url} fallback={r.id} />
                      <div className="meta details">
                        <span>{r.portal}</span>
                        {r.department ? <span>{r.department}</span> : null}
                      </div>
                      <div className="meta tags">
                        {r.type ? <span className="tag type">{r.type}</span> : null}
                        {newSince && r.first_seen_at >= newSince ? <span className="tag">new this week</span> : null}
                        {feedbackFrom.has(r.id) ? <span className="badge tone-grey">feedback sent</span> : null}
                      </div>
                    </div>
                  </div>
                </td>
                <DueCell due={r.due_date} daysLeft={r.days_left} extra={r.extra ?? null} tz={tz} />
                <td className="fit"><FitText row={r} /></td>
                <td className="reason">
                  <p className="clamp">{reasons.length ? `${reasons.join("; ")}.` : <span className="muted">No reasons stored for this score.</span>}</p>
                  {open ? (
                    <form action={rankFeedbackAction} className="inline-panel">
                      <input type="hidden" name="id" value={r.id} />
                      <input type="hidden" name="return_to" value={returnTo} />
                      <label htmlFor={`feedback-${r.id}`}>
                        What is wrong with this rank? The team reads these notes each week with the fit ratings.
                      </label>
                      <textarea id={`feedback-${r.id}`} name="note" rows={3} maxLength={RANK_FEEDBACK_MAX} required autoFocus
                        placeholder="For example: outside our past performance, or a large incumbent holds the related work." />
                      <div className="actions">
                        <button type="submit" className="btn-primary">Send feedback</button>
                        <a className="btn" href={closeHref}>Cancel</a>
                      </div>
                    </form>
                  ) : null}
                </td>
                <td className="opts">
                  <details className="menu row-menu">
                    <summary className="btn icon-btn" aria-label={`Options for ${title}`} aria-haspopup="menu">
                      <EllipsisVertical aria-hidden="true" />
                    </summary>
                    <div className="menu-body" role="menu">
                      <a className="menu-item" role="menuitem" href={feedbackHref(r.id)}>Give feedback on this rank</a>
                      <form action={decide}>
                        <input type="hidden" name="id" value={r.id} />
                        <input type="hidden" name="expected" value="" />
                        <input type="hidden" name="return_to" value={returnTo} />
                        <DecideButton value="pursue" className="menu-item">Pursue: move to Proposals</DecideButton>
                      </form>
                      {r.url ? (
                        <a className="menu-item" role="menuitem" href={r.url} target="_blank" rel="noreferrer">Open on the portal</a>
                      ) : null}
                    </div>
                  </details>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
