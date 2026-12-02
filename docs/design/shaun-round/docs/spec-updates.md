# Spec updates for `docs/design/dashboard-design-spec.md`

Proposed rows for Shaun's round. Merge them in the first pull request, after David has answered the blocking
assumptions they rest on ([ASSUMPTIONS.md](../ASSUMPTIONS.md)); rewrite a row to match each answer before merging.
New areas use two-letter prefixes that the spec does not use yet: RK (ranking), RS (response stage), OC (outcomes)
and FR (fit review). Home keeps the IDs H1 to H5, rewritten in place, because `tests/test_design_brief.py`
requires H1 to H5 to exist and H6 and H7 not to.

No en dash or em dash anywhere in the merged text; the same test checks it.

## Pages table

- Calls, Top 10, `/review?view=top10`: "Every open call not yet pursued, ranked by fit score; the first N, 10 by default".
- Automation, add a row: Fit review, `/fit-review` (or another free address), "New calls this week, rated by the team one at a time".

## Home (rewrite H1 to H5)

| ID | Requirement |
| --- | --- |
| H1 | Option A: three content cards in a row, each with a label band that links to its view: Qualified pipeline (Calls, Top 10), Drafting (Proposals, Drafting), Submitted and results (Proposals, Results). Option B: the same three cards under a row of six link cards (qualified and open, strong-fit proposals, drafting, submitted and waiting, win rate, submission rate). Keep the option David chooses. |
| H2 | Qualified pipeline shows the pool's size split into proposals, RFIs and events (RK2), the proposals' fit mix by band, and the top proposals by rank (five in option A, ten in option B). Drafting shows the drafts by stage (RS1) with each draft's due date, stage and blocker, and names the top-ranked calls nobody has pursued. Submitted and results shows win rate, submission rate, started not finished, waiting on a result and won (OC1, OC2), with a period menu. |
| H3 | Unchanged: the status line. |
| H4 | Unchanged: the link to the weekly briefs. |
| H5 | Home records nothing. The Top 10 table, its Decide menus and its Good pick ratings leave Home (rating moves to Fit review, FR1). Was: Home records the Top 10's decisions (5 Nov 2026). |

## Ranking (new)

| ID | Requirement |
| --- | --- |
| RK1 | The pool is every call that is open, has a fit score, has no team decision and no pursuit, is a call rather than an umbrella or announcement, and is more than 7 days from its deadline. Last week's open calls stay in it. |
| RK2 | The pool splits into Proposals, RFIs and Events by type, from one mapping that Shaun approves; tabs show each group with its count, and All. |
| RK3 | Calls, Top 10 ranks the chosen group by fit score, highest first, and shows the first N; Show top offers 5, 10, 15 and 20, kept in the address, 10 by default. |
| RK4 | Each row shows the rank, logo, title linked to the portal, portal and agency, type, deadline and days left, one fit badge and the reasons behind the score. No judge verdicts, votes or Decide menu on this view. |
| RK5 | Each row has an options menu: Give feedback on this rank (a note kept per call and person, reviewed weekly with the fit ratings), Pursue (records the pursue decision; the call moves to Proposals, To draft) and Open on the portal. |
| RK6 | Under the table: how the rank is built, in words, and this week's pool: carried over, new, dropped and pursued. |

## Response stage (new)

| ID | Requirement |
| --- | --- |
| RS1 | Each pursuit has a review stage set by hand, in the order Shaun confirms (drawn as Pink team, Blue team, Final review, Submitted), and a free-text next blocker. The stage accepts automated updates later. |
| RS2 | Proposals, Drafting adds the stage track, the blocker field and a button for the next stage to the live columns (P3). Stop closes the pursuit and counts it as started, not finished. Mark submitted opens the Submit gate. |

## Outcomes (new)

| ID | Requirement |
| --- | --- |
| OC1 | Win rate, submission rate and started not finished are defined in words on the page, as David decides (A24, A25), for the chosen period: last 12 months, last 90 days, the fiscal year or all time. |
| OC2 | Proposals, Results adds tiles for those measures, a filter by result, and a chart of submitted and won by quarter, beside the live win rate by portal (P5). Dollar figures appear only once a value source exists (A22). |

## Fit review (new)

| ID | Requirement |
| --- | --- |
| FR1 | Automation, Fit review shows the week's new calls one at a time with the fit badge and its reasons. A person rates each Good fit, Not a fit or Unsure, with a reason, then saves and moves on, or skips. |
| FR2 | The page counts the week's ratings and lists disagreements: a rating that contradicts the call's band. Disagreements feed the weekly review of the fit ratings; nothing changes a score on its own. |

## Decision log row

| Date | Decision | Ticket |
| --- | --- | --- |
| 2 Dec | Shaun's round: Home becomes three cards (pipeline, drafting, results); Calls, Top 10 becomes a live ranking with one fit score, Show top and a row menu; drafts get a hand-set review stage and blocker; Results gains the measures; Automation gains Fit review | [ticket] |
