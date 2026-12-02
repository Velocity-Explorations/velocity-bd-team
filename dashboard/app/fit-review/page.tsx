import type { Metadata } from "next";
import { fitReviewAction } from "@/app/actions";
import { AutomationCards } from "@/components/AutomationCards";
import { PortalLogo } from "@/components/PortalLogo";
import { preloadShell, Shell } from "@/components/Shell";
import { FitBadge, Flash, TitleLink } from "@/components/bits";
import { descriptionCell } from "@/lib/description";
import { whyThisScore } from "@/lib/fit";
import { choiceLabel, currentCall, disagreements, FIT_CHOICES, FIT_NOTE_MAX, nextUnrated, place, progress, weekCounts } from "@/lib/fitreview";
import { formatDue } from "@/lib/format";
import { listingBadge } from "@/lib/listing";
import { labeler, timeZone } from "@/lib/me";
import { displayPerson } from "@/lib/people";
import { fitReviewQueue, fitReviewRatingsOn } from "@/lib/queries";
import { firstParam, isClosed } from "@/lib/text";
import { allowlist, currentViewer } from "@/lib/viewer";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Fit review" };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/**
 * Automation, Fit review (Shaun's round, FR1 to FR3, PRO-898): the week's new calls (first seen in the last 7 days, kept
 * by the filter, with a fit score) one at a time, with the fit badge and the reasons behind the score. The viewer rates
 * each Good fit, Not a fit or Unsure with a reason, then saves and moves on, or skips. Beside it, the week's counts and
 * the ratings the fit score contradicts, which the weekly review of the fit ratings reads; nothing here changes a score.
 */
export default async function FitReviewPage({ searchParams }: { searchParams: SearchParams }) {
  preloadShell("automation");
  const sp = await searchParams;
  const [queue, viewer, tz, label] = await Promise.all([fitReviewQueue(), currentViewer(), timeZone(), labeler()]);
  const ids = queue.map((c) => c.id);
  const ratings = await fitReviewRatingsOn(ids);
  const mine = new Set(ratings.filter((r) => r.given_by === viewer).map((r) => r.call_id));
  const callId = currentCall(ids, mine, firstParam(sp.call, 300));
  const call = queue.find((c) => c.id === callId) ?? null;
  const own = call ? ratings.find((r) => r.call_id === call.id && r.given_by === viewer) : undefined;
  const next = call ? nextUnrated(ids, mine, call.id) : null;
  const done = progress(ids, mine);
  const counts = weekCounts(ratings);
  const byId = new Map(queue.map((c) => [c.id, c]));
  const against = disagreements(ratings, (id) => byId.get(id)?.fit_band ?? null);
  const users = allowlist();
  const nameOf = (by: string) => label(displayPerson(by, users));
  const why = call ? whyThisScore(call) : null;
  const kind = call ? listingBadge(call.listing) : null;
  const summary = call ? descriptionCell(call.portal, call.description, call.extra, call.ai_summary).text : "";

  return (
    <Shell section="automation">
      <h1 className="sr-only">Fit review</h1>
      <AutomationCards current="fit-review" />
      <Flash notice={firstParam(sp.notice, 300)} error={firstParam(sp.error, 300)} />
      <div className="lead-line">
        <p className="muted">
          For the team: rate each new call and say why. The ratings are read each week with the fit ratings; nothing here
          changes a score.
        </p>
        {viewer && ids.length ? <p className="fit-progress muted">{done.rated} rated, {done.toGo} to go</p> : null}
      </div>
      <div className="with-side fit-review">
        <div className="main-col">
          {ids.length === 0 ? (
            <div className="empty">
              <p className="title">No new call this week.</p>
              <p className="muted">Calls first seen in the last 7 days show here once the filter keeps them and they have a fit score.</p>
            </div>
          ) : !call ? (
            <div className="empty">
              <p className="title">You have rated every new call this week.</p>
              <p className="muted">Open a call under Disagreements to review to change its rating, or come back after the next scan.</p>
            </div>
          ) : (
            <section className="content-card fit-call" data-call-id={call.id} aria-labelledby="fit-call-label">
              <h2 id="fit-call-label" className="content-card__label">Call {place(ids, call.id)} of {ids.length} new this week</h2>
              <div className="content-card__body">
                <div className="call-with-logo">
                  <PortalLogo portal={call.portal} />
                  <div className="call-body">
                    <TitleLink title={call.title} url={call.url} fallback={call.id} />
                    <p className="fit-call-meta meta details">
                      <span>{call.portal}</span>
                      {call.department ? <span>{call.department}</span> : null}
                      <span>{call.due_date ? `closes ${formatDue(call.due_date, tz)}` : "no deadline given"}</span>
                    </p>
                    <div className="fit-call-badges meta badges">
                      {call.type ? <span className="badge tone-info">{call.type}</span> : null}
                      {kind ? <span className="badge tone-info" title={kind.title}>{kind.text}</span> : null}
                      {isClosed(call.extra) ? <span className="badge tone-grey">closed</span> : null}
                    </div>
                  </div>
                </div>
                {summary ? <p className="fit-call-summary">{summary}</p> : null}
                <div className="fit-facts">
                  <div>
                    <p className="field-label">Fit</p>
                    <FitBadge row={call} />
                  </div>
                  <div>
                    <p className="field-label">Why it scored this</p>
                    {why && why.parts.length ? (
                      <ul className="why-parts">
                        {why.parts.map((part) => <li key={part}>{part}</li>)}
                      </ul>
                    ) : (
                      <p className="muted">{why?.headline}</p>
                    )}
                  </div>
                </div>
                {viewer ? (
                  <form action={fitReviewAction} className="fit-form">
                    <input type="hidden" name="call_id" value={call.id} />
                    <input type="hidden" name="next" value={next ?? ""} />
                    <fieldset className="fit-choices">
                      <legend className="field-label">Your rating</legend>
                      {FIT_CHOICES.map((c) => (
                        <label key={c.value} className={`fit-choice tone-${c.tone}`}>
                          <input type="radio" name="rating" value={c.value} required defaultChecked={own?.rating === c.value} />
                          {c.label}
                        </label>
                      ))}
                    </fieldset>
                    <label className="field">
                      <span className="field-label">Why</span>
                      <textarea name="note" rows={3} maxLength={FIT_NOTE_MAX} required placeholder="A few words, saved with the rating"
                        defaultValue={own?.note ?? ""} />
                    </label>
                    <div className="fit-actions">
                      <button type="submit" className="btn-primary">Save and next</button>
                      {next ? <a className="btn" href={`/fit-review?call=${encodeURIComponent(next)}`}>Skip</a> : null}
                    </div>
                  </form>
                ) : (
                  <p className="muted">Choose who you are (top right) to rate this call.</p>
                )}
              </div>
            </section>
          )}
        </div>
        <aside className="side-col" aria-label="This week's ratings and disagreements">
          <section className="content-card fit-week" aria-labelledby="fit-week">
            <h2 id="fit-week" className="content-card__label">This week</h2>
            <div className="content-card__body">
              <div className="stat-cells">
                {FIT_CHOICES.map((c) => (
                  <div key={c.value}>
                    <b>{counts[c.value]}</b>
                    <span>{c.label.toLowerCase()}</span>
                  </div>
                ))}
              </div>
            </div>
          </section>
          <section className="content-card fit-disagreements" aria-labelledby="fit-against">
            <h2 id="fit-against" className="content-card__label">Disagreements to review</h2>
            <div className="content-card__body">
              <p className="muted">
                A rating the fit score contradicts: good fit on a weak or ruled out call, or not a fit on a strong one. The weekly
                review of the fit ratings reads them; nothing changes a score on its own.
              </p>
              {against.length ? (
                <ul className="fit-against">
                  {against.map((r) => {
                    const rated = byId.get(r.call_id);
                    return (
                      <li key={`${r.call_id}-${r.given_by}`} data-call-id={r.call_id} data-person={r.given_by}>
                        <a href={`/fit-review?call=${encodeURIComponent(r.call_id)}`}>{rated?.title || r.call_id}</a>
                        <div className="meta">
                          {rated ? <FitBadge row={rated} /> : null}
                          <span>
                            {nameOf(r.given_by)}: {choiceLabel(r.rating)}
                          </span>
                        </div>
                        {r.note ? <p className="muted">{r.note}</p> : null}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <p className="muted">None this week.</p>
              )}
              <a className="btn" href="/fit">Open Fit ratings</a>
            </div>
          </section>
        </aside>
      </div>
    </Shell>
  );
}
