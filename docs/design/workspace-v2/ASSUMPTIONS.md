# Where the design needs data the code does not have yet, and other assumptions

Checked against `velocity-bd-team` at `e6d6426` (8 Dec 2026). Each item says what the design shows, what the code
has today, and what to build until David says otherwise.

**Rule for the build:** items marked **Blocking** need David's answer before that part is built; ask, and build the
rest meanwhile. Items marked **Default** are built as written here and named in the pull request so David can
overrule them.

## Data

| ID | The design shows | The code today | Until confirmed |
| --- | --- | --- | --- |
| A1 | A color team review row with "Rules applied", a list of named checks each with evidence (for the Pink team: 38 of 38 requirements placed, 14.0 of 15 pages, 3 of 3 themes where scored) | The roles return a markdown review plus a JSON block. Pink: `{verdict, gaps[{requirement, section, why}]}`. Blue: `{verdict, themes[{theme, factor, evidence}], cut[{theme, why}]}`. Gold: `{recommendation, reasons, blockers}`. White glove: `{verdict, findings[{item, fix}], portal_steps}`. Red: the evaluators' ratings. No "rules" and no per-check evidence are stored | **Default:** build the row from what is stored: the verdict, the one-line result, and the findings (gaps, kept and cut themes, ratings, reasons and blockers, findings), plus the footer and the Drive link. Leave "Rules applied" and "Checks" out when the content has no such keys. **Blocking, separate ticket:** adding `rules` (a string) and `checks` (`[{name, pass, evidence}]`) to each role's JSON block (`drafting/roles/*.md`, parsed in `drafting/write.py` and `drafting/qualify.py`) changes the role texts, which David approves. Render them when present |
| A2 | "What Claude is doing" lists every phase of the step: done, working, and the ones still to come by name, each with a usual time | `pursuit_steps.phases` holds each finished model call's label, seconds and cost while working; `phase`, `phase_index`, `phase_count` and `phase_at` hold the current one. The names of phases still to come are not stored | **Default:** show finished phases from `phases`, the current one from `phase`, then one line "{n} more phases" (`phase_count - phase_index`). Usual times come from `typical.phases` when known. Naming the coming phases needs the worker to write the expected labels when it calls `StepContext.phases` (a small worker change: its own ticket) |
| A3 | The Drive path `Google Drive / 02 Submissions / {folder}` | `pursuits.drive_folder_name`, which today reads like `02 Submissions/2026-11-10_dsip_...` in the live app | **Default:** split `drive_folder_name` on `/`; every segment but the last is a grey parent. If the name has no `/`, show `Google Drive / {name}`. Do not call Drive from the dashboard (AGENTS rule 1) |
| A4 | Stage dates: "done Nov 10", "target Dec 10", "target Dec 18", "target Dec 28", "target Jan 2", "due Jan 6" | `pursuits.target_dates`, JSON with `submit_by` and milestones for `outline`, `draft`, `compliance`, `reviews`, `final` (set by Requirements and checklist, `drafting/qualify.py` `_target_dates`) | **Default:** a stage's target is the target of its last step (Plan: `outline`; Draft: `compliance`, else `draft`; Review: `reviews`; Finalize: `final`); Submit shows the call's due date; a done stage shows the latest `decided_at` among its steps and gates. No target known: show nothing |
| A5 | Each done row's detail ("Approved Nov 9 by David Wood. 6 files found") | `decided_by`, `decided_at` on the step row; key results in `content` per step | **Default:** "Approved {date} by {name}" always; the key result only where the content already has it (named in README WV8); no new fields |
| A6 | Submission checklist rows marked "due Nov 24, late" | `ChecklistRow` has `due_date`, `owner`, `done` | **Default:** late means `due_date` before today in the viewer's time zone and not done |
| A7 | Gate review footer "Reviewed Dec 8, 12:40, by the Pink team agent. 48 s, $0.06." | The review runs inside its step; the step row has `started_at`, `finished_at`, `cost_usd`, and `phases` holds the review's own model call with its seconds and cost | **Default:** take the time, seconds and cost from the review's entry in `phases` when present (its label names the review, for example "pink team review"); otherwise show only the step's finished time |

## Behaviour

| ID | Assumption | Until confirmed |
| --- | --- | --- |
| B1 | Decisions leave the step list rows (undoes the list half of PRO-925) | **Decided** by David, 8 Dec 2026, with this handover |
| B2 | Spend leaves the header; the cap still stops the worker and shows as "Budget reached" with Raise the cap | **Decided** by David, 8 Dec 2026 |
| B3 | Approval mode ("key gates only" or "every step") moves into the People panel | **Default** |
| B4 | The "More" menu is named "Add material or stop" and holds Add material and the no-go | **Decided** by David, 8 Dec 2026 |
| B5 | Approve stays green | **Decided** by David, 8 Dec 2026 |
| B6 | A ready step fills its full share of its stage bar in yellow (the mock shows half) | **Default** |
| B7 | A gate review with problems (gaps, cuts, deficiencies, blockers, findings) opens by default; a pass stays closed | **Default** |
| B8 | The toast does not close itself | **Default** |
| B9 | Below about 1100 px the step list stacks above the card and is not sticky | **Default** |
| B10 | Black hat and Green team are not drawn until built; the track's tooltip names them | **Default** |

## Sample data in the design

Everything in the design's text is sample data, written to look real: the dates, the 38 requirements and 45
checklist items, the section table, the Pink team's checks, the phase list and its times, the percentage, the
spend and the checklist items. None of it goes into fixtures as is; tests use the repo's own fixtures in
`tests/test_dashboard_workspace.py`.
