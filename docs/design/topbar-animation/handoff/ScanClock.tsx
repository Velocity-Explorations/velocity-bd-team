'use client';

// dashboard/components/ScanClock.tsx

import { useEffect, useRef, useState, type CSSProperties } from 'react';

type ScanClockProps = {
  /** When the last scheduled scan ran. ISO string or epoch ms. */
  lastScanAt: string | number;
  /** When the next scheduled scan is due. ISO string or epoch ms. */
  nextScanAt: string | number;
};

/**
 * A 2px fill along the bar's foot that reaches the right edge when the
 * next scan is due. Timing is set once per schedule; the browser runs it.
 * Rendered after mount only, so server and client markup match.
 */
export function ScanClock({ lastScanAt, nextScanAt }: ScanClockProps) {
  const start = new Date(lastScanAt).getTime();
  const end = new Date(nextScanAt).getTime();
  const [style, setStyle] = useState<CSSProperties>();

  useEffect(() => {
    const sync = () => {
      const span = Math.max(end - start, 1000);
      const elapsed = Math.min(Math.max(Date.now() - start, 0), span);
      setStyle({ animationDuration: `${span}ms`, animationDelay: `-${elapsed}ms` });
    };
    sync();
    // re-align after the tab has been in the background
    document.addEventListener('visibilitychange', sync);
    return () => document.removeEventListener('visibilitychange', sync);
  }, [start, end]);

  return (
    <div className="topbar-scan" aria-hidden="true">
      {style && <div key={start} className="topbar-scan-fill" style={style} />}
    </div>
  );
}

/** True for 1.2 s after `count` goes up. Never true on first render. */
export function useNewPulse(count: number) {
  const [isNew, setIsNew] = useState(false);
  const prev = useRef(count);

  useEffect(() => {
    const rose = count > prev.current;
    prev.current = count;
    if (!rose) return;
    setIsNew(true);
    const t = setTimeout(() => setIsNew(false), 1200);
    return () => clearTimeout(t);
  }, [count]);

  return isNew;
}
