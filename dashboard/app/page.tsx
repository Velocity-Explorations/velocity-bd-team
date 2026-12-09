import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { DRAFTS_SHOWN, DraftingCard, PipelineCard, ResultsCard } from "@/components/HomeCards";
import { preloadShell, Shell } from "@/components/Shell";
import { Flash } from "@/components/bits";
import { localDay } from "@/lib/format";
import { scanLate, shortWhen } from "@/lib/home";
import { labeler, openingRedirect, timeZone } from "@/lib/me";
import { pickPeriod } from "@/lib/outcomes";
import { aliasesFor, displayPerson } from "@/lib/people";
import { stepProgress } from "@/lib/progress";
import { sortIntoViews } from "@/lib/proposals";
import { listProposals, listRuns, proposalCalls, rankingCandidates, workingSteps } from "@/lib/queries";
import { firstParam } from "@/lib/text";
import { allowlist, currentViewer } from "@/lib/viewer";

export const dynamic = "force-dynamic";
// The title template in layout.tsx only applies below the root segment, so this one is spelled out.
export const metadata: Metadata = { title: "Home | BD Team" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/**
 * Home (H1 to H5, PRO-570; option A of Shaun's round since 2 Dec 2026, PRO-899; sitewide v2, HV1 to HV5): three content
 * cards, Qualified pipeline, Drafting, and Submitted and results, each with one way into its view. No header row (A4);
 * requests live on the top bar's Automation count and the last scan in the pipeline's headline (A5). It reads the ledger
 * live and records nothing (H5).
 */
export default async function HomePage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("home");   // the frame's queries run beside this page's
  const sp = await searchParams;
  const opening = await openingRedirect();
  if (opening) redirect(opening);
  const users = allowlist();
  const [tz, label, candidates, rows, register, latest, viewer] = await Promise.all([
    timeZone(),
    labeler(),
    rankingCandidates(),
    proposalCalls({ portals: [], state: "all", tag: "" }),
    listProposals(),
    listRuns(1),
    currentViewer(),
  ]);
  const now = new Date();
  const run = latest[0];
  const updated = { text: run ? `Updated ${shortWhen(run.finished_at ?? run.started_at, tz)}` : "No scan yet", late: scanLate(run, now) };
  const shown = sortIntoViews(rows).drafting.slice(0, DRAFTS_SHOWN);
  const working = await workingSteps(shown.filter((r) => r.step_state === "working").map((r) => r.id));
  const progress = Object.fromEntries(working.steps.map((s) => [s.call_id, stepProgress(now, s, working.typical).percent]));
  const day = localDay(now.toISOString(), tz);
  const nameOf = (by: string | null) => label(displayPerson(by, users));

  return (
    <Shell section="home">
      <h1 className="sr-only">Home</h1>
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      <div className="home-cards">
        <PipelineCard candidates={candidates} updated={updated} />
        <DraftingCard rows={rows} names={viewer ? aliasesFor(viewer, users) : []} progress={progress} nameOf={nameOf} />
        <ResultsCard rows={rows} register={register} tz={tz} day={day} period={pickPeriod(firstParam(sp.period, 10))} />
      </div>
    </Shell>
  );
}
