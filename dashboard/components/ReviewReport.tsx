import { ArrowLeft } from "lucide-react";
import { Markdown } from "@/components/Markdown";
import { formatTime } from "@/lib/format";
import { blocks, contents } from "@/lib/markdown";
import { latestReport, stepInfo } from "@/lib/workspace";

/**
 * The Color Team Review (PRO-975, David, 10 Dec 2026): one report of what each color team checked, found and changed, and how
 * each ended, opened from the step list at any step and from the submission packet. The worker puts it together after each
 * team's review; its Word file is in the draft's Drive folder.
 */
export function ReviewReport({ report, step, tz }: { report: NonNullable<ReturnType<typeof latestReport>>; step: string; tz: string }) {
  const parts = contents(blocks(report.text));
  return (
    <section className="ws-card ws-report" aria-labelledby="ws-step-title">
      <div className="ws-step-head">
        <h2 id="ws-step-title">
          Color Team Review
          <span className="ws-attempt">{report.done} of {report.of} teams</span>
        </h2>
        {report.link ? (
          <div className="ws-decide">
            <a className="btn ws-outline" href={report.link} target="_blank" rel="noreferrer">
              <img src="/logos/google-drive.png" alt="" width={14} height={13} />Open the Word file in Drive
            </a>
          </div>
        ) : null}
        <div className="ws-head-line">
          <p>
            What each color team checked, found and changed, and how it ended.{report.at ? ` Put together ${formatTime(report.at, tz)}.` : ""} It is
            brought up to date after every color team review.
          </p>
        </div>
      </div>
      <div className="ws-card-body">
        <nav className="ws-subcrumb" aria-label="Back to the step">
          <a href={`?step=${encodeURIComponent(step)}`}><ArrowLeft aria-hidden="true" />{stepInfo(step)?.label ?? step}</a>
          <span>/ Color Team Review</span>
        </nav>
        <nav className="ws-report-parts" aria-label="In this report">
          {parts.map((part) => <a key={part.id} href={`#${part.id}`}>{part.text}</a>)}
        </nav>
        <Markdown text={report.text} />
      </div>
    </section>
  );
}
