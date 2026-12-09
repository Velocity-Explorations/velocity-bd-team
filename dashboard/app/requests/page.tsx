import type { Metadata } from "next";
import { decideRequestAction } from "@/app/actions";
import { AutomationCards } from "@/components/AutomationCards";
import { preloadShell, Shell } from "@/components/Shell";
import { Flash, StateWord } from "@/components/bits";
import { formatTime } from "@/lib/format";
import { countDecidedRequests, decidedRequests, waitingRequests, type RequestRow } from "@/lib/queries";
import { APPLY_WHEN, kindLabel, nextStep, previewText } from "@/lib/requests";
import { timeZone } from "@/lib/me";
import { firstParam } from "@/lib/text";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Requests" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

function WaitingCard({ req, tz }: { req: RequestRow; tz: string }) {
  const preview = previewText(req.preview);
  return (
    <section className="latest edge-warn request" aria-label={`Request ${req.id}`} data-request-id={req.id}>
      <div className="meta">
        <span className="num">#{req.id}</span>
        <span className="badge tone-grey">{kindLabel(req.kind)}</span>
        <span>
          asked by {req.requested_by}, <span className="when">{formatTime(req.requested_at, tz)}</span>
        </span>
      </div>
      <p className="request-summary">{req.summary}</p>
      {req.reason ? <p className="muted">Why: {req.reason}</p> : null}
      {preview ? <p className="preview">{preview}</p> : null}
      <form action={decideRequestAction} className="request-decide">
        <input type="hidden" name="id" value={req.id} />
        <input type="text" name="note" maxLength={2000} placeholder="Note (optional)" aria-label={`Note on request ${req.id}`} />
        <div className="buttons">
          <button type="submit" name="choice" value="approve" className="fn-approve" title={`Approve request ${req.id}`}>
            Approve
          </button>
          <button type="submit" name="choice" value="reject" className="fn-stop" title={`Reject request ${req.id}`}>
            Reject
          </button>
        </div>
      </form>
    </section>
  );
}

/**
 * Automation, Requests (PRO-570, PRO-573; sitewide v2, AV2): a Waiting and Decided switch, the requests waiting for
 * approval, oldest first, or (`?view=decided`) the last 50 decided, newest first, with their result.
 */
export default async function RequestsPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("automation");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const view = firstParam(sp.view, 20) === "decided" ? "decided" : "requests";
  const [waiting, decidedCount, decided] = await Promise.all([
    waitingRequests(),
    countDecidedRequests(),
    view === "decided" ? decidedRequests(50) : Promise.resolve([]),
  ]);
  const tz = await timeZone();

  return (
    <Shell section="automation">
      <h1 className="sr-only">Requests</h1>
      <AutomationCards current="requests" />
      <div className="view-switch">
        <nav className="segmented" aria-label="Requests">
          {([["requests", "Waiting", "/requests", waiting.length], ["decided", "Decided", "/requests?view=decided", decidedCount]] as const).map(
            ([key, label, href, n]) => (
              <a key={key} href={href} className={view === key ? "active" : undefined} aria-current={view === key ? "page" : undefined}>
                <span className="seg-name">{label}</span>
                <span className="seg-count">{n}</span>
              </a>
            ),
          )}
        </nav>
      </div>
      <div className="lead-line">
        <p className="muted">
          Changes the portal assistant was asked to make. Nothing changes until someone approves a request here; the scan machine
          then carries it out {APPLY_WHEN}.
        </p>
        <p className="bar-count">
          {view === "decided"
            ? `${decided.length} decided, newest first`
            : `${waiting.length} ${waiting.length === 1 ? "request" : "requests"} waiting`}
        </p>
      </div>

      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />

      {view === "requests" ? (
        waiting.length === 0 ? (
          <div className="empty">
            <p className="title">Nothing is waiting for approval.</p>
            <p className="muted">
              A request appears here when someone asks the assistant to change a portal&apos;s keywords, review a call again,
              scan a portal now, start a draft or report a scraper fault. <a href="/requests?view=decided">See decided requests</a>.
            </p>
          </div>
        ) : (
          waiting.map((req) => <WaitingCard key={req.id} req={req} tz={tz} />)
        )
      ) : null}

      {view === "decided" ? (decided.length === 0 ? (
        <div className="empty">
          <p className="muted">No request has been decided yet.</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Request</th>
                <th>Status</th>
                <th>Asked by</th>
                <th>Decided</th>
                <th>Result</th>
              </tr>
            </thead>
            <tbody>
              {decided.map((req) => (
                <tr key={req.id} data-request-id={req.id}>
                  <td className="call">
                    <span>
                      <span className="num">#{req.id}</span> {req.summary}
                    </span>
                    <div className="meta">
                      <span>{kindLabel(req.kind)}</span>
                    </div>
                  </td>
                  <td>
                    <StateWord value={req.status} tone={req.status === "rejected" ? "ink-2" : undefined} />
                  </td>
                  <td className="nowrap">{req.requested_by}</td>
                  <td>
                    <span className="nowrap">{req.decided_by ?? ""}</span>
                    <div className="meta">
                      <span className="when">{formatTime(req.decided_at, tz)}</span>
                    </div>
                    {req.decision_note ? <div className="muted">{req.decision_note}</div> : null}
                  </td>
                  <td className="reason">
                    {req.status === "failed" ? (
                      <span className="error-text">{nextStep(req.kind, req.status, req.result)}</span>
                    ) : (
                      nextStep(req.kind, req.status, req.result)
                    )}
                    {req.applied_at ? (
                      <div className="meta">
                        <span className="when">{formatTime(req.applied_at, tz)}</span>
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )) : null}
    </Shell>
  );
}
