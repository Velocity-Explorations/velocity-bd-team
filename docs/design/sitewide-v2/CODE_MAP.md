# Where each change lands

Paths are under `dashboard/` unless they start with `tests/` or `docs/`. Line numbers are at `17bb727` and drift; search
for the names.

## Sitewide

| Item | Files | Notes |
| --- | --- | --- |
| SV1 color | `components/Badge*`, `lib/fit.ts` (TONES), `lib/fitreview.ts` (FIT_CHOICES tones), `lib/outcomes.ts` (`resultTone`), `lib/proposals.ts` (`draftBadge`), `components/Results.tsx`, `app/globals.css` | Replace tone props with word plus neutral style; keep `tone-good` only for won and forward actions. |
| SV2 dropdowns | `app/globals.css` fields block (about 1170 to 1192), `.start-draft select`, `.profile-form select`, `components/FilterBar.tsx` menu triggers | Add the shared rule; delete the height overrides. |
| SV3 view cards | `components/ViewCards.tsx`, `.vt-card` (about 2192) | Arrow only when `href` changes route. |
| SV4 filter area | `components/FilterBar.tsx`, `components/HeaderCell*` (drop `groups`), `app/review/page.tsx`, `app/calls/page.tsx`, `components/ProposalsView.tsx` | Quick filters as `?quick=` repeated params; chips built from the parsed filter state. |
| SV5 inset cards | `app/globals.css` (`vt-card--inset`), `components/HomeCards.tsx`, Results tiles, Top 10 pool | Reuse the subgrid from `.vt-card`. |
| SV6 percents | `lib/outcomes.ts` `percent()` | `toFixed(1)` becomes `Math.round`. Update `outcomes.test.ts` and Python tests that assert decimals. |
| SV7 width, headings, ⓘ | `app/globals.css`, `TooltipController` | Reuse `.ws-heading` from workspace v2. |

## Home

| Item | Files |
| --- | --- |
| HV1 to HV5 | `components/HomeCards.tsx` (PipelineCard, DraftingCard, ResultsCard, HomeCard), `app/page.tsx` (status line, brief link), `lib/home*.ts`, `lib/workspace.ts` (`stateWord`, `stateTone`), `.ws-working-fill`, `.stage-track` (about 2881, remove from Home only) |

Tests: `tests/test_dashboard_home.py`, `lib/home.test.ts`.

## Calls

| Item | Files |
| --- | --- |
| CV1, CV2 | `lib/views.ts` (`callViewCards`, VIEW_LABELS; keep each view's filter logic for redirects), `app/review/page.tsx` |
| CV3, CV7 | `app/review/page.tsx`, `app/calls/page.tsx` (Filter column, decision words, `decideLabel`) |
| CV4 Decide menu | the Decide menu component in `app/review/page.tsx` / `components/`, `app/actions.ts` `decide` (about line 200), `lib/queries.ts` `saveFitReview` (about 687), `lib/fitreview.ts` FIT_CHOICES, `lib/decide.ts` reasons (unchanged) |
| CV5 Unsure | `app/review/page.tsx` Unsure columns |
| CV6 Top 10 | `lib/ranking.ts` (`DROP_DAYS`, `poolExclusion`, rule text about line 154), `lib/ranking.test.ts` (about 38 and 137), `app/review/page.tsx` (RANK_TABS, ShowTop, rank cards), `docs/design/dashboard-design-spec.md` RK1 |

Tests: `tests/test_dashboard_calls.py`, `_ranking.py`, `_decide.py`, `_filters.py`, `_fit_review.py`, `lib/views.test.ts`, `lib/ranking.test.ts`, `lib/fitreview.test.ts`.

## Proposals

| Item | Files |
| --- | --- |
| PV1, PV2 | `lib/proposals.ts` (`proposalCards`), `components/ProposalsView.tsx` |
| PV3 | `ProposalsView.tsx` To draft table (Judges column becomes Fit) |
| PV4 | `ProposalsView.tsx` Drafting table, `BlockerField`, `stepStateWords`, `stepLine`; remove the row buttons calling `moveStageAction` and `stopDraftAction` (keep the actions) |
| PV5 | `ProposalsView.tsx` Submitted table, `recordResultAction`, `noNewsYetAction` |
| PV6 | `components/Results.tsx` (ResultsTable, ResultTiles, QuarterChart, HowCounted), `lib/outcomes.ts` |

Tests: `tests/test_dashboard_proposals.py`, `_outcomes.py`, `_drafting.py`, `_stages.py`, `lib/proposals.test.ts`, `lib/outcomes.test.ts`.

## Automation

| Item | Files |
| --- | --- |
| AV1 | `lib/views.ts` (`automationCards`, 8 cards become 3), `app/automation*` or the section's index route, `middleware.ts` or `next.config` redirects |
| AV2 | `app/requests/page.tsx`, `decideRequestAction` |
| AV3 | `app/runs/page.tsx` (drop the Most recent run card), `app/judges/page.tsx` (five sections into folds), `lib/runs.ts`, `lib/judges.ts` |
| AV4 | `app/fit/page.tsx` (FitRules, SLIDER, TopTabs), `saveFitRatingAction`, Disagreements from the fit review page |
| AV5 | `app/fit-review/` (remove the page), `fitReviewAction` |
| AV6 | `app/top10-reviews/` into `app/brief/page.tsx` `#pick-ratings` |

Tests: `tests/test_dashboard_automation.py`, `_fit_tuning.py`, `_portal_scans.py`, `_top10_ratings.py`, `lib/runs.test.ts`, `lib/judges.test.ts`, `lib/fitratings.test.ts`.

## Docs to update with the build

`docs/DASHBOARD.md` (every section described), `docs/design/dashboard-design-spec.md` (RK1, N1, the color rules), and
this folder's acceptance checklist ticked in the final pull request.
