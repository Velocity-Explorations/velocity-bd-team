# Code map: what changes where

Paths are under `dashboard/` unless they start with `docs/`, `drafting/` or `tests/`. Line numbers are at
`e6d6426` and will drift.

## app/proposals/[callId]/page.tsx

Today it renders, in order: `WorkspaceHeader`, `Flash`, `WorkspacePanels`, `StageStrip`, `WorkspaceLive` (when a
step is queued or working), then `.ws-body` with `StepList` and `StepCard` (or `SlopResult`).

New order:

1. `WorkspaceHeader` (WV2, WV3).
2. `WorkspacePanels` (People with approval mode, Checklist, History).
3. `.ws-body`: `StepList` (now holding the stage track, the stage groups and the checklist block) and `StepCard`
   (now opening with `StepHeader`). `SlopResult` keeps its place in the card.
4. `Toast` for `?notice=`; `?error=` passed to `StepHeader` instead of `Flash`.

Remove `StageStrip` and the band use of `WorkspaceLive`. Keep fetching `liveWorkspace(call.id)` when a step is
queued or working, and pass it to a client provider (below) that both the step list row and the card header read.

## components/Workspace.tsx

| Today | Change |
| --- | --- |
| `WorkspaceHeader` (84) | Facts line per WV2; Drive path per WV3 (icon at `/logos/google-drive.png`); remove the approval mode and spend spans; remove the Checklist button; rename "Show history" to "History" |
| `WorkspacePanels` (151) | People: add the approval mode line under the owner. Checklist panel unchanged, opened by the step list's "All {n} items" (`data-panel="ws-checklist"`) |
| `StageStrip` (242), `GateTagView` (263) | Delete. Add `StageTrack` (WV6): six columns from `STAGES`, fills from a new `stageFill()` (below), gates from `gateTags()` grouped by `GATE_PLACES[*].stage`, skipping `built: false` |
| `StepList` (277) | Rewrite per WV7, WV8, WV10: `StageTrack` at the top; one `<details>` per stage (open rules in WV7); rows in the WV8 order with gate rows from `GATE_PLACES` (step and place); detail lines; checklist block at the foot. Drop the `StepDecisions` row call and `PlannedGateRow` |
| `PlannedGateRow` (334) | Delete |
| `StepDecisions` (376) | Keep the forms; delete `layout="row"` and its branches. Its panel layout moves into `StepHeader` (WV12). Group No-go and Stop here into the "Add material or stop" menu with Add material |
| `StateNotice` (533) | Delete as a block; its words move into `StepHeader` row 2 (WV11) |
| `StepScreen` (590), `StepCard` (637) | `StepCard` opens with a new `StepHeader` (sticky, WV11 to WV14). The purpose line and file links stay at the top of the body; the eyebrow goes |

New, in Workspace.tsx or its own files:

- `StepHeader`: name, tag, decisions, row 2 by state, inline forms for Ask for changes, Go with conditions and Mark
  submitted, the `?error=` Notice.
- `StatusTag`: the WV16 word in the WV17 colors.
- `Toast` (components/Toast.tsx, client): fixed bottom right, Dismiss.

## components/WorkspaceLive.tsx

Turn the band into a provider and two views, keeping its polling, its one-second tick and its `router.refresh()` on
a state change exactly as they are:

- `WorkspaceLiveProvider` (client): owns `live`, `now` and the poll; exposes `{ step, progress, line, queued }` via
  context for the step that `liveStepOf` picks.
- `LiveRow`: the step list row's state word, detail line and bar (WV9).
- `LiveHeader`: the card header's working line, bar and percentage (WV13), or the compact line with Open when the
  open step is another one (WV14).

`lib/progress.ts` (`stepProgress`, `workingLine`, `queuedLine`, `placeInLine`, `startsIn`) stays as it is; add a
helper for the phase list (finished from `phases`, current from `phase`, the count left).

## components/StepScreens.tsx

- New `components/GateReview.tsx` (WV15): props `gate`, `verdictWord`, `summary`, `findings` (a node), optional
  `rules` and `checks`, `reviewedAt`, `seconds`, `cost`, `fileHref`, `openByDefault`. Native `<details>` with
  `id="review-{gate}"`.
- `AlignmentView` (180): the Blue team row from `content.blue_team`.
- `OutlineView` (306): the Pink team row from `content.pink_team`, placed before the Sections table. Change the
  section headings from `.field-label` to the WV18 heading style. The `unmapped_criteria` notice stays, in
  `--caution`.
- `ReviewsView` (around 470 to 640): the Red team row from the evaluators' ratings (deficiencies via
  `deficiencyList`), then the Gold team row from `content.gold_team`.
- `FinalView`: the White glove row from its check and findings.
- Every screen: `.field-label` section headings become the WV18 style; check words and "done" stop using
  `tone-good`.

## lib/workspace.ts

- `stateWord(row, { viewerIsOwner, ownerLabel })`: the WV16 table. "waiting" becomes "not started"; "ready" becomes
  "your turn" or "waiting on {owner}"; add "queued".
- `stateTone(word)`: done and working become grey, your turn and budget reached yellow (`accent`), failed red;
  nothing returns `good` or `info` for a step state.
- New `stageFill(stage, latest, live)`: per WV6, the segments of a stage's bar as `{ kind: "done" | "ready" |
  "working", share }[]`.
- New `stageDate(stage, pursuit, latest, call)`: per ASSUMPTIONS.md A4.
- `stageStates` stays for the breadcrumb and `aria-current`.

## lib/stages.ts

- `gateTags` keeps its states; the words "next" and "later" are only used in `title` and screen-reader text now.
- `GATE_PLACES` drives both the track columns and the gate rows; add each gate's row label ("Blue team review",
  "Pink team review", "Red team scoring", "Gold team decision", "White glove review") and its content key for
  `GateReview`.

## app/globals.css

- `main` or a `.ws-page` wrapper: `max-width: 2200px; margin: 0 auto; padding: 20px 28px 40px`.
- `.ws-body` (4354): from the grid to the WV5 flex layout; `.ws-steps` sticky with the max-height scroll.
- New: `.ws-track`, `.ws-track-bar`, `.dia` and `.dia.o`, `.ws-row`, `.ws-row .meta` (hidden until open, live, hover
  or focus), `.ws-head` sticky header, `.ws-tag` variants, `.ws-working-fill` with `@keyframes slide`,
  `.gate-review` and its open and closed parts, `.ws-toast`, `.ws-heading` (WV18).
- Delete: `.ws-strip`, `.ws-stage*`, `.ws-gates`, `.ws-gate*` (keep `.gate-*` color variables at 4303 to 4309),
  `.ws-step-gates`, `.ws-step-planned`, `.ws-step-decide*`, `.ws-live*`.

## public/

- Add `public/logos/google-drive.png` from this package (`design/assets/logos/google-drive.png`).

## docs/

- docs/DASHBOARD.md, the workspace section (around lines 239 to 280): rewrite Header, Stage strip and step list,
  The worker live, and The step card to match WV1 to WV21; record David's decisions of 8 Dec 2026 (B1, B2, B4, B5).
- Copy this package into `docs/design/workspace-v2/` in the first pull request so later ones can cite it.

## tests/

`tests/test_dashboard_workspace.py` (browser suite, `WORKSPACE_TESTS=1`) asserts the old layout. Update or replace:

| Test (line) | Change |
| --- | --- |
| `test_the_page_shows_the_header_the_strip_the_steps_and_the_open_card` (482) | No `.ws-strip`; assert the track's six stages, the stage groups and the open card header |
| `test_the_owner_decides_a_waiting_step_from_its_row_in_the_step_list` (520) | Replace: decisions are in the card header only; rows have no decision controls for anyone |
| `test_the_gate_is_decided_from_its_row_with_go` (541) | Replace: Go from the card header |
| `test_reviews_row_waits_until_every_change_is_decided` (551) | Assert the header's Approve is disabled with the reason |
| `test_the_bar_and_the_step_list_show_where_each_color_team_gate_sits` (559) | Assert gate diamonds per track column, gate rows per stage, filled versus hollow, and no Black hat or Green team row |
| `test_a_queued_step_shows_its_place_and_a_running_one_its_phase_live` (634) | Read the live line from the step list row and the card header instead of `.ws-live .ws-live-line` |
| `test_people_working_with_the_owner_add_material_and_tick_items_but_do_not_decide` (660) | Open the checklist from the step list link, not the header's Checklist button; assert "waiting on {owner}" |
| `test_show_history_lists_what_happened` (715) | The button is named "History" |

Add:

- the sticky header keeps Approve in view after scrolling to the bottom of a long Reviews card;
- a success `?notice=` shows as a toast with Dismiss; an `?error=` shows inside the card header;
- opening a done step while another works shows the compact Working line and Open goes to the working step;
- each gate review row opens and closes, links to its file, and opens by default when it has problems;
- the Drive path splits into segments and links to the folder;
- `lib/workspace.test.ts`: `stateWord` and `stateTone` for every state and both viewers; `stageFill` and `stageDate`
  for each stage;
- `lib/stages.test.ts`: the gate rows and track columns from `GATE_PLACES`.
