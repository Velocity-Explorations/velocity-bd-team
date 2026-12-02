# Answers to the blocking assumptions

David, 2 Dec 2026. Each answer replaces the "Until confirmed" column of [ASSUMPTIONS.md](ASSUMPTIONS.md) for its
IDs, and the spec ([dashboard-design-spec.md](../dashboard-design-spec.md)) is rewritten to match. The Default
assumptions are built as written and named in the pull request that relies on them.

| ID | Answer |
| --- | --- |
| A2 | Option A: three content cards. |
| A3 | Home records nothing. The Top 10 table, its Decide menus and its Good pick ratings leave Home. |
| A4 | Top 10 to watch leaves Home; /brief keeps it. |
| A8 | Calls, Top 10 becomes the live ranking. The Monday brief, its Slack post and /brief keep the brief's frozen list. |
| A10 | One mapping table, David's interim grouping, which Shaun refines. Proposals: Solicitation, SBIR Phase I, SBIR Direct to Phase II, STTR Phase I, STTR Direct to Phase II, SBIR/STTR solicitation, OTA Prototype, FAR Acquisition, Challenge, and RFP, CSO, BAA, OTA. RFIs: RFI, Sources sought, Market Research. Events: Industry day, Webinar, Conference, Event. No group, ranked under All only: Presolicitation, Special notice, SBIR cycle, STTR cycle. |
| A15, A28 | One new table holds both the rank feedback and the Fit review ratings: one row per call, person and kind. |
| A18 | The stages follow Shaun's color team white paper, which David chose as the guide for the color team review process and its agents, in its order: Blue team, Black hat, Pink team, Red team, Green team, Gold team, White glove. Submitted is the pursuit's state, recorded by Mark submitted at the Submit gate, not a stage. |
| A22 | No dollar figure anywhere until a value source exists. |
| A23 | No answer is a submission past its result expected by date with no result, or a Register row with no outcome 90 days after it went in. One "won", with no split into contract to come and contracted. |
| A24 | Win rate stays won over won plus lost; no answer does not count as lost. |
| A25 | Started, not finished counts only drafts closed with Stop; a no-go does not count. |
| Not listed | Automation's Top 10 reviews page stays, for past weeks' pick ratings. New ratings happen in Fit review. |

Process: each pull request gets its own Linear ticket once the BD Automation project's Slack link is off. Ledger
changes go through the Coordinator: whoever builds this round writes the Coordinator issue and the migration pull
request, and David approves before the live ledger changes.

## Where the code differs from this package

- A20 and the data map: closing a pursuit exists only in `ledger/queries.py` (`close_pursuit`). The dashboard has no
  Stop or close action yet, so the Drafting pull request adds one that mirrors it. No schema change.
- SAMPLE_DATA.md, rule 3: the dashboard's tests do not use SQLite. Its unit tests run on pure functions
  (`node --test`), and its browser tests start a throwaway Postgres in Docker. The Python ledger tests use SQLite.
- A3 and A15 refer to A18 where they mean A28.
- A10's list misses most of the types the portals write; the answer above covers the types open on 2 Dec.
- The spec's N1 said Automation opens on Agent update requests; the app opens on Fit ratings (David, 9 Nov), as A6
  says.

## Answers given during the build

David, 2 Dec 2026, as each pull request raised them. The spec carries each one.

| Point | Answer | Where it shows |
| --- | --- | --- |
| The browser suites' Postgres ports | Fixed ports outside the ranges Windows reserves on the scan PC, guarded by a test. | `tests/test_browser_suite_ports.py` (PRO-892) |
| Calls the fit score has ruled out | They stay out of the ranking pool: the pool holds only a fit score that does not rule the call out. | RK1, `dashboard/lib/ranking.ts` |
| The ranking's pool card | This week's pool counts the last 7 days, as New this week does, since the weekly scan runs Sunday night and lands before a Monday-start week. | RK6 |
| Quarters on Results' chart | Calendar quarters, as A26 built them. | OC2 |
| Register rows with no submitted date | They show under All time only; filling the dates in the Register sheet is a follow-up. | Results; PRO-897 |
| Fit review's queue | Calls first seen in the last 7 days, as New this week counts them, for the same reason as the pool card. | FR1 |
| Who rates on Fit review | Anyone signed in, as with rank feedback and decisions; since 29 Oct anyone at Velocity can sign in, so A29's DASHBOARD_USERS is not a narrower list. | FR1 |
| The color team plan | Follows the seven gates of Shaun's white paper; ticketed for after this round, and rewritten on 2 Dec. | PRO-890, `docs/plans/color-team.md` |
| Show top's default (A13) | The team's default of 10, kept in the address; no per-person setting. | RK3 |
| Pursue in the ranking's row menu (A14) | Records the decision only; Start the draft stays a separate step. | RK5 |

