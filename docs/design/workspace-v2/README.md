# Proposal workspace, layout v2: handover for the build

David Wood, 8 Dec 2026. This package hands Claude Code everything needed to rebuild the proposal workspace page
(`/proposals/{call id}`) to the layout v2 design. Read this file first, then [ASSUMPTIONS.md](ASSUMPTIONS.md), then
[CODE_MAP.md](CODE_MAP.md). [CLAUDE_CODE_PROMPT.md](CLAUDE_CODE_PROMPT.md) is the prompt that starts the build.

- **The design:** `design/Proposal Workspace Layout v2.dc.html` in this package, and live on the design canvas
  "Velocity BD Dashboard Redesign", page "Proposal workspace, layout v2"
  (https://claude.ai/artifact/9M5VuYtHnqiTBVEpLrSFsg#page-Proposal-Workspace-Layout-v2). Its Tweaks panel switches
  between three states: Ready for you, Claude working, and First draft building. The page is a sketch with sample
  data; this file is the contract. Where they differ, this file wins.
- **Built against:** `Velocity-Explorations/velocity-bd-team` at commit `e6d6426` (8 Dec 2026).
- **Replaces:** the stage strip (PW1, PRO-926 tags), the decisions in step list rows (PRO-925), and the live band
  under the strip (PRO-927, its placement only; its data and polling stay).
- **House rules apply:** no en dash or em dash anywhere, ranges written with "to", sentence-case labels, status
  always written as a word as well as a color.

## Why the page changes

The workspace showed the same thing in several places and asked for a decision in two:

1. **Progress twice.** The stage strip and the step list both listed every stage with the same color team tags.
2. **Status three times.** The green Done notice, the blue live band and the step card's own notice stacked up.
3. **Decisions twice.** Approve and Ask for changes sat in the step list row and again in the step card.
4. **Decisions off screen.** In the card they sat at the bottom, below long content.
5. **Color meant several things.** Blue was both the Blue team and "working"; yellow was the Gold team, the current
   stage and "your turn"; green filled everything that was done, so finished work drew the eye.

Layout v2 gives each part of the page one job:

| Part | Its one job |
| --- | --- |
| Header | What this proposal is |
| Step list (left, sticky) | Where it stands, and moving between steps |
| Step card header (sticky) | The open step's state and its decision |
| Step card body | What Claude prepared, or what Claude is doing now |
| Toast | A one-off confirmation after an action |

## Page anatomy

```
+--------------------------------------------------------------------------------------------+
| Top bar (unchanged)                                                                         |
+--------------------------------------------------------------------------------------------+
| Breadcrumb: Proposals / Planning                                          [People] [History]|
| Title                                                                                       |
| DSIP / SBIR or STTR technical volume   Due Jan 6, 2027, 29 days left   Owner   [Drive] path |
+------------------------------+-------------------------------------------------------------+
| STEP LIST (480 px, sticky)   | STEP CARD                                                   |
|  Progress       Step 5 of 9  |  +-------------------------------------------------------+  |
|  [stage track, 6 columns]    |  | Outline [Your turn]   [Approve] [Ask] [Add or stop] |  | sticky
|  > Qualify       done Nov 10 |  | Your call: does the outline cover ... ?              |  |
|  v Plan        target Dec 10 |  +-------------------------------------------------------+  |
|     5 Outline     your turn  |  purpose line                         Outline v1 in Drive  |
|     <> Pink team review pass |  [Pink team: passed ............ Show review v]           |
|  > Draft       target Dec 18 |  Sections table                                           |
|  > Review ...                |                                                           |
|  Submission checklist 1 / 45 |                                                           |
+------------------------------+-------------------------------------------------------------+
                                                              [Done  Go recorded ...  x] toast
```

## The specification

Each item has an ID (WV1 to WV21) for commits, tests and the spec in docs/DASHBOARD.md.

### WV1. Page width

- The workspace body uses the screen: `max-width: 2200px`, centred, 28 px side padding (today `main` has
  `padding: 16px 24px 32px` and the content stops well short of a wide screen).
- The title's block is capped at 1400 px so a long title stays readable.
- Changed on 8 Dec 2026, when David observed PRO-930: the workspace keeps the app's page rule instead, as Home does, with
  the whole window and 24 px each side, like every other page; there is no 2,200 px cap.

### WV2. Header

- Line 1: the breadcrumb, `Proposals / {stage doing word}` (Qualifying, Planning, Drafting, Reviewing, Finalizing,
  Submitting; or No-go, Submitted, Closed), as today.
- Line 2: the title, as today (24 px bold).
- Line 3, the facts, in this order, each only when it has a value:
  1. `{portal} / {format}`, for example "DSIP / SBIR or STTR technical volume".
  2. `Due {date}, {n} days left`, the date in bold white.
  3. `Owner: {name}`.
  4. `Working with: {names}` when there are collaborators.
  5. The Drive folder (WV3).
- **Removed from the facts line:**
  - "User approval required: ..." moves into the People panel, as one line under the owner.
  - "Spent $x of $200" is removed from the page header. The cap still works: when a step would pass it, the step
    is `blocked` and its header says so with Raise the cap (WV12, WV17).
- **Buttons at the right:** People and History (renamed from "Show history"). The Checklist button is removed; the
  checklist lives in the step list (WV10), whose "All 45 items" link opens the same Checklist panel.
- The portal logo at the left of the header stays as built.

### WV3. Drive folder in the header

- The Google Drive icon (`public/logos/google-drive.png`, in this package at `design/assets/logos/google-drive.png`,
  96 px wide, shown at 16 px) then the path, segments split on `/`:
  `Google Drive / 02 Submissions / 2026-11-10_dsip_sample-001-example-topic`.
- "Google Drive" and the parent segments are grey (`--ink-3`), separators `--ink-4`; the last segment, the
  proposal's own folder, is `--ink` and underlined. The whole path is one link to
  `https://drive.google.com/drive/folders/{drive_folder_id}`, opening in a new tab, with the title
  "Open the proposal's folder in Google Drive".
- The last segment ellipsizes (`overflow: hidden; text-overflow: ellipsis; white-space: nowrap`) so a long name never
  pushes the facts onto another line.
- The path comes from `pursuit.drive_folder_name`; see ASSUMPTIONS.md A3 for the parent segments.
- With no Drive folder yet, keep today's text, "On the scan PC until Drive is set up", without the icon.

### WV4. Notices

- **Success notices become a toast.** `?notice=` (for example "Go recorded. The outline is queued.") shows bottom
  right, fixed, with a "Done" label in `--approve`, the text, and a Dismiss button (an `x`, `aria-label="Dismiss"`).
  It stays until dismissed or the page is left (no timer: people read at different speeds). `role="status"`.
- **Errors stay in the page.** `?error=` shows as today's conflict Notice, but placed at the top of the step card,
  inside its sticky header (WV11), so it sits next to the action that failed.
- **The live band is removed** (`WorkspaceLive` as a band under the strip). Its data moves into the step list (WV9)
  and the step card header (WV13, WV14). The polling, `/api/workspace`, `stepProgress` and the reload on a state
  change stay exactly as built (PRO-927).
- **The card's StateNotice is removed** as a separate block; each state's words move into the card header (WV11).

### WV5. Body layout

- Two columns: the step list, `flex: 0 0 480px`, and the step card, which takes the rest (`flex: 999 1 640px;
  min-width: 0`). Gap 20 px. Today `.ws-body` is a grid with `minmax(220px, 280px)`; change it.
- The step list is `position: sticky; top: 16px`, so it stays in view while the card scrolls. If the list is taller
  than the window, give it `max-height: calc(100vh - 32px); overflow-y: auto`.
- Below about 1100 px the two columns stack: the step list first at full width, not sticky.
- Both are cards in the Velocity Theme style: the 135deg gradient `#2C2C2C` to `#262626` to `#212121`, a 1 px
  `#333333` border, 6 px radius (project CLAUDE.md, Windows and menus). The step card has the card shadow.

### WV6. The stage track (replaces the stage strip)

At the top of the step list, under a row with "Progress" at the left and "Step 5 of 9" at the right (13 px). The
days left are not repeated here; they are in the header.

- An ordered list, `aria-label` and `title`: "Stages. Diamonds are the color team gates: filled passed, hollow still
  to come. Black hat and Green team are not built yet."
- Six columns, `grid-template-columns: 1fr 1fr 1fr 1fr 1.25fr 0.8fr` (Finalize wider so "White glove" fits on one
  line, Submit narrower), column gap 6 px. Each column has three rows:
  1. **The stage name**, 12 px. Done: `--ink-2`, regular. Current: `--ink`, bold. Not reached: `--ink-2`.
  2. **The bar**, 6 px high, 3 px radius, track `--line`. Its fill, left to right:
     - each **done** step in the stage fills its share in `--ink-2` (`#BEBEBE`), not green;
     - a step that is **ready for the owner** fills its share in `--accent` (yellow);
     - a step that is **working** fills `share x percent` with the striped grey working fill (WV17), from
       `stepProgress`;
     - a step **queued** fills nothing.
     A step's share is `1 / number of steps in the stage` (Qualify 4, Plan 1, Draft 2, Review 1, Finalize 1;
     Submit is the gate alone and fills when submitted). Gates are not steps and have no share. The mock shows a
     ready Plan at 50%; this rule (full share in yellow) wins.
  3. **The gates of that stage**, stacked one per line, 11.5 px `--ink-2`, each a diamond and a short name:
     Qualify: Blue, Go. Plan: Pink. Review: Red, Gold. Finalize: White glove. Submit: the due date ("Jan 6"),
     `--ink-2`, no diamond.
- **Diamonds** (`.dia`, an 8 px square rotated 45deg): passed is filled in the gate's color; not yet passed is a
  7 px hollow square with a 1 px border in the gate's color. Gate colors are the existing `.gate-*` values
  (`globals.css` 4303 to 4309). The Go or no-go diamond is `--ink` (it is a decision, not a color team gate).
- **Black hat and Green team** are not drawn, because they are not built; the tooltip and label above say so.
  When one is built, it appears in its stage's column by GATE_PLACES with no other change.
- Under the track: nothing. The old "Color team 2 of 5 passed" line and the color team chips are gone.

### WV7. Stage groups in the step list

Under the track, one `<details>` per stage, in order.

- **Open by default:** the stage of the current step, and any stage holding a step that is working or queued.
  Others start closed. Opening and closing is the person's; do not persist it.
- **The summary row** (40 px min height): a chevron (rotates 90deg when open), the stage name as a label
  (Chakra Petch, uppercase, 11 px, `--ink-2`; the current stage `--ink`), and at the right one date, 12.5 px:
  - done: `done {date}` in `--ink-3`: the decided_at of the stage's last step or gate;
  - current or later: `target {date}` in `--ink-2`, from `pursuits.target_dates` (ASSUMPTIONS.md A4);
  - Submit: `due {date}` in `--ink-2`.
- No step or gate counts in the summary (the track shows how full each stage is).

### WV8. Step rows and gate rows

Inside each stage, its steps and the gates it runs, in the order they happen:

- Qualify: 1 Discovery, 2 Opportunity summary, 3 Alignment, Blue team review, 4 Requirements and checklist,
  Go or no-go.
- Plan: 5 Outline, Pink team review.
- Draft: 6 First draft, 7 Compliance check.
- Review: 8 Reviews, Red team scoring, Gold team decision.
- Finalize: 9 Final checks, White glove review.
- Submit: Mark submitted.

Each row is a three-column grid: `22px minmax(0, 1fr) auto`, 7 px 10 px padding, 4 px radius, 14 px text.

- **Column 1:** the step number (Chakra Petch 12 px, `--ink-3`, right aligned), or for a gate its diamond
  (WV6 rules). Go or no-go and Mark submitted use a diamond too.
- **Column 2:** the name. A step not reached, or done, is `--ink-2`; the open step and a working step are `--ink`,
  600 weight.
- **Column 3:** the state word (WV16), Chakra Petch 11 px uppercase, colored by WV17.
- **Detail line** (spans columns 2 and 3, 12 px, `--ink-3`): shown only on the open row, on a working or queued
  row, and on hover or keyboard focus of any other row (`.row:hover .meta, .row:focus-visible .meta`). Its text:
  - done step: `Approved {date} by {name}`, then one key result when the step's content has one (Discovery: files
    found; Alignment: the direction; Requirements: requirement and checklist counts; Go or no-go: the decision and
    its first condition);
  - ready step: `Prepared {time}. Waiting on {owner, or "you"}, target {date}`;
  - working step: WV9;
  - not reached: `Target {date}` when there is one;
  - passed gate: its one-line result (Blue: themes kept and cut; Pink: "Passed: 38 of 38 requirements placed",
    or its gap count; Gold: the recommendation; White glove: ready or findings count; Red: deficiency count).
- **The open row** has a `#2E2E2E` fill and a 2 px `--accent` bar on its left edge (`box-shadow: inset 2px 0 0`).
- **A reached step** is a link (`?step=`), as today. A gate row links to the step that runs it, with
  `#review-{gate}` so the card scrolls to and opens that gate's review row (WV15). A row not reached is plain text.
- **No decisions in rows.** Remove `StepDecisions` with `layout="row"` and the `.ws-step-decide` markup. This undoes
  the step list half of PRO-925; the card keeps every decision (WV12). David agreed this on 8 Dec 2026.
- **No "not built yet" rows.** The greyed Black hat row before Go or no-go (`PlannedGateRow`) is removed.

### WV9. A working or queued step in the step list

The live data PRO-927 polls (every 10 s, ticking each second) now feeds the step's own row:

- **Working:** the word "working" (grey, WV17); detail line `Phase {i} of {n}, {percent}%. {phase}, {elapsed} so far`;
  under the row a 4 px bar (`margin: 0 10px 6px 40px`), track `#3A3A3A`, fill the striped grey working fill at
  `percent`. The stage track's bar moves with it (WV6).
- **Queued:** the word "queued"; detail line from `queuedLine` (place in line and likely start), or the worker
  offline text from today's `WorkspaceLive`. No bar.
- This shows whichever step the person has open, which is how they follow a running draft while reading another
  step. Clicking the row opens it.

### WV10. Submission checklist in the step list

At the foot of the step list, after a 1 px rule, once Requirements and checklist has made a checklist:

- A row: "Submission checklist" (label style) and `{done} of {total}` (13 px).
- A 4 px bar, track `--line`, fill `--ink-2` at the done share.
- Up to three items still open, in this order: late first (due date before today), then by due date, then the rest.
  Each row: the item's text (13 px) and at the right either `due {date}, late` in `--caution` for a late item, or
  `due {date}` in `--ink-3`, or the owner's name in `--ink-3` when there is no date.
- A link, "All {total} items", opening the Checklist panel (today's `ws-checklist` panel, unchanged inside).
- People working with the owner tick items in the panel, as today (PW24).

### WV11. The step card's header (sticky action bar)

The first thing in the step card. `position: sticky; top: 0; z-index: 3`, background `#2A2A2A`, 16 px 24 px padding,
a 1 px `#333333` bottom border and a soft shadow (`0 6px 12px rgba(0,0,0,0.35)`), so the decision stays on screen
while the content scrolls. No colored edge.

- **Row 1:** at the left, the step's name as the card's `h2` (20 px, 600) followed by its status tag; at the right,
  the decisions (WV12). It wraps on narrow screens.
- **The status tag:** a Chakra Petch label, 3 px 8 px padding, 3 px radius, 1 px border, in the WV17 colors:
  "Your turn" (yellow), "Working" (grey), "Queued" (grey), "Done" (grey), "Failed" (red), "Budget reached" (yellow,
  since it needs the owner), "Stopped" (grey). For a person who is not the owner, "Your turn" reads
  `Waiting on {owner}` (WV19).
- **Row 2, by state:**
  - ready, owner: `Your call:` in `--accent`, 600, then the step's check-in question in `#DADADA`, 14 px. Keep the
    step's existing question text; append a gate's one-line result when the step runs one (Outline: "The Pink team
    passed it.").
  - ready, not the owner: `Waiting on {owner} to decide.`
  - working: WV13.
  - queued: today's queued line, or the worker offline line.
  - done, with another step working: WV14.
  - done, nothing working: `Approved {date} by {name}. Read only.`
  - failed: the reason and Retry (owner).
  - budget reached: `This step would pass the ${budget} cap. Spent so far: ${cost}.` and Raise the cap (owner).
  - an `?error=` from the last action: today's conflict Notice, here, above row 2.
- The old eyebrow ("Plan / Step 5 of 9") is removed; the step list already shows it.

### WV12. Decisions

- The decisions sit only in the card header, at the right of row 1, in `decisionChoices` order, 36 px high:
  - the primary choice filled: **Approve and continue** (or the step's `approveLabel`), **Go** at the gate, **Mark
    submitted** at Submit: background `--approve`, text `#1E1E1E`, 600. Approve stays green (David, 8 Dec 2026).
  - **Ask for changes:** an outline button, text `#DADADA`, border `#555555` (no longer blue). It opens its form
    inline, as a third row of the header: the label "What to change. The Writer redoes the step with your note.",
    a textarea and "Send the note". `aria-expanded` on the button.
  - **Go with conditions** (gate only): an outline button opening its form inline, as today.
  - **Add material or stop:** an outline button, `aria-haspopup="menu"`, opening a menu (the app's menu component)
    with Add material (today's form) and, where `actionsFor` allows it, "Stop here, no-go" in `--stop`. At the gate
    the menu holds No-go instead. This replaces the scattered secondary buttons; it was called "More" in an earlier
    draft and was renamed so the no-go is never hidden behind a vague word.
  - **Mark submitted** keeps its fields (confirmation number, submitted at, result expected by); its form opens
    inline under the header like Ask for changes.
- Reviews keeps its wait (Approve disabled until every change is decided, with the reason as the button's title)
  and Final checks keeps its wait for a Ready final version (PW12, PW13).
- Only the owner sees decisions (PW17); everyone else sees row 2's "Waiting on" line.

### WV13. A working step's card

When the open step is working:

- **Header row 2:** `Working: {phase}, phase {i} of {n}. {elapsed} so far, usually about {usual}. ${spent} spent so far.`
  (today's `workingLine`), 14 px `#DADADA`; under it a full-width 8 px bar (track `#3A3A3A`, 4 px radius, the
  striped grey fill at `percent`) with the percentage beside it (Chakra Petch 15 px 600, `#DADADA`, min width 40 px,
  right aligned). The bar is `role="progressbar"` with `aria-valuenow`, as today. Its width animates
  (`transition: width 400ms ease-out`); the stripes move (`@keyframes slide`), both off under
  `prefers-reduced-motion`.
- **Body:** "What Claude is doing", a list of the step's phases, each with a word and a time:
  - finished phases from `pursuit_steps.phases` (label and seconds), word "done" in `--ink-3`;
  - the current phase from `phase`, word "working" in `#DADADA`, with a line under it when the step has sub-parts
    (the First draft's volume writers: which sections are done);
  - the rest: see ASSUMPTIONS.md A2.
- Under the list: "Nothing to decide until it is saved. You can open other steps or leave this page; the step list
  keeps showing progress, and Slack posts in the call's thread when {file} is ready."
- No decisions in the header while working.

### WV14. A done step open while another step works

When the person opens a done step (for example the approved Outline) while a later step works:

- The header shows the done step with its "Done" tag and `Approved {date} by {name}. Read only.`
- Under it, a compact line in a box (8 px 12 px padding, background `#262626`, 1 px `#555555` border, 4 px radius):
  the label "Working" (grey), `{step}: {phase}, phase {i} of {n}, {percent}%`, a mini bar (4 px, flexible width,
  min 100 px), and an "Open" link to that step.
- The step list's row for the working step shows WV9 at the same time.

### WV15. Color team review rows (every gate)

Wherever a step's content holds a color team review, the card shows it as one expandable row (a new
`GateReview` component; native `<details>` so it works without JavaScript):

| Gate | Step card | Content key | Saved file |
| --- | --- | --- | --- |
| Blue team | Alignment | `content.blue_team` (verdict, themes, cut) | `blue_team_review.md` |
| Pink team | Outline | `content.pink_team` (verdict, gaps) | `pink_team_review.md` |
| Red team | Reviews | the evaluators' `ratings` (strengths, weaknesses, deficiencies, risks) | the review files |
| Gold team | Reviews | `content.gold_team` (recommendation, reasons, blockers) | `gold_team_review.md` |
| White glove | Final checks | the white glove check and its `findings`, `portal_steps` | `white_glove_review.md` |

- **Closed (the summary):** a 3 px left border in the gate's color; the diamond and `{Gate}: {verdict word}` in 600;
  a one-line result (13 px `--ink-2`), the same text as the step list's gate detail line; at the right "Show review"
  with a chevron, which reads "Hide review" when open. The whole summary is the click target. Hover turns the
  "Show review" text `--accent`; focus shows the 2 px accent outline.
- **Open:**
  1. `Rules applied`: what the gate checked against, when the review says (ASSUMPTIONS.md A1).
  2. `Checks`: one row per check: a word ("pass" in `--ink-2`, or the count of problems in `--conflict`), the check's
     name (600), and its evidence in `--ink-2`. Grid `70px 200px 1fr`.
  3. The gate's findings, by gate:
     - Pink: `Gaps`: each gap's requirement (in the solicitation's words), the section that should answer it, and
       why; or "None.".
     - Blue: `Kept` themes with their factor and evidence; `Cut` themes with why.
     - Red: per evaluation factor, the rating and its strengths, weaknesses, deficiencies (in `--conflict`, "disqualifying
       until fixed") and risks, each with its page.
     - Gold: the recommendation (submit, fix first, no-bid), its reasons, and blockers in `--conflict`.
     - White glove: the findings, each an item and its fix; or "Nothing to fix before submitting.".
  4. A footer: `Reviewed {date}, {time}, by the {Gate} agent. {seconds} s, ${cost}.` (12.5 px `--ink-3`), and at the
     right "Read the full review in Drive", an outline button with the Drive icon, opening the saved file.
- **Verdict words:** passed, `{n} gaps`, `{n} themes cut`, submit, fix first, no-bid, `{n} to fix`, or "read the
  review" when the dashboard could not read a verdict (`unread`), which links straight to the file.
- **Placement:** the review row sits near the top of its step's body, after the purpose line and the step's file
  link, before the step's main content (for the Outline, before the Sections table). The Gold team row follows the
  Red team row in Reviews.
- **Anchors:** each row has `id="review-{gate}"`; arriving with that hash opens it (a small client effect setting
  `open`).
- A gate with problems opens by default, so the person sees the problems without a click.

### WV16. Status words

One small set, always written as a word, never color alone:

| Ledger state | Owner sees | Others see | Where |
| --- | --- | --- | --- |
| step not queued yet | not started | not started | rows |
| `queued` | queued | queued | rows, header |
| `working` | working | working | rows, header tag "Working" |
| `ready` | your turn | waiting on {owner} | rows; header tag "Your turn" or "Waiting on {owner}" |
| `approved` | done | done | rows, header tag "Done" |
| `failed` | failed | failed | rows, header tag "Failed" |
| `blocked` | budget reached | budget reached | rows, header tag "Budget reached" |
| `stopped` | stopped | stopped | rows, header tag "Stopped" |
| `skipped` | skipped | skipped | rows |

Gates in rows: "passed" when passed (Go or no-go: "passed" for Go, "go with conditions" when it carries
conditions, "no-go" when stopped there), otherwise no word; the hollow diamond says it is still to come. The words
"next" and "later" are no longer shown (they stay in tooltips and screen-reader text from `gateTags`). Replace
"waiting" with "not started" and "ready" with "your turn" in `stateWord`, with the viewer passed in.

### WV17. Color: grey by default, color only where it says something

| Color | Token | Means | Used for |
| --- | --- | --- | --- |
| Greys and white | `--ink`, `--ink-2`, `--ink-3`, `--line` | everything else | text; done stages, bars, steps and checks; the working state |
| Yellow | `--accent` `#FFCB03` | needs you | the "Your turn" tag; "Your call:"; a ready step's word and its share of the stage bar; the open row's left bar; focus rings and link hover (app-wide, unchanged) |
| Green | `--approve` `#80DBA2` | moving it forward | the Approve, Go and Mark submitted buttons; the "Done" label of the toast. Nothing else |
| Orange | `--caution` `#FAB36D` | late or at risk | late checklist items; a target date that has passed on a step not done |
| Red | `--conflict` `#FFA59D`, `--stop` | blocked, failed, a problem | Failed; review gaps, deficiencies, blockers; the no-go menu item |
| Gate colors | `.gate-*` | which color team gate | diamonds; the review row's left border. Never for states |

- **The working fill:** `repeating-linear-gradient(90deg, #DADADA 0 20px, #A8A8A8 20px 40px)`, `background-size:
  40px 100%`, `animation: slide 1s linear infinite`, on a `#3A3A3A` track. The working word and tag are `#DADADA`,
  border `#555555`, background `#262626`. Blue (`--info`) is no longer used for working anywhere on this page.
- **Done is quiet:** no green on done stages, words, bars, checks or tags. The "Done" tag is `#BEBEBE` on `#2A2A2A`
  with a `#555555` border.
- **Ask for changes** is grey (`--change` blue is not used on this page).
- **The current stage** is bold white, not yellow. Yellow only where the owner must act.
- **Status tag colors** (text, border, background): Your turn `#FFCB03`, `#99642A`, `#322314` (the caution wash);
  Working and Queued `#DADADA`, `#555555`, `#262626`; Done `#BEBEBE`, `#555555`, `#2A2A2A`; Failed `--conflict`,
  `--conflict-line`, `--conflict-wash`.

### WV18. Type

- Headings inside the step card are sentence case in the body face: "What Claude is doing", "Sections", "Rules
  applied", "Checks", "Gaps", and the other screens' section headings that use `.field-label` today. Style: Inter
  Tight 13 px 600, no letter spacing, no uppercase, `--ink-2`.
- Uppercase Chakra Petch labels stay for: table column headers (matching the app's tables), the step list's
  "Progress", stage names and "Submission checklist", status tags and state words.

### WV19. Owner and others

- The owner sees "your turn" and the decisions. Anyone else (people working with the owner, other viewers) sees
  "waiting on {owner}" and no decisions, and can still add material and tick checklist items (PW24).
- Nobody logged in sees the page read only, as today.

### WV20. What is removed

- `StageStrip`, `GateTagView` chips, `.ws-strip`, `.ws-stage*`, `.ws-gates`, `.ws-gate*` (keep the `.gate-*` color
  variables), the step-level `.ws-step-gates` tags, and `PlannedGateRow`.
- `StepDecisions` `layout="row"` and `.ws-step-decide`.
- The `WorkspaceLive` band markup and `.ws-live*` styles (the hook and polling stay; see CODE_MAP.md).
- `StateNotice` as a block in the card body.
- The Checklist button in the header; spend and approval mode from the facts line.
- The "Step n of 9" eyebrow in the card.

### WV21. Accessibility

- Every control is a real `<button>`, `<a href>` or `<summary>`; icon-only buttons have `aria-label`.
- Status is always a word; color never carries meaning alone (diamonds have the gate name beside them, or in the
  row's text).
- The sticky header must not cover the focused element: give the card body `scroll-margin-top` equal to the header
  height for anchors and `#review-{gate}`.
- `aria-current="page"` on the open row; `aria-current="step"` on the current stage's column in the track.
- Progress bars: `role="progressbar"` with `aria-valuenow` where a number is shown; decorative bars `aria-hidden`.
- The toast is `role="status"`; errors keep `role="alert"` from Notice.
- Text contrast 4.5:1 or better on its fill, including 11 px labels (`--ink-3` `#959595` on `#262626` passes;
  do not go darker for text).
- Motion off under `prefers-reduced-motion`.

## Build order

One Linear ticket, one branch and one pull request each (AGENTS.md), squash-merged into main, each with its tests
first:

1. **Layout, header and notices:** WV1 to WV5, WV20's header parts, the toast. Small, unblocks the rest.
2. **Stage track and step list:** WV6 to WV8, WV10, WV16 in rows, WV17 for the list, WV20's strip and row parts.
3. **Step card header and decisions:** WV11, WV12, WV19, WV20's card parts.
4. **Live progress in place:** WV9, WV13, WV14, WV20's band.
5. **Color team review rows:** WV15 for all five gates, with any role schema change in ASSUMPTIONS.md A1 as its own
   ticket first if David approves it.
6. **Polish and spec:** WV17 and WV18 across every step screen, WV21 pass, docs/DASHBOARD.md rewritten for the
   workspace section, screenshots refreshed.

## Acceptance checklist

- [ ] One progress display: no stage strip; the track and the stage groups live only in the step list.
- [ ] One place to decide: the card's sticky header; no decision controls in step list rows.
- [ ] One place for status: no Done banner, no live band, no StateNotice block; a toast for success, errors in the
      card header.
- [ ] The decision stays visible while scrolling the longest step (Reviews with many changes).
- [ ] The step list stays visible while scrolling, and scrolls itself when taller than the window.
- [ ] A running step's percentage moves in its step list row, in the stage bar, and in the card when it is open,
      from the same poll.
- [ ] Opening a done step while another works shows the compact Working line with Open.
- [ ] Every passed gate has a review row that opens in place and links to its file in Drive; a gate with problems
      opens by default.
- [ ] Green appears only on Approve, Go, Mark submitted and the toast's Done label.
- [ ] Blue is not used for working anywhere; yellow appears only where the owner must act, plus focus and hover.
- [ ] A collaborator sees "waiting on {owner}" and no decisions.
- [ ] The page works at 1280, 1440, 1920 and 2560 px wide, and stacks below 1100 px.
- [ ] `pytest`, `npm test`, `npm run build`, and `WORKSPACE_TESTS=1` browser suites pass.
- [ ] docs/DASHBOARD.md's workspace section describes the new page; no en or em dashes added anywhere.
