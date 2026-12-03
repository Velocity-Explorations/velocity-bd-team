# Top bar animation: handoff

**Shipping: bar themes.** People choose 1i Deep field (default), 1j Line clear or 1f Ground drift in their personal settings. The full build spec and code are in `handoff/bar-themes/`; start with `handoff/bar-themes/README.md`. The notes below cover the earlier alternates, 1h Scan clock and 1a Sweep.

Board: `Top Bar Animation Concepts.dc.html` (eight concepts, live, in a copy of the bar). It stays off GitHub, on the PC that keeps the design system export it runs on (`.gitignore`).
Top two: **1h Scan clock** and **1a Sweep**. They can ship together: Sweep behind, Scan clock on the foot.

## Files

| File | Goes to |
| --- | --- |
| `sweep.css` | `dashboard/app/globals.css`, after the `.topbar` rules |
| `sweep-markup.tsx` | `Shell.tsx`, first child of the `.topbar` element |
| `scan-clock.css` | `dashboard/app/globals.css`, after the `.topbar` rules |
| `ScanClock.tsx` | `dashboard/components/ScanClock.tsx` |
| `scan-clock-markup.tsx` | `Shell.tsx`: `<ScanClock>` as last child of `.topbar`; `data-new` on the Calls badge |
| `topbar-visibility.ts` | `dashboard/components/`; call `watchTabVisibility()` once in a `useEffect` in Shell |

## Data Scan clock needs

- `lastScanAt` and `nextScanAt` from the scan scheduler (the job that pulls SBIR topics, BAAs and OT calls).
- The Calls count the bar already shows. The ring fires when it goes up between renders.

## Check before merging

1. **Token names.** The board could not read `dashboard/app/theme.css`. Each CSS file maps `--fx-ink` and `--fx-accent` in one place at the top, with hex fallbacks. Point them at the theme's ink and accent tokens.
2. **The foot rule.** If it is `border-bottom` on `.topbar`, `.topbar-scan` keeps `bottom: -2px`. If it is an inset shadow or a child element, set `bottom: 0`.
3. **Layering.** Every effect uses `z-index: -1` inside `.topbar` (which sets `isolation: isolate`), so it paints above the ground and behind all bar content. Content must not set a negative z-index. If the foot rule is a child element, give it `z-index: -2`.
4. **No clipping.** Only `.topbar-fx` and `.topbar-scan` have `overflow: hidden`. Do not add it to `.topbar`; the account menu would be cut off.
6. **Hydration.** `ScanClock` renders its fill after mount, so server and client markup match.
7. **Reduced motion.** Test with DevTools rendering emulation. Sweep parks in the empty stretch; the scan fill moves in 12 steps; the ring is dropped.
8. **Contrast.** The brightest Sweep frame lifts the ground from #1E1E1E to about #292929. Inactive labels (#BEBEBE) stay at 7.8:1 or better. Badges and the button are opaque and unaffected.
9. **Phone (three rows, about 172px).** Sweep covers all three rows. The scan fill runs along the foot of row three. Nothing else changes.
