// dashboard/components/Shell.tsx
// Shows where the Scan clock pieces go. Merge into the existing Shell;
// the names below (callsCount, scan, the nav markup) stand in for what Shell already has.

import { ScanClock, useNewPulse } from './ScanClock';

type ShellBarProps = {
  callsCount: number;
  scan: { lastScanAt: string; nextScanAt: string };
};

export function ShellBarExample({ callsCount, scan }: ShellBarProps) {
  const callsIsNew = useNewPulse(callsCount);

  return (
    <header className="topbar">
      {/* existing logo, sections, Ask Grok and account markup */}

      {/* On the Calls count badge (add the class if the badge uses another name) */}
      <span className="topbar-badge" data-new={callsIsNew || undefined}>
        {callsCount}
      </span>

      {/* Last child of the bar */}
      <ScanClock lastScanAt={scan.lastScanAt} nextScanAt={scan.nextScanAt} />
    </header>
  );
}
