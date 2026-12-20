# Runbook

How to run the pipeline, what the flags do, and what to look at when something is off.

## Run it by hand

Open PowerShell in the repo root, activate the venv, run:

```powershell
.\.venv\Scripts\Activate.ps1
python run.py
```

A full run of Vulcan SOF takes about three minutes: cookie login, 60 detail pages, filter,
LLM review of any new kept rows, then the digest on stdout.

| Flag | Effect |
|---|---|
| `--portal vulcan_sof` | One portal only. Default: every package under portals/ with a PORTAL dict, except the paused ones (Pausing a portal, below). |
| `--dry-run` | Everything runs, including the browser and the LLM, but every ledger write goes through one transaction that is rolled back at the end. The digest still prints. Use it to test without touching history. |
| `--skip-fetch` | No browser. Filters rows still `pending` and reviews kept rows without a verdict. Cheap way to re-run the back half. |
| `--no-review` | No LLM. Kept, unreviewed rows get verdict `maybe` with reasoning "LLM review disabled". |
| `--limit N` | Scrape at most N calls and review at most N rows. |
| `--fetch-timeout S` | Override every portal's fetch budget (default 300 s from its PORTAL dict). For testing the timeout path. |
| `--feedback-only` | Only sync Slack: thread replies into notes, decisions onto the cards. This is what the daily task runs. |
| `--debug` | DEBUG logging, which includes the first rendered review prompt. |
| `--deliver-run N` | Post run N's Slack summary, held by `--hold-slack` or lost to a Slack failure (for example after `not_in_channel`), then exit. |
| `--hold-slack` | Judge and save as usual, but post no run summary. The run prints its number, and `--deliver-run N` posts the summary once someone has looked at the calls on the dashboard. |
| `--linear-sync` | Open and move issues in Linear's Pursuits project to match the calls the team pursues, then exit. The "velocity-bd-team linear" task runs it at 08:07 and 13:07 (Linear's Pursuits project, below). |

Exit codes: 0 all portals completed, 1 at least one portal did not complete, 2 unknown
portal slug, 3 another pipeline holds the lock.

Only one pipeline runs at a time. `data/pipeline.lock` holds the owning pid; a lock whose
pid is dead or that is older than two hours is treated as stale and replaced.

## Slack delivery and feedback

Every full run posts a one-line summary to SLACK_CHANNEL_ID: calls scanned and the new ones by
verdict, with a link to the dashboard. Since 4 Nov 2026 no card goes out per call (David; the
first full SAM.gov scan found 119 new calls): calls are decided on the dashboard
(docs/DASHBOARD.md), and reactions are not read.

Cards posted before then keep working. Any reply in a card's thread is stored on the call's
human_notes (a leading `note:` is dropped). The feedback pass also edits each card whose
decision differs from the ledger, so the channel shows what was decided, by whom and when. It
runs at the start of every pipeline run and in the daily "velocity-bd-team feedback" task
(`run.py --feedback-only`). Decisions feed the next review as a RECENT HUMAN DECISIONS block in
the prompt. A dry run prints the summary instead of posting and makes no Slack calls.
DASHBOARD_URL in `.env` sets where summaries link: the hosted dashboard since 4 Nov.

### Workspace notices in Slack

The proposal workspace can post to Slack too (PW18), in two scheduled jobs that never take the
pipeline's lock:
- **Every 5 minutes** (`run.py --workspace-slack`, task "velocity-bd-team workspace slack"): a card
  for any pursued call that has none, so its notices have a thread; then each step newly ready for
  its owner, in the call's thread. Steps the worker goes on from by itself (Semi-Auto and Auto) are not posted.
- **At 08:00** (`run.py --workspace-morning`, task "velocity-bd-team workspace morning"): each step
  past its target date (worked back from the internal submit-by date) in its call's thread, then one
  message per owner listing what waits on them: steps ready, failed (Retry) or past the budget.

They post nothing until `WORKSPACE_SLACK=on` is in `.env`: the team asked on 28 Oct for fewer
automatic posts in the channel, so they start off. Each notice goes out once; what was posted is kept
in the pursuit's history (`slack_ready`, `slack_behind`), and the digest's day in
`data/slack/workspace_digest.txt`. People are tagged by the Slack ids in DASHBOARD_USERS (`Name=<Slack id>`, comma
separated), read from `.env`, or from `dashboard/.env.local` when `.env` has none; a name without a Slack id is
written out. Rerun `scripts/install-schedule.ps1` once to register the two tasks.

**A draft that needs its owner (PRO-974, David, 10 Dec 2026).** The five-minute job also posts one message in the
channel each time a draft in Semi-Auto or Auto stops for its owner: at the submission packet, where Semi-Auto stops
after a color team, at a No-go or a no-bid, on a failed step and at the spending cap. It tags the owner and gives the
call's title, why the draft stopped, how much is still open (findings, claims with no fact, tasks, placeholders), the
next date on its checklist, and links to the draft and its Color Team Review; never the proposal's words. When the
rounds of fixes end with something the text should have fixed, one heads-up says so while the draft goes on. A Manual
draft posts nothing. Each stop is posted once (`slack_needs_you`, `slack_rounds` in the history), and only within a day
of it happening. These have a switch of their own, `DRAFT_SLACK=on` in `.env`; the cards, the steps in threads and the
morning digest stay with `WORKSPACE_SLACK`.

## Linear's Pursuits project

Each call the team marks Pursue on the dashboard gets an issue in the Pursuits project of Velocity's
Operations team on Linear (David, 4 Nov 2026). The "velocity-bd-team linear" task runs
`run.py --linear-sync` at 08:07 and 13:07 (David, 5 Nov), without the pipeline's lock, in a hidden
console like every task here (linear/pursuits.py):

- A newly pursued call gets an issue in Backlog titled "Submit (the call) by (its day)", due on the
  deadline, assigned to whoever marked Pursue (their address in DASHBOARD_USERS, else their dashboard
  sign-in, matched to a Linear user by email), Urgent within 7 days of the deadline, High within 14,
  Medium after that. The description holds Claude's summary and reason, Grok's verdict, the portal's
  details and links to the call on its portal and on the dashboard (DASHBOARD_URL).
- The issue moves to In Progress when drafting starts and to Done when the call is marked Submitted,
  with a comment saying who and when; a recorded result adds a comment; a withdrawn Pursue, a no-go or
  a closed draft moves it to Canceled with the reason. A call pursued again gets a new issue, since a
  canceled one is never reopened.
- `linear_issues` (migration 012) keeps each call's issue and the stage it last showed, so the sync
  acts only when the call moves on, and a person may move an issue by hand meanwhile. A call already
  submitted when the sync first runs, or whose deadline has passed, gets no issue.

To set it up, once:

1. In Linear, open Settings, then Account, Security & access, Personal API keys, and create a key named
   "BD pipeline" with Read and Write on the Operations team. Linear shows it once.
2. Add it to the repo's `.env` as `BD_LINEAR_API_KEY=...`, and nowhere else.
3. Apply the migration: `python -m ledger.migrate`.
4. Rerun `scripts/install-schedule.ps1`, or run one sync by hand: `python run.py --linear-sync`.

Without the key the task prints that it is not set and writes nothing.

## Logs

- `data/logs/run_YYYY-MM-DD_HHMM.log`, one per run, same lines as stdout. The path is also
  stored in `runs.log_path`.
- Stage lines look like `FETCH: 60 rows (171.2s) status=completed`, `FILTER: 0 rows (0.4s)`,
  `REVIEW: 3 rows (12.9s)`, `NEW: 3 rows`.
- Timeouts log `FETCH TIMEOUT: Vulcan SOF exceeded 300s, skipping`.

## What runs.status means

| status | meaning | what to do |
|---|---|---|
| running | the run has started and not finished | if it is older than the fetch timeout plus a few minutes, the process died; check the log and the lock file |
| completed | all stages ran; stage_counts is filled | nothing |
| skipped_timeout | fetch exceeded its budget; the browser was force-closed; filter and review still ran on whatever was saved | look at the log for where it stalled; a one-off is normal, two in a row means the site changed |
| error | fetch or a later stage raised; `error` holds the message | read the log; fix; re-run (a re-run is safe, upserts are idempotent) |

`dry_run = 1` rows are from `--dry-run` runs. They exist only when the dry-run session
could not be rolled back, which should never happen; normally a dry run leaves no row.

## Failure alerts

When fetch times out, fetch errors, login returns False, or a later stage raises, the
pipeline posts one line to Slack (BD_SLACK_BOT_TOKEN and SLACK_CHANNEL_ID in `.env`) with the
portal, the stage, the error and the log path. Without those two settings the alert is
written to the log at WARNING instead, and the run continues.

## Re-triggering an OTP login

Vulcan SOF asks for an emailed six-digit code on a fresh login and remembers the browser
for a while after. Saved cookies live in `data/vulcan_sof/cookies.json`; every portal keeps
its own in `data/<slug>/cookies.json`.

- To force a fresh login: delete the cookie file, or run
  `python -m portals.vulcan_sof.test_login --fresh`. The code is read automatically from
  the OTP mailbox over IMAP (VELOCITY_GMAIL_APP_USERNAME and VELOCITY_GMAIL_APP_PASSWORD).
- If the login keeps failing at the passcode step, check that the app password still works:
  `python -c "from config import require; from portals.shared import otp; from portals.vulcan_sof.auth import VULCAN_OTP; print(len(otp.fetch_via_imap(VULCAN_OTP, require(VULCAN_OTP.mailbox_key))))"`
  should print a number, not an authentication error.
- A run whose error on Runs starts `MailboxRefused` means Gmail rejected the app password itself (first seen
  16 Nov 2026, run 103): the wait for the code stops at once instead of retrying. Sign in to Google as the account in
  VELOCITY_GMAIL_APP_USERNAME, make a new app password at myaccount.google.com/apppasswords (2-Step Verification must
  be on), put it after VELOCITY_GMAIL_APP_PASSWORD= in `.env`, check it with the command above, then run
  `python run.py --portal vulcan_sof`. Changing that account's Google password revokes its app passwords.
- Vulcan may skip the code entirely when it has seen this machine recently. That is normal.

### Pausing a portal

A portal whose adapter gives `"paused": "why"` in its PORTAL dict (`portals/registry.py`) is not fetched from: the weekly
scan leaves it out and names it in its summary, `--portal <slug>` and a scan asked for on Requests answer with the reason,
and Health shows it as paused. Its stored calls stay, and `--portal <slug> --skip-fetch` still filters and judges them.

Vulcan SOF has been paused since 11 Dec 2026 (David, PRO-960): its terms of use, updated on 18 Nov 2026, bar automated
access, and since then every sign-in stops at a page that asks for them to be accepted, so the scans of 22 Nov, 29 Nov and
6 Dec read no calls. While it is paused its sign-in refuses to run, from any script. Someone looks at its calls page by
hand and adds each one worth judging with Add a call (below). To start the scan again, once Vulcan has allowed it in
writing or given an approved feed, and someone has accepted the terms: empty `PAUSED` in `portals/vulcan_sof/auth.py`,
take Vulcan SOF out of `PAUSED` in `dashboard/lib/runs.ts`, and run `python run.py --portal vulcan_sof --dry-run`.

### Adding a call no scan reads

**Add a call**, beside Table settings on All calls, Needs review and Unsure, is for one no scan reads: a Vulcan SOF call while
its scan is paused, one that came by email, one on a site nobody scans (PRO-985). Anyone logged in gives its title, where
it was posted and its text; the link, deadline, type and agency are optional. It is listed at once, and Ask Grok's
assistant (`run.py --assistant`, always on) has Claude and Grok rate it, tags it and scores it, usually within two minutes.
While the scan PC is off the call waits (`judge_call` in `worker_jobs`).

A link to a Vulcan SOF, SAM.gov or DIU call, or a DSIP topic number in the title, gives the call the id its scan would, so a
later scan updates it. A call already listed, by its id, its title on the same portal or its link, is not added again: the
form links to it. The keyword filter always keeps an added call. A job that failed says why in `worker_jobs.result`;
`python run.py --rejudge-open` asks the judges again.

### Reading the code through the Gmail API (the way for GKE)

David chose on 16 Nov 2026 to read sign-in codes through the Gmail API with the Google service account the worker
already uses for Drive, rather than an app password: no password to change or revoke, no browser sign-in, and on GKE
it can run without a key file. Once `OTP_GMAIL_ACCOUNT` is set in `.env` (the mailbox Vulcan sends its code to, today
the Vulcan login's own address) and `GOOGLE_SERVICE_ACCOUNT_FILE` points at the key, the scanner uses it before the app
password. Two one-time steps, both by someone with the rights:

1. Google Cloud Console, project `velocity-bd-team`: APIs and services, Library, Gmail API, Enable.
2. Google Admin console (a Workspace super admin): Security, Access and data control, API controls, Manage domain wide
   delegation, Add new. Client ID: the service account's (bd-worker@velocity-bd-team.iam.gserviceaccount.com; its
   numeric client ID is on the service account's Details page). OAuth scope, exactly:
   `https://www.googleapis.com/auth/gmail.readonly`. Authorize. It can take a few minutes to apply.

The grant lets that service account read, never change, any mailbox in the Workspace; the scanner asks for one. Keep
the key file outside the repo as it is today. If a run's error says Google refused the delegation or that the Gmail API
is off, one of the two steps is missing. On GKE, a fresh container may not keep Vulcan's cookies, so Vulcan is likely to
ask for a code on every scan there; keep `data/vulcan_sof/cookies.json` on a persistent volume.

## Scheduled runs

`scripts\install-schedule.ps1` registers a Windows Task Scheduler task named
"velocity-bd-team pipeline" that runs `run.py` from the venv weekly (default Sunday 22:00, so the
results are in before the Monday meeting). The scan PC is a desktop set never to sleep or hibernate
on mains power, and the scan task may wake it if it was put to sleep by hand.
The task's MultipleInstances policy is IgnoreNew, and the lock file is a second guard.

```powershell
.\scripts\install-schedule.ps1                 # install or replace
Start-ScheduledTask -TaskName "velocity-bd-team pipeline"   # run now
Get-ScheduledTaskInfo -TaskName "velocity-bd-team pipeline" # last run time
.\scripts\uninstall-schedule.ps1               # remove
```

The task runs as the current user with an interactive logon, so it fires only while that
user is logged on (locked screen is fine). `.env` and the cookie file are read from this
repo as usual. To run while logged off, re-register with a password-backed principal.

Each task starts python through `conhost.exe --headless`, so no console window opens, for
python or for anything it starts. Task Scheduler's Last Run Result therefore reads 0 even
when a run fails: look for failures in data\logs and the Slack alerts.

## The worker (proposal workspace)

The worker runs the proposal workspace's steps on this PC. When someone chooses Start the draft on the
dashboard, Discovery waits in the ledger until the worker takes it, and so on, one step at a time. It is
one always-on program, `python -m drafting.worker`, that checks the ledger every 20 seconds and runs each
step with Claude (claude-opus-5-5 at effort max, through `ANTHROPIC_API_KEY` or David's Claude plan, below; David,
9 Dec 2026, PRO-953).
`WRITER_EFFORT` in `.env` names another level (low, medium, high or xhigh). `WRITER_MODEL=grok-4.7` in `.env` would
switch it to Grok through `BD_XAI_API_KEY`; it is unset. It logs the model as it starts; after changing
WRITER_MODEL or WRITER_EFFORT, restart it (Stopping it, below). Claude thinks before it answers and the thinking counts
against a call's output limit, so each call gets 64,000 tokens of room for it on top of the answer's
budget, and at xhigh or max effort the whole 128,000-token output limit; the model is told that budget (the task
budgets beta) and paces its thinking to leave room for the answer. A call at max or xhigh that still runs out with
nothing written is asked once more at high effort, since the same request would only do the same (9 Dec 2026: Discovery
at max thought through 72,000 tokens twice); one that runs out at high fails with that reason. The pass that cuts a draft
to its page limit (PRO-979) and the one that rewrites what the AI slop check marks (PRO-954) run at high from the start.
A call's time cap is tripled at max effort (doubled at xhigh). A summary of the thinking streams as it goes, so a long think never reads as a dropped connection. When a safety classifier declines a call, the API
reruns it on a fallback model chosen by the refusal's category, in the same call, and the log says so. A worker log line ending "(hit max_tokens, output cut off)" means an answer still ran out.

**Claude on David's plan (PRO-993).** `CLAUDE_ROUTE=claude-code` in `.env` sends every Claude call, the worker's
steps and the scans' Claude judge and summaries alike, through `claude -p` signed in with David's Claude plan instead of
the API. No API account is billed: the calls count against the plan's five-hour and weekly limits, the same ones David's
own Claude Code sessions use. Cards show these calls at $0; the worker log keeps their tokens and how much of each limit
is used ("on the Claude plan (seven-day limit 11% used)"). Unset, or `api`, calls go to the API as before.

- **Each call** runs `claude.exe` (`CLAUDE_CODE_BIN`, else `claude` on the PATH) in an empty folder in the temp
  directory, with no tools, settings, MCP servers, skills, CLAUDE.md or saved session, the step's own system text in
  place of Claude Code's, and the prompt and any PDF on stdin. `ANTHROPIC_API_KEY` is left out of its environment, since
  with a key there `claude -p` bills the key's account. The API's server-side fallbacks and task budgets do not apply;
  a call at xhigh or max still gets the whole 128,000-token output limit. Anthropic does not support task budgets on
  Claude Code. On 16 Dec 2026 a call with one (Claude Code's hidden `--task-budget`) declined to write Final checks'
  formatted document, so none is passed. Without one a call at max effort can think through all 128,000 tokens without
  answering; Claude Code then drops that thinking and asks again, so the call takes about twice as long (Final checks'
  checklist: 30 minutes and 222,000 tokens on the plan, where the API took 3 minutes and 22,000 on 10 Dec).
- **A limit reached** fails the step with the limit and when it resets, and is not tried again: Retry once it resets.
- **Extra usage:** a call that ran on the plan's extra usage, which is paid, stops the step after it, and the card says
  so. Keep extra usage off for the plan; on 16 Dec 2026 it was off at the organization level.
- **Sign-in:** the worker uses Claude Code's stored sign-in on this PC, since its scheduled tasks run as David. When
  that runs out (on 16 Dec 2026 it ran to 15 Jan 2027), calls fail saying Claude Code is not signed in: run `claude`
  and then `/login`, or run `claude setup-token` and put the token it prints in `CLAUDE_CODE_OAUTH_TOKEN` in `.env`.
  Restart the worker after any change to `.env`.

**Starting it.** Run the schedule script again in PowerShell from the repo folder. It adds a task named
"velocity-bd-team worker" and replaces the others unchanged:

```powershell
.\scripts\install-schedule.ps1                               # adds "velocity-bd-team worker"
Start-ScheduledTask -TaskName "velocity-bd-team worker"      # start it now rather than at the next logon
```

The task starts the worker when you log on, and checks every 5 minutes that it is running, starting it
again if not. As soon as the worker starts it records a heartbeat in the ledger, and the dashboard's
Start the draft buttons switch on; until then they say "Drafting is not set up yet". The dashboard shows
the worker as offline once its heartbeat is more than 10 minutes old (the PC is off or asleep, or the
worker stopped), and queued steps wait for it.

**Where a step has got to (PRO-927).** While it runs a step the worker records its phase on the step's row (migration 024): `Reading the record`, each model call by its label, then `Saving to Drive`, with its place among the step's phases, what the step has spent so far and each finished call's seconds and cost. The heartbeat names the phase too. The workspace reads these to show the step live; a ledger hiccup while recording is logged, and the step goes on.

**Drafts whose call has closed.** While idle, the worker closes a draft whose call has closed, as Stop does
(PRO-924, David, 7 Dec 2026): the day after the call's deadline day in Denver, as the dashboard shows it, or once
the portal marks the call closed. Its waiting steps stop, its history says why ("Closed: the call closed on 1 Dec
2026"), and Results counts it as started, not finished. A draft at the Submit gate stays, since it may have gone in
on the deadline day without being marked; the call's decision and the Drive folder are left as they are.

**What it spends.** Each step's cost is added to the step and its pursuit. Every pursuit has a $200 cap:
a step that would start past it waits as "budget reached", and a step whose spending crosses it stops
there and waits the same way. The prices are in `drafting/costs.py`; update them when Anthropic's or xAI's change.

**Stopping it.** Ending the task leaves the worker's Python running (seen on 29 Oct, when a restart found
the old worker still holding its lock), so end that process too, preferably while the dashboard shows the
worker idle:

```powershell
Stop-ScheduledTask -TaskName "velocity-bd-team worker"
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like "*drafting.worker*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-ScheduledTask -TaskName "velocity-bd-team worker"      # to restart it; the log's first line names its model
Disable-ScheduledTask -TaskName "velocity-bd-team worker"    # or keep it stopped; Enable-ScheduledTask undoes it
```

A step the worker was working on when it stopped shows as failed ("The worker stopped while it worked on
this step") the next time the worker starts, and Retry runs it again.

**Files and logs.** Until the Drive phase, each pursuit's documents are Markdown files in
`data\drafting\pursuits\pursuit-<id>\`, each with a Word file beside it in the format the call sets
(font, size, margins and spacing, found at Requirements and checklist; Times New Roman 12 with one-inch
margins until then), and each step's key points show on the dashboard. The drafts
are numbered: `draft_v1.md` (First draft), `draft_v2.md` (Compliance check), `draft_v2.1.md` and on (each
round of fixes at Reviews, with `fixes_v2.1.md` saying what became of each finding; PRO-973), `draft_v3.md`
(the reviewers' changes the owner accepted, put in at the start of Final checks) and `draft_final.md`
(Final checks). When the owner sends a draft back (PRO-976), the worker keeps its final version, as it stands in
the folder, as the next number (`draft_v4.md`), and each step after that makes the number after it, so no earlier
draft is overwritten. A retry after an attempt that was cut off finds the draft that attempt kept and goes on from it,
Word file and all; a final version the cut-off attempt left beside it is unfinished and is removed (PRO-1014: on 16 Dec
2026 a retry kept one over the draft before it). `color_team_review.md`, with its Word file, is the Color Team Review (PRO-975): one report of what every color team checked, found and changed, replaced after
each of their reviews. Each new draft gets the AI slop check: the worker first replaces dashes and removes
tracking parameters from links, then runs the scanner from `AI_SLOP_SCAN`, or from the skill's default
place in your profile, and keeps the result in the ledger (`slop_scans`); without the scanner the step
says the check did not run. Then the passages it marks are rewritten (PRO-954): every paragraph, list item or
table row with a finding a rewrite can fix goes to the Writer in one call, with the skill's own revision rules,
read beside the scanner (`references/revision.md` and `proposals.md`). Open placeholders, headings and the title
block are left alone, and so are words people set: the owner's version of a change, and what someone typed into a
draft. New text is used only when it keeps every figure, link, name and placeholder of the old one, brings in no
figure or name the draft does not already have, keeps to the page limit and scans better; then the draft is scanned
again and both scans are kept. A passage the Writer leaves with a reason is not asked about again until the facts,
the call's files or the added material change. Each call costs about $0.20. Check again on the dashboard queues a
scan of the newest draft, which the worker runs when no step is waiting. The result page (See the result in Reviews)
shows the newest scan and the text as scanned; to clear a placeholder, fill it in in the newest draft's Word file on
Drive (Editing a draft in Word, below). Final checks also runs the compliance check once more on the final version (`final_compliance.md`).
What it can fix where it stands, such as a keyword, a reference the solicitation names or a glossary entry,
goes into the final version. A corrected version that would drop a placeholder or a heading, lose text or run
over the page budget is not used, and the check says why. Fix the rest by hand. The worker
cannot open portal pages: its steps work from what the scanner saved and the call's files in the draft's folder (The
call's files in drafts). Login-gated text (Vulcan SOF, NSTXL member pages) goes to the Anthropic
API and these local files, by David's decision of 27 Oct, and never into the repo. The log is
`data\drafting\logs\worker.log`, a new file each midnight with the last 30 kept; it records step ids,
states and costs, never a call's text.

**Editing a draft in Word.** People edit the newest draft in its Word file on Drive, the one its step's card links to, in
Word or in Google Docs (PRO-983). The worker reads what they saved before every step, at Check again, before it files a
submitted proposal, and by itself: while idle it looks every two minutes, and checks a changed file once nobody has saved
it for five, which asks no model. It compares the file with the one it made and puts each heading, paragraph, list item
and table row that changed into the draft's Markdown; every other line stays to the letter. Tracked changes count as made.
The workspace lists each reading under Changes made in Word: who saved the file, when, and each change. Formatting,
pictures and comments stay in the Word file, which becomes this PC's copy too and is the one filed in `01_submitted`. A dash
someone typed comes out of the draft, and the workspace says to take it out of the Word file too.
- On Drive the drafts carry names that sort the first draft's final version to the top of `02_working` (PRO-991):
  `draft_final` is `00_First_Draft_FINAL.docx`, and `draft_v1` and the rest are `01_First_Draft_v1.docx` and on. This PC
  keeps the short names. The workspace header links the newest draft's Word file, as "First draft, final version" once
  Final checks has made it.
- A file someone has saved is never written over. When a step makes a draft of the same name again, theirs stays beside it
  as `00_First_Draft_FINAL (<name>, 2026-12-10 1405).docx`.
- Only the newest draft's own Word file is read, renamed or not: not a copy of it, such as one saved as a Google Doc, an
  earlier draft, or the other documents. Changes saved while a step runs are told in the history, and stay in their file.
- The sentences people set go to every later step with the instruction to keep them, the line editor leaves them alone, and a
  step's card says when one is gone (`drafting/people.py`). Asked for changes, a step goes on from the version people edited.
- A file the worker cannot read is told once in the history. `word_edits.json` in the draft's folder holds each file's
  checksum as the worker last uploaded or read it.

**One step by hand.** With the venv active, `python -m drafting.worker --once` runs the oldest queued
step, if there is one, and exits. While the scheduled worker runs it holds `data\drafting\worker.lock`,
and a second worker says so and leaves, so stop the task first.

## Portal assistant

Try any tool from the command line, for example `python -m assistant explain <call id>` or
`python -m assistant deadlines`; `python -m assistant tools` lists them all. Three scheduled
jobs run from run.py: deadline reminders daily at 08:00 (`--remind`), the weekly summary on
Mondays at 09:00 (`--post-summary`), and approved change requests daily at 12:07 and 17:07
(`--apply-requests`). Every scan also alerts when it reads too many pages badly, and when it reads no calls from a portal whose last
good scan read some: that run is recorded as failed, with both counts (PRO-984). Open the portal's site and sign in as the
scan does: it may ask for something new, or its page may have changed. A portal that read fewer than five calls last time
can really have nothing open, so it alerts at its first empty scan only. A portal can also add a check of its own
(PORTAL `watch`): DSIP alerts on any open AFWERX or SpaceWERX cycle with no topics, for a person to
drop the release's DSIP files in data/dsip/inbox (portals/dsip/NOTES.md). Details in docs/ASSISTANT.md.

The weekly summary also stores its week for the dashboard's Monday brief (`/brief`).
`python run.py --write-brief` stores this week's brief without posting to Slack, for example to
fill the page before the first Monday run.

Change requests:

- `python -m assistant requests` lists them; the dashboard's Requests page is where they
  are approved or rejected.
- An approved keyword change waits while this checkout is on a branch other than main, or
  while the portal's keywords.yaml has uncommitted edits. Its result on the Requests page
  says which. Switch back to main (or commit the edit) and the next pass applies it.
- The commit it makes is local. Push it with `git push origin main`.
- To carry out approved requests now instead of waiting for the next pass:
  `python run.py --apply-requests`.

### Ask Grok's assistant

`python run.py --assistant` answers the questions asked from the dashboard's Ask Grok panel (docs/ASSISTANT.md, Ask
Grok). The scheduled task "velocity-bd-team assistant" keeps it running, like the worker, and `data\assistant.lock`
keeps it to one. Its logs are in `data\assistant\logs`, and its heartbeat is the `assistant` row in `workers`; the
panel says Grok is offline when that row is more than two minutes old.

- **Restart it** after a change to `assistant/` or run.py: check no question is being answered (`workers.state` for
  `assistant` is idle), stop the python process whose command line holds `run.py --assistant`, then
  `Start-ScheduledTask -TaskName "velocity-bd-team assistant"`. A question it was answering waits again.
- **Budget:** `ASSISTANT_DAILY_USD` in .env, the team's dollars a day (default 5).
- **Start the draft's suggestions** run here too (David, 7 Nov 2026): the dialog's Suggest button writes a
  `draft_suggestions` row, and the assistant has the Writer's model recommend the format, how to approve, a
  direction and the past work to build on (`drafting/suggest.py`), about 10 cents each, from the same budget.

## GitHub token

Approved fault reports become GitHub issues through `gh issue create`. With `BD_GITHUB_TOKEN`
in `.env`, the pipeline files them with its own token, which has its own name and expiry and
can be revoked without signing anyone out of gh. Without it, gh uses whoever is signed in on
the scan machine.

The token is a classic token with the `repo` scope, so like the gh login it reaches every
repo its owner can. A token limited to this repo's issues is a fine-grained token with
Velocity-Explorations as its resource owner, which the org's settings did not offer when the
token was set up (2026-10-19).

To create the token (about five minutes):

1. Go to https://github.com/settings/tokens/new (profile picture, Settings, Developer
   settings, Personal access tokens, Tokens (classic), Generate new token (classic)).
2. Set Note to `velocity-bd-team pipeline` and Expiration to 90 days, and tick the `repo`
   scope only. Creating issues in a private repo needs it.
3. Click Generate token and copy it. It starts with `ghp_`, and GitHub shows it only once.
4. If the token list shows Configure SSO next to the new token, authorize Velocity-Explorations.
5. Open `.env` in VS Code, set `BD_GITHUB_TOKEN=` followed by the token, and save.
6. Check it: `python -m config` should show `BD_GITHUB_TOKEN` as `set` instead of `MISSING`.

To renew it, open the token on the Tokens (classic) page, choose Regenerate token, and
replace the value in `.env`. GitHub emails a reminder before it expires.

If Velocity-Explorations later allows fine-grained tokens, switch to one: resource owner
Velocity-Explorations, only velocity-bd-team, and Issues set to Read and write.

When the token expires or loses access, the fault report's result on the Requests page names
`BD_GITHUB_TOKEN` and says what to fix. Replace the value in `.env`; the next pass files the
report.

## Company facts

Everything the Writer says about Velocity comes from the BD Proposal Library's `01 Company Reference` folder on
Drive: 00 Company Facts (F-numbered facts), 01 Past Performance Register (PP-), 02 Products & Capabilities (PR-),
03 People (PE-), the Brand Guide in 04 Brand, and 05 Conflicts & Open Questions (CF-). Edit the facts there; the
repo keeps none of them. `.env` names each file by its Drive id:

```
COMPANY_FACTS_DOC_ID=        PAST_PERFORMANCE_SHEET_ID=    PRODUCTS_SHEET_ID=
PEOPLE_SHEET_ID=             BRAND_GUIDE_DOC_ID=           FACT_CONFLICTS_SHEET_ID=
```

The worker reads all six through its service account at the start of every step (`drafting/facts.py`). It sends
them first in every call, as the only source for claims about the company, and each prompt says where they are
and when they were read. It saves what it read to `data\drafting\facts\`; when Drive cannot be read, that copy
stands in for up to 24 hours and the prompt says so. With no copy that recent, or with an id missing from
`.env`, the step fails and its card says why.

The facts, about 36,000 tokens, are marked for Claude's prompt cache for an hour. The first call writes them to
the cache (about $0.29 on Opus 5.5), and each call that starts within an hour of the last one that used them
reads them for about $0.01. A step that starts more than an hour later writes them again. The default five
minutes ran out between max-effort steps, so every step wrote them at about $0.18 (PRO-966). The worker log
shows both counts on each call: "(36089 from the cache, 0 written to it)".

The files' rules are applied in code before the model sees anything:
- A person marked FORMER EMPLOYEE in 03 People is left out of bios and key personnel. A partner stays, named as
  one.
- An item marked SENSITIVE, and each column marked SENSITIVE (a clearance), is marked [SENSITIVE] and used only
  when the solicitation requires it.
- An item naming a 05 Conflicts question that is not resolved is marked [OPEN: CF-nn]. The draft must not state
  it as settled, and writes [NEEDS FACT: settle CF-nn, ...] where it needs it. An answer "confirmed by David,
  evidence pending" is marked [EVIDENCE PENDING: CF-nn] and may be used.
- The proposing company is Velocity Explorations. Hoverslam Designs LLC's facts appear only when the owner's
  direction (or material the team added) names Hoverslam; then its SAM renewal is flagged for confirmation.
- Title-page fields come from the fact `drafting/company.yaml` names for each, such as `cage: "[F-03: CAGE]"`.
  00 Company Facts leaves contact emails and phones out on purpose, so they stay [NEEDS FACT: ...] and are
  filled in at submission.

Since 2026-11-04 the First draft gives each success measure a starting target: a figure drawn from the
solicitation, the published literature or the system's own measured record, stated as a target the work will
test, never as a result. One [NEEDS INPUT: confirm the proposed targets with the stakeholder] follows for the
owner. No target rests on a figure the Company Reference marks DO NOT USE.

A company fact the files do not hold is written [NEEDS FACT: what is missing]. It counts as an open item, like
NEEDS INPUT, at every gate. After the First draft, the Compliance check and Final checks, one more call lists
the facts the draft rests on. Those steps then save `facts_used_v1.md`, `facts_used_v2.md` and
`facts_used_final.md`, each with:
- every id the draft cites, and where;
- what to review: SENSITIVE items, open or pending questions, and a Hoverslam bid's SAM renewal;
- claims that rest on what the team told the Writer, the owner's direction or a note, and go no further than its words
  (PRO-980);
- claims with no fact behind them;
- ids the files do not have.

The step's card counts them, for example "Facts used: 24 cited, 3 to review, 1 with no fact". The check costs
about $0.10 to $0.20 a draft; if it fails, the draft stands and the card says the check did not run.

## Page budget

Drafts are held to the call's page limit. The Outline records the limit and each section's share as page
counts. Every later step turns them into words at 350 a page (`WORDS_PER_PAGE` in `drafting/write.py`). That is
about what Velocity's submitted technical volumes run: 39 measured in the library ran a median 303 words a page,
the technical volumes alone about 380, and a winning 2025 volume 315.

The limit may cover part of the draft (PRO-972). A section the Outline puts outside it, such as an abstract for a
portal, a cost volume or resumes, does not count against it, and every step is told which those are. On 10 Dec a
three-page limit for one volume was held against the whole draft, and the Compliance check dropped two sections to fit.

Every count leaves placeholders out (`text_words` in `drafting/steps.py`), since filling one replaces its words, and a
table's bars and a heading's marks, which are not words.
On 2 Nov a final version ran 5,320 words, 1,110 of them inside 92 placeholders; its own text, 4,210 words, fit
13 pages.

- **First draft:** writes to the budget, section by section. Each volume writer is also told its own sections'
  share (PRO-905).
- **Compliance check:** writes to it too, and sees the draft's length against it. It always checks Draft v1, so a redo
  starts from the whole draft. A section its corrected draft leaves out goes back as it was, and the card says so,
  unless the owner's note asked to take it out.
- **Reviewers:** see the length too, and what the changes earlier reviewers proposed would make it. They must
  pay for any addition with a cut when the draft is over. In the 1 Nov rerun their changes had added about
  1,300 words.
- **A round of fixes at Reviews (PRO-973):** the Writer pays for an addition with a cut, and a draft that still runs more
  than a twentieth over is cut as Final checks does, below, before it is scored again.
- **Final checks:** when Draft v3's own words run more than a twentieth over, it cuts it to the budget in a pass of
  its own, before the formatting pass, whose prompt may not change wording. A pass can stop short (on 2 Nov one
  asked for 4,550 words stopped at 4,912, placeholders counted), so it aims a twentieth under the budget. A second
  pass follows when the first falls short. The cut keeps every section, fact, figure, name, table row and placeholder.
  A cut that loses a placeholder or a heading, or cuts nothing, is thrown away and the text before it stands;
  the card says which. Sections outside the limit are set aside while it cuts. A section the formatting pass then
  leaves out goes back as it was, and so does the title page (PRO-1014). A formatting reply with under half the draft's
  words, or one that with those put back still drops a placeholder or a heading, loses text or breaks the budget, is not
  used: the final version is the draft as it went in, and the Formatting check fails with the reason (on 16 Dec 2026 the
  reply was a note saying the document would not fit, and it became the final version). A part that runs more than a twentieth over its own pages is cut the same way, even
  when the volume fits (PRO-992): the prompt names the part and aims a twentieth under its pages, and asks to leave
  the other parts as they are when the volume fits. The card names the part and its words before and after.
- **Page fit:** one of the eight final checks. It passes up to a twentieth over the budget, since 350 words a
  page is an estimate with a wider margin than that, and says how many words are left for the placeholders still
  to fill. Where the call also limits parts of the volume on their own, such as Part 1 at one page of three, each
  part is held to its own pages with the same twentieth (PRO-990). The check names a part that runs over first, then
  each part's words, its limit and the room for its placeholders. A part runs from a heading that names it, or is one
  of its outline sections, to the next heading beside or above it that is in no part. The Outline lists these parts in
  `part_limits`; an outline that lists none has them read from its own text, such as "Part 1: 1 page", and a part
  counts only when an outline section is in it. Final checks cuts a part that runs over, as above. Check again
  measures the fit once more on the final version as the owner left it, and the card shows that.
- **Submit gate:** checks the page fit again on the final version as the owner left it, since filling the placeholders
  adds words. A version over the budget, or with a part over its own, shows on the gate's card with how much to
  cut.

A call with no page limit gets no budget, and Page fit reads not run.

## The call's files in drafts

As each step starts, the worker fetches the attachments the call's portal gives without a login into its draft's
`00_solicitation` folder on Drive (`drafting/attachments.py`, PRO-958), then reads every file there, whole
(`drafting/solicitation.py`, PRO-959). To add one, put it in the folder: the next step reads it. To give every later step
its words, put it there before Requirements and checklist, or send the draft back to that step.

- **What it fetches:** SAM.gov's attachments, Space Florida's documents and the files an NSTXL post or a DOE SBIR page links
  on its own site, each once, by one plain GET with no key, under the name the portal gives. An attachment posted later comes at the next step after the scan sees it. It never replaces a
  file a person put there, and one a person deletes stays deleted. What does not come (a login, a withdrawn file, over
  100 MB) is listed on the page as yours to fetch, with its link, and tried again at the next step.
- **What it does not:** the files no robot may have are listed as yours to fetch, each with where it is and a link to open
  (`drafting/owner_files.py`, PRO-960). For a DSIP topic: the topic, its component's instructions and its questions and
  answers; an AFWERX or SpaceWERX cycle has the same three, since its topics are on DSIP, whose robots.txt keeps robots
  out (PRO-536). For Vulcan SOF: each document the scan saw, by name. For NSTXL: the post's Key Documents, which it gives
  through a request form or to members. One leaves the list once a file whose name has its words is in the folder: a DSIP
  topic's own file name does, a document kept under the name on the list does, and questions and answers need Q&A in the
  name. The page sees a file put there within two minutes. Other portals give the scan no file links.

- **What it reads:** PDFs, Word files with their tables, Google Docs and Slides, PowerPoint, text, Markdown, CSV and
  saved web pages, also one folder down. The page says why any other was not read: a spreadsheet or a picture (save it
  as a PDF), a zip file (unpack it), an old `.doc`, a file locked with a password.
- **Scans:** a PDF page that is only a picture goes to Claude once, to be copied word for word (at low effort; three
  pages cost $0.09 on 10 Dec 2026). The copy of a scan goes beside it as `<name> (transcribed text).md`. Correct it
  there and the next step reads the correction. A transcript you make under that name does the same, and is never
  written over. Over 100 pages, the rest is left out and the text says so.
- **What it leaves out:** a file whose name says a later version replaced it ("earlier version", "superseded"), and a
  file whose pages are marked CUI, FOUO or SECRET, since the API is no place for it. A scan's marking shows only once
  it is copied, so keep a marked scan out of the folder, or put CUI in its name.
- **How much:** 600,000 characters in all, about 210,000 tokens, the shortest files first. A long file that does not fit
  is cut, and the page says how much of it was read.
- **Cost:** the files go after Velocity's facts in every call with a cache mark of their own, so the first call after an
  hour's break pays to write them and the rest read them at a twentieth of the input price. Counted on 10 Dec 2026: a
  Navy SBIR's topic, instructions and BAA are 161,000 tokens, $1.29 to write and $0.03 a call to read; a short open
  topic is 22,000, $0.17 to write. A draft that waits for approvals writes them about seven times, one in Auto fewer.

While idle, the worker looks in each working draft's `00_solicitation` every two minutes, so the page lists a file you put
there, marked as the next step's to read. Each file's text is kept in the draft's `source/` folder on the scan PC, by its
Drive id, and is read again only when the file changes. When Drive cannot be read, the step goes on with the files as last read and the page says so.

## Past bids in drafts

The Outline and the First draft also read the past bids nearest the call (`drafting/past_bids.py`):
- **Which:** the first three Register rows in the Writer's ranking whose folder in 02 Submissions holds files. The
  ranking favors the same agency, an exemplar, a win, its strength, and words its title and themes share with
  the call.
- **What:** each one's `01_submitted/` and `03_outcome/`, read live through the service account. Volumes and
  papers come first, then slides; cost files, cover sheets, letters, forms and other paperwork in `01_submitted/`
  are left out. Text comes from PDFs, Word files, slide decks and Google Docs or Slides, at most 12,000
  characters a file and 20,000 a bid.
- **How it's used:** the prompt says to reuse their language, structure and lessons only, and to take every fact
  from VELOCITY FACTS, never a figure, price or name from an old bid.

The step's card says which bids were read, and `past_bids.md` beside the draft holds the text the Writer saw.
When Drive cannot be read, the step goes on and the card says so.

## Second judge (Grok)

Every call the Claude review rates is also judged by Grok (`grok-4.7`) with the same prompt,
and both verdicts are kept in the `judgments` table for the dashboard. Claude's verdict still
decides what is posted. Grok runs only when `.env` has `BD_XAI_API_KEY` (the key named
velocity-bd-team on Velocity's xAI team, limited to grok-4.7, expiring 2027-01-17); remove
the line to turn it off. A Grok failure logs a warning and the run carries on.

To fill the history once, after migration 003: `python run.py --backfill-judgments` copies
Claude's past verdicts and has Grok judge every kept call it has not judged yet. It is safe
to rerun.

## Tags

Every call carries tags from `review/tags.yaml`: one type, plus work, customer and access tags
(PRO-556). Rules set the tags a call's own data makes certain, on every call each run sees;
Claude and Grok pick the rest on a TAGS line of the review answer they already give, so tags cost
no extra model calls. A tagging failure only logs a warning.

Fit score (PRO-487, `review/fit.py`). Each judge names a call's main work on the MAIN WORK line of its answer.
The team rates each tag, keyword and NAICS code on the dashboard's Fit ratings page (Automation, `/fit`); a change queues
a `fit_scores` job and the worker scores every call again within about a minute, so the worker must be running.
`python run.py --fit-scores` does the same by hand (`--dry-run` counts the bands and writes nothing).
`python run.py --load-fit-ratings FOLDER` loaded the first ratings from an export of the page used before `/fit`; it
replaces every row, so it would undo changes made on `/fit`. Each scan scores the calls it saw. A Never rules a call out only on
its main work, its type or its NAICS code; on what the judges name, only when they agree. `python run.py --rejudge-open`
has both judges rate every open, undecided call again and name its main work, for after a profile change;
`--dry-run` counts and prices it, and a rerun skips calls already done. With `--judged-before 2026-12-11T14:30:00Z
--longer-than 1500` it takes the calls a judge last rated before then whose text is longer than that, as the ones judged on
their first 1,500 characters until PRO-961. Ratings never go in the repo, which is public.
A call both judges rate no is weak at best. `python run.py --refilter` puts every stored call through the keyword filter
again after its rules change (`--dry-run` counts). A keyword of three characters or fewer matches only as a whole word.
The filter looks for keywords in a call's whole text, and for the blocklist in its title and first 4,000 characters, so one
"repair" deep in a software call does not drop it. The judges read the first 20,000 characters (`DESCRIPTION_CHARS` in
`review/reviewer.py`); a whole SAM.gov notice costs both judges $0.0275, measured on 40 on 11 Dec 2026 (PRO-961).

Vulcan SOF writes the same office (USSOCOM) on every call, so no rule tags its calls SOCOM and the judges' prompt does not
name that office as the buyer: the judges read the call and say who is buying. A title naming INDOPACOM or one of its
exercises tags the call INDOPACOM by rule.

After migration 006, `python run.py --backfill-tags` tags every stored call by its rules and has
Claude and Grok tag the kept, reviewed calls, asking for tags alone. Grok takes about 20 s a call,
so a full pass over about 120 calls runs some 40 minutes. It is safe to rerun: each pass only asks
about calls a judge has not tagged.

## Executive summaries

The review also asks Claude for a SUMMARY line, two plain sentences for an executive, kept in
`calls.ai_summary` (migration 009); the dashboard's Description column shows it, with the portal's
own words on hover. Apply the migration once with `python -m ledger.migrate`. For calls reviewed
before it, `python run.py --backfill-summaries --dry-run` counts every call with no summary,
the keyword filter's rejects and decided calls too, and prices the run; without `--dry-run` it
summarizes them with claude-haiku-5-5, asking for the summary alone. It is safe to rerun: each pass
only asks about calls with no summary. Each scan also summarizes the calls its review did not, the
keyword filter's rejects above all, so every call has one. Migration 009 and the backfills ran on
the live ledger on 28 and 29 Oct: all 187 calls, about $0.04 in all.

To change the list, edit `review/tags.yaml`: each tag with a few words on what it covers, which
the judges read. Names must differ across groups. The next run (or `--backfill-tags`) copies the
list into the ledger's `tag_list`, which the dashboard's Tag filter reads.

## SAM.gov

The SAM.gov portal reads the public Opportunities API with `BD_SAM_API_KEY` from `.env`
(portals/sam_gov/NOTES.md). Each request counts against the key's daily limit, and each new
notice's description is a request of its own. A run spends at most 900 requests, then stops
cleanly; so does a run when SAM.gov answers 429 (the day's limit is reached). The notices it
did not read wait for the next run. Every run reads the soonest deadlines first.

- The run log's last SAM.gov line gives the counts: open notices, dropped, already on Front
  Door, stored (new), waiting, failed, and requests spent.
- If many notices are waiting after the first ingest, run it again the next day:

```powershell
python run.py --portal sam_gov
```

- To try it without storing anything or posting to Slack, cap the new notices it reads:
  `python run.py --portal sam_gov --dry-run --limit 25` (about 30 requests).
- HTTP 401 or 403 means the key has expired (personal keys last 90 days): generate a new one
  in the SAM.gov account profile and replace it in `.env`.
- NAICS codes, offices (IARPA) and title words (TRMC) searched whatever their codes, notice types
  and set-asides are in `portals/sam_gov/search.yaml`; the next run uses any change.

## Proposal Register

The "00 Proposal Register" sheet in the BD Proposal Library Drive folder lists past submissions
(docs/LIBRARY_CONVENTIONS.md). After rows are filled in or changed, or a submitted proposal's folder is added to 02
Submissions by hand, ask Claude to "sync the register". It first appends a starter row for any submitted folder
without one (submission_id, submitted_date and portal from the folder name, no date for a `nodate_` folder,
drive_link to the folder) and never changes a row people have filled in. A draft's folder gets none: the worker makes
it in 02 Submissions at Start the draft, named with the day the draft started, and it has no Register row until the
worker files the proposal on submission, renames the folder to the day it went in and adds the row itself
(`drafting/drive.py`). A draft's folder belongs to a pursuit still on Proposals, Drafting and has nothing in its
`01_submitted/`; the sync names it as a draft's folder, apart from the folders that lack a row (PRO-902). Then it reads the sheet and the folder names in 02 Submissions through the Google connectors,
writes them to
`data/library/register_rows.json` and `data/library/folders.json`, and runs

```powershell
python -m library.register sync --rows data/library/register_rows.json --folders data/library/folders.json
```

It upserts every valid row into `proposals`, skips a row with a problem (its ledger row keeps its last
good values), and lists the problems, folders with no row and rows with no folder. Exit code 0 when every
row synced, 1 when some were skipped.

## Google Drive and Sheets (setup for the proposal workspace)

The proposal workspace's worker uses Google Drive to make each proposal's folder, save its Word files and
index past work for Builds on, and Google Sheets to add the Proposal Register row when a proposal is
submitted. It signs in as a **service account**, a Google account for a program rather than a person, so
nothing depends on anyone's own login. The dashboard itself never calls Google (AGENTS rule 1). The OAuth
client for people's Google sign-in is a separate step, done with the sign-in phase.

You need to be signed in to Google as a Velocity admin, or have one with you, for steps 1, 4 and 5. It takes
about 20 minutes. Nothing from these steps goes into the repo, a commit, a ticket or a chat: the key file
stays on this PC.

1. **Create the project.** Open https://console.cloud.google.com, sign in with your Velocity account, open
   the project picker at the top of the page, choose **New project**, name it `velocity-bd-team`, keep
   velocityexplorations.com as the organization, and choose **Create**. Make sure the new project is
   selected in the picker before the next step.
2. **Turn on the two APIs.** In the left menu choose **APIs and services**, then **Library**. Search for
   **Google Drive API**, open it and choose **Enable**. Go back to the Library, search for
   **Google Sheets API**, and enable it the same way.
3. **Create the service account.** In the left menu choose **IAM and admin**, then **Service accounts**,
   then **Create service account**. Name it `bd-worker`, choose **Create and continue**, skip the optional
   roles, and choose **Done**. Copy its email address (it ends in `iam.gserviceaccount.com`); step 5 needs it.
4. **Make its key file.** Open `bd-worker`, go to the **Keys** tab, choose **Add key**, then
   **Create new key**, keep **JSON**, and choose **Create**. A file downloads.
   - If Google says key creation is turned off by an organization policy (new Google Cloud
     organizations block it by default), an admin opens **IAM and admin**, then **Organization policies**,
     finds **Disable service account key creation**, and sets an exception for the `velocity-bd-team`
     project only. Then repeat this step.
   - Move the file out of Downloads to a folder outside the repo, for example
     `C:\Users\<you>\.velocity\bd-worker.json`. Do not open it in a chat, email it, or put it in Drive.
5. **Give it the Proposal Library on a shared drive.** The worker can only reach files shared with its email,
   and a shared drive keeps the files owned by Velocity rather than by one person.
   - In Google Drive choose **Shared drives** in the left menu. If the BD Proposal Library is not on one
     yet, choose **New**, name the shared drive `BD Proposal Library`, and move the existing
     "BD Proposal Library" folder into it (right-click the folder, **Organize**, **Move**, then pick the
     shared drive). The folder keeps its id, so `LIBRARY_DRIVE_FOLDER_ID` in `.env` stays as it is.
   - Open the shared drive, choose **Manage members**, paste the service account's email from step 3,
     set its access to **Content manager**, untick **Notify people**, and choose **Share**.
   - Shared drives need a Google Workspace plan that includes them. If **Shared drives** is missing from the
     menu, the plan does not include them; tell Claude, and the worker will use a folder shared with the
     service account instead.
   - If the library folder is already on a shared drive, as Velocity's is (checked 29 Oct), nothing moves: add
     the service account to the folder itself, as a Content manager. It can then list, create, move and trash
     there. It cannot delete for good, so the worker only ever trashes.
6. **Point the repo at the key file.** Open `.env` in the repo folder in a text editor and add one line with
   the file's full path, for example:
   ```
   GOOGLE_SERVICE_ACCOUNT_FILE=C:\Users\<you>\.velocity\bd-worker.json
   ```
   Save the file. `.env` is never committed. Google names the downloaded key after the project and the key's
   id; either rename it to the name on this line or put its own name here.
7. **Check it.** In the repo folder, with the venv active, run `python -m config`. It should list
   `GOOGLE_SERVICE_ACCOUNT_FILE` as set (it never shows values). Then `python -m drafting.worker --drive-check`
   reads the library folder through the service account and says what it found; it never writes. Run
   `pip install -r requirements.txt` first for Google's libraries.

Once Drive is set up, the worker (docs/RUNBOOK.md, The worker) makes each pursuit's folder,
`02 Submissions/<YYYY-MM-DD_portal_short-title>/` with its four folders, the first time one of its steps runs;
the date is the day the draft started. Each step's Word files go to its `02_working/`, a new version replacing
the last under the same link unless someone has saved it since (Editing a draft in Word, above), and the step's card links
to them. If Drive fails, the files stay on this PC
and the card says so. Drafts uploaded before PRO-991 kept their short names (`draft_final.docx`); with the venv active,
`python run.py --name-drafts --dry-run` lists what would change in every pursuit's `02_working`, and
`python run.py --name-drafts` renames each draft in place, so its link still opens it, and puts up any numbered draft
Drive lacks. A draft someone has saved is left for them to rename by hand, since a rename by the worker could let a later
upload write over it. Restart the worker first, so it uploads under the new names. While idle the worker refreshes the
library's index for Builds on every quarter of an hour (`drive_items`), and moves a no-go pursuit's folder to `02 Submissions/_no-go/`.

Once a proposal is marked submitted at its Submit gate, the idle worker files it:
- **The folder** is renamed to the day it went in. The library's submission_id carries that date.
- **The final version** goes into `01_submitted/` under its volume's name, for example `white-paper.docx`.
- **The Register row** is added to the "00 Proposal Register" sheet with what the workspace knows: the id, title, portal, agency, type where the format settles it, dates, outcome `pending` and the folder's link. People fill in the rest, and the next sync brings it into the ledger.

When its result is recorded, the outcome note goes to `03_outcome/`. The outcome goes onto that row, cancelled by the agency as `no_award`, with its date; the debrief fills why won or lost only while that cell is blank. Replace the file in `01_submitted/` with what actually went in if it differs. Calls marked Submitted outside the workspace are not filed, so their rows are never duplicated.

If a key file is ever exposed (pasted, emailed or committed), delete that key on the service account's
**Keys** tab, make a new one (step 4), and replace the file on this PC.

## Dashboard

The workspace's browser tests press its buttons, so they run against a throwaway Postgres, never the
ledger: build the dashboard first (`npm run build` in dashboard/), make sure Docker Desktop is running,
then in PowerShell from the repo folder:

```powershell
$env:WORKSPACE_TESTS = "1"; pytest tests/test_dashboard_workspace.py; Remove-Item Env:WORKSPACE_TESTS
```

They start a `postgres:17-alpine` container and the built dashboard on port 8002 against it, seed
pursuits in every state, and remove both at the end.

```powershell
cd dashboard
npm run dev      # http://localhost:8000
```

It reads `dashboard/.env.local` (DATABASE_URL, DASHBOARD_USERS). Pages, the decision buttons and
how they coexist with Slack are in docs/DASHBOARD.md.

To add a person, append `, Name=<Slack id>` to DASHBOARD_USERS in `dashboard/.env.local` and
restart the dashboard. With more than one name, each person picks who they are in the top bar.
Everyone's decisions are kept in the `decisions` table (migration 004) and scored on `/judges`;
the Monday summary ends with one line scoring each judge against the team's decisions.

While the judges are being trained, everyone decides every call: each person's review queue
holds the calls they have not decided. To go back to one decision per call, set
`DASHBOARD_QUEUE=shared` in `dashboard/.env.local` and restart the dashboard.

### Google sign-in

With Google sign-in set up, every page of the dashboard needs a session (phase 11). Anyone at Velocity
signs in at `/login` with their Velocity Google account; nobody else gets in. Who decides then comes
from the session: the name picker goes, and owner-only actions are the owner's alone. Each sign-in
is recorded in the ledger's people table (migration 010), which names the person from then on. A
session lasts 12 hours. Until the three settings below are in `dashboard/.env.local`, the dashboard
keeps the name picker. It takes about 10 minutes in the browser, in the same `velocity-bd-team`
Cloud project as the service account.

1. **The consent screen.** In https://console.cloud.google.com, with `velocity-bd-team` selected, open
   **APIs and services**, then **OAuth consent screen**. If there is no app yet, choose **Get started**:
   - name it `BD Team` and choose your email for support;
   - set the audience to **Internal**, so only velocityexplorations.com accounts can use it;
   - give your email as the contact, and choose **Create**.
2. **The OAuth client.** Open **Clients** (or **Credentials**, then **Create credentials**, then
   **OAuth client ID**):
   - choose **Web application** and name it `BD Team dashboard`;
   - under **Authorized redirect URIs**, add `http://localhost:8000/api/auth/callback/google`. Once the
     dashboard is hosted, add `https://<its address>/api/auth/callback/google` as well;
   - choose **Create**. Google shows a client ID and a client secret. Keep that window open for step 3,
     and never paste them in a chat or a ticket.
3. **The settings.** Open `dashboard/.env.local` in VS Code and add the two values Google showed:
   ```
   AUTH_GOOGLE_ID=<the client ID>
   AUTH_GOOGLE_SECRET=<the client secret>
   ```
   Then, in a terminal in the `dashboard` folder, run `npx auth secret`. It adds a random `AUTH_SECRET`
   to `.env.local` for you.
4. **The people (optional).** Anyone at Velocity can sign in without being listed. To give someone a
   set name and their Slack id, list them on DASHBOARD_USERS with their Google email, as
   `David Wood <david@velocityexplorations.com>=<Slack id>`.
5. **Restart the dashboard.** Opening it now goes to the sign-in page. Choose **Sign in with Google**.
   Log out is in the account menu at the top right.

If the client secret is ever exposed, open the OAuth client, add a new secret, delete the old one, and
put the new one in `.env.local`.

## Running the stages separately

The stage commands from earlier phases still work and share the same ledger:
`python -m portals.vulcan_sof.run_scrape`, `python -m portals.vulcan_sof.run_filter [--all]`,
`python -m review.run_review [--limit N]`. Do not run them while the pipeline is running.
