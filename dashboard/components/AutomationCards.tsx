import { ViewCards } from "@/components/ViewCards";
import { kindsLine } from "@/lib/home";
import { matchPercent } from "@/lib/judges";
import { fitUnratedCount, judgeRecords, latestPortalRuns, waitingRequests } from "@/lib/queries";
import { portalsScanned } from "@/lib/runs";
import { automationCards, type AutomationPage } from "@/lib/views";

/** Automation's three cards (sitewide v2, AV1): Requests, Health and Fit settings. */
export async function AutomationCards({ current }: { current: AutomationPage }) {
  const [requests, latest, records, unrated] = await Promise.all([waitingRequests(), latestPortalRuns(), judgeRecords(), fitUnratedCount()]);
  return (
    <ViewCards
      label="Automation views"
      cards={automationCards({
        current,
        waiting: requests.length,
        kinds: kindsLine(requests.map((r) => r.kind)),
        scans: portalsScanned(latest, new Date()),
        match: matchPercent(records, "claude"),
        unrated,
      })}
    />
  );
}
