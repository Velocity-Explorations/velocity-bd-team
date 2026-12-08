# Prompt for Claude Code

Paste this into Claude Code at the root of `velocity-bd-team`, with this package copied to
`docs/design/workspace-v2/`.

---

You are rebuilding the proposal workspace page (`/proposals/{call id}`, `dashboard/app/proposals/[callId]/page.tsx`)
to the layout v2 design David approved on 8 Dec 2026.

Read, in this order, before writing any code:

1. `AGENTS.md`, then `docs/STATUS.md`.
2. `docs/design/workspace-v2/README.md`: the specification, WV1 to WV21. It is the contract.
3. `docs/design/workspace-v2/ASSUMPTIONS.md`: what the code lacks and what to do until David answers. Items marked
   Blocking need his answer first; build everything else.
4. `docs/design/workspace-v2/CODE_MAP.md`: which files and tests change.
5. `docs/design/workspace-v2/design/Proposal Workspace Layout v2.dc.html`: the sketch, with sample data. Use it for
   look and spacing only. Where it and the README differ, the README wins.
6. The current workspace code: `components/Workspace.tsx`, `components/WorkspaceLive.tsx`,
   `components/StepScreens.tsx`, `lib/workspace.ts`, `lib/stages.ts`, `lib/progress.ts`, and the `.ws-*` rules in
   `app/globals.css`, and the workspace section of `docs/DASHBOARD.md`.

Then:

- Build in the six pull requests of README "Build order", one Linear ticket, branch and pull request each, in the
  BD Automation project, with the labels AGENTS.md names. Name each pull request with its WV IDs.
- Write the failing tests first (AGENTS rule 8), then the code. Keep the existing guards: decisions post to the
  same actions with the same `expected` timestamps, and a page left open while a step changed still saves nothing.
- Keep PRO-927's polling, its 10-second interval, its one-second tick and its reload on a state change unchanged;
  only where its output shows moves.
- The dashboard never calls Drive or Slack (AGENTS rule 1). Everything the page shows comes from ledger rows.
- Use the theme tokens in `app/theme.css` (`--accent`, `--approve`, `--caution`, `--conflict`, `--stop`, the
  `--ink-*` and `--line*` greys) and the `.gate-*` colors. Follow README WV17 for where each color may appear: green
  only on Approve, Go, Mark submitted and the toast's Done label; blue never for working.
- House rules: no en dash or em dash anywhere, ranges with "to", sentence-case labels, status always a word.
- Verify with `pytest`, `npm test` and `npm run build` in `dashboard/`, and the browser suites with
  `WORKSPACE_TESTS=1`. Check the page at 1280, 1440, 1920 and 2560 px wide and below 1100 px.
- In the last pull request, rewrite the workspace section of `docs/DASHBOARD.md` and refresh its screenshots.

If anything in the README cannot be built as written, stop and say which WV item, what blocks it and what you
propose; do not invent a different design.
