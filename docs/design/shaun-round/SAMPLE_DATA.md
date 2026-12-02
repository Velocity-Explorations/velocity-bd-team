# Sample data: read this before building

**Every value in these designs is invented sample data.** None of it was read from the ledger, a portal, the Proposal
Register or any person's work. The numbers were made up to fill the layouts and to look plausible together. They are
not targets, not test expectations and not facts about Velocity's pipeline.

This applies to the six design files in `design/`, the eight screenshots in `screenshots/`, and the stat lines
quoted in `README.md` and `docs/`.

## Rules for the build

1. Read every count, score, date, dollar value, name and status from the ledger. Where the ledger has no source for a
   value, see [ASSUMPTIONS.md](ASSUMPTIONS.md) and [docs/data-map.md](docs/data-map.md): show the value only once a
   source exists, or leave that part out and say so in the pull request.
2. Do not copy sample values into code, seed data, defaults or fallbacks. A view with no data shows the app's
   existing empty state, never a sample number.
3. Do not assert sample values in tests as if they were real. Tests build their own fixtures in the SQLite test
   ledger, as the existing dashboard tests do.
4. Do not treat the sample's internal arithmetic as a rule. It was kept consistent for presentation (for example,
   4 waiting submissions add up to $2.4M) and proves nothing about how a measure is defined. Measure definitions
   are listed as assumptions in ASSUMPTIONS.md.
5. The repo is public (AGENTS.md rule 9). The sample is safe to commit because it is invented: no call title,
   reason or summary comes from a portal, and nothing comes from a login-gated page.

## What is invented, board by board

The reference date for every "days left" and "this week" in the sample is Monday 30 Nov 2026.

| Board | Invented values |
| --- | --- |
| All boards | Top bar counts (Calls 28, Proposals 2, Automation 2); the signed-in person "Analyst A" (AA); the status line ("2 requests waiting", "Last scan completed Mon 30 Nov, 06:12", "agree on 77%") |
| Home, option A and B | Pool counts (60 open: 32 proposals, 18 RFIs, 10 events); fit mix (8 strong, 14 possible, 10 weak); the Top 5 and Top 10 lists; 3 drafts and their stages; win rate 37.5% (3 of 8); submission rate 80% (12 of 15); 3 started, not finished; $2.4M waiting; $1.1M won; the result table rows; the quarter chart; "30 new, 30 carried over, 4 dropped"; "$2.25M in active drafts" |
| Calls, Top 10 | The seven view card counts and lines (28, 10, 2, 19, 9, 30, 122); tab counts (32, 18, 10, 60); all 15 calls: titles, portals, agencies, types, due dates, days left, fit scores and bands, and the "Why it ranks here" reasons; the pool card (30, 30, 4, 3) |
| Proposals, Drafting | The five view card counts and lines; the three drafts: titles, portals, types, agencies, values ($500K, $250K, $1.5M), due dates, stages, blockers and owners (Analyst A, B, C); "3 drafts · $2.25M"; "Ranks 1 and 2 have not been pursued" |
| Proposals, Results | The five tiles; all 12 submissions: titles, portals, types, agencies, submitted dates, values and results; the quarter chart (submitted 2, 3, 3, 4; won 2, 1, 0, 0) |
| Automation, Fit review | The eight view card counts and lines; the three calls in the queue with their summaries, fit scores and reasons; "Call 18 of 30"; the week's ratings (6, 9, 2) |

## Names that are real

- **Portal names and logos** (SAM.gov, AFWERX, DIU, SpaceWERX, NSTXL, SSC) are the portals the app scans. The logos
  are copies of `dashboard/public/logos/`. The call titles shown under them are invented. "DSIP" appears with the
  app's initials tile because the app has no logo for it.
- **Agencies and opportunity types** (Space Force, Army, SBIR, CSO, and so on) are real categories used as labels
  only. No row describes a real solicitation.
- **People:** none. "Analyst A", "Analyst B" and "Analyst C" are placeholders, as in the 28 Oct handoff.
