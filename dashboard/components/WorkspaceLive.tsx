"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { formatTime } from "@/lib/format";
import {
  liveStepOf,
  placeInLine,
  queuedLine,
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

/**
 * The draft's step waiting for the worker or being worked, live (PRO-927, David, 7 Dec 2026): its place in line and
 * likely start, then its phase, a bar, the time so far and its spend, asked again every 10 seconds. When any step's
 * state changes the page reloads its data, so what the worker saved shows without a reload.
 */
export function WorkspaceLive({ callId, initial, labels, open, tz }: {
  callId: string;
  initial: Live;
  labels: Record<string, string>;   // each step's name in words, as the step list shows it
  open: string;                      // the step the page has open
  tz: string;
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

  const step = liveStepOf(live.steps);
  if (!step) return null;
  const name = labels[step.step] ?? step.step;
  const offline = live.worker.readiness !== "ready";
  let line: string;
  let percent: number | null = null;
  if (step.state === "working") {
    const progress = stepProgress(now, step, live.typical);
    line = workingLine(step, progress);
    percent = progress.percent;
  } else if (offline) {
    line = live.worker.readiness === "not set up"
      ? "Queued. Drafting is not set up yet: the worker has not run."
      : `Queued. The worker was last seen ${live.worker.seenAt ? formatTime(live.worker.seenAt, tz) : "a while ago"}; the step starts when it is back.`;
  } else {
    const where = placeInLine(live.queue, step.id);
    const wait = startsIn(now, where.running, where.ahead, live.typical);
    line = queuedLine(where.place, Boolean(where.running), wait, formatTime(new Date(now.getTime() + wait * 1000).toISOString(), tz));
  }
  return (
    <section className={`ws-live${step.state === "working" ? " working" : ""}`} aria-live="polite" aria-label="The worker">
      <p className="ws-live-line">
        <strong>{name}</strong> <span>{line}</span>
        {step.step !== open ? <> <a href={`?step=${step.step}`}>Open</a></> : null}
      </p>
      {percent !== null ? (
        <div className="ws-live-bar" role="progressbar" aria-label={`${name}, share done`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
          <span style={{ width: `${percent}%` }} />
        </div>
      ) : null}
    </section>
  );
}
