"use client";

import { Fragment, useState, type ReactNode } from "react";

/**
 * One of the card header's decisions (layout v2, WV12): a form decided in one click (Approve, Go), a button that opens
 * its form under the header (Ask for changes, Go with conditions, Mark submitted, Alignment's Approve with its
 * direction), or anything else as it is (Check again, the Add material or stop menu).
 */
export type HeaderAction =
  | { kind: "node"; key: string; node: ReactNode }
  | { kind: "toggle"; key: string; label: ReactNode; className: string; panel: ReactNode; disabled?: boolean; title?: string };

/**
 * The decisions at the right of the card's header, and the one form open under them as the header's last row. The forms
 * are the server's own, posting to the same actions with the same expected time, so a page left open still saves
 * nothing; only which form is open lives here. The header's grid places the two parts.
 */
export function HeaderActions({ actions }: { actions: HeaderAction[] }) {
  const [open, setOpen] = useState<string | null>(null);
  if (!actions.length) return null;
  const panel = actions.find((a) => a.kind === "toggle" && a.key === open);
  return (
    <>
      <div className="ws-decide">
        {actions.map((a) =>
          a.kind === "toggle" ? (
            <button key={a.key} type="button" className={a.className} aria-expanded={open === a.key} aria-controls={open === a.key ? `ws-form-${a.key}` : undefined}
              disabled={a.disabled} title={a.title} onClick={() => setOpen(open === a.key ? null : a.key)}>
              {a.label}
            </button>
          ) : (
            <Fragment key={a.key}>{a.node}</Fragment>
          ),
        )}
      </div>
      {panel && panel.kind === "toggle" ? (
        <div id={`ws-form-${panel.key}`} className="ws-head-form">{panel.panel}</div>
      ) : null}
    </>
  );
}
