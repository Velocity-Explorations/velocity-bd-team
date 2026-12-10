"use client";

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { formatTime } from "@/lib/format";
import {
  compactLine,
  duration,
  liveStepOf,
  nothingSent,
  phaseList,
  placeInLine,
  queuedLine,
  rowLine,
  startsIn,
  stateSignature,
  stepProgress,
  workingLine,
  type LiveStep,
  type QueueItem,
  type Typical,
} from "@/lib/progress";

/** How often the live view asks again while a step waits or runs. */
export const LIVE_POLL_MS = 10_000;

type Live = { now: string; steps: LiveStep[]; queue: QueueItem[]; typical: Typical; worker: { readiness: string; seenAt: string | null } };
type LiveValue = { live: Live; now: Date; labels: Record<string, string>; tz: string };

const LiveContext = createContext<LiveValue | null>(null);

/**
 * The draft's step waiting for the worker or being worked, live (PRO-927, David, 7 Dec 2026): asked again every 10
 * seconds, the time so far moving each second, and the page's data reloaded when any step's state changes, so what the
 * worker saved shows without a reload. Layout v2 (WV9, WV13, WV14) shows it in place: in the step's row of the step list,
 * in the stage track, and in the card's header; this provider holds the one poll they all read.
 */
export function WorkspaceLiveProvider({ callId, initial, labels, tz, children }: {
  callId: string;
  initial: Live;
  labels: Record<string, string>;   // each step's name in words, as the step list shows it
  tz: string;
  children: ReactNode;
}) {
  const router = useRouter();
  const [live, setLive] = useState<Live>(initial);
  const [now, setNow] = useState<Date>(() => new Date(initial.now));
  const seen = useRef(stateSignature(initial.steps));

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function poll() {
      try {
        const response = await fetch(`/api/workspace?call=${encodeURIComponent(callId)}`, { cache: "no-store" });
        if (response.ok && !stopped) {
          const data = (await response.json()) as Live;
          setLive(data);
          setNow(new Date());
          const signature = stateSignature(data.steps);
          if (signature !== seen.current) {
            seen.current = signature;
            router.refresh();
          }
        }
      } catch {
        // The next poll asks again.
      }
      if (!stopped) timer = setTimeout(poll, LIVE_POLL_MS);
    }
    timer = setTimeout(poll, LIVE_POLL_MS);
    const tick = setInterval(() => setNow(new Date()), 1000);   // the time so far moves between polls
    return () => {
      stopped = true;
      if (timer) clearTimeout(timer);
      clearInterval(tick);
    };
  }, [callId, router]);

  return <LiveContext.Provider value={{ live, now, labels, tz }}>{children}</LiveContext.Provider>;
}

/** The live step and what the page says about it: its name, its share done while it runs, the header's line, the row's
 *  line, and while it waits its place in line, or that the worker is away. */
function useLive() {
  const value = useContext(LiveContext);
  if (!value) return null;
  const { live, now, labels, tz } = value;
  const step = liveStepOf(live.steps);
  if (!step) return null;
  const name = labels[step.step] ?? step.step;
  if (step.state === "working") {
    const progress = stepProgress(now, step, live.typical);
    return { step, name, working: true as const, percent: progress.percent, header: workingLine(step, progress) + nothingSent(step.step), row: rowLine(step, progress), typical: live.typical };
  }
  let line: string;
  if (live.worker.readiness === "not set up") line = "Queued. Drafting is not set up yet: the worker has not run.";
  else if (live.worker.readiness !== "ready") {
    line = `Queued. The worker was last seen ${live.worker.seenAt ? formatTime(live.worker.seenAt, tz) : "a while ago"}; the step starts when it is back.`;
  } else {
    const where = placeInLine(live.queue, step.id);
    const wait = startsIn(now, where.running, where.ahead, live.typical);
    line = queuedLine(where.place, Boolean(where.running), wait, formatTime(new Date(now.getTime() + wait * 1000).toISOString(), tz));
  }
  return { step, name, working: false as const, percent: null, header: line + nothingSent(step.step), row: line, typical: live.typical };
}

/** A queued or running step's line of detail in the step list (WV9), live; the server's words until the poll knows it. */
export function LiveRowMeta({ step, fallback }: { step: string; fallback: string }) {
  const live = useLive();
  const text = live && live.step.step === step ? live.row : fallback;
  return text ? <span className="ws-row-meta" aria-live="polite">{text}</span> : null;
}

/** The running step's bar under its row in the step list (WV9). */
export function LiveRowBar({ step }: { step: string }) {
  const live = useLive();
  if (!live || !live.working || live.step.step !== step) return null;
  return (
    <span className="ws-row-bar" aria-hidden="true">
      <span className="ws-working-fill" style={{ width: `${live.percent}%` }} />
    </span>
  );
}

/** The running step's share of its stage's bar in the track (WV6), moving with the step. */
export function LiveTrackFill({ step, full, initial }: { step: string; full: number; initial: number }) {
  const live = useLive();
  const share = live && live.working && live.step.step === step ? (full * live.percent) / 100 : initial;
  return <span className="fill-working" style={{ width: `${share * 100}%` }} />;
}

/** The card header's line for the open step while it waits or runs (WV11, WV13): its place in line, or what the worker is
 *  doing with a bar and its share done; the server's words until the poll knows it. */
export function LiveHeaderLine({ step, fallback }: { step: string; fallback: ReactNode }) {
  const live = useLive();
  if (!live || live.step.step !== step) return <>{fallback}</>;
  if (!live.working) return <p aria-live="polite">{live.header}</p>;
  return (
    <>
      <p aria-live="polite">{live.header}</p>
      <div className="ws-head-progress">
        <span className="ws-head-bar" role="progressbar" aria-label={`${live.name}, share done`} aria-valuemin={0} aria-valuemax={100}
          aria-valuenow={live.percent}>
          <span className="ws-working-fill" style={{ width: `${live.percent}%` }} />
        </span>
        <span className="ws-head-percent">{live.percent}%</span>
      </div>
    </>
  );
}

/** On a done step's card while a later step runs (WV14): a compact line with that step, its phase and share, and Open. */
export function LiveCompact({ open }: { open: string }) {
  const live = useLive();
  if (!live || !live.working || live.step.step === open) return null;
  return (
    <div className="ws-head-compact" role="status">
      <span className="ws-label">Working</span>
      <span>{compactLine(live.name, live.step, live.percent)}</span>
      <span className="ws-compact-bar" aria-hidden="true"><span className="ws-working-fill" style={{ width: `${live.percent}%` }} /></span>
      <a href={`?step=${live.step.step}`}>Open</a>
    </div>
  );
}

/** What Claude is doing (WV13, assumption A2): the finished phases with their times, the one running with its usual time,
 *  and how many are still to come, for the open step while it runs. */
export function LivePhases({ step }: { step: string }) {
  const live = useLive();
  if (!live || !live.working || live.step.step !== step) return null;
  const phases = phaseList(live.step, live.typical);
  return (
    <section className="ws-phases" aria-label="What Claude is doing">
      <h3 className="ws-heading">What Claude is doing</h3>
      <ol>
        {phases.done.map((phase, i) => (
          <li key={i}>
            <span className="ws-word">done</span>
            <span>{phase.label}</span>
            <span className="when">{duration(phase.seconds)}</span>
          </li>
        ))}
        {phases.current ? (
          <li className="now">
            <span className="ws-word tone-working">working</span>
            <span>{phases.current.label}</span>
            <span className="when">{phases.current.usual ? `usually about ${duration(phases.current.usual, true)}` : ""}</span>
          </li>
        ) : null}
        {phases.more ? (
          <li className="later">
            <span className="ws-word">next</span>
            <span>{phases.more === 1 ? "1 more phase" : `${phases.more} more phases`}</span>
            <span />
          </li>
        ) : null}
      </ol>
      <p className="hint">Nothing to decide until it is saved. You can open other steps or leave this page; the step list keeps showing progress.</p>
    </section>
  );
}
