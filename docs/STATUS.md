# Status

Kept by the Coordinator. Read before starting work; update in your PR if your change affects it.

## Live

- Ledger (Phase 0), migration 001_initial applied to the hosted Supabase Postgres on
  2026-10-16, 002_change_requests on 2026-10-17, 003_judgments and 004_decisions on
  2026-10-20. Tables: calls, change_requests, decisions, judgments, proposals, runs,
  schema_migrations. Connect through the Session pooler URL (the
  direct URL is IPv6-only and unreachable from David's network). Each thread keeps one
  connection open across its transactions (`ledger/db.py`): reconnecting cost about 585 ms a
  query against 183 ms reused, and ran two portals' fetches past their limit in the first full
  scan on 24 Oct (PRO-550).

## In progress

- Phase 7 (pipeline): `python run.py` runs every registered portal (fetch under a hard timeout,
  filter, review, digest) and writes data/logs/run_*.log. Scheduled weekly (Sunday 22:00 since 2026-10-20) via
  scripts/install-schedule.ps1 as of 2026-10-16. Failure alerts go to Slack once SLACK_CHANNEL_ID
  is set; until then they are log warnings.
- Phase 8 (Slack delivery and feedback): cards and a summary per run; thread replies polled into
  notes and cards edited to show decisions (`run.py --feedback-only`, daily task). Live on
  2026-10-16. Since 2026-10-17 reactions are not read: decisions are made on the dashboard.
  Since 2026-11-04 a run posts only its summary, no card per call (David).
- Linear's Pursuits project (4 Nov 2026): at 08:07 and 13:07 `run.py --linear-sync` opens an issue in the
  Operations team's Pursuits project for each call marked Pursue and moves it as the call moves. Live on
  5 Nov: BD_LINEAR_API_KEY in .env, migration 012 applied, the task installed; the first sync found no
  open pursued call.
- Fit score (PRO-487, 6 Nov 2026): the judges name each call's main work, and `review/fit.py` scores calls 0 to 100
  from the team's ratings (the Call Fit Ratings page, loaded into the ledger). The judges' profile was rewritten from
  the Company Reference and the Register at David's request. Waits on migration 013 on the live ledger.
- Phase 9 (dashboard): Next.js 16.4 app in dashboard/, run locally with `npm run dev`. The only
  place decisions are made: review queue buttons, plus a change control on all calls. Several
  people can decide (DASHBOARD_USERS lists David and Shaun since 2026-10-20); each person's
  decisions are kept and a judges page scores Claude and Grok against them. While the judges
  are trained, everyone decides every call: each person's queue holds the calls they have not
  decided (DASHBOARD_QUEUE=each, the default). A Monday brief page (2026-10-21) shows the week
  the Monday summary posted, with a Top 10 across portals. Runs and proposals pages too. Since
  2026-10-29 the team reaches it from anywhere: the scan PC runs the container image
  (dashboard/Dockerfile) with a Cloudflare Tunnel beside it (dashboard/compose.yml, README, On the
  scan PC), and Google sign-in admits any Velocity account. The PC must stay on and awake. GKE
  (PRO-477) replaces this once Alec has it set up.

- Phase 2 (Vulcan SOF login): working as of 2026-10-16. Username, password, then the emailed
  code read over Gmail IMAP (VELOCITY_GMAIL_APP_USERNAME + VELOCITY_GMAIL_APP_PASSWORD; gog CLI
  is used instead when installed). Calls listing reachable, 120 call links seen.
- Phase 3 (session persistence): cookies saved to data/vulcan_sof/cookies.json after each successful
  login and restored first on the next run; verified 2026-10-16.
- Portal assistant, step 1 (2026-10-17): read tools in assistant/ (explain, brief, deadlines,
  scraper health, weekly summary, portal profile, settings preview, tuning report), daily
  deadline reminders, the Monday summary and the scraper watch. No model connected yet.
- Portal assistant, step 2 (2026-10-17): approvals. Propose tools (keyword change, re-review,
  scan now, start a draft, fault report) record requests in change_requests (migration 002);
  the dashboard's Requests page approves or rejects them; `run.py --apply-requests` carries
  them out twice a day, at 12:07 and 17:07. Drafts wait for the Writer; fault reports wait for a GitHub
  remote. The reminder and summary jobs moved from `python -m assistant` to run.py.
- GitHub (2026-10-18): the repo is at Velocity-Explorations/velocity-bd-team, public since
  2026-10-19 (a scan of every commit found no credentials first), with main
  pushed. Approved fault reports now file there as issues.
- GitHub token (2026-10-19): fault reports file with the pipeline's own token
  (`BD_GITHUB_TOKEN`), a classic token with the repo scope that expires 2027-01-17, and with
  the gh login when `.env` has none. A token limited to this repo's issues would need
  fine-grained tokens enabled for Velocity-Explorations. Renewal steps are in
  docs/RUNBOOK.md, "GitHub token".
- Drafts (2026-10-21): drafting phase 7.6 leaves each draft's opening paragraph, and its abstract's
  first three sentences, for a person to write: a [PERSON WRITES: ...] placeholder with points to
  land under it, and a checklist item (PRO-494).
  Phase 7.7 then runs the AI slop detection skill's scanner and ends with a verdict, such as
  "Not ready: 1 PERSON WRITES, 34 NEEDS INPUT; band clean (provisional)"; `python -m drafting.cli check
  --draft <file>` reruns it after edits (PRO-510). The scanner must be installed wherever drafts run
  (AI_SLOP_SCAN); its bands stay provisional until calibrated on past Velocity proposals.
- Proposal Library (2026-10-21): the "00 Proposal Register" sheet and "00 README" are in the BD Proposal
  Library Drive folder, with one row per folder in 02 Submissions. `library/register.py` checks the rows and
  syncs them into `proposals`; Claude runs it on request through David's Google connectors, as no
  scheduled job can read the sheet until gog or a service account exists (PRO-475). Since 2026-10-30 it
  takes the Register's newer values too: eleven more portals (dsip to tacfi), the exercise and
  commercial types, the not_submitted outcome (migration 011 widens the ledger's check), the prime
  (Hoverslam) role and undated `nodate_` ids.
- Plans (2026-10-18): the Writer Plan, the Draft-Ready Upgrade and the Proposal Library plan were revised
  so the dashboard decides. Drafts are requested with the dashboard's Draft button, an approved
  draft request from the assistant, or the CLI. Offline copies are in docs/plans/.
- Shared portal helpers (2026-10-17): browser, saved sessions, emailed sign-in codes and the
  keyword filter live in portals/shared/ for every adapter; Vulcan SOF keeps only its own
  login, scraping and keywords.yaml.
- Phase 4 (Vulcan SOF scrape): `python -m portals.vulcan_sof.run_scrape` writes every listed call
  (60 on 2026-10-16, 18 open and 42 closed; closed flagged in extra.vulcan_closed) in about 170 s
  with 100% field fill. Descriptions are stored at up to 1,500 characters (widened from 400 on 2026-10-16).
- Phase 5 (keyword filter): `python -m portals.vulcan_sof.run_filter` (add `--all` after editing
  portals/vulcan_sof/keywords.yaml). On 2026-10-16: 60 rows, 58 kept (6 tight, 52 broad), 2 rejected.
  The `ai` substring keeps most rows in broad; the LLM review is the real gate.
- Phase 6 (LLM review): `python -m review.run_review` reviews kept, unreviewed rows of the latest run
  with claude-haiku-5-5. On 2026-10-16: 58 rows, yes 17, maybe 33, no 8, 206 s. Model failure yields
  "maybe" with a "Review error" reason, never "no".
- DSIP (2026-11-16): portals/dsip/ makes each Defense Department SBIR and STTR topic a call of its own
  (id `dsip-<topic number>`, portal DSIP), reviewed by both judges (David). DSIP's robots.txt forbids automated
  access, so the topics come from SBIR.gov's copy (its open Department of War topics: 82 on 16 Nov, about 90
  requests a second apart, 167 s) and from DSIP topic DOCX files a person drops in data/dsip/inbox. After each
  scan a watch alerts on any open AFWERX or SpaceWERX cycle with no topics: on 16 Nov SBIR.gov had all 79 topics
  of Release 2 and none of the 23 of Release 1 (27.BZ, 27.BX and 27.TZ). Keywords keep every topic; the
  blocklist is empty. Runs with the Sunday scan. Notes: portals/dsip/NOTES.md.
- APFIT (2026-10-24): portals/apfit/ reads the cycle-status posts on the APFIT page, one request
  a run: one call per cycle with its status, and how a company takes part (through a government
  sponsor). A cycle in final selection, evaluation or awarded is closed; both on 24 Oct were, so
  nothing was stored. Runs with the Sunday scan (PRO-547).
- Space Florida (2026-10-24): portals/space_florida/ reads the active RFPs on Space Florida's
  solicitations page, one request a run: title, documents, notes, published and due dates. An RFP
  past its due date or with a notice of intent to award counts as closed; the one listed on 24
  Oct was both, so nothing was stored. Runs with the Sunday scan (PRO-546).
- NASA Forecast (2026-10-24): portals/nasa_forecast/ reads NASA's acquisition forecast
  spreadsheet with the standard library: one download a run, each planned buy one call of type
  Forecast with no deadline, its expected solicitation and award quarters in the description.
  Kept on Velocity's five NAICS codes or its topics. Runs with the Sunday scan (PRO-545).
- DOE SBIR (2026-10-24): portals/doe_sbir/ reads DOE's SBIR and STTR solicitations from its
  Application Hub's public WordPress API (sbir-sttr.connectwerx.org), since the programs moved to
  DOE's Office of Technology Commercialization and the Office of Science page Yukon read is
  closed. One request a run. Both listings were closed on 24 Oct, so nothing is stored until the
  next opens. Every listing reaches the judges. Runs with the Sunday scan (PRO-543).
- SpaceWERX (2026-10-23): portals/spacewerx/ reads the Space Force's listings on SpaceWERX's Get
  Funded page, which uses AFWERX's template: SBIR and STTR cycles, and STRATFI and TACFI notices
  for Phase II holders (one, a TACFI notice open on a continuous basis, on 23 Oct). One request a
  run; both adapters share portals/shared/funding_list.py. Kept on "sbir", "sttr", "stratfi" or
  "tacfi". Runs with the Sunday scan (PRO-538).
- AFWERX (2026-10-23): portals/afwerx/ reads the SBIR and STTR cycles on AFWERX's Get Funded page
  (those with Air Force or Space Force topics): one request a run. Each cycle is one call with its
  pre-release, open and close dates. The topics are on DSIP, whose robots.txt forbids automated
  access, so the call links DSIP's topic search for a person to read them. Kept on "sbir" or
  "sttr". Runs with the Sunday scan (PRO-536).
- DIU (2026-10-23): portals/diu/ reads DIU's open CSOs, prize challenges and CLASS ACT bridge
  solicitations from the state its open-solicitations page embeds, without running the page's
  code: one request a run. Each call has the solicitation text and eligibility, and the close
  time in Eastern time. Runs with the Sunday scan (PRO-534).
- NSTXL (2026-10-22): portals/nstxl/ reads the S2MARTS, SpEC, JDEC and Microelectronics Commons
  opportunities from NSTXL's public WordPress API, with stable ids: Current and Coming Soon items,
  less those awarded, canceled or stale. Member-only pages (mostly SpEC) are stored with their
  title and a note; reading them needs a member sign-in (PRO-531). Deadlines are read from the
  page text. Runs with the Sunday scan (PRO-530).
- SAM.gov (2026-10-22): portals/sam_gov/ reads the public Opportunities API with one key
  (BD_SAM_API_KEY): open notices under five NAICS codes, solicitation and notice types Velocity
  pursues, full and open, small business and WOSB set-asides. A run spends at most 900 requests
  and reads new notices' descriptions soonest deadline first; the rest wait for the next run.
  Requests go over IPv4 (SAM.gov's IPv6 address hangs from the scan PC). A notice Front Door
  reposts is stored once, by whichever adapter sees it first. Built, not yet run for real
  (PRO-525). It also searches IARPA's office whatever the NAICS code, because iarpa.gov refuses
  automated clients (PRO-537), and notice titles naming TRMC, which runs JMETC and posts some
  notices with no NAICS code (PRO-548).
- SSC Front Door (2026-10-21): portals/ssc_front_door/ reads the site's public Events list over
  plain HTTP, with no login and no browser, and stores listings that have not ended. Most are events
  (conferences, industry days, webinars); both judges rate those on their topic. It runs with the
  Sunday scan; `python run.py --portal ssc_front_door --dry-run` tests it.
- Second judge (2026-10-20): Grok (grok-4.7) judges every call the Claude review rates, with the
  same prompt, when BD_XAI_API_KEY is set. Both verdicts go to the judgments table (migration 003)
  and show on the dashboard with how often they agree; Claude's verdict still decides what is
  posted. `python run.py --backfill-judgments` fills the history once.
- Tags (2026-10-24): every call carries tags from the list in review/tags.yaml, in four groups: one
  type, and any work, customer and access tags (call_tags, migration 006). Rules set what a call's
  data makes certain, such as SOCOM on Vulcan calls; Claude and Grok tag the rest in the review
  answer they already give. `python run.py --backfill-tags` tags stored calls (PRO-556). The
  dashboard shows them under each title, type first, with a Tag filter (tag_list, migration 007,
  PRO-557).
- Dashboard redesign brief (2026-10-25): docs/design/ holds the design spec, a static snapshot
  of the dashboard on public-portal data, the Velocity Theme design system and the build prompts,
  so Claude Design on the Velocity account can read them from GitHub (PRO-559). The redesign
  itself waits on that design. On 2026-10-26 the brief moved from seven pages to four sections:
  Home (new), Calls, Proposals and Automation, with an account menu and Profile settings.
- Dashboard redesign build (from 2026-10-28): Claude Design's handoff is in docs/design/handoff/,
  its spec updates are merged into the spec, and docs/design/redesign-plan.md sets the build in
  phases 0 to 11, with Google sign-in last (PRO-565, PRO-566).
  - Phase 1 (PRO-568): migration 008 adds the proposal workspace's tables (pursuits, pursuit_steps,
    step_changes, pursuit_events, checklist_items, drive_items, slop_scans, profiles, worker_jobs,
    workers) and `ledger/queries.py` the pursuit lifecycle. `ledger/schema.sql` had stopped at 002;
    it now matches every migration, and a test keeps it so.
  - Phase 2a (PRO-569): every page wears the dark BD Team theme from the handoff (tokens, fonts,
    Lucide icons, buttons, badges, tags, menus, notices, tooltips, tables, fields), with no change
    in what the pages do.
  - Phases 2b and 3a (PRO-570): the top bar has four sections (Home, Calls, Proposals, Automation)
    with count chips, and the account menu replaces the Deciding as picker. Home is at `/` (five
    link cards, the Top 10, the status line). The queue moved to `/review`, with a Due soon view.
    Each section opens on view cards in place of a title. Calls' other views, Automation's
    Decided requests and Scan problems, and Profile settings come with phases 3b and 3c.
  - Phase 3b, part 1 (PRO-571): Calls has all seven views. The tables have the handoff's columns:
    logos, the dotted details line, Votes, Description, and days left. Below 1280px the AI reason
    folds under the call. The Decide menu, the reasons and notes panels, the header menus' search
    and Hide column, and the Top 10 focus from Home follow in part 2.
  - Phase 3b, part 2 (PRO-572): the Decide menu with your status (needs your decision, or You:),
    the reasons and notes panels behind 20px note buttons, header menus with sorts in words,
    keyword search and Hide column, and the Top 10 focus from Home. All calls' Notes column is
    gone; notes open from the Votes cell.
  - Phase 3c, part 1 (PRO-573): Automation has its five views (Decided requests and Scan problems
    added, Scans with a Portals filter and a sortable Started column), and the past weekly briefs
    page has a breadcrumb home, the Top 10 table as on Home, and boards that link their portal's calls.
  - Phase 3c, part 2 (PRO-574): Profile settings at /profile, kept in the profiles table: display name
    and initials, where the dashboard opens, Calls' default filters, and time zone.
  - Phase 4a (PRO-575): Proposals opens on five views (Closing in 14 days, To draft, Drafting,
    Submitted and waiting, Results).
  - Phase 4b (PRO-576): Start the draft opens from To draft, a pursued call's Decide cell, and Pursue
    and start the draft, and writes the pursuit with Discovery queued. Until the worker has run
    (phase 5) it says Drafting is not set up yet and holds Start back. Calls with a draft carry a
    badge with a menu on every table, and Open workspace replaces Start the draft in the Decide cell.
  - Since 2026-12-09 the Writer drafts with Claude Opus 5.5 at max effort (David's call, PRO-953;
    WRITER_EFFORT names another level), with the whole 128,000-token output limit at max, told to it as its task
    budget so it leaves room to answer, and server-side fallbacks;
    the Start the draft suggestion asks at high effort, since someone waits for it.
  - From 2026-10-29 to 2026-12-09 the Writer drafted with Claude Sonnet 5.5. It can draft with Grok 4.7 on Velocity's xAI key
    (WRITER_MODEL=grok-4.7 in `.env`), but after the 29 Oct trial on a won call David kept Claude, whose
    draft was the better start. The workspace calls it the Writer either way.
  - Since 2026-10-29 every Claude call in the Writer has 32,000 tokens of room to think on top of its
    answer's budget. Sonnet 5.5 thinks at high effort and the thinking counts against max_tokens: in
    the trial each reviewer stopped before its changes, so Reviews recorded none and Draft v3 matched
    v2, and the go or no-go brief and the submission checklist were cut short. A reviewer whose answer
    has no readable list of changes now shows as failed, not as no changes.
  - Since 2026-10-30 the Writer reads Velocity's facts from 01 Company Reference on Drive for every step, as the
    only source for company claims; the repo keeps only the files' ids. Former employees, Hoverslam's facts
    outside a Hoverslam bid, SENSITIVE items and unsettled questions are handled in code, a missing fact is
    [NEEDS FACT: ...], and the First draft, Compliance check and Final checks each save Facts used notes
    (docs/RUNBOOK.md, Company facts). Since 2026-11-01 the facts go first in every call and Claude's prompt
    cache serves them after the first, at about a twentieth of the input price.
  - Since 2026-11-02 drafts are held to the call's page limit at 350 words a page, the rate Velocity's submitted
    volumes run: the First draft, the Compliance check and the reviewers write to that budget, Final checks cuts a
    draft that runs over and reports the page fit, and the Submit gate checks the fit again on the filled version
    (docs/RUNBOOK.md, Page budget).
  - Since 2026-11-04 Final checks puts what its compliance re-check can fix in place (a keyword, a reference the
    solicitation names, a glossary entry) into the final version, unless the corrected version would drop a
    placeholder or a heading, lose text or run over the page budget; the rest stays in its report.
  - Since 2026-11-01 the Outline and the First draft read the three nearest past bids that have files in the
    Proposal Library: their submitted volumes and any outcome files. They use them for language and lessons
    only, never for facts (docs/RUNBOOK.md, Past bids in drafts).
  - Since 2026-10-30 every step reads the whole draft. The compliance check, the review passes, the
    formatting pass and the re-check read only its first 50,000 characters before (the checklist 30,000,
    the reviewers 60,000), so a longer draft lost its end, as Grok's 62,000-character trial draft did. A
    step that writes the whole draft out again has output room for all of it.
  - Phase 5a (PRO-577): the Writer's worker, `python -m drafting.worker`, runs the workspace's steps
    on this PC with its own lock and a heartbeat in `workers`, which switches on Start the draft. It
    records each step's cost against the pursuit's $200 cap, approves steps itself with key gates
    only, reruns a step with the owner's note, stops when the pursuit is closed, and fails a step a
    stopped worker left. It runs the Qualify steps (Discovery to the Go or no-go brief) from the
    opportunity-assessment skill. Files stay in data/drafting until Drive. Not started yet: it
    starts once `scripts/install-schedule.ps1` is run again (RUNBOOK).
  - Phase 5b (PRO-578): the worker runs every step after Go too: Outline, First draft and
    Compliance check from the reference pipeline's prompts with the proposal-drafting skill, Reviews
    as the reference's four review passes until phase 8 brings changes to decide one by one, Final
    checks (readiness checklist, formatting, the opening held for a person, the AI slop check), and
    the Submit gate's checks and submission packet. Every file and card it saves has its dashes
    replaced.
  - Phase 6a (PRO-579): every workspace document gets a Word file beside its Markdown, in the format
    the call sets (font, size, margins, spacing), placeholders highlighted yellow. Drive (6b) waits
    for the Google service account (RUNBOOK, Google Drive and Sheets).
  - Phase 7a (PRO-580): the proposal workspace at /proposals/{call id}: the header with People,
    Checklist and Show history, the stage strip, the step list and the step card, with Approve and
    continue, Ask for changes, Add material, Stop here no-go, the gate's Go, Go with conditions and
    No-go, Retry, Raise the cap and checklist ticks, each guarded and owner-only where the spec says.
    Its browser tests run on a throwaway Postgres (RUNBOOK, Dashboard).
  - Phase 7b (PRO-581): each step's own screen: Discovery's tasks, the summary's key facts,
    Alignment's tagged points with the direction choice, Requirements' rows with the checklist, the
    gate's decision brief with Claude's conditions filled in, and the Outline's direction, past work
    and sections, locked once it is approved. The owner changes who works with them from People.
  - Phase 8a (the worker side of Reviews and the AI slop check): every new draft (v1, v2, final) is
    fixed where the worker can (dashes, tracking parameters) and scanned, and the scan is kept in
    `slop_scans`. Reviews runs three reviewers (two evaluators who rate each criterion in words,
    then Velocity's leadership) who propose changes, one per `step_changes` row. Final checks puts
    the accepted and edited changes into Draft v3. With key gates only the worker accepts the
    changes itself. Check again jobs run when no step is waiting.
  - Phase 8b (Reviews and the AI slop check on the dashboard): Reviews lists the slop check, the
    three reviewers with the evaluators' ratings, and each change with Accept, Reject, Edit, Undo
    and Accept all; Approve waits until every change is decided. The result page shows the verdict,
    open placeholders, paragraphs to revise first, findings by family with their fixes, proposal
    faults apart, the scanned text at a line, and Check again. Under 150 words a draft has no band
    and only its placeholders decide Ready.
  - Phase 9a (the worker side of Final checks): the seven checks of PW13 in words (formatting, the
    compliance re-check as a report only, the placeholder sweep, the AI slop check's final pass with
    the dash check, the package check until Drive, the checklist, the final version saved), each open
    placeholder with its line and section, and one checklist item per kind still open. Alignment
    reads the notes for next time from recorded results. A result maps to the Register's outcome,
    cancelled by the agency as no_award, ready for the Register write with Drive.
  - Phase 9b (Final checks, the Submit gate and results on the dashboard): Final checks shows the
    seven checks, what is still open with links to its lines, and the checklist, and is approved only
    once the newest scan of the final version says Ready. The Submit gate shows the files, the portal
    with Open the call page, the checks and the portal's steps, and Mark submitted records the
    submission and the call's decision (C8 guarded). Submitted and waiting puts overdue results first,
    with No news yet and Record result; overdue results count in the top bar and on the cards. The
    Register write and the folder moves on submit wait for Drive.
  - Phase 9c (an executive summary for each call, added at David's request on 28 Oct): the review
    asks Claude for a SUMMARY line, kept in `calls.ai_summary` (migration 009), and the Description
    column shows it with the portal's words on hover, as Home's Top 10 does since 29 Oct. Each scan
    also summarizes the calls its review skips (the keyword filter's rejects), and
    `run.py --backfill-summaries` fills any call without one: all 187 have one as of 29 Oct.
  - Phase 10 (the workspace's notices in Slack, PW18): every 5 minutes, a card for a pursued call
    without one and each step newly ready for its owner, in the call's thread; at 08:00, steps behind
    their target and a digest per owner. Built with posting off, as David chose on 28 Oct: nothing
    posts until `WORKSPACE_SLACK=on` is in `.env`, and the two tasks need `install-schedule.ps1`
    rerun once.
  - Phase 6b, part 1 (the worker's Drive): the service account is set up (29 Oct) and reads and writes
    the BD Proposal Library on its shared drive. The worker makes each pursuit's folder with its four
    parts, puts each step's Word files in `02_working/` with their links on the cards, refreshes the
    library's index (`drive_items`) every quarter of an hour and on a Drive refresh job, and moves no-go folders
    to `02 Submissions/_no-go/`; `python -m drafting.worker --drive-check` reads only.
  - Phase 6b, part 2 (Builds on from Drive): Start the draft offers past work from the library's
    index, past submissions and company reference files; the Outline adds from it too, and Refresh
    the list queues a re-index.
  - Phase 6b, part 3 (filing): once marked submitted at the gate, the worker renames the proposal's
    folder to the day it went in, puts the final version in `01_submitted/`, and adds its Register
    row; a recorded result goes to `03_outcome/` and onto the row (cancelled as no_award).
  - Phase 11 (Google sign-in inside the dashboard, Auth.js): `/login`, Google sign-in for any verified
    velocityexplorations.com account (opened to the whole company on 29 Oct; each sign-in recorded in
    the people table, migration 010), 12-hour sessions, Log out; signed out, every
    page goes to `/login`; the session alone names the viewer, so owner-only actions are enforced. It is
    switched on by AUTH_GOOGLE_ID, AUTH_GOOGLE_SECRET and AUTH_SECRET in `dashboard/.env.local`
    (docs/RUNBOOK.md, Google sign-in); until David makes the OAuth client, the name picker stays. With
    this, every phase of the redesign plan is built; hosting (PRO-477) gives sign-in its HTTPS address.
- Shaun's round (2 Dec 2026, PRO-889 and PRO-891 to PRO-900; the package and David's answers are in
  docs/design/shaun-round/). Live: Home is three cards (Qualified pipeline, Drafting, Submitted and results) and
  records nothing; Calls, Top 10 is the live ranking by fit score, with Proposals, RFIs, Events and All tabs, Show top
  and a row menu (Give feedback on this rank, Pursue, Open on the portal), while /brief keeps the Monday list;
  Drafting shows each draft's review stage (the seven gates of Shaun's color team white paper) and next blocker, which
  its owner sets, and Stop; Results counts each submission once, with the period's win rate, submission rate, started
  not finished, waiting and won, a result filter and submitted and won by calendar quarter, and no dollar figure;
  Automation still opens on Fit ratings, and its first card is Fit review, where anyone signed in rates the week's new
  calls. Migration 023 (review stage, blocker, call_feedback) is applied. Follow-ups: the color team agents, planned
  gate by gate in docs/plans/color-team.md (PRO-890; building them waits on David's go-ahead), and the Register's
  missing submitted dates (PRO-897). Open with Shaun: the call types in each tab (RK2, David's interim mapping). Show
  top's default of 10 is the team's (A13), and Pursue records the decision only (A14), as David answered on 2 Dec.
- Workspace layout v2 (8 Dec 2026, PRO-930 to PRO-936; the package is docs/design/workspace-v2/, its README the
  contract, WV1 to WV21). Built in six pull requests plus the A1 role change, which David approved. Live so far: the
  page takes up to 2,200 px with the step list as a sticky 480 px card beside the step card, stacking below 1,100 px;
  the header's facts read portal and format, deadline, owner, who works with them and the Drive folder's path; the
  approval mode is in People, the spend is off the header, and a success notice is a toast (PRO-930). The step list
  holds progress: the stage track with each stage's bar and its gates as diamonds, a group per stage with its steps and
  gate rows in words, and the submission checklist; the stage strip and the row decisions are gone (PRO-931). The card
  opens with a sticky header: the step's name and status tag, the owner's decisions with the no-gos in Add material or
  stop, the line by state, the forms the decisions open, and an action's error (PRO-932). The live band is gone: a queued
  or running step's place, phase and share show in its row, the stage track, the card's header and, while it runs,
  What Claude is doing, from PRO-927's one poll, unchanged (PRO-933). Each color team gate's review also names the rules
  it checked against and its checks, each with pass and evidence (PRO-934, the role texts David approved on 8 Dec; the
  worker reads them once restarted). A step that ran a gate shows its review as one row near the top of its card,
  open when it found problems, with its findings, its rules and checks, and its saved review (PRO-935). Every step
  screen follows the layout's colors (green only to move forward, no blue for working) and sentence-case headings, and
  the guide's workspace section describes the page with four screenshots (PRO-936). Layout v2 is built.
- Draft modes (10 Dec 2026, PRO-969, David): each draft runs in Manual, Semi-Auto or Auto, chosen at Start the draft and
  switched by its owner at any step from the workspace's Progress panel. Manual stops after every step; Semi-Auto after
  each color team review, at Go or no-go and once the submission packet is ready; Auto once the packet is ready, or sooner when the work says not to bid. Nothing here submits (PRO-977). It
  replaces every step and key gates only (PW5), which older drafts read as Manual and Semi-Auto. The worker approves
  where the mode does not stop, carrying the Writer's angle and the brief's conditions, and retries once by itself a step
  a restart cut off. Migration 025 adds pursuits.mode.
- Color team rounds (10 Dec 2026, PRO-970, PRO-973, David): each color team says which of its findings the text can fix and
  which wait for a person. In Auto the first kind goes back to the Writer, at Alignment, the Outline and Reviews, up to
  three rounds while each leaves less than the one before; the second kind goes on the submission checklist with who and
  by when. At Reviews a round makes the next draft (Draft v2.1), which the two evaluators and the Gold team read again; in
  Manual and Semi-Auto, Ask for changes does one. Claims the facts check finds no fact for count as findings, and a
  reviewer may not suggest text that says something was done when no source says so.
- Send back (10 Dec 2026, PRO-976, David): the owner sends a draft back to any step it has passed, with a note, and it runs
  forward again from its newest text, with everything people added since. The final version is kept as the next numbered
  draft. Sent back to Reviews, the round also takes up what the White glove would fix and the last facts check found.
- Color Team Review (10 Dec 2026, PRO-975, David): one report of what each color team checked, found at each look and
  changed, what is still open and with whom, and each team's final analysis, put together after every color team review
  from what they saved. It opens from the step list at any step and from the submission packet, with its Word file in the
  draft's Drive folder.
- What the Blue team cuts stays cut (10 Dec 2026, PRO-965, David): the themes it cuts are named in the direction offered at
  Alignment, again at the Outline, and in the alignment document every later step reads. Its checks read before and after the
  cuts and fail only when a theme it kept does, so a review that cut three themes no longer shows three fails.
- Edits in Word reach the draft (10 Dec 2026, PRO-983, David): what people change in the newest draft's Word file on Drive
  is read before every step, at Check again, and by itself a few minutes after they stop, and goes into the draft piece by
  piece. The workspace lists each change with who saved it. A file someone has saved is never written over, the later steps
  are told to keep people's words, and the Word file as they left it is the one filed when the proposal goes in.
- The AI slop check rewrites what it marks (10 Dec 2026, PRO-954, David): after a new draft's scan, the paragraphs, list
  items and table rows with a finding a rewrite can fix go to the Writer in one call, under the skill's own revision rules,
  and the draft is scanned again. New text is used only when it keeps every figure, link, name and placeholder, adds none
  the draft does not have, and scans better. The result page shows each passage's old and new text and why, with the verdict
  before and now. Open placeholders, which are most of what the scan marks, still wait for a person.
- The facts check reads the notes (10 Dec 2026, PRO-980): a claim that says no more than the owner's direction or a note is
  listed as resting on what the team told the Writer, not as a claim with no fact, so it starts no round of fixes.
- The page count knows every volume (10 Dec 2026, PRO-972): a section outside the limit stays outside under the number the
  formatting pass gives its heading, and a volume the outline never listed takes no room in the one the limit covers.
- The call's files (10 Dec 2026, PRO-959, David): every step of a draft reads the files in its 00_solicitation folder on
  Drive, whole, scanned PDFs included: Claude copies a scan into text once and saves the copy beside it. The workspace lists
  each file with how it was read, or why not (docs/RUNBOOK.md, The call's files in drafts).
- Add a call (11 Dec 2026, PRO-985, David): a form on the Calls pages for a call no scan reads, Vulcan SOF's among them.
  Claude and Grok rate it within a few minutes, through Ask Grok's assistant, and no keyword change drops it.
- Whole texts (11 Dec 2026, PRO-961, David): every scanner keeps a call's whole text, the judges read its first 20,000
  characters in place of 1,500, the Writer reads all of it, and the reasons panel opens it. The keyword filter looks for
  its keywords in the whole text and for the blocklist in the opening. A draft fetches DOE SBIR's files too.
- Empty scans (11 Dec 2026, PRO-984, David): a scan that reads no calls from a portal whose last good scan read some is
  recorded as failed, alerted in Slack and shown on Health. Vulcan SOF's had read none for three weeks as completed.
- More portals' files (11 Dec 2026, PRO-960, David): a draft fetches the files an NSTXL post links, and lists for its owner
  the ones no robot may have, each with where it is: DSIP's three for a topic or an AFWERX or SpaceWERX cycle, Vulcan SOF's
  by name, NSTXL's Key Documents. One leaves the list once it is in the folder.
- Vulcan SOF is paused (11 Dec 2026, PRO-960, David): its updated terms bar automated access, and its scans had read no calls
  since 16 Nov. docs/RUNBOOK.md, Pausing a portal, says how it starts again.
- Attachments fetched (10 Dec 2026, PRO-958, David): the folder is made as Discovery starts, and the worker fetches what
  SAM.gov and Space Florida post into it. What a portal will not give is listed for the owner with its link.
- Room to answer (10 Dec 2026, PRO-979): a call at max effort that thinks through its whole allowance and writes nothing is
  asked once more at high effort, rather than failing its step. The pass that cuts a draft to its page limit runs at high
  from the start: at max it thought for 18 minutes and gave no draft.
- Whole documents (10 Dec 2026, PRO-978): every workspace step reads the whole of what earlier steps saved. The
  requirements analysis had been cut at 25,000 or 30,000 characters, which left off its last section, the call's keywords
  that the Compliance check checks against.
- Needs you (10 Dec 2026, PRO-974, David): a draft that stops for its owner opens with what it needs, and in Semi-Auto
  and Auto one message in the channel tags the owner with the short version, once per stop, with a heads-up when the
  rounds leave a problem. `DRAFT_SLACK` switches the messages on, apart from the cards and the digest.
- The page limit covers its own sections (10 Dec 2026, PRO-972): a section the outline puts outside the limit, such as an
  abstract for a portal, a cost volume or resumes, does not count against it, is named as such to the writers, the
  Compliance check and the reviewers, and is set aside while Final checks cuts. A section the Compliance check or the
  formatting pass leaves out goes back as it was, and the card says so. A redo of the Compliance check starts from Draft
  v1. A table's bars and a heading's marks no longer count as words.
- Added material (10 Dec 2026, PRO-971, David): the workspace lists what people added under the checklist, each note with
  its full text, who and when, and the steps that read it, which the worker records from the prompts it sends. The owner
  or the person who added a note can remove it.

## Known breakages
