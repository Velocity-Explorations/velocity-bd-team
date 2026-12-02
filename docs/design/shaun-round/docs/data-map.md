# Data map: where each value on the boards comes from

Checked against `docs/LEDGER_SCHEMA.md` and the dashboard code at commit `76f087f`. "Exists" means the ledger and
the app already provide it; "derive" means a query over existing columns; "new" means nothing holds it today and a
Coordinator migration or a decision is needed first. Every value shown on the boards is sample data
([SAMPLE_DATA.md](../SAMPLE_DATA.md)); the IDs refer to [ASSUMPTIONS.md](../ASSUMPTIONS.md).

## Home (both options)

| On the board | Source | Status | See |
| --- | --- | --- | --- |
| Open qualified calls, split into proposals, RFIs and events | The ranking pool, grouped by `calls.type` | derive | A9, A10 |
| Proposal fit mix (strong, possible, weak) | `calls.fit_band` over the pool's proposals | exists | A11 |
| Top 5 or Top 10 proposals | The ranking, first N of the Proposals group | derive | A8, A9 |
| Drafts, their stage counts and blockers | `pursuits` where `state = working`, plus the new stage and blocker | new | A17 to A19 |
| Next due, days left | `calls.due_date` of each pursuit's call | exists | |
| "Ranks 1 and 2 have not been pursued" | The ranking against `calls.human_status` | derive | A14 |
| Win rate, submission rate, started not finished | `pursuits.state`, `pursuits.result`, `proposals.outcome` | derive | A23 to A25 |
| Waiting on a result, won, values | `pursuits` with `state = submitted`; values have no source | new | A22, A23 |
| Result table and quarter chart | `pursuits.submitted_at`, `pursuits.result`; Register rows from `proposals` | derive | A23, A26 |
| Status line and brief link | As today (spec H3, H4) | exists | A5 |
| Option B link cards | The same figures as the cards below them | derive | A2 |

## Calls, Top 10

| On the board | Source | Status | See |
| --- | --- | --- | --- |
| View cards (Needs review to All calls) | As today (`lib/views.ts`) | exists | |
| Type tabs and their counts | The pool grouped by `calls.type` | derive | A10 |
| Show top | Address parameter, default 10 | new (no ledger change) | A13 |
| Rank, title, portal, agency, type, logo | `calls.title`, `portal`, `department`, `type`, `url`; `PortalLogo` | exists | |
| Due and days left | `calls.due_date`; `formatDue`, `daysLeftText` | exists | |
| Fit badge | `calls.fit_score`, `fit_band`; `FitBadge` | exists | A11 |
| Why it ranks here | `calls.fit_why` (the plain reasons) | exists | Use `fitReasons`; the sample sentences are invented |
| Pursue | The existing decide action (`pursue`) | exists | A14 |
| Give feedback on this rank | A new table | new | A15 |
| Pool card: carried over, new, dropped, pursued | `calls.first_seen_at`, `due_date`, `human_status`, `human_at` | derive | A16 |

## Proposals, Drafting

| On the board | Source | Status | See |
| --- | --- | --- | --- |
| View cards | As today (`lib/proposals.ts`) | exists | |
| Call, portal, agency, type, due | `calls` through `pursuits.call_id` | exists | |
| Value | None | new | A22 |
| Stage track and its buttons | New `pursuits` column | new | A17, A18 |
| Next blocker | New `pursuits` column | new | A17 |
| Owner | `pursuits.owner` | exists | A21 |
| Stop, Mark submitted | Close the pursuit; the existing Submit gate | exists | A20 |
| Workspace step, Open workspace, Drive folder | As today (spec P3); not drawn on the board | exists | A19 |

## Proposals, Results

| On the board | Source | Status | See |
| --- | --- | --- | --- |
| Tiles: win rate, submission rate, started not finished | `pursuits`, `proposals` | derive | A24, A25 |
| Tiles: waiting on a result, won (dollars) | None for pursuits | new | A22 |
| Period menu | Filters on `pursuits.submitted_at` and `proposals.submitted_date` | derive | A26 |
| Result filter and badges | `pursuits.result`, `proposals.outcome`, `result_expected_by` | derive, with two new words | A23 |
| Quarter chart | `pursuits.submitted_at` and `result` | derive | A26 |
| Win rate by portal | As today (spec P5); not drawn on the board | exists | A27 |

## Automation, Fit review

| On the board | Source | Status | See |
| --- | --- | --- | --- |
| Fit review card and the queue | Calls first seen this week | derive | A28 |
| Rating and reason | A new table | new | A28 |
| This week's counts | The new table | new | A28 |
| Fit and why it scored this | `calls.fit_score`, `fit_band`, `fit_why` | exists | |
| Disagreements | The new table against `calls.fit_band` | derive once the table exists | A30 |
| Who may rate | `DASHBOARD_USERS` | exists | A29 |
