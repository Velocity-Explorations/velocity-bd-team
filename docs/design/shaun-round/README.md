# Handoff: Shaun's round of dashboard updates

2 Dec 2026, David. For Claude Code, building in `Velocity-Explorations/velocity-bd-team`. Designed against commit
`76f087f` (30 Nov 2026) on the live BD Team theme.

> **Built on 2 Dec 2026.** Every part of this round is live on the dashboard, built in these pull requests: #204 (the
> spec, PRO-889), #206 (the ledger's migration 023, PRO-891, from Coordinator issue #205), #207 (the browser suites'
> ports, PRO-892), #208 (the ranking module, PRO-893), #209 (Calls, Top 10, PRO-894), #210 (Drafting's review stage,
> PRO-895), #211 (Results' measures, PRO-896), #212 (Fit review, PRO-898) and #213 (Home, PRO-899); this note is
> PRO-900. David's answers, including those given during the build, and where the code differs from this package are
> in [ANSWERS.md](ANSWERS.md). The designs below stay as delivered, for reference.

> **Read these two files before anything else.**
>
> - [SAMPLE_DATA.md](SAMPLE_DATA.md): every number, name, date, score and dollar value in these designs is
>   invented. Read every value from the ledger. Never copy a sample value into code, defaults or tests.
> - [ASSUMPTIONS.md](ASSUMPTIONS.md): 34 assumptions the design made where the scope or the code did not settle
>   a point. Those marked Blocking need David's answer before their part is built.

## What this round changes

Shaun asked for a new landing page and a simpler ranked list. The scope, as recorded on the design canvas:

1. A new three-panel landing page replaces the Top 10 and voting screen.
2. The Top 10 view moves to a drill-down. Voting, fit buttons and per-model scores are removed from it. One weighted
   score is shown.
3. Each item gets an options menu: Provide feedback, Move to Responding.
4. Ranking covers every open item not yet responded to. Items drop off 7 days before close. Top N is a setting,
   10 by default.
5. Lifecycle: Qualified, then Responding (a stage), then Submitted (an outcome). Stage changes are manual for now;
   the field accepts automated updates later.
6. The rating workflow stays on its own page for scorers.

Later phases, not in this round: automatic blue and pink team review of the Top N before Monday; a Slack connector
(on hold). A separate task moves hosting off the personal domain.

## Where each piece goes

| Board | Section and view | Address | Screenshot |
| --- | --- | --- | --- |
| [Main.dc.html](design/Main.dc.html) | Home, option A: three cards | `/` | [01](screenshots/01-home-option-a.png) |
| [Overview.dc.html](design/Overview.dc.html) | Home, option B: link cards, then three cards | `/` | [02](screenshots/02-home-option-b.png) |
| [Pipeline.dc.html](design/Pipeline.dc.html) | Calls, Top 10, as a live ranking | `/review?view=top10` | [03](screenshots/03-calls-top-10.png), [07](screenshots/07-calls-row-menu-and-feedback.png) |
| [InProgress.dc.html](design/InProgress.dc.html) | Proposals, Drafting, with review stage and blocker | `/proposals?view=drafting` | [04](screenshots/04-proposals-drafting.png), [08](screenshots/08-drafting-after-actions.png) |
| [Outcomes.dc.html](design/Outcomes.dc.html) | Proposals, Results, with the measures | `/proposals/results` | [05](screenshots/05-proposals-results.png) |
| [Review.dc.html](design/Review.dc.html) | Automation, Fit review (new view) | new | [06](screenshots/06-automation-fit-review.png) |

Shaun's words map to the app's words: Responding is the Drafting view; Move to Responding is Pursue; opportunities
are calls; the weighted score is the fit score.

## What is in this folder

| Path | What it is |
| --- | --- |
| [SAMPLE_DATA.md](SAMPLE_DATA.md) | The sample data warning, and what is invented on each board |
| [ASSUMPTIONS.md](ASSUMPTIONS.md) | Every assumption, what the repo says, and what to do until it is confirmed |
| [CLAUDE_CODE_PROMPT.md](CLAUDE_CODE_PROMPT.md) | A ready first message for a Claude Code session |
| [docs/data-map.md](docs/data-map.md) | Each value on each board: its ledger source, or that none exists yet |
| [docs/spec-updates.md](docs/spec-updates.md) | Rows to merge into `docs/design/dashboard-design-spec.md` |
| [docs/build-plan.md](docs/build-plan.md) | The blocking questions, then nine pull requests in order |
| `design/` | The six boards, `bd-team.css`, the runtime `support.js`, the app's fonts and logos |
| `screenshots/` | Each board at 1440 px, plus the row menu and the Drafting actions |

## Fidelity

- **Theme: exact.** `design/bd-team.css` copies the tokens in `dashboard/app/theme.css` and the rules in
  `dashboard/app/globals.css` unchanged. The boards use the app's own class names (`vt-card`, `content-card`,
  `badge`, `tag`, `logo-tile`, `top-tab`, `segmented`, `tiles`, `notice`), so build with the existing components.
- **New pieces:** the section "Mockup additions" at the end of `bd-team.css`. Its classes are listed in
  [docs/build-plan.md](docs/build-plan.md).
- **Layout and copy: high fidelity**, drawn at 1440 px. Labels follow the house rules: sentence case, status always
  a written word, no en or em dash.
- **Data: none.** See [SAMPLE_DATA.md](SAMPLE_DATA.md).

## Opening the boards

The boards are Design Components and need `support.js` beside them, as in the 28 Oct handoff. Serve the `design/`
folder over HTTP, for example `cd design` then `python -m http.server 8000`, and open
`http://localhost:8000/Main.dc.html`. `support.js` loads React and Babel from unpkg.com, so the browser needs
network access. The boards are interactive: tabs, Show top, the row menu, the feedback box, the stage buttons, the
result filter and the rating buttons all work on sample data.

The living version is the design canvas "Shaun's Dashboard Updates" on claude.ai, which David can open. This folder
is a snapshot of it on 2 Dec 2026.

## Repo rules that apply

- The repo is public (AGENTS.md rule 9). The sample data is invented and safe to commit; keep it that way.
- Ledger changes go through the Coordinator (AGENTS.md, Working alongside other agents, rule 3). Assumptions A15,
  A17, A22 and A28 each need one.
- The dashboard reads and writes ledger rows only.
