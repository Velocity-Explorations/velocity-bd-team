// Small presentational pieces shared by the pages.

import { ArrowRight, ChevronRight, ExternalLink } from "lucide-react";
import type { ReactNode } from "react";
import { Notice } from "@/components/Notice";
import type { Detail } from "@/lib/details";
import { fitWord, type FitColumns } from "@/lib/fit";
import { PAGE_SIZE, type Pager } from "@/lib/filters";
import { wordTone, type WordTone } from "@/lib/values";

const LABELS: Record<string, string> = {
  kept: "passed",   // the keyword filter kept it (CV7)
  not_relevant: "not relevant",
  skipped_timeout: "timeout",
  no_award: "no award",
  not_submitted: "not submitted",
  cancelled_by_agency: "cancelled by the agency",
  proposed: "waiting",
};

/**
 * A status as a word in its color (sitewide v2, SV1), in place of a toned badge: grey by default, Pursue and Submitted
 * in white, won in green, failures in red (lib/values.ts, wordTone). Since 8 Dec 2026 this replaces David's 5 Nov red
 * for not relevant and 16 Nov amber for Unsure: decisions are greys.
 */
export function StateWord({ value, empty = "none", tone }: { value: string | null | undefined; empty?: string; tone?: WordTone }) {
  if (!value) return <span className="state-word tone-ink-4">{empty}</span>;
  return <span className={`state-word tone-${tone ?? wordTone(value)}`}>{LABELS[value] ?? value}</span>;
}

/**
 * A folded section in a card of its own (sitewide v2, AV3 and AV4): a chevron, the section's name, and a count or a hint at
 * the right; `open` unfolds it on arrival.
 */
export function Fold({ id, className, name, hint, hintTone, open, children }: {
  id?: string;
  className?: string;
  name: string;
  hint?: string;
  hintTone?: "caution";
  open?: boolean;
  children: ReactNode;
}) {
  return (
    <details id={id} className={`content-card fold${className ? ` ${className}` : ""}`} open={open || undefined}>
      <summary>
        <ChevronRight className="fold-chev" aria-hidden="true" />
        <span className="fold-name">{name}</span>
        {hint !== undefined ? <span className={`fold-hint${hintTone ? ` ${hintTone}` : ""}`}>{hint}</span> : null}
      </summary>
      <div className="content-card__body">{children}</div>
    </details>
  );
}

/** A judge's verdict as a word with a shape (SV1): yes a filled dot, maybe a ring, no a short dash beside a grey word. */
export function Verdict({ value, empty }: { value: string | null | undefined; empty: string }) {
  if (!value) return <span className="verdict verdict-none">{empty}</span>;
  return (
    <span className={`verdict verdict-${value}`}>
      <span className="verdict-mark" aria-hidden="true" />
      {value}
    </span>
  );
}

/** What an action reports, as a notice: Refused for an error, Done for the rest. */
export function Flash({ notice, error, link }: { notice?: string; error?: string; link?: { href: string; label: string } | null }) {
  if (error) {
    return (
      <Notice key={error} tone="conflict">
        {error}
      </Notice>
    );
  }
  if (notice) {
    return (
      <Notice key={notice} tone="good">
        {notice}
        {link ? (
          <>
            {" "}
            <a href={link.href}>{link.label}</a>
          </>
        ) : null}
      </Notice>
    );
  }
  return null;
}

/** Links to the pages either side of this one (lib/filters.ts pager), under a table that runs to more than a page. */
export function PageLinks({ pager }: { pager: Pager }) {
  if (pager.pages <= 1) return null;
  return (
    <nav className="pager" aria-label="Pages">
      {pager.prev ? <a className="btn" href={pager.prev} rel="prev">Previous {PAGE_SIZE}</a> : null}
      <span className="pager-where">Page {pager.page} of {pager.pages}</span>
      {pager.next ? <a className="btn" href={pager.next} rel="next">Next {pager.nextCount}</a> : null}
    </nav>
  );
}

/** A call's title, linked to its page on the portal in a new tab, with the external-link icon. */
export function TitleLink({ title, url, fallback }: { title: string | null; url: string | null; fallback: string }) {
  const text = title || fallback;
  return url ? (
    <a href={url} target="_blank" rel="noreferrer" className="call-title">
      {text}
      <ExternalLink aria-hidden="true" />
    </a>
  ) : (
    <span className="call-title">{text}</span>
  );
}

/** Hover text on something that is not a link: focusable and dotted, so the keyboard reaches it too. */
function tip(title: string | undefined, className = ""): { title?: string; tabIndex?: number; className?: string } {
  if (!title) return className ? { className } : {};
  return { title, tabIndex: 0, className: `${className} tip`.trim() };
}

/** A call's fit as text (SV1): the score in bold and the band, strong in white, the rest grey, with what it rests on as
 *  the hover text; nothing for a call with no score yet. */
export function FitText({ row }: { row: Partial<FitColumns> }) {
  const fit = fitWord(row);
  if (!fit) return null;
  return (
    <span {...tip(fit.why, fit.strong ? "fit-text strong" : "fit-text")}>
      {fit.score === null ? null : <><b>{fit.score}</b> </>}
      {fit.band}
    </span>
  );
}

/** A call's portal details (lib/details.ts), after the portal name in a row's meta line. */
export function Details({ items }: { items: Detail[] }) {
  return (
    <>
      {items.map((item, i) =>
        item.tone ? (
          <span key={i} {...tip(item.title, `badge tone-${item.tone}`)}>
            {item.text}
          </span>
        ) : item.href ? (
          <a key={i} href={item.href} title={item.title} {...(item.href.startsWith("mailto:") ? {} : { target: "_blank", rel: "noreferrer" })}>
            {item.text}
          </a>
        ) : (
          <span key={i} {...tip(item.title)}>
            {item.text}
          </span>
        ),
      )}
    </>
  );
}


/** One metric card inside a content card (sitewide v2, SV5): its label, number and line; with a detail, a link to it. */
export type InsetCard = {
  key: string; label: string; value: ReactNode; line?: string; href?: string; open?: string;
  dim?: boolean;      // a number counted, not ranked: grey (HV2)
  accent?: boolean;   // a number that needs the viewer: yellow (HV3, SV1)
};

/**
 * Numbers inside a card as flat cards (SV5): each row of up to `perRow` shares the house card's three rows, so labels,
 * numbers and lines line up. A card with a detail opens it and says so to a screen reader (`open`).
 */
export function InsetCards({ items, perRow }: { items: InsetCard[]; perRow?: number }) {
  const size = Math.max(1, perRow ?? items.length);
  const rows: InsetCard[][] = [];
  for (let i = 0; i < items.length; i += size) rows.push(items.slice(i, i + size));
  return (
    <div className="inset-cards">
      {rows.map((row, i) => (
        <div key={i} className="vt-card-row">
          {row.map((item) => {
            const parts = (
              <>
                <span className="vt-card__label">
                  {item.label}
                  {item.href ? <ArrowRight aria-hidden="true" /> : null}
                </span>
                <span className={`vt-card__number${item.accent ? " vt-card__number--needs-you" : item.dim ? " vt-card__number--dim" : ""}`}>{item.value}</span>
                <span className="vt-card__description">{item.line ?? ""}</span>
              </>
            );
            return item.href ? (
              <a key={item.key} href={item.href} className="vt-card vt-card--inset" aria-label={item.open}>{parts}</a>
            ) : (
              <div key={item.key} className="vt-card vt-card--inset">{parts}</div>
            );
          })}
        </div>
      ))}
    </div>
  );
}

/**
 * An explanation behind a 20 px button (sitewide v2, SV7), named by `label`. Its words show in the tooltip
 * (TooltipController) on hover, on a click and on keyboard focus, and a screen reader hears them as its description.
 */
export function InfoTip({ label, text }: { label: string; text: string }) {
  return (
    <button type="button" className="info-tip" aria-label={label} title={text}>
      <span aria-hidden="true">i</span>
    </button>
  );
}

/** A diamond (WV6): filled once passed, hollow still to come, in its gate's color or, for a decision, in white. Shared by
 *  the workspace's track and Home's Drafting card (HV3). */
export function Diamond({ gate, passed }: { gate: string | null; passed: boolean }) {
  return <span className={`dia${gate ? ` gate-${gate.replace("_", "-")}` : " decision"}${passed ? "" : " o"}`} aria-hidden="true" />;
}
