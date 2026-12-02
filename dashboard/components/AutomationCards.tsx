import { ViewCards } from "@/components/ViewCards";
import { formatTime } from "@/lib/format";
import { kindsLine } from "@/lib/home";
import {
  countDecidedRequests, countProblemRuns, countRuns, fitRatingCount, fitReviewCounts, judgeAgreement, lastCompletedRun, topRatingsSummary,
  waitingRequests,
} from "@/lib/queries";
import { timeZone } from "@/lib/me";
import { automationCards, lastRunLine, type AutomationPage } from "@/lib/views";
import { currentViewer } from "@/lib/viewer";

/** Automation's row of view cards (PRO-570, PRO-573): Fit review (FR3, PRO-898), Fit ratings, Top 10 reviews, Agent update
 *  requests, Decided requests, Scans, Scan problems and Judges agree. */
export async function AutomationCards({ current }: { current: AutomationPage }) {
  const viewer = await currentViewer();
  const [requests, decided, runs, problems, latest, agreement, ratings, reviews, review] = await Promise.all([
    waitingRequests(),
    countDecidedRequests(),
    countRuns(),
    countProblemRuns(),
    lastCompletedRun(),
    judgeAgreement(),
    fitRatingCount(),
    topRatingsSummary(),
    fitReviewCounts(viewer),
  ]);
  const finished = latest ? formatTime(latest.finished_at ?? latest.started_at, await timeZone()) : "";
  return (
    <ViewCards
      label="Automation views"
      cards={automationCards({
        current,
        waiting: requests.length,
        kinds: kindsLine(requests.map((r) => r.kind)),
        decided,
        runs,
        problems,
        lastRun: lastRunLine(finished),
        agree: agreement,
        ratings,
        reviews,
        review: { ...review, viewer: Boolean(viewer) },
      })}
    />
  );
}
