# First message for Claude Code

Paste this into a Claude Code session opened on `Velocity-Explorations/velocity-bd-team`, with this folder copied
to `docs/design/shaun-round/`.

---

You are building Shaun's round of dashboard updates in this repo: a new Home, a live ranked Top 10 under Calls, a
review stage on drafts, the outcome measures on Results, and a Fit review page under Automation. The designs are in
`docs/design/shaun-round/`. Follow the repo's own rules in AGENTS.md: each pull request gets its own Linear ticket,
its own branch and failing tests first; docs are updated alongside it; ledger changes go through the Coordinator.

Two things about these designs matter more than anything else:

1. **The data in them is invented.** Every count, title, date, fit score, dollar value, owner and result on the
   boards and screenshots is sample data. Read every value from the ledger. Never copy a sample value into code,
   defaults, fallbacks or test assertions. Where the ledger has no source for a value, do not invent one: say so and
   ask. `docs/design/shaun-round/SAMPLE_DATA.md` lists what is invented.
2. **The design rests on assumptions.** `docs/design/shaun-round/ASSUMPTIONS.md` lists 34, each with what the repo
   says today. Treat each as a proposal, not a decision. Build Default ones as written and name them in the pull
   request. Do not build any part that rests on a Blocking one until I have answered.

Read these first, in this order, and tell me what you understand before writing any code:

1. `docs/design/shaun-round/README.md`
2. `docs/design/shaun-round/SAMPLE_DATA.md`
3. `docs/design/shaun-round/ASSUMPTIONS.md`
4. `docs/design/shaun-round/docs/data-map.md`
5. `docs/design/shaun-round/docs/spec-updates.md`
6. `docs/design/shaun-round/docs/build-plan.md`

Then:

- **Ask me the blocking questions** in `docs/build-plan.md`, in one message, and wait for the answers. If anything in
  the code contradicts an assumption, tell me which one and what you found.
- **Start with PR 1:** merge `spec-updates.md` into `docs/design/dashboard-design-spec.md`, rewritten to match my
  answers. Keep H1 to H5 as IDs; `tests/test_design_brief.py` requires them.
- **Take the pull requests in order.** Stop after each one and tell me what changed, what the tests cover, which
  assumptions it relies on, and anything in the design you could not match and why.
- **Treat the design files as a reference for look and behaviour.** Serve `docs/design/shaun-round/design/` over HTTP
  to open them. Build with the app's own components and the tokens in `dashboard/app/theme.css`. Do not copy the HTML,
  the inline styles, the div tables or the template syntax.
- **Keep what the live views already show** unless a requirement removes it: the Drafting view's workspace step,
  Open workspace and Drive folder, and Results' win rate by portal stay.
- **House rules:** no en dash or em dash anywhere (write ranges with "to"); sentence-case labels; status always
  written as a word; nothing login-gated or sensitive in commits, fixtures, screenshots or logs.
