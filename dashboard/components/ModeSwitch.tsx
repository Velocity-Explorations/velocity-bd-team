"use client";

import { useState } from "react";
import { setModeAction } from "@/app/actions";
import { modeLabel, MODES, modeStops, type Mode } from "@/lib/modes";

/**
 * How far the draft runs before it stops for its owner (PRO-969, David, 10 Dec 2026), in the Progress panel: Manual,
 * Semi-Auto or Auto, with where the chosen one stops under it. The owner switches with one click, at any step, while a step
 * runs or waits. A mode that would not stop at the step waiting now approves it, so that switch says so and asks first.
 * Everyone else reads the mode.
 */
export function ModeSwitch({ callId, step, mode, waiting, canChange }: {
  callId: string;
  step: string;
  mode: Mode;
  waiting: { label: string; goesOn: Mode[] } | null;   // the step waiting for the owner, and the modes that go on from it
  canChange: boolean;
}) {
  const [asked, setAsked] = useState<Mode | null>(null);
  const form = (value: Mode, className: string, words: string, title?: string) => (
    <form key={value} action={setModeAction}>
      <input type="hidden" name="call_id" value={callId} />
      <input type="hidden" name="step" value={step} />
      <input type="hidden" name="mode" value={value} />
      <button type="submit" className={className} title={title}>{words}</button>
    </form>
  );
  return (
    <div className="ws-mode">
      <span className="ws-label" id="ws-mode-label">Mode</span>
      {canChange ? (
        <div className="segmented ws-mode-switch" role="group" aria-labelledby="ws-mode-label">
          {MODES.map((m) => (
            m.value === mode ? (
              <button key={m.value} type="button" className="active" aria-pressed="true" title={m.stops} onClick={() => setAsked(null)}>{m.label}</button>
            ) : waiting?.goesOn.includes(m.value) ? (
              <button key={m.value} type="button" aria-pressed="false" aria-expanded={asked === m.value} title={m.stops}
                onClick={() => setAsked(m.value)}>{m.label}</button>
            ) : (
              form(m.value, "", m.label, m.stops)
            )
          ))}
        </div>
      ) : (
        <span className="ws-mode-name">{modeLabel(mode)}</span>
      )}
      <p className="ws-mode-line">{modeStops(mode)}.</p>
      {asked && asked !== mode && waiting ? (
        <div className="ws-mode-ask" role="status">
          <p>{modeLabel(asked)} approves {waiting.label}, which waits for you now, and goes on.</p>
          <div>
            {form(asked, "btn ws-outline", `Switch to ${modeLabel(asked)}`)}
            <button type="button" className="btn-text" onClick={() => setAsked(null)}>Cancel</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
