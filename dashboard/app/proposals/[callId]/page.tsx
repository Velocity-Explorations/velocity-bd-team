import type { Metadata } from "next";
import type { ReactNode } from "react";
import { notFound } from "next/navigation";
import { preloadShell, Shell } from "@/components/Shell";
import { ReviewReport } from "@/components/ReviewReport";
import { SlopResult } from "@/components/SlopResult";
import { Toast } from "@/components/Toast";
import { StepCard, StepList, WorkspaceHeader, WorkspacePanels } from "@/components/Workspace";
import { WorkspaceLiveProvider } from "@/components/WorkspaceLive";
import { Flash } from "@/components/bits";
import { drafting, labeler, timeZone } from "@/lib/me";
import { pastWorkGroups, pastWorkLabel } from "@/lib/pastwork";
import { draftMode, needsOwner } from "@/lib/modes";
import { liveWorkspace, pastWork, workspace } from "@/lib/queries";
import { formatTime } from "@/lib/format";
import { liveStepOf, stepProgress } from "@/lib/progress";
import { firstParam } from "@/lib/text";
import { allowlist, currentViewer, team } from "@/lib/viewer";
import { displayPerson } from "@/lib/people";
import { draftOnDrive, latestReport, latestSteps, openStep, parseJson, permissions, STEPS } from "@/lib/workspace";

export const dynamic = "force-dynamic";

type Params = Promise<{ callId: string }>;
type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const found = await workspace(decodeURIComponent((await params).callId));
  return { title: found?.call.title || "Proposal workspace" };
}

/**
 * The proposal workspace (PW1 to PW25, PRO-580): one pursuit followed step by step. The header, the step list with
 * its stage track and checklist, and the open step's card, with People, Checklist and History under the header.
 * `?step=` opens a step the pursuit has reached; a done step opens read only. `&view=slop` opens the AI slop
 * check's result in the card (PW20), and `&lines=` the scanned text beside it at those lines.
 * Layout v2 (docs/design/workspace-v2, David, 8 Dec 2026): the page takes up to 2,200 px, a success notice shows as a
 * toast at the bottom right, and an error in the card's header, beside the action that failed (WV1, WV4).
 */
export default async function WorkspacePage({ params, searchParams }: { params: Params; searchParams: SearchParams }) {
  preloadShell("proposals");   // the frame's queries run beside this page's
  const callId = decodeURIComponent((await params).callId);
  const sp = await searchParams;
  const found = await workspace(callId);
  if (!found) notFound();
  const { call, pursuit } = found;
  if (!pursuit) {
    return (
      <Shell section="proposals">
        <h1 className="sr-only">{call.title || call.id}</h1>
        <div className="empty">
          <p className="title">This call has no draft yet.</p>
          <p className="muted">
            Start the draft from <a href="/proposals">To draft</a> or the call&apos;s Decide menu once it is marked Pursue.
          </p>
        </div>
      </Shell>
    );
  }
  const [viewer, label, tz, worker, past] = await Promise.all([currentViewer(), labeler(), timeZone(), drafting(), pastWork()]);
  const chosen = parseJson<{ id?: string | null }[]>(pursuit.builds_on, []).map((item) => item?.id).filter((id): id is string => Boolean(id));
  const library = {
    groups: pastWorkGroups(past.items, chosen).map((g) => ({ title: g.title, items: g.items.map((i) => ({ id: i.id, label: pastWorkLabel(i) })) })),
    indexed: past.indexedAt ? formatTime(past.indexedAt, tz) : null,
  };
  const users = allowlist();
  const name = (who: string) => label(displayPerson(who, users));
  const latest = latestSteps(found.steps);
  const open = openStep(firstParam(sp.step, 40) || undefined, latest, pursuit.current_step);
  const row = latest.get(open);
  const can = permissions(viewer, pursuit.owner, parseJson<string[]>(pursuit.collaborators, []));
  // A step waiting for the worker or being worked shows live, asked again every 10 seconds (PRO-927); so does one the
  // worker is about to go on from by itself, in the draft's mode (PRO-969).
  const current = latest.get(pursuit.current_step);
  const goingOn = pursuit.state === "working" && current?.state === "ready" && !needsOwner(current, draftMode(pursuit));
  const live = goingOn || found.steps.some((s) => s.state === "queued" || s.state === "working") ? await liveWorkspace(call.id) : null;
  const running = live ? liveStepOf(live.steps) : null;
  const percent = live && running?.state === "working" ? stepProgress(new Date(live.now), running, live.typical).percent : null;
  const notice = firstParam(sp.notice, 300);
  const error = firstParam(sp.error, 300);
  const slop = Boolean(row) && firstParam(sp.view, 10) === "slop";
  const report = firstParam(sp.view, 10) === "review" ? latestReport(found.steps) : null;   // the Color Team Review (PRO-975)
  return (
    <Shell section="proposals">
      <div className="ws-page">
        <WorkspaceHeader call={call} pursuit={pursuit} draft={draftOnDrive(found.steps)} label={name} tz={tz} />
        {row && !slop && !report ? null : <Flash error={error} />}
        <WorkspacePanels call={call} pursuit={pursuit} checklist={found.checklist} events={found.events} step={open} can={can}
          people={(await team()).map((person) => ({ name: person.name, label: label(person.name) }))} label={name} tz={tz} />
        <LiveBody live={live} callId={call.id} tz={tz}>
          <div className="ws-body">
            <StepList latest={latest} open={open} reading={Boolean(report)} call={call} pursuit={pursuit} checklist={found.checklist} events={found.events} edits={found.edits}
              steps={found.steps} folder={found.folder} viewer={viewer} can={can} label={name} tz={tz} percent={percent} />
            {report ? <ReviewReport report={report} step={open} tz={tz} /> : row && slop ? (
              <SlopResult call={call} pursuit={pursuit} row={row} scan={found.scan} job={found.job} canCheck={can.contribute}
                hasDraft={found.steps.some((s) => s.step === "draft" && (s.state === "ready" || s.state === "approved"))}
                linesParam={firstParam(sp.lines, 20) || undefined} tz={tz} />
            ) : row ? (
              <StepCard call={call} pursuit={pursuit} row={row} steps={found.steps} checklist={found.checklist} changes={found.changes}
                scan={found.scan} job={found.job} library={library} can={can} worker={worker} label={name} tz={tz} error={error || undefined} />
            ) : (
              <p className="muted">Nothing has been queued for this pursuit yet.</p>
            )}
          </div>
        </LiveBody>
        {notice ? <Toast key={notice} text={notice} /> : null}
      </div>
    </Shell>
  );
}

/** While a step waits for the worker or runs, the step list and the card read one live poll (PRO-927; layout v2, WV9,
 *  WV13, WV14); otherwise the body stands alone. */
function LiveBody({ live, callId, tz, children }: { live: Awaited<ReturnType<typeof liveWorkspace>>; callId: string; tz: string; children: ReactNode }) {
  if (!live) return <>{children}</>;
  return (
    <WorkspaceLiveProvider callId={callId} initial={live} labels={Object.fromEntries(STEPS.map((s) => [s.name, s.label]))} tz={tz}>
      {children}
    </WorkspaceLiveProvider>
  );
}
