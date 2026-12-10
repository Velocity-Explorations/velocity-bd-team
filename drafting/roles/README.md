# Drafting roles

One file per role: the system text a model is given when it plays that role (color team plan, step 1, PRO-903;
docs/plans/color-team.md). `drafting/prompts.py` reads each file with `role("<name>")`. A file holds the text exactly,
ending in one newline that the reader drops; `{company_name}` and the other braces are filled in when a prompt is built.

Eleven texts came over unchanged from the reference pipeline's prompts, apart from the dashes: every file below except
`editor.md`, `pink-team.md`, `blue-team.md`, `red-team.md`, `gold-team.md`, `white-glove.md`, `reviser.md`, `line-editor.md` and the three
volume writers, which are Velocity's own. Do not edit the reference wording
here: propose prompt changes in docs/WRITER_FINDINGS.md (W4). A volume writer's file is added after the reference
proposal writer's text, so each writer keeps the reference's drafting rules and adds its own part. `tests/test_drafting_prompts.py` compares those eleven with the reference, and
`tests/test_drafting_roles.py` checks that each file is here and read.

| File | Role | Where it runs | Color team gate it will serve |
|---|---|---|---|
| `bd-analyst.md` | the senior BD analyst's requirements analysis | Requirements and checklist (`drafting/qualify.py`); the command-line pipeline | Pink team (the matrix it checks against) |
| `capture-strategist.md` | the capture strategist's alignment assessment | the command-line pipeline (`drafting/pipeline.py`) | Blue team |
| `proposal-strategist.md` | the outline and compliance plan | Outline (`drafting/write.py`); the command-line pipeline | Pink team |
| `proposal-writer.md` | the first draft | First draft (`drafting/write.py`); the command-line pipeline | Red team |
| `evaluator.md` | review pass 1, an external evaluator | the command-line pipeline | Red team |
| `second-evaluator.md` | review pass 2, a second evaluator reading fresh | the command-line pipeline | Red team |
| `leadership-reviewer.md` | review pass 3, a Velocity leader's read | the command-line pipeline | Gold team |
| `credibility-reviewer.md` | review pass 4, the credibility check | the command-line pipeline | Red team |
| `compliance-checker.md` | the mechanical compliance check | Compliance check, and its re-check at Final checks (`drafting/write.py`); the command-line pipeline | Pink team, White glove |
| `compliance-reviewer.md` | the submission-readiness checklist | the command-line pipeline | White glove |
| `formatter.md` | the markdown formatter | the command-line pipeline | White glove |
| `editor.md` | cutting a draft to its page budget | the page budget pass (`drafting/write.py`) | White glove |
| `blue-team.md` | the Blue team's review of the strategy: each win theme kept only when an evaluator could record it as a strength against a stated factor, with its evidence | the end of Alignment (`drafting/qualify.py` blue_team; PRO-908) | Blue team |
| `pink-team.md` | the Pink team's review of the plan: every requirement has a home, every section fits its pages, every theme sits where it is scored | the end of Outline (`drafting/write.py` pink_team; PRO-904) | Pink team |
| `red-team.md` | how the two workspace evaluators score, as the Red team: the buyer's own factors and scale; strengths, weaknesses and significant weaknesses, deficiencies and risks, each citing its page | Reviews, added to the two evaluators' prompts (`drafting/write.py` REVIEWERS; PRO-911) | Red team |
| `gold-team.md` | the Gold team's recommendation: submit, fix first or no-bid, weighed from the reviews, with cited reasons; no new review or score | the end of Reviews (`drafting/write.py` gold_team; PRO-910) | Gold team |
| `reviser.md` | the Writer fixing what the Red and the Gold team found: each finding in turn, from what the sources hold, or left as a placeholder or a plan for a person to settle | Reviews, when it comes back for a round of fixes (`drafting/write.py` _fix; PRO-973) | Red team, Gold team |
| `line-editor.md` | the line editor rewriting the passages the AI slop check flags, keeping every figure, name and placeholder | after the scan of each new draft (`drafting/slop_rewrite.py`; PRO-954) | White glove |
| `white-glove.md` | the White glove's review of delivery: the volumes, forms, markings, format and portal steps the evaluator will receive, with the days left | the end of Final checks (`drafting/write.py` white_glove; PRO-909) | White glove |
| `technical-writer.md` | the technical volume writer: the approach, and any section no other writer owns | First draft, when the outline gives sections to more than one writer (`drafting/write.py` volume writers; PRO-905) | Red team |
| `management-writer.md` | the management volume writer: management, staffing, schedule, facilities | First draft, as above | Red team |
| `past-performance-writer.md` | the past performance writer: relevant past work, from the facts and the past bids | First draft, as above | Red team |

Each gate's json block also names the rules it checked against and one check per thing it checks, each with pass and
its evidence (layout v2, assumption A1, David, 8 Dec 2026); the two evaluators give theirs through `RATED_SPEC` in
`drafting/write.py`, one check per evaluation factor. `drafting/steps.py` gate_checks keeps what parses and drops the
rest, and the workspace's review rows show them (docs/design/workspace-v2, WV15).

The Pink team's gaps, the evaluators' deficiencies and the Gold team's blockers each carry `person`: null when a change to
the text can fix the finding, otherwise what only a person can give, decide or do. Only the first kind goes back to the
Writer; the rest become checklist tasks (PRO-973).

The workspace's other steps (Discovery, Opportunity summary, Alignment, Go or no-go, Reviews and the Submit gate) build
their system text in `drafting/steps.py` system_prompt from the proposal skills in `drafting/skills/`; they move to role
files in a later step of the plan.
