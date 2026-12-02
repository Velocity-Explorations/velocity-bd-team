# Build plan

Nine pull requests, in order. Each follows AGENTS.md: its own Linear ticket and branch, failing tests first, the docs
updated in the same pull request, one concern per pull request. The dashboard agent owns `dashboard/`; ledger
changes go through the Coordinator as an issue (AGENTS.md, Working alongside other agents, rule 3).

Every value in the design is sample data ([SAMPLE_DATA.md](../SAMPLE_DATA.md)). Tests build their own fixtures.

## Before PR 1: the blocking questions

Ask David these, in one message, and wait. Each names the assumption in [ASSUMPTIONS.md](../ASSUMPTIONS.md).

1. Home: option A, option B, or Shaun's mockup? Does "Top 10 to watch" move to Calls or go? (A2 to A4)
2. Calls, Top 10: confirm it becomes a live ranking while `/brief` keeps the Monday list. (A8)
3. Which call types count as Proposals, RFIs and Events? (A10, Shaun)
4. Rank feedback and fit review ratings: one new table or two? (A15, A28)
5. Review stage order: Pink then Blue, or Blue then Pink? (A18, Shaun)
6. Dollar values: add a value to pursuits, or hide values for now? (A22)
7. Results: what "no answer" means, and whether "won" splits into contract to come and contracted. (A23)
8. Win rate: does no answer count as lost? Does a no-go count as started, not finished? (A24, A25)

## The pull requests

| PR | Concern | Main files | Tests |
| --- | --- | --- | --- |
| 1 | Spec and package: copy this folder to `docs/design/shaun-round/`, merge [spec-updates.md](spec-updates.md) as answered, add the decision log row | `docs/design/` | `tests/test_design_brief.py` passes: links resolve, no en or em dash, H1 to H5 present |
| 2 | Ledger (Coordinator issue, then its pull request): `pursuits` review stage and blocker; the feedback and rating table or tables; a value column if David chose one | `ledger/migrations/`, `docs/LEDGER_SCHEMA.md`, `ledger/queries.py` | Migration applies twice cleanly; query helpers covered |
| 3 | The ranking: one function for the pool (RK1), the type mapping (RK2), the ranking and Show top (RK3), the weekly pool counts (RK6) | `dashboard/lib/` (a new ranking module), `lib/queries.ts` | Each pool condition alone; the 7-day drop; type mapping; ordering and ties; N of 5, 10, 15, 20 |
| 4 | Calls, Top 10: the new table, type tabs, Show top, row menu with Pursue and Give feedback, the two cards below | `app/review/page.tsx`, a new table component, `app/actions.ts` | Columns present and absent (no verdicts, votes or Decide); Pursue writes the decision; feedback saved per person |
| 5 | Proposals, Drafting: stage track, blocker, next-stage button, Stop | `components/ProposalsView.tsx`, `lib/proposals.ts`, `app/actions.ts` | Stage moves one step at a time; blocker saved; Stop closes the pursuit; live P3 columns still there |
| 6 | Proposals, Results: measures, period and result filters, quarter chart | `app/proposals/results/page.tsx`, `lib/proposals.ts` | Each measure against a hand-built fixture; period edges; by-portal table unchanged |
| 7 | Automation, Fit review: the view card, the queue, rating and reason, counts, disagreements | `app/` (new page), `lib/views.ts`, `app/actions.ts` | Queue holds this week's new calls; save and skip; disagreement rule |
| 8 | Home: the option David chose, the three cards, status line and brief link kept; the Top 10 table removed | `app/page.tsx`, `lib/home.ts` | Cards link to the right views; Home writes nothing; H3 and H4 unchanged |
| 9 | Status: `docs/STATUS.md`, `docs/DASHBOARD.md`, and this package's README marked built | `docs/` | `tests/test_design_brief.py` |

Home comes last because it summarises the three views built before it.

## Building from the design files

- Match the look with the app's own components and tokens: `ViewCards`, the `content-card` classes, `Badge`,
  `FitBadge`, `PortalLogo`, the table rules, `.segmented`, `.tiles`, `.notice`. The design files use the same class
  names, copied from `globals.css`.
- The new pieces are at the end of `design/bd-team.css` under "Mockup additions": `.home-panels`,
  `.content-card__foot`, `.big-stat`, `.stat-cells`, `.mini-list`, `.mix-bar`, `.stage`, `.stage-labels`,
  `.row-menu`, `.inline-panel`, `.qbars`. Move each into `globals.css` when its screen is built.
- Do not copy the HTML, the inline styles, the div tables (A32) or the `{{ }}` template syntax.
