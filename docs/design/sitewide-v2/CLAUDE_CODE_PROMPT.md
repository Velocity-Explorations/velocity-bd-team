You are implementing the second dashboard redesign in velocity-bd-team: Home, Calls, Proposals and Automation.

1. Unzip `C:\Users\dpwoo\Downloads\sitewide-v2-handover.zip` into `docs/design/` in the repo (it creates `sitewide-v2/`). Pull main first.
   The package was written against commit 17bb727; note anything that has changed since.
2. Read, in order: `docs/design/sitewide-v2/README.md`, `ASSUMPTIONS.md`, `CODE_MAP.md`, then AGENTS.md and
   `docs/design/workspace-v2/README.md`. The `design/` folder holds the mockup sources for reference only; the README is
   the contract.
3. The most important rule: the mockups are representative samples. Keep every existing row, column, filter, sort,
   action, guard, empty state and link unless the README removes or moves it by name. If you are unsure whether
   something is removed, keep it and list it in your plan.
4. Reuse what workspace v2 added (`stateWord`, `stateTone`, `.ws-working-fill`, the diamonds, `.ws-heading`, `Toast`)
   instead of building new versions.
5. Before writing code, reply with a plan: the seven tickets from the README's build order, each with the README IDs
   it covers, the files it touches, the tests you will add or change first, and any conflict between the README and
   the code. List the open questions in ASSUMPTIONS section B that block a ticket. Then wait for my go-ahead.
6. After approval, work one ticket at a time: Linear ticket, branch, tests first, implementation, `pytest`,
   `npm test`, `npm run build`, and `WORKSPACE_TESTS=1` browser suites, then a pull request. No en or em dashes in
   code, copy or docs. The dashboard never calls Drive or Slack directly.
7. In the Calls pull request, state that the Top 10 closing-day rule replaces Shaun's 7-day rule (ASSUMPTIONS A1).
8. In the last pull request, update docs/DASHBOARD.md and the design spec, and tick the README acceptance checklist.
