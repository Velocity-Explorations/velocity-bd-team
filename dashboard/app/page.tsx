import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { DraftingCard, PipelineCard, ResultsCard } from "@/components/HomeCards";
import { preloadShell, Shell } from "@/components/Shell";
import { Flash } from "@/components/bits";
import { formatAgo, formatTime, localDay } from "@/lib/format";
import { labeler, openingRedirect, timeZone } from "@/lib/me";
import { pickPeriod } from "@/lib/outcomes";
import { displayPerson } from "@/lib/people";
import { judgeAgreement, lastCompletedRun, listProposals, listRuns, proposalCalls, rankingCandidates, waitingRequests } from "@/lib/queries";
import { firstParam } from "@/lib/text";
import { allowlist } from "@/lib/viewer";

export const dynamic = "force-dynamic";
// The title template in layout.tsx only applies below the root segment, so this one is spelled out.
export const metadata: Metadata = { title: "Home | BD Team" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/**
 * Home (H1 to H5, PRO-570; option A of Shaun's round since 2 Dec 2026, PRO-899): three content cards, Qualified
 * pipeline, Drafting, and Submitted and results, each opening its view; then the status line and the briefs. It reads the
 * ledger live and records nothing (H5): the Top 10, its Decide menus and its pick ratings left Home, and /brief keeps the
 * Monday list and the list to watch.
 */
export default async function HomePage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("home");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const opening = await openingRedirect();
  if (opening) redirect(opening);
  const users = allowlist();
  const [tz, label, candidates, rows, register, requests, latest, lastRun, agreement] = await Promise.all([
    timeZone(),
    labeler(),
    rankingCandidates(),
    proposalCalls({ portals: [], state: "all", tag: "" }),
    listProposals(),
    waitingRequests(),
    listRuns(1),
    lastCompletedRun(),
    judgeAgreement(),
  ]);
  const run = latest[0];
  const day = localDay(new Date().toISOString(), tz);
  const nameOf = (by: string | null) => label(displayPerson(by, users));

  return (
    <Shell section="home">
      <h1 className="sr-only">Home</h1>
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      <div className="home-cards">
        <PipelineCard candidates={candidates} />
        <DraftingCard rows={rows} candidates={candidates} nameOf={nameOf} />
        <ResultsCard rows={rows} register={register} tz={tz} day={day} period={pickPeriod(firstParam(sp.period, 10))} />
      </div>

      <p className="status-line">
        <Link href="/requests">
          {requests.length} {requests.length === 1 ? "request" : "requests"} waiting
        </Link>
        <span aria-hidden="true">·</span>
        <Link href="/runs">
          {run
            ? `Last scan ${run.status === "completed" ? "completed" : run.status.replace("_", " ")}, ${formatTime(run.started_at, tz)} (${formatAgo(run.started_at)})`
            : "No scan yet"}
          {run && run.status !== "completed" && lastRun ? `; last completed ${formatTime(lastRun.finished_at ?? lastRun.started_at, tz)}` : ""}
        </Link>
        <span aria-hidden="true">·</span>
        <Link href="/judges">
          {agreement && agreement.both
            ? `Claude and Grok agree on ${Math.round((100 * agreement.agree) / agreement.both)}% of the calls both judged`
            : "Claude and Grok have not both judged a call yet"}
        </Link>
      </p>
      <p className="brief-link">
        <Link href="/brief">This week&apos;s brief and past weekly briefs</Link>
      </p>
    </Shell>
  );
}
