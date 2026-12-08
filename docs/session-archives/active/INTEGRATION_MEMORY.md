# Integration Memory

Session log for velocity-bd-team, read whole by `/continue`. Each entry is a pointer: what
changed, what was decided, what is still open. The evidence lives in the PRs, Linear issues
and docs it links. This repo is public, so nothing here may name a credential or quote
portal content.

<!-- New sessions are added directly below this line, newest first. -->

## Current Session

**Date**: 2026-12-07
**Focus**: Drafting guards and closed calls; the workspace's step list decisions, color team gates and live worker progress

### What Was Done
- Start the draft refuses an umbrella or an announcement (#230, PRO-922); the Calls Tag menu gains a Listing group matched on `calls.listing` (#236, PRO-929).
- Closed calls: Calls and Needs review open on Open, Proposals stays on All, a call past its deadline cannot be drafted (#231, PRO-923); the idle worker closes a draft the day after its call closes, Submit gate drafts excepted (#232, PRO-924).
- Workspace: the waiting step's row in the step list carries the card's decisions (#233, PRO-925); the stage strip and step list show the seven color team gates as tags, Black hat and Green team greyed (#234, PRO-926); a live band shows a queued step's place and likely start, then its phase, bar, time and spend, and reloads the page when a step lands (#235, PRO-927).
- Migration 024 applied to the live ledger and the worker restarted twice, each with David's OK; the dashboard container rebuilt after every merge.

### Key Decisions
- David, 7 Dec: closed is worked out from the deadline and the portal's flag when a page loads; no Not pursued decision is written, since the judges learn from decisions.
- Drafts whose call closes close automatically, as Stop does; a draft at the Submit gate stays.
- Every choice in the waiting step's row; gates as tags under each stage; unbuilt gates greyed; real progress recorded by the worker.

### Key Files Modified
| File | Change |
|------|--------|
| `dashboard/lib/proposals.ts`, `filters.ts`, `stages.ts`, `progress.ts`, `tags.ts` | Draft checks, the Open default, gate places and states, live progress |
| `dashboard/components/Workspace.tsx`, `WorkspaceLive.tsx`; `dashboard/app/api/workspace/route.ts` | Row decisions, gate tags, the live band and its API |
| `drafting/worker.py`, `ledger/queries.py`, `ledger/migrations/024_step_progress.sql` | Closing drafts of closed calls; recording a step's phases |

### In Progress
- David is testing PRO-922 to PRO-927 and PRO-929 on the live dashboard; his words go on each ticket as its observation.

### Blockers
- None

## Session: 2026-12-02

**Date**: 2026-12-02
**Focus**: Shaun's round of dashboard updates, built and live; the color team plan and its first three steps; the Register's dates

### What Was Done
- Shaun's round, #204 to #214 (PRO-889, PRO-891 to PRO-900): Home is three cards and records nothing; Calls, Top 10 is the live ranking by fit; Drafting has the seven-gate review stage, a blocker and Stop (migration 023, applied); Results counts each submission once, with the period's measures, a result filter and a quarter chart; Automation leads with Fit review. Package, answers and where the code differs: docs/design/shaun-round/.
- docs/plans/color-team.md rewritten around the seven gates of Shaun's white paper (#215, PRO-890); the paper stays out of the repo.
- Color team steps 1 to 4 and the Blue team, Red team, Gold team and White glove gates (#219 onward, PRO-903 to PRO-911): the Blue team reviews Alignment's win themes; the two evaluators score as the Red team, recording deficiencies; the Gold team recommends submit, fix first or no-bid after Reviews; the White glove reviews delivery at the end of Final checks; each role's prompt in `drafting/roles/`; the Outline ends with a Pink team review; the First draft splits among technical, management and past performance writers when the outline gives them sections, and the Outline card names each section's writer. Step 4 (PRO-907): the Pink team's review moves the draft's review stage forward to Pink team.
- Register: the undated rows whose folder names carry a date got it in the sheet, with David's OK, then a sync (PRO-897). The sync steps give a draft's folder no starter row (#216, PRO-901) and name it as a draft (#217, PRO-902).
- Linear's GitHub link does not track this repo's PRs: tickets go to In Review and Merged by hand, with the PR attached.

### Key Decisions
- David, 2 Dec: option A Home; the live ranking; ruled out calls left out of the pool; 7-day windows for the pool card and Fit review; one won; win rate over won plus lost; no dollar figures; calendar quarters; anyone signed in rates; Show top's team default of 10; Pursue records the decision only. All in shaun-round/ANSWERS.md.
- Color team (David, 2 Dec): the Pink team is a pass inside Outline, and the volume writers take the same shape inside the First draft. Step 4 then let a built gate move the review stage itself, forward only (PRO-907).

### Key Files Modified
| File | Change |
|------|--------|
| `dashboard/lib/ranking.ts`, `outcomes.ts`, `fitreview.ts`, `stages.ts` | The round's rules, node-tested |
| `dashboard/components/HomeCards.tsx`, `Results.tsx`; `dashboard/app/fit-review/page.tsx` | Home, Results and Fit review |
| `ledger/migrations/023_review_stage_and_feedback.sql` | Review stage, blocker, call_feedback |
| `docs/design/dashboard-design-spec.md`, `docs/DASHBOARD.md`, `docs/STATUS.md`, `docs/plans/color-team.md` | Spec, guide, status, plan |
| `drafting/roles/`, `drafting/write.py`, `dashboard/components/StepScreens.tsx` | Role files, the Pink team pass, the volume writers, the Writer column |

### In Progress
- PRO-897 (Blocked): the submitted dates of three Vulcan SOF rows, from David or the Vulcan portal; then sync.
- Shaun refines which call types go in each ranking tab (RK2). PRO-889 to PRO-911 are Merged; Done is David's after he observes them. The color team's open questions are in the review doc's Decisions checklist for Shaun.
- No pursuit has reached the Outline yet: the first to get there is the first live run of the Pink team, the stage move and the volume writers.

### Blockers
- Unchanged: PRO-477 waits on Alec; the Gmail API grant waits on a Workspace super admin.

## Session: 2026-11-29

**Date**: 2026-11-29
**Focus**: The gate review for one DSIP Release 2 pursuit; how DSIP topic questions work

### What Was Done
- A review pack for one Release 2 pursuit waiting at Go or no-go: the Writer's 10 Nov brief rechecked against the live Company Reference, updated dated conditions, and questions for the topic authors for David to send. It stays local in data/dsip/, with a pointer in data/tasks/decisions-2026-11-18.md.
- `docs/research/explorations/2026-11-29_dsip-topic-questions.md`: when topic authors may be emailed, when DSIP Topic Q&A closes, the 2027 release dates, and what the BAA already answers.
- No code changes.

### Key Decisions
- None new.

### Key Files Modified
| File | Change |
|------|--------|
| `docs/research/explorations/2026-11-29_dsip-topic-questions.md` | New |
| `docs/research/INDEX.md` | Its row |

### In Progress
- David: send the questions by 1 Dec (pre-release contact ends when Release 2 opens on 2 Dec), then apply the three Release 2 gates on the dashboard; none was applied on 29 Nov.

### Blockers
- Unchanged: PRO-477 waits on Alec; the Gmail API grant waits on a Workspace super admin.

## Session: 2026-11-19

**Date**: 2026-11-19 (the evening of 18 Nov, after the nine-task entry below)
**Focus**: The fit score's rules on Fit ratings, closed calls off the open lists, DSIP go/no-go work

### What Was Done
- #199: Fit ratings has "How the fit score works" (weights, bands, what rules a call out, the caps); tests/test_fit.py keeps its numbers equal to review/fit.py's.
- #201: a call is closed when flagged or past its deadline. Closed calls leave this week's Top 10, Needs review, the Unsure view and the Open filter, and stay in the ledger and on All calls.
- DSIP go/no-go work for David on Release 1 and the Release 2 pursuits. The decisions and notes stay local in data/tasks/ and data/dsip/, not in this public repo.
- Task 8 done by velocity-bd-team-ac (6c68365 on the local PRO-477 branch).

### Key Decisions
- A closed call never leaves the ledger; only the open lists drop it (David).

### In Progress
- David applies the Release 2 go/no-go gates on the dashboard; the local notes list them.

### Blockers
- PRO-477: Alec. Gmail API for sign-in codes: a Workspace super admin.

## Session: 2026-11-18

**Date**: 2026-11-18 (beside the two 18 Nov entries below)
**Focus**: Screening the strong DSIP topics, Direct to Phase II on fit, PRO-477's hosting plan

### What Was Done
- The first live DSIP scan (run 105, 16 Nov) stored 105 topics. A screen of the 12 that fit called strong found none worth pursuing. Each is Not relevant under David's name, with its reason as the note, so the judges learn from it:
  - Release 1 (closes 25 Nov): DV001, DV012 and DV003. All three are Direct to Phase II, and each fails the prior-work gate.
  - Release 2 Phase I (closes 6 Jan): seven were too specialized or mostly hardware. NV501 (USSF damage assessment analytics, $150K, 3 months) got a full alignment and was a no-go, because its core is sensor fusion. Its rules are saved locally in `data/dsip/nv501/`.
- #185: a Direct to Phase II call scores at most 69 (possible) on fit, with the reason in its fit line. 12 undecided DSIP topics moved from strong to possible.
- PRO-477: `docs/plans/pro-477-hosting.md` is on the local branch (6c68365). It covers what still runs on the scan PC, the stage 2 plan, and every open value for David and Alec (Task 8 from the dashboard session).

### Key Decisions
- Direct to Phase II is possible at best on fit: it needs Phase I-level work Velocity did itself, and no tag shows that.
- DSIP topics get a quick read against their hard gates (prior-work proof, STTR partner, ITAR paperwork) before any full alignment.

### In Progress
- PRO-477 waits on Alec: the questions, the tfvars PR and secretVersionAdder. The plan page lists every open value. The branch stays unpushed.
- The 92 calls no judge has named the main work of are with velocity-bd-team-cb (`--rejudge-open`).

### Blockers
- PRO-477: Alec.

## Session: 2026-11-18

**Date**: 2026-11-18
**Focus**: The nine dashboard tasks from the 9 Nov review with Shaun, one PR each (task list and decisions kept locally in data/tasks/)

### What Was Done
- Task 1 (#186): the Decide menu says Saving, comes back to the row and says Saved; a repeat is Already saved. On 9 Nov the Pursue had saved on the first click; only the feedback failed.
- Task 2 (#188): Start the draft shows Asking Claude from the click and holds Start until the suggestion lands; errors offer Retry.
- Task 3 (#189): Fit ratings gets Find and Sort; the slider says Saved; a failed save shows at its row; the Scans card's date no longer breaks.
- Task 4 (#190): Why this score in the reasons panel; Grok's reason beside Claude's on Home. #190's `judge` class stacked Home's headers for about an hour; #191 fixed it with an alignment test.
- Task 5 (#192): Good pick? on Home's Top 10 and Automation's Top 10 reviews; migration 022 applied to the live ledger (David's OK).
- Task 6 (#193): Scans shows each portal's newest scan and its share of the Top 10 ([analysis](../../research/analysis/2026-11-18_portal-mix-and-duplicates.md)).
- Task 7 (#195): docs/plans/color-team.md, a proposal only. Task 9 (#196): Home's Top 10 line from the data; picks closed since are marked.
- Test fixes #187 and #194; Next.js 16.4.6 (#197). The live container was rebuilt after each merge.

### Key Decisions
- The Top 10 keeps the 6 Nov ranking; rating a pick is kept apart from deciding it; Fit's note box stays three lines (David).
- No source merging until a call turns up on two portals; none has since 24 Oct (David).
- Task work runs in the worktree C:\Projects\velocity-bd-team-tasks, so the scan PC's checkout stays on main.

### In Progress
- Task 8: velocity-bd-team-ac is to add three docs to its unpushed PRO-477 branch (what runs on the PC, a stage 2 plan, the open values); no reply yet.
- Shaun's written Top 10 feedback has not arrived; it becomes new tasks.

### Blockers
- PRO-477: Alec. Gmail API for sign-in codes: a Workspace super admin.

## Session: 2026-11-18

**Date**: 2026-11-18 (covers 16 to 18 Nov, the session beside the one below)
**Focus**: Ask Grok docked beside the page, Decide menu (reasons, Unsure, umbrella tag), Vulcan SOF scanning again, fit ratings

### What Was Done
- Ask Grok docks at the right and the page narrows beside it. It lives in the root layout, so it stays open across pages and reloads (#170), and its left edge drags to resize, kept per browser (#171).
- Decide menu:
  - six more Not relevant reasons from David's notes on the week's Top 10 (#173);
  - changing your own decision from the review queue now changes the call (#174);
  - Unsure holds a call for the team, with its own view on Calls (#176, migration 020);
  - Umbrella announcement only is a listing tag (call_tags source `team`, migration 021), and Needs review leaves out umbrellas and announcements (#180).
- Vulcan SOF run 103 failed: Vulcan asked for an emailed code for the first time, and Gmail rejected the app password.
  - A refused mailbox now ends the wait with a clear error (#177).
  - A Gmail API backend through the service account is built (#179) but off: it needs a super admin's grant.
  - David made a new app password.
  - Vulcan had also redesigned its pages, so each call is now read from the call feed its page loads (#183). Run 107 read 60 calls, ids kept, no deadline lost.
- Ledger changes at David's approval:
  - migrations 020 and 021, each dry-run first;
  - E-ICAM, JVCC and ERIS set to Not relevant (the #174 bug had left them at pursue);
  - TRANSCOM AoI 901's newest note set to Cyber or enterprise IT;
  - DAF 27.BZ Release 2's decision cleared;
  - fit ratings: INDOPACOM core, jadc2 and c4isr neutral.
- Re-judge: the unscored, undecided calls are all closed, which `--rejudge-open` skips by design. Grok judged the one open call.

### Key Decisions
- Unsure is a vote, never the call's decision; nobody is scored against it. Umbrellas and announcements are not rated, whoever tagged them.
- Vulcan is read from its call feed, not the page text. Dates keep the stored Mountain-time form, and a call keeps its type while that is still one of its objectives.
- Sign-in codes on GKE: the Gmail API through the service account (decisions/2026-11-16_sign-in-code-mailbox.md). An app password is used meanwhile.

### In Progress
- Gmail API for codes needs a Workspace super admin: Gmail API on in project velocity-bd-team, and gmail.readonly for the service account in domain-wide delegation (RUNBOOK). Then uncomment OTP_GMAIL_ACCOUNT in .env.
- On GKE, keep data/vulcan_sof/cookies.json on a persistent volume, or Vulcan asks for a code on every scan.

### Blockers
- Gmail API for codes: a super admin.

## Session: 2026-11-16

**Date**: 2026-11-16 (covers 15 to 16 Nov)
**Focus**: PRO-477 move to Velocity's cluster, notes that save themselves and sit beside each vote, DSIP topics as calls, fit scoring fixed

### What Was Done
- PRO-477 stage 1 (dashboard on the production cluster, ledger still on Supabase) is built on the local branch `david/pro-477-host-the-dashboard-on-gke-with-alec` (worktree `C:\Projects\velocity-bd-team-pro-477`). It stays unpushed until Alec answers the public-repo question. The infra tfvars PR waits on his review. His 11 questions are in `data/hosting/questions-for-alec.md` (local).
- A note under Add a note saves itself as it is typed, under the signed-in name, with no decision needed (#172). Each person's notes show beside their vote on hover, focus or click, which replaces the Notes panel (#175).
- DSIP (#178) makes each DoD SBIR/STTR topic a call (`dsip-<topic>`):
  - Read from SBIR.gov's copy, because DSIP's robots.txt bars every robot, AI browsers included.
  - DSIP DOCX files a person drops in `data/dsip/inbox` cover releases SBIR.gov misses.
  - A new PORTAL `watch` hook alerts on any open cycle with no topics.
  - First live run (105): 102 new topics, Claude 9 yes, 26 maybe, 67 no; Grok 14 yes, 5 maybe, 83 no.
- Fit scoring: no scan had scored fit since a12a71d (6 Nov, a missing import). Fixed (#181), then `--fit-scores` re-scored 477 of 569 calls. DSIP has 26 strong.

### Key Decisions
- No robot on DSIP (PRO-536 stands). On 16 Nov SBIR.gov had all 79 Release 2 topics and none of Release 1's 23, hence the drop folder and the watch.
- DSIP keeps every topic for both judges, with an empty blocklist: the shared one drops topics that mention repair.
- An autosaved note edits its own line. A decision that carries the typed note replaces that line, so the judges still read "reason: note".

### In Progress
- PRO-477 waits on Alec: his answers, the tfvars review and secretVersionAdder. Then push the branch and deploy.
- Three strong DSIP Release 1 topics (DAF27TZ01-DV001, DAF27BZ01-DV012, DAF27TZ01-DV003) close 25 Nov and are not assessed yet.
- 92 reviewed calls had no fit score because no judge named their main work. Resolved 18 Nov: every undecided one is closed (see the entry above).
- The open items from 10 Nov below still stand.

### Blockers
- PRO-477: Alec.

## Session: 2026-11-10

**Date**: 2026-11-10 (covers 9 to 10 Nov)
**Focus**: Top bar themes from Claude Design, Deep field's planets and meteors, faces beside names, a DSIP topic screen

### What Was Done
- Draft request kind retired; a draft starts from Start the draft (#161). Pictures or initials beside names on votes, notes, Changed by and Working with (#162). An unknown call's draft page answers 404 (#163).
- Top bar themes from the Claude Design handoff: Deep field (default), Line clear, Ground drift, picked in Profile settings (migration 019 `profiles.bar_theme`, #164). Stars and craft blend with lighten so overlaps never add up behind a label (#165).
- Deep field gains planets: a random sky each visit, rocky, banded, storm or ice, with rings, gas clouds or moons (#166). Then shooting stars, meteor showers and comets at random (#167). Layout and events live in `dashboard/lib/sky.ts`.
- DSIP 27.BZ, 27.BX and 27.TZ: all 102 topics screened against the Company Reference (2 Strong, 4 Moderate; nothing strong in Release 1). Three Navy Release 2 topics (NV021, TZ-NV012, TZ-NV011) added by hand as `DSIP` calls (run 92) and pursued as pursuits 2 to 4; all three wait at go/no-go. How: docs/research/explorations/2026-11-10_manual-call-to-pursuit.md.

### Key Decisions
- Every part of a theme stays at or under 22% ink, so silver labels keep 4.5:1 (worst measured 4.55:1).
- Deep field is everyone's default, Shaun included; choosing it saves an empty value, so a new default moves everyone who has not picked another.
- The company design system bundle (`docs/design/topbar-animation/_ds/`) is gitignored; only `handoff/bar-themes` is committed.
- David holds all three DSIP gates and the two Release 1 AFWERX pursuits open; no topic-author questions for these topics.

### Key Files Modified
| File | Change |
|------|--------|
| `dashboard/components/bar-themes/` | The three themes, planets, meteors, the shared clock |
| `dashboard/lib/barthemes.ts`, `lib/sky.ts` | Theme ids and copy; planet sky and sky events |
| `ledger/migrations/019_bar_theme.sql`, `dashboard/proxy.ts` | Theme column; 404 for unknown drafts |

### In Progress
- David is watching Deep field and may ask to tune `PLANETS` or `METEORS` in `lib/sky.ts`.
- Go/no-go open on pursuits 2 to 4 (DSIP, due 6 Jan 2027) and on pursuit 1 (AFWERX Release 1, due 25 Nov). The screen and shortlist are local in `data/dsip/`.
- Drive fixes for David: 02 Products PR-11 says VALKYRIE "proposed" while the Register says won; the training-assistant result rests only on PE-04's bio.
- Still unrated on `/fit`: INDOPACOM, `jadc2`, `c4isr`. The Unison CUI addendum was due 12 Nov; its status was not checked this session.
- Linear catch-up notes for #109 to #167 wait in data/linear/catchup.md until Linear writes resume.

### Blockers
- None.

## Session: 2026-11-09

**Date**: 2026-11-09 (covers 7 to 9 Nov)
**Focus**: Listing kinds, Ask Grok, draft suggestions, the Fit ratings page reworked, and profile pictures

### What Was Done
- Listings are Call, Umbrella or Announcement (migration 015, #139); Home's Top 10 has a second tab for umbrellas and announcements to watch (#140). PR #119 merged.
- Ask Grok: a chat panel on every page, answered by `run.py --assistant` (migration 016, #141 to #143); it may propose keyword changes, re-reviews and scans for a person to approve (#146).
- Start the draft's Suggest: Claude recommends the format, approval mode, direction and Builds on picks (migration 017, #144, #145).
- Fit ratings: Automation opens on it (#147); sliders from Never to Core (#148); primary focus inside Calls, header tooltips (#149, #150); Rating and note second, notes save as typed, three lines tall (#151, #152); Work renamed Capability area (#153); fit reasons say primary focus, 296 calls rescored (#154); one section per tab (#155); bigger row names (#156).
- Profile settings: upload a picture (migration 018 `profile_pictures`, re-encoded with sharp, #157); every change saves as it is made (#158).
- A brief for Claude Design to ideate a looping top bar animation: `docs/design/topbar-animation` (#159).

### Key Decisions
- The Top 10 is calls only; umbrellas and announcements go to the watch tab.
- Ask Grok answers from the ledger and the Drive facts minus SENSITIVE items; anything it proposes waits for a person. `ASSISTANT_DAILY_USD` caps Ask Grok and Suggest together.
- Pictures sit in their own table so Reset to defaults keeps them; the server re-encodes every upload.
- Test servers run with `DASHBOARD_DB_MAX=3`: the pooler holds 15 clients (#150).

### Key Files Modified
| File | Change |
|------|--------|
| `assistant/`, `drafting/suggest.py`, `run.py` | Ask Grok, its proposals, draft suggestions |
| `dashboard/app/fit/page.tsx`, `dashboard/components/Fit*.tsx`, `TopTabs.tsx` | Fit ratings page |
| `dashboard/components/AskPanel.tsx`, `StartDraftDialog.tsx` | Ask Grok panel, Suggest |
| `dashboard/components/AutoSaveForm.tsx`, `PictureField.tsx`, `Avatar.tsx`, `app/api/picture/` | Profile autosave and pictures |
| `review/fit.py`, `review/tags.py` | Listing kinds, fit reason wording |

### In Progress
- David is testing Ask Grok, Suggest, `/fit` and pictures; the top bar brief waits for a Claude Design run, then a build from that folder.
- Still unrated on `/fit`: INDOPACOM, `jadc2`, `c4isr`. The draft request kind still says "Writer not built yet".
- Due: the Unison CUI addendum on 12 Nov; a person must read the AFWERX cycle topics by 25 Nov.
- Linear catch-up notes for #109 to #159 wait in data/linear/catchup.md until Linear writes resume.

### Blockers
- None.

## Session: 2026-11-06

**Date**: 2026-11-06 (covers 4 to 6 Nov)
**Focus**: Scans post a summary, pursued calls in Linear, a faster dashboard, and a fit score from the team's ratings with both judges re-run on the open queue

### What Was Done
- Scans: `--hold-slack` (#110); a scan posts its summary and no card per call (#115); a cut answer is retried (#118). The SAM.gov role works: a first full scan made 305 requests.
- Linear: each pursued call gets an issue in Pursuits, moved as the call moves (#116, #117, #120).
- Dashboard: Needs review and All calls at 100 rows, pages answer at once (#111, #112, #121, #123, #124); decide from Home (#122); Not relevant asks why (#125, #126). Slop check counts long placeholders (#113, #114).
- Fit score (PRO-487): each judge names a call's main work and calls score 0 to 100 from the team's ratings (#127); short keywords match whole words and both judges' no caps a call at weak (#128); shown on the dashboard (#129); ratings changed on `/fit` in Automation (#131); an INDOPACOM tag and a fix to Vulcan's SOCOM tag (#132). Migrations 013 and 014 applied live; rule tags refreshed on 61 calls.
- Both judges re-ran all 258 open calls ([evidence](../../research/analysis/2026-11-06_fit-score-against-judges.md)).
- Top 10: a judge's yes ranks first, and inside each group calls due within 60 days come first (#133, #135). The judges' examples drop Claude's reasoning where the team decided otherwise (#134), and David's four per-call reasons are stored on those calls.

### Key Decisions
- Ratings live in the ledger and never in the repo. Do not run `--load-fit-ratings` again: it replaces changes made on `/fit`.
- The score rates a call's categories, not what the listing asks for, so verdicts lead the Top 10; Needs review stays best fit first (David, 6 Nov).
- A Never rules a call out only on its main work, type or NAICS code.

### Key Files Modified
| File | Change |
|------|--------|
| `review/fit.py`, `review/reviewer.py`, `review/tags.py` | The score, main work, the judges' profile, tag rules |
| `review/feedback.py` | Examples show reasoning only where it agrees with the decision |
| `assistant/tools.py`, `dashboard/lib/queries.ts` | RANKING and Home's live ranking |
| `dashboard/app/fit/page.tsx`, `dashboard/lib/fitratings.ts`, `dashboard/lib/fit.ts` | The Fit ratings page and the score on call rows |
| `linear/`, `slack/sink.py`, `run.py` | Pursuits sync, summary-only scans, new run flags |

### In Progress
- Grok updated the stale Company Reference items in two passes (6 and 7 Nov); each was checked live and landed as written.
- David to rate the new INDOPACOM tag and the `jadc2` and `c4isr` keywords on `/fit` (unrated counts as Neutral).
- The AFWERX cycle listings close 25 Nov and left the Top 10. DSIP forbids automated access, so a person has to read the topics.
- Linear catch-up notes for #109 to #135 are kept locally in data/linear/catchup.md until Linear writes resume.

### Blockers
- None.

## Session: 2026-11-04

**Date**: 2026-11-04 (covers 30 Oct to 4 Nov)
**Focus**: The Writer on Claude with Velocity's facts read live from Drive, the page budget, the 02 Submissions rename, and a drafting trial against a past winner

### What Was Done
- Writer: back on Claude (#95), room to think (#96), the whole draft read at every step (#98).
- Facts: read live from 01 Company Reference at every step, with NEEDS FACT and Facts used notes (#99), sent first in every call from the prompt cache (#101); CLAUDE.md and docs/velocity-knowledge.md point sessions at them (#100). The three nearest past bids feed the Outline and First draft (#102).
- Page budget at 350 words a page, placeholders not counted (#103), checked again at the Submit gate (#104) and on Check again (#106).
- Final checks applies what its compliance re-check can fix in place (#107); the First draft proposes a target for each success measure (#108).
- Library: newer Register values (#97, migration 011 applied) and the submissions folder renamed 02 Submissions (#105); the Register synced to the live ledger on 30 Oct (74 rows) and 4 Nov (78).
- Trial on a past winning SBIR topic, scored on eleven criteria: 36 (29 Oct), 39 (1 Nov), then 41 and 42 (4 Nov) against the winner's 42. Scores and drafts are in a private Claude Doc.

### Key Decisions
- The Writer drafts with Claude Sonnet 5.5 (David, 29 Oct).
- No fact value enters the repo; Drive file ids may (David, 1 Nov).
- Placeholders do not count against the page budget, and a twentieth over still fits.

### Key Files Modified
| File | Change |
|------|--------|
| `drafting/write.py` | Page budget, tightening, Page fit, in-place re-check fixes, targets rule |
| `drafting/facts.py`, `drafting/past_bids.py`, `drafting/llm.py` | Facts from Drive, past bids, prompt cache |
| `drafting/drive.py`, `dashboard/lib/pastwork.ts`, `dashboard/lib/proposals.ts` | 02 Submissions |
| `library/register.py`, `ledger/migrations/011_not_submitted.sql` | Register values |

### In Progress
- Five Company Reference items are still open in Drive (private gaps doc). Linear catch-up notes for #95 to #108 are kept locally in data/linear/catchup.md until Linear writes resume.

### Blockers
- The SAM.gov key allows 10 requests a day until its account gets a role in Velocity's registration (CF-38, PRO-529).
- The AI slop scanner misses placeholders longer than about 210 characters; the placeholder sweep catches them ([investigation](../../research/investigations/2026-11-04_slop-scanner-long-placeholders.md)).

## Session: 2026-10-25

**Date**: 2026-10-25
**Focus**: Dashboard redesign brief for Claude Design: spec, snapshot, build prompts and the Velocity Theme, in the repo

### What Was Done
- Redesign brief: a design spec of every dashboard requirement and decision (IDs Q1 to B9, the theme's fit, open questions), a static snapshot of the seven pages on public-portal data with sample votes by Analyst A and Analyst B, and six build prompts (0 for Claude Design, 1 to 5 for Claude Code).
- Claude Design runs on the Velocity login, which cannot open David's personal artifacts, so the brief moved into docs/design with the Velocity Theme (PR #51, PRO-559); `tests/test_design_brief.py` checks that every link resolves and nothing written has a dash. The spec and prompts Claude Docs now point at the repo.

### Key Decisions
- The theme zip's example text came from an internal slide deck; the public copy uses this project's own text and writes ranges with "to". The snapshot went in as captured (David).
- The repo copies are the ones to keep current. A finished design comes back as an export in docs/design/redesign/ by pull request, because Claude Code cannot open designs on the Velocity login.

### Key Files Modified
| File | Change |
|------|--------|
| `docs/design/` | Index, spec, build prompts, snapshot pages and screens, velocity-theme |
| `tests/test_design_brief.py` | Parts exist; markdown, HTML, font and GitHub links resolve; no dashes |
| `AGENTS.md`, `docs/STATUS.md`, `docs/DASHBOARD.md` | Point at docs/design |

### In Progress
- David runs prompt 0 in Claude Design; prompts 1 to 5 then build the design, one PR each.
- Monday: check Sunday's 22:00 run, the first to read SAM.gov and to tag new calls in the review.
- Still open from 24 Oct: SAM.gov role (PRO-529), hosting with Alec (PRO-477), NSTXL member sign-in (PRO-531), shared portal account (PRO-509), Register judgment columns (PRO-480).

### Blockers
- AI vendor clearance (PRO-473) is still open. SAM.gov allows 10 requests a day until the role is approved.

## Session: 2026-10-24

**Date**: 2026-10-24 (covers 20 to 24 Oct)
**Focus**: Ten new portals and the first full scan, two judges and the review queue, the dashboard's hosting container, Proposal Register, drafting gates

### What Was Done
- Portals: SSC Front Door (PR #15), SAM.gov (#22, Yukon prior art #21), NSTXL (#23), DIU (#24), AFWERX (#26), SpaceWERX (#28), DOE SBIR (#32), NASA Forecast (#33), Space Florida (#34), APFIT (#35); IARPA (#27) and TRMC/JMETC (#36) through SAM.gov searches. AFWERX and SpaceWERX share `portals/shared/funding_list.py`. BidNet is built but shelved, unmerged, on `bidnet/adapter` (PRO-544).
- Judges and queue: each judge's verdict kept (#11), judges scored against people's decisions (#13), everyone decides every call during training (#14).
- Dashboard: filter panel (#8), Monday brief with a Top 10 (#16), container with Google sign-in through IAP (#20), portal details on call rows (#25, #31, #37). Slack Monday summary (#9); weekly scan on Sunday night (#10).
- Drafting and library: drafting port (#2), a person writes each opening (#17), slop check gate (#18), Proposal Register sync (#19). Flaky assistant test fixed (#29).
- 24 Oct: a dry run of all eleven portals passed, then David started the first full scan a day early: 32 cards (Claude 2 yes, 30 maybe). NSTXL and Front Door ran past their fetch limit because every ledger query opened a new Supabase connection; one reused connection per thread fixed it (#39, PRO-550, 585 to 183 ms a query). Checking its rows on the dashboard led to clearer NASA contacts, set-asides and empty due cells (#40, PRO-551), and every page now fits the window with 24px each side, checked by `tests/test_dashboard_layout.py` against a running dashboard (#42, PRO-552). Review doc for Shaun ("BD Automation Review") is current; its Decisions section lists what waits on him.
- 24 Oct, later: choosing a name under "Deciding as" applies at once, with a Clear User Selection button (#44, PRO-553); a vote's notice says the call left your queue and links to everyone's votes (#45, PRO-554); a Settings dialog picks each table's columns per browser, Tier hidden by default (#46, PRO-555); tags from `review/tags.yaml` on every call, by rules, Claude and Grok (#47, PRO-556; backfill: 183 calls by rule, 121 by each judge), shown under titles with a Tag filter (#48, PRO-557); the filter panel became a bar above the table, and headers sort and filter (#49, PRO-558). A two-person voting demo ran on a throwaway Docker database and was removed.

### Key Decisions
- No getting around a site's block: DSIP (robots.txt) gets cards linking its topic search (PRO-536); IARPA (403) and TRMC (no public listings) come through SAM.gov office and title searches (PRO-537, PRO-548); BidNet (AWS bot challenge after a few requests) is shelved (PRO-544).
- One SAM.gov key with an entity role, not rotated keys (PRO-529). A Front Door repost of a SAM.gov notice is stored once, first copy wins (PRO-525). SAM.gov's v2 search ignores `subtier`; offices are searched by `organizationName`.
- SpaceWERX keeps STRATFI and TACFI notices and AFWERX drops them, until Shaun says whether Velocity holds a Phase II (PRO-538). DOE SBIR and APFIT keep every listing for the judges, since a rejected row is never filtered again.
- Since 24 Oct David's standing rule: PRs are merged without asking once verified.
- A contact links to its address only when a word of the name is in it: NASA's forecast pairs one person's name with another person's address on some rows (PRO-551).
- Tags: David approved the list (one type, plus work, customer and access tags; the customer catch-all is "Other buyer"). Rules set what a call's data makes certain and both judges tag on a TAGS line of their review answers, so no extra model calls. The pipeline copies the list into the ledger's `tag_list` so the dashboard never reads review files (AGENTS rule 1).

### Key Files Modified
| File | Change |
|------|--------|
| `portals/` | ten adapters, `shared/funding_list.py`, SAM.gov office and title searches |
| `dashboard/`, `review/`, `drafting/`, `library/` | Filters, brief, container and IAP, portal details; judges; drafting gates; Register |
| `ledger/db.py` | One Postgres connection kept per thread across transactions (PRO-550) |
| `review/tags.yaml`, `review/tags.py`, migrations 006 and 007 | Tag list, rules, `call_tags` and `tag_list` (PRO-556, PRO-557) |
| `dashboard/components/` | FilterBar, HeaderCell, MenuController, SettingsDialog, ViewerPicker (PRO-553 to PRO-558) |
| `docs/` | STATUS, RUNBOOK, LEDGER_SCHEMA and OWNERS for each portal |

### In Progress
- Monday: check Sunday's 22:00 run, the first to read SAM.gov (24 Oct's 10 requests went to the dry run) and the first to tag new calls in the review, and its SAM.gov rows on the dashboard.
- SAM.gov role for David's key, waiting on Velocity's entity administrator, then the first full ingest (PRO-529). Hosting with Alec (PRO-477), NSTXL member sign-in (PRO-531), shared portal account (PRO-509), Register judgment columns (PRO-480).

### Blockers
- AI vendor clearance (PRO-473) is still open. SAM.gov allows 10 requests a day until the role is approved.

## Session: 2026-10-19

**Date**: 2026-10-19
**Focus**: Pipeline GitHub token, Proposal Library naming and Drive layout, progress update and Linear project, public repo, quieter schedule

### What Was Done
- Fault reports file with the pipeline's own classic token, `BD_GITHUB_TOKEN` (PRs #3, #4; renewal in RUNBOOK "GitHub token").
- The past-submissions collection is now called the Proposal Library everywhere (PR #5). Drive folder "BD Proposal Library" laid out, with folders for Vigilant Eagle 27 and Northern Edge 27.
- Progress update for Shaun (Claude Doc "Velocity BD Progress Update") and Linear project BD Automation, issues PRO-473 to PRO-483.
- Repo made public after a scan of every commit found no credentials.
- Scheduled tasks run in a hidden console; approved requests run at 12:07 and 17:07 (PR #6, PRO-483).

### Key Decisions
- Classic token: fine-grained tokens would need the org to allow them for members.
- Public repo (David): commits, PRs and issues are world-readable, approved fault reports included (AGENTS.md rule 9).
- The dashboard will be hosted on a Velocity domain (PRO-477), not shared from David's PC.
- Hidden consoles over pythonw or S4U: docs/research/decisions/2026-10-19_hidden-task-windows.md.

### Key Files Modified
| File | Change |
|------|--------|
| `run.py`, `config.py` | Pipeline GitHub token (PR #3) |
| `scripts/install-schedule.ps1` | Hidden consoles, requests twice a day (PR #6) |
| `docs/RUNBOOK.md`, `docs/STATUS.md`, `AGENTS.md` | Token, schedule, public repo |

### In Progress
- Drafting port, PR #2: waits on David's read of the sample draft (PRO-474).
- Proposal Library: dates for JATF-26 and Tactical Edge PNT, files into folders (PRO-480), then phase A (PRO-475).

### Blockers
- Vendor clearance (PRO-473) blocks the Grok assistant (PRO-476) and the knowledge base (PRO-478).
