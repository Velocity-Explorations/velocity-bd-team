import { cache } from "react";
import { DraftBadge } from "@/components/DraftBadge";
import { PersonName } from "@/components/PersonName";
import { PortalLogo } from "@/components/PortalLogo";
import { FitText, StateWord, TitleLink, Verdict } from "@/components/bits";
import { rowAnchor } from "@/lib/decide";
import { formatDue } from "@/lib/format";
import { daysLeftText, topTenOrder } from "@/lib/home";
import { verdictsFor } from "@/lib/judges";
import { fitBadge } from "@/lib/fit";
import { listingBadge } from "@/lib/listing";
import { draftsFor, latestJudgments, topTenRows } from "@/lib/queries";

/** The calls' rows, both judges and their drafts, read together once per request (the ids as JSON, the cache key). */
const topTenData = cache(async (key: string) => {
  const ids = JSON.parse(key) as string[];
  const [rows, judged, drafts] = await Promise.all([topTenRows(ids), latestJudgments(ids), draftsFor(ids)]);
  const byId = new Map(rows.map((r) => [r.id, r]));
  return { byId, order: topTenOrder(ids, new Set(byId.keys())), judged, drafts };
});

/**
 * The past weekly briefs' Top 10 and Top 10 to watch (PRO-573): rank, logo, title and portal, the deadline and days left,
 * the fit, both verdicts, the decision now and both judges' reasons, each as the ledger has them now; a call with a draft
 * shows its badge (DB1), and an umbrella or announcement wears its badge. It records nothing: Home's Top 10, its Decide
 * menus and its pick ratings left with Shaun's round (H5, 2 Dec 2026), and Calls, Top 10 is the live ranking.
 */
export async function TopTenTable({ ids, tz, nameOf, watch = false }: {
  ids: string[];
  tz: string;
  nameOf: (by: string | null) => string;
  watch?: boolean;
}) {
  const { byId, order, judged, drafts } = await topTenData(JSON.stringify(ids));
  if (order.length === 0) {
    return (
      <div className="empty">
        <p className="title">{watch ? "Nothing to watch yet." : "Nothing to rank yet."}</p>
        <p className="muted">
          {watch
            ? "This list holds open yes and maybe umbrellas and announcements nobody has decided: standing CSOs, BAAs and cycles, and notices with nothing to submit yet."
            : "The Top 10 lists open yes and maybe calls nobody has decided. New ones arrive with each scan."}
        </p>
      </div>
    );
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th className="rank">#</th>
            <th>Call</th>
            <th className="due">Deadline</th>
            <th className="fit">Fit</th>
            <th className="verdict-col">Claude</th>
            <th className="verdict-col">Grok</th>
            <th className="decision">Decision now</th>
            <th className="wide">Judges&apos; reasons</th>
          </tr>
        </thead>
        <tbody>
          {order.map((id, i) => {
            const call = byId.get(id)!;
            const verdicts = verdictsFor(judged.get(id), call.ai_verdict, call.ai_reasoning);
            const draft = drafts.get(id);
            const kind = listingBadge(call.listing);
            return (
              <tr key={id} id={rowAnchor(id)} data-call-id={id}>
                <td className="rank num">{i + 1}</td>
                <td className="call">
                  <div className="call-with-logo">
                    <PortalLogo portal={call.portal} />
                    <div>
                      <TitleLink title={call.title} url={call.url} fallback={call.id} />
                      <div className="meta">{call.portal}</div>
                      {kind ? <div className="meta badges"><span className="tag type" title={kind.title}>{kind.text}</span></div> : null}
                      {draft ? <DraftBadge draft={draft} nameOf={nameOf} /> : null}
                    </div>
                  </div>
                </td>
                <td className="when">
                  {formatDue(call.due_date, tz) || <span className="muted">no deadline</span>}
                  {call.days_left !== null ? (
                    // A pick that has closed since the brief picked it says so in the caution tone (Task 9, 18 Nov 2026).
                    <div className={call.days_left < 0 ? "meta closed-since" : "meta"}>{daysLeftText(call.days_left)}</div>
                  ) : null}
                </td>
                <td className="fit">
                  {fitBadge(call) ? <FitText row={call} /> : <span className="muted">not yet</span>}
                </td>
                <td>
                  <Verdict value={verdicts.claude?.verdict} empty="not reviewed" />
                </td>
                <td>
                  <Verdict value={verdicts.grok?.verdict} empty="not yet" />
                </td>
                <td>
                  {call.human_status ? (
                    <>
                      <StateWord value={call.human_status} />
                      <div className="meta"><PersonName by={call.human_by}>{nameOf(call.human_by)}</PersonName></div>
                    </>
                  ) : (
                    <span className="muted">undecided</span>
                  )}
                </td>
                <td className="wide reason">
                  {/* Both judges' reasons (Task 4, 18 Nov 2026): Grok gives one with every verdict. */}
                  <p className="clamp judge-reason"><b>Claude</b> {verdicts.claude?.reasoning ?? "not reviewed"}</p>
                  <p className="clamp judge-reason"><b>Grok</b> {verdicts.grok?.reasoning ?? "not yet"}</p>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
