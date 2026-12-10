# BD Dashboard Design Spec

25 Oct 2026, David; revised 26 Oct for Home and the four sections, 28 Oct for the handoff, and 2 Dec for Shaun's round

Every requirement and decision behind the Velocity BD triage dashboard as of 26 Oct 2026, written as a brief for redesigning it in the Velocity Theme design system. A redesign keeps every requirement here; how each one looks is open. On 26 Oct the seven pages became four sections, Home, Calls, Proposals and Automation (section Pages); on 27 and 28 Oct Claude Design's handoff replaced tabs with view cards and added the proposal workspace (section Proposal workspace). The snapshot still shows the seven pages they come from. On 2 Dec Shaun's round ([shaun-round/](shaun-round/README.md), answered in [ANSWERS.md](shaun-round/ANSWERS.md)) made Home three cards and Calls, Top 10 a live ranking by fit score, and added a review stage on drafts, the outcome measures on Results and Automation's Fit review (sections Home, Calls: Top 10 ranking, Proposals: review stage, Proposals: outcomes and Automation: Fit review).

## Purpose and users

The dashboard is the one place Velocity's BD team decides which government opportunities to pursue. Slack posts a card per promising call and carries the discussion; it never records a decision.

The loop it serves, every week:

1. Sunday 22:00 the pipeline scans 11 portals (Vulcan SOF, SSC Front Door, SAM.gov, NSTXL, DIU, AFWERX, SpaceWERX, DOE SBIR, NASA Forecast, Space Florida, APFIT).
2. A keyword filter keeps likely fits. Claude (claude-haiku-5-5) rates each kept call yes, maybe or no with a one-sentence reason, and Grok (grok-4.7) gives a second verdict.
3. Rules, Claude and Grok tag every call from a set list.
4. People triage on the dashboard: Pursue, Not relevant, Submitted or Dismiss, with an optional note. Every decision feeds the next review's prompt and scores the judges.

People: David and Shaun decide today, and more can be added. While the judges are being trained, everyone decides every call, so each person has their own queue.

The jobs, most frequent first:

- See what needs attention at a glance: calls waiting, the best open calls, deadlines coming up and submissions waiting on a response.
- Triage the week's new calls quickly, seeing why each was flagged.
- Find calls by portal, tag, deadline or verdict, and revisit a decision.
- Follow pursued calls to submission, and see what is still waiting on a response.
- See how Claude and Grok compare with each person.
- Approve or reject the portal assistant's change requests, and check scan health.

David's design goal, 24 Oct: use the space effectively. Long reasons, tags, details and up to eight columns compete for width.

## Pages

Four sections share one top bar: Home, Calls, Proposals and Automation. Pages have no title and no tabs: each section opens on a row of view cards (VC1), and the selected card says which view is open. The bar carries the brand (the Velocity mark and BD Team, David, 28 Oct), the four section links with the current one highlighted, count badges (N3) and the account menu.

| Section | View card | Address | What it shows |
| --- | --- | --- | --- |
| Home | none | / | Three content cards: qualified pipeline, drafting, and submitted and results (section Home) |
| Calls | Needs review | /review | Calls rated yes or maybe that wait for the viewer, with the quick filters Due soon, New this week, Judges agree and Judges disagree (sitewide v2, CV1, SV4) |
| Calls | Unsure | /review?view=unsure | Calls someone held for the team to settle, with who held each (CV7) |
| Calls | Top 10 | /review?view=top10 | Every open call nobody has decided or pursued, ranked by fit score; the first N, 10 by default (section Calls: Top 10 ranking) |
| Calls | All calls | /calls | Every call scanned, rejected ones too, 100 rows a page with Previous and Next, and Showing N of M |
| Proposals | To draft | /proposals | Pursued calls with no draft yet, with the quick filter Closing in 14 days (PV1) |
| Proposals | Drafting | /proposals?view=drafting | Pursuits under way: where each stands, its color team gates and its blocker, with the quick filters Closing in 14 days and Your turn (PV4) |
| Proposals | Submitted and waiting | /proposals/submitted | Submitted calls waiting on a result |
| Proposals | Results | /proposals/results | Decided submissions, recorded here and from the Proposal Register, with win rate by portal (PV6) |
| Proposals | none | /proposals/{call id} | The proposal workspace for one call (section Proposal workspace) |
| Automation | Requests | /requests | Waiting requests with Approve and Reject with a note; Decided (?view=decided), the last 50 with their result (AV2) |
| Automation | Health | /health | Portals scanned, scan problems and the judges against the team; each portal's latest scan, then the run history and the judges' sections as folds (AV3) |
| Automation | Fit settings | /fit | What every call's fit score is built from, each part rated by the team, with Disagreements to review (AV4) |

Past weekly briefs keep a page at /brief, outside the top bar and linked from Home (H4), because Monday's Slack post links there. It shows the week as the Monday 9:00 job posted it: the brief's frozen Top 10, then Pick ratings (#pick-ratings; sitewide v2, AV6), how each person rated that week's picks while Home took ratings, until 2 Dec 2026, and whether they agree, then the Top 10 to watch, then one board per portal, each a content card whose label band links to that portal's calls, with earlier weeks linked at the top.

Addresses that moved answer a permanent redirect, 308, to where their content lives (B4, David, 9 Dec 2026; `lib/moved.ts`): Calls' old views (/review?view=due-soon, new, judges-agree and judges-disagree) and the old judges filter open Needs review or All calls with that quick filter; /proposals?view=closing opens Drafting with Closing in 14 days; /proposals/results?result=waiting opens Submitted and waiting; /runs and /runs?view=problems open Health with the run history unfolded on All runs or Problems; /judges opens Health at the judges; /fit-review opens Needs review with New this week; /top10-reviews opens the newest brief's Pick ratings.

| ID | Requirement |
| --- | --- |
| N1 | The top bar shows four sections: Home, Calls, Proposals and Automation. The current section is highlighted whichever view is open, including the proposal workspace under Proposals. Automation opens on Requests (sitewide v2, AV1, 9 Dec 2026; it opened on Fit ratings from 9 Nov 2026). |
| N2 | Each section opens on a row of view cards in place of tabs (VC1). Each view has its own address, so a link opens the right view (table above). |
| N3 | Count badges on the section links: Calls, calls waiting for the viewer; Proposals, pursued calls with no draft plus workspace steps ready for the viewer; Automation, requests waiting. Each badge has a label saying what it counts. |
| N4 | Old addresses keep working: /review, /calls with its filters, /brief, /requests, /fit, /proposals, /proposals/submitted and /proposals/results each open their view, and an address that moved answers a permanent redirect to where its content lives (Pages). |
| N5 | The account menu sits at the right of the top bar on every page (U1). |
| N6 | Switching view cards within a section keeps the portal, tag and open or closed filters, and resets the column filters and sort to the view's own. |

The rest of this spec calls Needs review the queue and All calls the All calls page. They get the most use and carry most of the requirements below.

## View cards

Every section but the proposal workspace opens on a row of view cards in place of a title and tabs (27 Oct).

| ID | Requirement |
| --- | --- |
| VC1 | A view card shows a label band, a count and one line of description, aligned across the row (the theme's card, `velocity-theme/components/view-cards`). Choosing one changes the table below; the chosen card is marked pressed. |
| VC2 | Counts follow the filter bar: a portal or tag filter narrows every card's count as well as the table. |
| VC3 | Home's three content cards each carry a label band that opens its view: Qualified pipeline opens Calls, Top 10; Drafting opens Proposals, Drafting; Submitted and results opens Proposals, Results (H1). Before 2 Dec Home had five link cards: Needs review, Due soon, Agent update requests, Proposals to draft, and Submitted and waiting. |
| VC4 | A column filter that matches no card's view leaves no card pressed. |

## Home

Home is the landing page: three content cards and the status line (Shaun's round, option A, 2 Dec 2026; before that, five link cards and the Top 10 table). Each reads the ledger live.

| ID | Requirement |
| --- | --- |
| H1 | Three content cards in a row, each with a label band that opens its view (VC3): Qualified pipeline (Calls, Top 10), Drafting (Proposals, Drafting), and Submitted and results (Proposals, Results). Option A of Shaun's round (David, 2 Dec 2026). Before that, five link cards. |
| H2 | Qualified pipeline shows the ranking pool's size split into proposals, RFIs and events (RK1, RK2), the proposals' fit mix by band, and the first five proposals by rank (RK3). Drafting shows the drafts by review stage (RS1), each with its due date, stage and blocker, and names the top-ranked calls nobody has pursued. Submitted and results shows win rate, submission rate, started not finished and waiting on a result (OC1, OC2), with the period menu, and no dollar figure. Before 2 Dec, H2 was the Top 10 table. |
| H3 | A status line under the cards: requests waiting, the last scan's result in words and when it ran, and how often Claude and Grok agree, each linked to its view. |
| H4 | A link to this week's brief and the past weekly briefs (/brief). |
| H5 | Home records nothing (David, 2 Dec 2026). The Top 10 table, its Decide menus and its Good pick ratings left Home: rating new calls moved to Fit review (FR1), and since 9 Dec to the Decide menu, and the Top 10 to watch stays on /brief. Was: Home records the Top 10's decisions, through the Decide menu on each row (David, 5 Nov 2026). |

## Calls: To review

Needs review (/review) is the queue. It lists the calls Claude rated yes or maybe that the keyword filter kept and the viewer has not decided, newest first, up to 500; Due soon, New this week, Judges agree and Judges disagree are quick filters on the same calls (sitewide v2, CV1; views until 9 Dec 2026), and Top 10 is the live ranking (section Calls: Top 10 ranking). Its columns, in order: Call, Votes (each judge's verdict and each person's latest vote: Q3, Q4 and Q8), Description (Q13), AI reason, Due, First seen (hidden by default), Decide. The Tier column is gone; All calls' Filter cell still shows the tier.

| ID | Requirement |
| --- | --- |
| Q1 | Who is waiting: while everyone decides every call (the default), each person's queue holds the calls they have not decided. In shared mode it holds the calls nobody has decided. |
| Q2 | The view cards' counts replace the metric cards (VC1); the Needs review card carries the waiting count with yes and maybe. |
| Q3 | Claude / Grok cell: each judge's verdict as a badge (yes green, maybe amber, no red, not reviewed grey). Grok's reason opens from a why toggle; Claude's reason is the AI reason column. |
| Q4 | Disagreement flags in that cell: judges disagree (amber) when the verdicts differ, and judges: yes vs no (red) when one said yes and the other no. |
| Q5 | Call cell: the title links to the portal's page; under it the details line, then the tags line (section Details, tags and badges). |
| Q6 | Due cell: the deadline in the dashboard's time zone; hover says where it came from; a blank deadline says why in a word or two (section Formats). |
| Q7 | AI reason cell: Claude's one-sentence reason, often 40 to 70 words, the longest text in the row. |
| Q8 | Decided so far (each-person mode only): other people's votes as Name: Decision, nobody yet when none, and a people disagree badge when one said yes and another no. |
| Q9 | Decide cell: a Decide menu listing Pursue, Not relevant, Submitted and Dismiss, each with its word; choosing one records it. When the call has no pursuit, the menu adds Pursue and start the draft, which records Pursue and opens Start the draft (P6). Add a note opens an optional note (up to 2,000 characters). |
| Q10 | After a vote the call leaves the voter's queue. The notice reads, for example, Pursue: PY26.2 TACFI Notice of Opportunity. It has left your queue. See everyone's votes on All calls, with that last part a link to the call on All calls. |
| Q11 | Empty states: No calls match these filters, Nothing waiting for you, or Nothing waiting for a decision, each with a line on when new calls arrive. |
| Q12 | Pages have no lead line (N2): the Needs review card's description says whose calls it holds, and V6 says how several people's decisions combine. |
| Q13 | Description column before the AI reason on every Calls view: the call's description, first 300 characters, up to four lines, in full on hover and on keyboard focus. Text the scanner wrote, not the portal (AFWERX, SpaceWERX, APFIT and the first sentence of NASA Forecast rows), is labelled Scanner summary. A members-only page says Members only. Hidden below 1280px; Table settings can hide it. |
| Q14 | Your decision status in the Decide cell. On a call in the queue that you have not decided, the Decide button has an accent border. In views that mix calls you have and have not decided (All calls), it also shows a needs your decision badge, with due today or due in N days on its own line under it when the call closes within 14 days. Once you decide, that badge becomes You: and your decision, with its time, and the button reads Change. Views that hold only calls waiting for you (Needs review, Due soon, Judges agree, Judges disagree, New this week) show no badge. The row itself is not tinted. |
| Q15 | Retired 2 Dec 2026 with Home's Top 10 (H5): Home's cards open their views (VC3), and Calls, Top 10 is the live ranking (RK3). Was: clicking a row in Home's Top 10 opened Calls, Top 10 with that call scrolled into view, marked with an accent bar and its reasons panel open. |
| Q16 | Every table's body rows lighten on hover. |
| Q17 | On a pursued call with no pursuit, the Decide cell shows Start the draft (P6); on a call with a pursuit, Open workspace with its current step. |

## Calls: Top 10 ranking

Calls, Top 10 is a live ranking by fit score (Shaun's round, David, 2 Dec 2026). The Monday brief, its Slack post and /brief keep the brief's frozen Top 10.

| ID | Requirement |
| --- | --- |
| RK1 | The pool is every call that is open (its portal has not flagged it closed and its deadline has not passed), has a fit score that does not rule it out (David, 2 Dec 2026), has no decision (Pursue, Not relevant, Submitted or Dismiss) and no pursuit, is a call rather than an umbrella or announcement, and has not reached its closing day (David, 8 Dec 2026, A1 of the sitewide v2 package, in place of Shaun's 7 days). A call with no deadline stays in it, and last week's open calls stay in it. |
| RK2 | The pool splits into Proposals, RFIs and Events by type, from one mapping table that Shaun refines (David, 2 Dec 2026). Proposals are solicitations, SBIR and STTR Phase I, Direct to Phase II and solicitations, RFPs, CSOs, BAAs, OTAs (NSTXL's OTA opportunities among them, PRO-951), FAR acquisitions and challenges; RFIs are RFIs, sources sought and market research; Events are industry days, webinars, conferences and events. Presolicitations, special notices and the SBIR and STTR cycles are in no group and rank under All only. Tabs show each group with its count, and All. |
| RK3 | The chosen group ranks by fit score, highest first; ties go to the nearest deadline, then the newest. The view shows the first N: Show top offers 5, 10, 15 and 20, kept in the address (?top=), 10 by default. |
| RK4 | Each row shows the rank, logo, title linked to its portal page, portal and agency, type, deadline and days left, one fit badge and the reasons behind the score. No judge verdicts, votes or Decide menu on this view; Needs review and All calls keep them. |
| RK5 | Each row has an options menu: Give feedback on this rank (a note kept per call and person, in the same table as the fit ratings of calls (FR1), read in the weekly review of the fit ratings), Pursue (records the Pursue decision; the call moves to Proposals, To draft, and no draft starts) and Open on the portal. |
| RK6 | Under the table: how the rank is built, in words, and this week's pool over the last 7 days, as the New this week card counts them (the weekly scan runs Sunday night, so a week from Monday would count its calls as carried over; David, 2 Dec 2026): carried over (in the pool and first seen before them), new (first seen in them), closed (every call that would be in the pool but has reached its closing day) and pursued (pursued in them). |

## Calls: All

All calls (/calls) lists every call the scanner has seen, the filter's rejects included, newest first, 100 at a time with Previous and Next under the table (200 at a time made a 4 MB page; changed 4 Nov 2026). Its columns, in order: Call, Filter, Votes, Description, AI reason, Due, First seen (hidden by default), Decide.

| ID | Requirement |
| --- | --- |
| C1 | A lead line: Showing N of M, Narrow the filters to see the rest when there are more, and how often Claude and Grok agree. |
| C2 | Filter cell: kept, rejected or pending as a badge, the tier (broad tier, tight tier), and for a rejected call the reason (no keyword match, or the blocklist pattern that matched). |
| C3 | Claude / Grok cell: both verdicts with both reasons behind why toggles, and the same disagreement flags as the queue. |
| C4 | Decision cell: the call's decision as a badge, or undecided. With one decision, who made it and when; with several, each person's decision and time, flagged people disagree when one said yes and another no. |
| C5 | Decision control in the same cell, labelled decide (undecided), change (your own decision) or add yours (someone else's): a decision select, an optional note, and Save. |
| C6 | Notes cell: every note on the call with its author and time. Notes come from the dashboard and from Slack thread replies. |
| C7 | Changing a decision here changes the call's decision; the newest change wins on the call, and every person's decision is kept. Add yours keeps both. |
| C8 | A form that is out of date writes nothing: if someone decided or changed the call after the page loaded, the page says what the call is now. |

## Draft and submitted badges

A call being worked or submitted says so wherever it appears (27 Oct).

| ID | Requirement |
| --- | --- |
| DB1 | Wherever a call appears (every Calls view, every Proposals view), a call with a pursuit shows a badge on its own line under its details: draft started, step N while it is being worked, or draft finished once it reaches the Submit gate. |
| DB2 | A submitted call shows submitted and its date instead, wherever it appears. |
| DB3 | The badge is a button that opens a menu: View the draft (or the submission) in Google Drive, View in Proposals, and one line saying who owns it and its step, or who submitted it, when, and when the result is expected. |

## Proposals

Proposals follows a call from Pursue to its result: four view cards (P1), the Start the draft dialog (P6) and the proposal workspace (section Proposal workspace).

| ID | Requirement |
| --- | --- |
| P1 | Four view cards: To draft, Drafting, Submitted and waiting, Results (sitewide v2, PV1). Closing in 14 days, a view until 9 Dec 2026, is a quick filter, beside Your turn and Result overdue where they apply. The filter bar (portals, tag, open or closed, the quick filters and removable chips) and a sortable key column work as on Calls. |
| P2 | To draft: pursued calls that are still open and have no pursuit, nearest deadline first, each with Start the draft. A call that cannot be drafted says why in place of the button: an umbrella or an announcement (PRO-922), closed, or needs the solicitation first (a members-only page the worker cannot read). |
| P3 | Drafting: each pursuit's call (the title opens the portal page and an Open workspace button the workspace, David, 9 Dec 2026, PRO-955; a tag opens the Drive folder), where it stands (its state word and step, with a moving bar while Claude works), its five built color team gates as diamonds with how many passed, its blocker (the owner edits it), and the owner (sitewide v2, PV4). Move to the next gate and Stop the draft sit in the workspace's Add material or stop menu, for the owner (B2). |
| P4 | Submitted and waiting: who submitted it and when, the confirmation number, days waiting and the result expected by date: the date Discovery found in the call for when results are announced, with its source, or 90 days after the deadline when the call does not say. The owner can change it at the Submit gate. Once that date passes the row says result overdue. No news yet moves the date 30 days on. Record result: Won, Lost, Withdrawn or Cancelled by the agency, with an optional debrief note and an optional What to do differently next time, which Results shows and the next alignment check reads; the call moves to Results. |
| P5 | Results: decided results recorded here and past submissions from the Proposal Register, with win rate by portal as a small table; waiting submissions are in Submitted and waiting (sitewide v2, PV6). Since 2 Dec each submission is listed once (a draft filed in the Register shows as its pursuit), with the measures, the result filter and the quarter chart (OC1, OC2). |
| P6 | Start the draft opens a dialog: the format read from the call's type (changeable when the call allows more than one), the mode (Manual, Semi-Auto or Auto), the owner (the viewer), the deadline, optional people to work with (PW24), an optional direction, and optional past work to build on. Its Start button is the person's approval to spend, since a draft takes 20 to 60 minutes and costs money. It creates the Drive folder and starts Discovery. A second pursuit of the same call, an umbrella or an announcement (PRO-922), or a call marked Not relevant, is refused with the reason. |
| P7 | Two workspace actions record the call's decision, through the same guard as All calls (C8): Mark submitted records Submitted, and No-go records Not relevant with its note. Choosing Submitted in a Decide menu on a call with an open pursuit opens its Submit gate instead. |
| P8 | Starting a draft needs the worker (build-plan, Worker). Until it exists, Start the draft says Drafting is not set up yet. |

## Proposals: review stage

Drafts carry a review stage and a blocker, set by hand (Shaun's round, 2 Dec 2026); a built gate's review also moves the stage forward to its gate (PRO-907).

| ID | Requirement |
| --- | --- |
| RS1 | Each pursuit has a review stage, set by hand, and a free-text next blocker. The stages follow Shaun's color team white paper, which David chose on 2 Dec 2026 as the guide for the color team review process and its agents, in its order: Blue team (strategy and win themes), Black hat (competitor assessment), Pink team (plan and compliance), Red team (the full draft, scored), Green team (price and cost realism), Gold team (the submit decision) and White glove (final production). The track ends at Submitted, read from the pursuit's state once Mark submitted records it (P7). A built gate's agent moves the stage to its gate when its review finishes, never backward; the first is the Pink team, at the end of the Outline ([color-team.md](../plans/color-team.md), step 4; PRO-907). |
| RS2 | Proposals, Drafting adds the stage track, the blocker and a button for the next stage to its live columns, which stay (P3): the workspace step and its state, the owner, Open workspace and the Drive folder. Stop closes the pursuit and counts it as started, not finished (OC1). Mark submitted opens the Submit gate (P7) and does not bypass it. The owner moves the stage, edits the blocker and stops a draft, as with the workspace's other actions (PW17). |

## Proposals: outcomes

| ID | Requirement |
| --- | --- |
| OC1 | Three measures, each defined in words on the page, for the chosen period (the last 12 months, the last 90 days, the fiscal year from 1 Oct to 30 Sep, or all time). Win rate is won over won plus lost, from results recorded here and the Proposal Register's outcomes, as today; no answer is not counted as lost. Submission rate is submitted over started, where started is every pursuit created in the period. Started, not finished counts the drafts closed with Stop; a no-go is not counted (David, 2 Dec 2026). |
| OC2 | Proposals, Results adds tiles for those measures and for waiting on a result, a filter by result, and a chart of submitted and won by calendar quarter, beside the live win rate by portal and the Register's past submissions (P5). Results are words: won (one word, with no split into contract to come and contracted), lost, withdrawn and cancelled by the agency as recorded, waiting, and no answer, which is a submission past its result expected by date with no result, or a Register row with no outcome 90 days after it went in. Register rows keep their own outcome words otherwise. No dollar figure appears until a value source exists (David, 2 Dec 2026). |

## Proposal workspace

One page per pursued call, where Claude does each step's work and the owner approves it (27 and 28 Oct). The step names and order are the contract; the worker builds each step from the `drafting/` phases (handoff/docs/build-plan.md, Steps).

| ID | Requirement |
| --- | --- |
| PW1 | The workspace is a page at /proposals/{call id}: a header (logo, title, portal, format, deadline, owner, Drive folder link, then Checklist from step 4 and Show history at the far right), and a stage strip: Qualify, Plan, Draft, Review, Finalize, Submit. |
| PW2 | A step list on the left with each step's state in words: waiting, working, ready, done, failed. Any done step opens read only. The row of a step waiting on its owner carries the card's decisions (PRO-925). |
| PW3 | The steps, in order: 1 Discovery, 2 Opportunity summary, 3 Alignment, 4 Requirements and checklist, the Go or no-go gate, 5 Outline, 6 First draft, 7 Compliance check, 8 Reviews, 9 Final checks, then the Submit gate. |
| PW4 | The open step shows what it is for, what Claude prepared (its file in Drive and the key points), the question for the person, and its actions: Approve and continue, Ask for changes (with a note; Claude redoes the step), Add material, and on steps 1 to 4 Stop here, no-go. Button colours follow their function on hover: green to approve, blue to change or add, red to stop. |
| PW5 | A draft runs in one of three modes, set at Start the draft and changed by its owner at any step from the Progress panel (PRO-969, David, 10 Dec 2026, replacing every step and key gates only). Manual stops after every step. Semi-Auto stops after each color team review, at Go or no-go and at Submit. Auto stops at Submit, and at Go or no-go or Reviews when the work says not to bid. Elsewhere the worker approves the step as the owner's click would, and the history says so. |
| PW6 | Discovery lists its tasks with their state: re-check the call page, download every attachment, find the parent instructions, pull out the key facts (including when results are announced, for P4), compare with past work (starting from Builds on), check for clashes, bring in the dashboard's record, write the Discovery summary. Anything behind a login is listed for the owner to fetch. |
| PW7 | Opportunity summary gives the call's full description and key facts, with Continue to Alignment. |
| PW8 | Alignment gives a verdict and how the call aligns for Velocity (both judges' reasons, people's notes, the past work), with the owner's direction beside Claude's proposed angle. The owner keeps theirs, takes Claude's or writes a new one; the result carries forward, shows again at the Outline, then locks. The step ends with the Blue team's review of the win themes, saved beside the alignment, with its pass or cuts in the card's summary; it moves the review stage forward to Blue team (color team gate 1; PRO-908). |
| PW9 | Requirements and checklist lists the volumes, evaluation, eligibility and keywords, and creates the submission checklist in six parts: registrations and eligibility, required documents and volumes, inputs needed from the owner and the team, formatting and packaging, reviews and approvals, submission (fewer for an RFI or white paper). Each item is specific to the call, cites its source, and has an owner and a due date; items already met start ticked. The step also sets an internal submit-by date one business day before the deadline, with the milestones worked back from it, and lists the questions for the government and the source documents. The checklist is tickable from the Checklist button from then on. |
| PW10 | Go or no-go shows Claude's decision brief: fit rating (Strong, Moderate, Stretch or Poor fit), win themes, critical gaps with how to address each, effort and timing against the milestones, and a recommendation. The owner chooses Go; Go with conditions, where each condition (one per line, at least one) joins the checklist as an item they own; or No-go, which needs the reason and what would change the answer, saves a decision note, records Not relevant (P7) and moves the call's folder to 02 Submissions/_no-go/. The brief reads the Blue team's review, and its win themes are the ones the Blue team kept (PRO-908). |
| PW11 | Outline lists the sections with the criterion each answers and its share of the page limit, and the past work each draws on. Past work can be changed until the Outline is approved; approving locks the direction and the past work. The step ends with the Pink team's review of the plan, saved beside the outline, with its pass or gaps in the card's summary; the owner still approves the outline (color team plan, step 2; David, 2 Dec 2026; PRO-904). Each section names its volume writer (technical, management or past performance), and the First draft runs those writers in turn, each on its own sections, put together in the outline's order (step 3; PRO-905). When more than one writer has sections, the sections table names each section's writer (PRO-906). |
| PW25 | The two evaluator passes rate each evaluation criterion in words (Outstanding, Good, Acceptable, Marginal or Unacceptable, or the solicitation's own scale), shown on their rows in Reviews. The leadership pass does not rate the criteria. The two evaluators score as the Red team (color team gate 4; PRO-911): each rating records strengths, weaknesses and significant weaknesses, deficiencies (disqualifying until fixed) and risks, each citing its page, shown under the row's Findings; the card counts the deficiencies, and the review stage moves forward to Red team. |
| PW12 | Reviews: the AI slop check runs on every new draft without asking and fixes what it can (PW20 to PW23). Then three Claude passes (an external evaluator, a second evaluator, Velocity leadership) each propose changes, one per row with the text now, the suggestion and why, and Accept, Reject and Edit at the right. The draft is approved once every change is decided. The step ends with the Gold team's recommendation, submit, fix first or no-bid, with its first reason on the card; it moves the review stage forward to Gold team (color team gate 6; PRO-910). |
| PW20 | AI slop check result, opened from the AI slop check row in Reviews, for the latest scan of the newest draft: (1) the verdict line, for example "Not ready: 1 PERSON WRITES, 2 NEEDS INPUT; band light (provisional)", with the band, its points, its confidence and the word count, the time of the last scan and the draft it ran on; (2) the open placeholders by kind, PERSON WRITES and NEEDS INPUT, each linked to its line; (3) up to five paragraphs to revise first, each linked to its line range; (4) the findings grouped by family, each with its tier, hits, rate per 1,000 words, the family's fix and its findings by line and column, then the tiers with nothing left; (5) the proposal faults in their own list, which do not count toward the band; (6) Check again. A line link opens the scanned text beside the list at that line. |
| PW21 | A draft is Ready when no placeholder is open and the band is clean or light. Below 150 words there is no band; below 300 words the band has low confidence. Until the band lines are calibrated on 20 or more Velocity proposals from 2019 to 2022, every band shows provisional. Submit opens only when the newest draft is Ready. |
| PW22 | Check again queues a scan of the newest draft in Drive. The page shows working with its start time and keeps the last result until the new one is saved. The scan runs in the worker, never in the browser. |
| PW23 | The AI slop check reports writing patterns and their fixes only. No screen, file or message says or implies that a text was or was not written by AI, and none shows a probability of it. |
| PW13 | Final checks shows nine checks with their result in words: formatting, the page fit, the compliance re-check, the placeholder sweep grouped by type with who provides each, the AI slop check's final verdict with the dash-check, the submission package check (format, names, size limits, markings, PDF fonts and page count), the White glove's review of what the evaluator will receive, with the days left (color team gate 7; PRO-909), the checklist update, and the final version saved. The White glove's review moves the review stage forward to White glove. Then the checklist for the owner to tick. While a placeholder is open the AI slop check says Not ready, Approve and continue is unavailable, and Check again runs the checks once more. |
| PW14 | The Submit gate links to the call's page (Open the call page, at the end of its row), and takes the confirmation number and the result expected by date. Mark submitted ends the workflow (P7); the call waits in Submitted and waiting. |
| PW15 | While Claude works a step, the step says so with its start time and asks nothing; Slack tells the owner when it is ready. A failed step says why, with Retry. A step waiting for the worker shows its place in line and likely start, and a step being worked its phase, a bar, the time so far and its spend, updating every 10 seconds; the page shows what landed on its own (PRO-927). |
| PW16 | Show history lists each event with its time and who: started, each step saved, approved or redone, the gate decisions, submitted. |
| PW17 | Only the owner sees the approve, change and gate actions and decides the reviewers' changes; everyone else sees the step with a line saying it is waiting on the owner. Enforced once Google sign-in is live (PRO-477). |
| PW24 | A pursuit has one owner and any number of people working with them, chosen at Start the draft or from People in the workspace header (only the owner changes the list). People working on it can add material and Builds on, tick checklist items, and get the step ready and behind Slack messages; the header lists them after the owner, and Show history records each change. |
| PW19 | Each pursuit has a spending cap, $200 by default. When the next step would pass it, the worker stops and the step says budget reached, with Raise the cap for the owner. The header shows what has been spent. |
| PW18 | Slack, in the call's thread: a step is ready, a step is behind its target (targets worked back from the internal submit-by date, PW9), and a daily 08:00 digest per owner of steps waiting on them. A call with no Slack card gets one posted when its pursuit starts. |

## Fit ratings of calls

| ID | Requirement |
| --- | --- |
| FR1 | A person rates a call's fit, Good fit, Not a fit or Unsure with a reason, in the Decide menu as they decide it, and the rating is optional (sitewide v2, CV4 and B3, 9 Dec 2026). From 2 Dec to 9 Dec, Automation, Fit review (/fit-review) showed the week's new calls one at a time for rating. Anyone signed in may rate, as with rank feedback and decisions (David, 2 Dec 2026; A29). Ratings are kept per call and person in the same table as RK5's rank feedback (David, 2 Dec 2026). |
| FR2 | Fit settings lists Disagreements to review (AV4): the ratings given in the last 7 days that the fit score contradicts, Good fit on a weak or ruled out call, or Not a fit on a strong call, under the week's counts. Disagreements feed the weekly review of the fit ratings; nothing changes a score on its own. |
| FR3 | Automation has three cards, Requests, Health and Fit settings, and opens on Requests (AV1, N1). The Fit review page is gone, and its address opens Needs review with New this week (AV5). Past weeks' pick ratings moved from Top 10 reviews to the briefs, under each week's Top 10 (AV6); nothing new is rated there (David, 2 Dec 2026). |

## Details, tags and badges

Under each title sit two lines: the details line (the portal, then facts the portal gives) and the tags line. Both must stay scannable at a glance; triage depends on them.

| Portal | Details shown | Badges and links |
| --- | --- | --- |
| Every portal | The type, unless the portal name already ends with it (no NASA Forecast Forecast); the office | closed (grey) when the portal flags the call closed |
| SAM.gov | The agency path shortened to its sub-tier (DEPT OF THE ARMY), the whole path on hover; set-aside; NAICS; solicitation number; first contact; attachment count | Contact name linked to its email |
| NASA Forecast | Expected solicitation quarter (award quarter on hover); estimated value; first contact | A contact whose address names someone else shows the name and the address apart, so a click never emails the wrong person |
| NSTXL | Consortium (SpEC, S2MARTS) | members only (amber), dropped when the Members only tag shows |
| SSC Front Door | Event location | also on SAM.gov, linked, when it reposts a notice |
| AFWERX, SpaceWERX |  | One badge per service whose topics the cycle includes (blue); opens 28 Oct (amber) until submissions open, the pre-release date on hover |
| DOE SBIR |  | upcoming (amber) |
| Space Florida | Document count, linked to the first document, every name on hover | intent to award (amber) |

Set-aside wording: NASA's To Be Determined reads set-aside to be determined. A detail that repeats a shown tag is left out.

Tags (PRO-556, PRO-557):

- Four groups: Type (exactly one per call), Work, Customer and Access (any that apply).
- Type: White paper, Proposal, RFI, OTA, SBIR or STTR, Prize challenge, Demo or exercise, Event, Forecast, Other.
- Work: Software, Hardware, AI and ML, Autonomy, C2, Space, ISR, Cyber, Communications, Data and analytics, Training and simulation, Test and evaluation, Services.
- Customer: USSF, USAF, Army, Navy, USMC, SOCOM, DIU, OSD, Intelligence community, NASA, DOE, Other buyer.
- Access: Members only, Small business set-aside, Phase II holders only, Sponsor needed.
- Display: the type first in blue, then the rest in the list's order in grey; a tag no longer on the list goes last.
- The type shown is the one the call's own data sets, else Claude's, else Grok's.
- Hover says who set each tag (the call's data, Claude, Grok); on the type it also names any other type a judge picked.
- Calls in the queue carry 3 to 15 distinct tags, 6.5 on average (all calls: 2 to 15, 4.8 on average), so the tags line often wraps to two or three lines.

Tone meanings, used across badges: green = good or yes or pursue, amber = caution or maybe or not open yet, red = conflict or no, blue = information (the type, a service, submitted), grey = neutral or closed.

## Filters, sorting and links

Filters that span the whole table sit in a bar between the metric cards and the table; a column's own filter and its sort live in its header, so no control appears twice (PRO-558).

| ID | Requirement |
| --- | --- |
| F1 | The bar holds title search (All calls only, applied on Enter), a Portals menu, a Tag menu, an All / Open / Closed switch, and Clear filters when any filter or a non-default sort is set. |
| F2 | Portals menu: one checkbox per portal that has completed a scan, with its number of stored calls; a portal with none is greyed and shows 0 (PRO-563). None ticked shows every portal. It applies when the menu closes if a box changed, and has an Apply button too. |
| F3 | Tag menu: Any, then the tags grouped as Type, Work, Customer, Access. |
| F4 | Clicking a column's name sorts by it; a second click reverses it. An arrow marks the sorted column, which also carries aria-sort. |
| F5 | Each column starts in its natural direction: First seen newest first, Due closing soonest (upcoming first, then undated, then past), Call A to Z, Claude / Grok yes first, Tier tight first, Decision pursue first, Filter kept first. The default is newest first. |
| F6 | Sortable: Claude / Grok, Call, Due, Tier, First seen on the queue; Call, Filter, Claude / Grok, Decision, Due, First seen on All calls. Free-text columns do not sort: AI reason, Notes, Decided so far, Decide. |
| F7 | Header filters open from a small button beside the name, highlighted while set: Claude / Grok (Claude's verdict, and whether the judges agree or disagree), Tier (queue), Filter (All calls), Decision (All calls, including undecided). |
| F8 | Under judges disagree, calls where one said yes and the other no come first, whatever the sort. |
| F9 | Every choice applies at once. One menu is open at a time; a click outside or Escape closes it. |
| F10 | Every view is a link that can be shared: portal, state, tag, judges, verdict, tier, filter_result, status, q, sort and dir are URL parameters, defaults left out. Old links (?sort=newest, ?sort=due, ?open=1) still work. |
| F11 | Deciding returns to the same view, filters and sort included. |

## Deciding

There is no login until the dashboard is hosted behind Google's sign-in (PRO-477); until then the account menu says who is deciding, and every person's every decision is kept.

| ID | Requirement |
| --- | --- |
| V1 | Deciding as: the account menu shows who is deciding. Until Google sign-in is live, its Switch user list holds the other allowed people (DASHBOARD_USERS), with a line saying why; choosing one applies at once, with no Set step (PRO-553). |
| V2 | Log out in the account menu clears the choice, as Clear User Selection does today; behind Google's sign-in it signs the person out. |
| V3 | With one allowed person the menu has no Switch user list. Behind Google's sign-in it shows the signed-in person, or that the account cannot decide. |
| V4 | Deciding with nobody chosen refuses with: Log in (top right) before deciding. |
| V5 | Decisions are Pursue, Not relevant, Submitted and Dismiss. Pursue and Submitted count as yes, Not relevant and Dismiss as no, when scoring the judges. |
| V6 | On the queue, the first decision becomes the call's decision; later ones are added beside it without changing it. A call's decision changes from All calls, and from the workspace's Mark submitted and No-go (P7). |
| V7 | Every decision is kept per person, with its note and time, so Health's judges sections can score each judge against each person (the Judges page until 9 Dec 2026). |
| V8 | Notices after an action show at the top of the page: green for done, red for refused, with what happened in one sentence. |
| V9 | Slack informs and never decides: each run posts a card per new yes or maybe call, card threads become notes, and cards are edited to show the decision made here. |

## Settings

Table settings, in the account menu and beside the filter bar, opens a dialog where each person chooses which columns the review queue and All calls show (PRO-555, PRO-557).

| ID | Requirement |
| --- | --- |
| S1 | One list per table, in column order, each column a checkbox. Needs review's list also sets the details under the title, the AI reason box and the note box; All calls has its own list. |
| S2 | Call and Decide (Decision on All calls) always show: ticked, disabled, marked always shown. |
| S3 | Tags under the title is a choice on both tables, shown by default. |
| S4 | Defaults: everything shows except First seen, and All calls' Notes column until the notes panel replaces it (PRO-571). |
| S5 | Save keeps the choice for this browser; Reset to defaults clears it; Cancel closes without saving. |
| S6 | The tables render without the hidden columns, so hidden columns give their width to the rest. |

David's broader idea for Table settings, not built: more choices than columns, such as which detail fields show. Profile settings are a separate page (section Account menu and profile).

## Account menu and profile

The account menu at the right of the top bar is each person's own corner: who is deciding, their settings, and signing out (26 Oct).

| ID | Requirement |
| --- | --- |
| U1 | The menu opens from the person's initials and name, with Deciding under the name. It holds the name with Decisions are recorded as you, Profile settings, Table settings, Switch user (until Google sign-in, V1) and Log out (V2). |
| U2 | Profile settings is a page at /profile: display name and initials (shown on votes, notes and the account menu) and, after Google sign-in (PRO-477), the account signed in with. |
| U3 | Where the dashboard opens: Home (the default) or Calls (Needs review). Opening / takes the person there. |
| U4 | Default filters for Calls: portals, tags and open or closed, applied when Calls opens with no filters in its address; a shared link's own filters still win (F10). |
| U5 | Time zone: every time and converted deadline (T1, T2) shows in the person's zone in place of the dashboard's America/Denver. |
| U6 | Profile settings are kept in the ledger, one row per person (a `profiles` table), so display names and initials show to everyone on votes and notes and settings follow the person across devices (David, 28 Oct). |
| U7 | Signed out, the dashboard opens its own sign-in page at /login: the Velocity mark and BD Team, Sign in with Google, Reset password (Google's account recovery) and Need access? Ask an admin. There is no Create account: an admin adds people. Messages in words: signed out, timed out, not allowed (a Google account not on the list), cancelled. Log out returns here. Dark only, no theme switch. |

## Layout and responsiveness

The pages use the window's full width with fixed 24px side margins, and tables wrap their text rather than hide columns (PRO-552).

| ID | Requirement |
| --- | --- |
| L1 | The top bar and the content keep exactly 24px on each side; there is no maximum width, so on wide screens the content reaches the margins. |
| L2 | No page scrolls sideways at widths from 1024 to 2560px, and no table hides columns behind a sideways scroll there. Below 1024px a table may scroll inside itself. |
| L3 | Text wraps to fit. A date breaks before its time, never inside the date. Long unbroken text (an email, a blocklist pattern) may break anywhere rather than widen its column. |
| L4 | Today's minimum column widths: Call 11rem, AI reason 12rem, Decide 12rem, date cells 7rem. They are tuning, not requirements. |
| L5 | The filter bar wraps onto more lines on a narrow window; header menus open over the table. |
| L6 | Dark only: there is no light theme and no theme switch (28 Oct). |
| L7 | Desktop first. Tested widths are 1024 to 2560px; phones are not a target yet. |

Rows are tall today: a queue row stacks two judge badges, a three-line title, a details line, two tag lines, a five-line reason and a note box with four buttons. Making rows denser without losing what triage needs is the main open design question.

## Formats and empty states

Every time shows in the dashboard's zone, America/Denver by default, while deadlines a portal wrote as text stay as written.

| ID | Requirement |
| --- | --- |
| T1 | Times: 2026-10-24 05:54 MDT (date, 24-hour time, zone). |
| T2 | Deadlines written as ISO timestamps (SAM.gov, DIU) convert to the dashboard's zone. Deadlines a portal wrote as text (30 OCT 2026 : 21:59 MDT) and bare dates (2026-11-25) show as written. |
| T3 | Hovering a deadline says where it came from when the portal says: NSTXL's or DOE's sentence (From the page: ...), DIU's own wording. |
| T4 | An empty deadline says why in a word or two, the whole reason on hover: forecast (NASA, with its expected quarter), members only (NSTXL, sign in to see it), see documents (NSTXL, deadline only in the documents), no close date (AFWERX, SpaceWERX, DOE: TBD or continuous), set by sponsor (APFIT). |
| T5 | NASA quarters read Q3 FY2026, or FY2026 alone while NASA has not set the quarter. |
| T6 | Values as the portal gives them: $1.1M - $2M, NAICS 541715, 2 attachments, 1 document. |
| T7 | Every page has an empty state that says what is missing and why, for example the ledger has no calls yet, or a migration is not applied yet. |

## Accessibility and writing rules

Today's accessibility basics stay, and the dashboard's words follow David's writing rules.

| ID | Requirement |
| --- | --- |
| A1 | The sorted column carries aria-sort; header filter buttons are labelled (Filter Claude / Grok); the search box, the account menu and note boxes have labels. |
| A2 | Notices use role=status, errors role=alert. Escape closes an open menu or the Settings dialog. |
| A3 | Every control is a link, button or form field, reachable by keyboard. |
| A4 | Much secondary information lives in hover text today (a deadline's source, a tag's author, a contact's address). A redesign should keep it reachable without a mouse. |
| A5 | Badges never carry meaning by colour alone: the word (yes, members only, judges disagree) is always written. |
| W1 | No en dash or em dash anywhere in the interface. Use a comma, a colon, parentheses, a plain hyphen, or the word to for ranges. |
| W2 | Plain, specific labels in sentence case; decisions are verbs or states (Pursue, Not relevant, Submitted, Dismiss). No emoji as decoration. |
| W3 | Messages say what happened and what to do next in one sentence, for example Log in (top right) before deciding. |

## Build constraints

A design must be buildable in the current stack and architecture; these are fixed unless the team decides otherwise.

| ID | Constraint |
| --- | --- |
| B1 | Next.js 16 (App Router) with React server components. Pages render on the server on every request, reading the ledger (Postgres on Supabase) directly; there is no API layer. |
| B2 | Filters and sort are URL parameters, so every view is a plain link. Writes are server actions: decide, approve or reject a request, choose or clear the viewer, save or reset Table settings, save Profile settings, and, once the drafts queue exists, request, cancel or retry a draft. |
| B3 | Client-side code stays small: today only the picker (to become the account menu), the Settings dialog and the menu behaviour run in the browser. |
| B4 | Cookies: bd_viewer (who is deciding, until Google sign-in) and bd_columns (Table settings). Profile settings live in the ledger (U6). |
| B5 | The dashboard reads only the ledger, never another component's files (AGENTS rule 1). The tag list, for example, reaches it through the tag_list table. |
| B6 | Sign-in is Google, inside the dashboard: its own /login page (U7), limited to the company domain and DASHBOARD_USERS (David, 28 Oct). IAP is no longer planned; the hosting itself is PRO-477, and the container from PRO-511 still applies. |
| B7 | Tests: unit tests (node --test) for the display logic, and Playwright browser tests for layout widths, Settings, the picker, and the filter bar and headers, run against a dashboard. A redesign keeps the behaviour those tests check; their selectors can follow the new markup. |
| B8 | The repository is public: no login-gated portal content, CUI or credentials in code, fixtures or screenshots. |
| B9 | The look comes from the app theme in handoff/velocity-theme (tokens-app.css, card.css and a guide per component), extended from the slide theme. Tone meanings map onto its good, caution, conflict, info and neutral tones. |

## Velocity Theme fit

The [Velocity Theme](velocity-theme/README.md) design system was built on 7 Oct from a Velocity slide deck, so it is a dark slide system; the dashboard needs it extended to app components.

What it gives: near-black ground (#1E1E1E) with surface #262626, ink #F5F5F5 down to muted #757575, one yellow accent (#FFCB03), Inter Tight for reading and Chakra Petch for labels, counts and codes, square corners (2px cards, 1px chips), 2px line borders, no shadows, and components StatTile, Tag, Card and the slide layouts. Sizes are set for a 1920x1080 slide; on the web they halve.

| Theme rule | What the dashboard did before the redesign | Decided (27 and 28 Oct) |
| --- | --- | --- |
| No table, form field, button, menu, dialog, top bar or notice components | Uses all of them on every page | The app theme defines them (handoff/velocity-theme/components) |
| The palette has no status colours; say status in words | Colours verdicts, disagreement and caution (green, amber, red, blue, grey), always with the word written | Five tones (good, caution, conflict, info, neutral), each always with its word. Since 9 Dec, grey by default and color only where it says something (sitewide v2, SV1): yellow needs someone, green moves it forward or marks a win, orange is late or at risk, red failed or blocked, the gate colors only on the diamonds; always with its word |
| Dark ground only | Follows the system's light or dark setting | Dark only (L6) |
| One accent, filling at most one block per slide | Highlights the active page, the sort, set filters and the type tag | The accent marks what needs you, the current selection and focus; never a status |
| Dates as 21 July 2026 | 2026-10-24 05:54 MDT; deadlines as each portal wrote them | A date format for tables, where width is tight |
| Titles in Title Case | Labels and titles in sentence case | Sentence case everywhere; caps only through CSS |
| Ranges with an en dash (in the original theme) | David's rule: no en or em dash anywhere | Decided: write ranges with to; the copy in velocity-theme/ already does |
| No icon set | Uses arrows for sort and a small triangle for menus | Lucide icons in the top bar and on buttons |

## Data per call

Each call is one row in the ledger's calls table, with its judgments, decisions, notes and tags beside it; a design can show any of these.

| Field | What it holds | Shown today |
| --- | --- | --- |
| title, url | The call's name and its page on the portal | Call (linked title) |
| portal | One of the 11 portals | Details line |
| type, department | The portal's own type and the issuing office | Details line |
| naics_code, set_aside | Where the portal gives them (SAM.gov, NASA) | Details line |
| due_date, posted_date | The deadline as the portal wrote it; the posting date | Due; posting date not shown |
| description | The call's text, up to 1,500 to 4,000 characters depending on the portal (handover-discovery, question 12) | Description column (Q13) |
| first_seen_at | When the scan first saw the call | First seen |
| filter_result, filter_reason, match_tier, matched_keywords | The keyword filter's outcome, its reason, tight or broad, and the keywords that matched | Filter column, Tier; keywords not shown |
| ai_verdict, ai_reasoning | Claude's verdict and reason, which decide what Slack posts | Claude / Grok, AI reason |
| judgments | Each judge's newest verdict and reason (claude, grok) | Claude / Grok |
| human_status, human_by, human_at, human_notes | The call's decision, who made it, when, and every note | Decision, Notes |
| decisions | Every person's decision with its note and time | Decided so far, Decision |
| call_tags | Each tag with who set it (rule, claude, grok) | Tags line |
| extra | Portal fields: closed flag, contacts, attachments, documents, services, open and pre-release dates, deadline sentences, members-only flag | Details line, badges, due hover |

The other tables behind the other pages: briefs (past weekly briefs), change_requests (Automation, Requests, and Home's status line), runs (Automation, Health, and Home's pipeline card), proposals (Proposals, Results), tag_list (the Tag filter).

## Not built yet and open questions

Shaun's column list (BD Automation Review, Columns) asks for fields the dashboard does not show yet; a redesign should leave room for them.

| Item | Status |
| --- | --- |
| Fit score, 0 to 100 with its parts | Formula proposed and trialled on 20 Oct; weights wait on Shaun |
| Effort: small, medium or large | For a bandwidth planner; not started |
| Matched keywords on the queue | Stored (matched_keywords), not shown |
| A Drive folder link for attachments, filled when a call is marked Pursue | Not started |
| Parsed dates for sorting across portals | Partly done: Due sorts across the portals' two date formats |
| Standard opportunity type, category tags, open or closed | Done: the Type tag, the tags, the closed badge and filter |
| Recording won or lost for a submitted call | Done: Record result on Submitted and waiting (P4); Results adds the measures (OC1, OC2) |
| Dollar values on drafts and results | Hidden until a value source exists (David, 2 Dec 2026) |
| Which call types count as Proposals, RFIs and Events | David's interim mapping (RK2); Shaun refines it |
| Linking Proposal Register rows to calls | Not started: the Register has no call id |
| Profile settings that follow a person across devices | Needs Google sign-in (PRO-477) and a ledger table (U6) |
| The Draft button and draft progress on Pursuing | Needs the drafts queue and worker (Draft-Ready Upgrade U1, Writer Plan W2a), a schema change (P8) |

Open questions for the design:

- [x] How dense should a row be, and what can fold away (the AI reason, the tags, the details) without slowing triage? One Votes column, a four-line description, and panels for reasons and notes (handoff).
- [x] How should hover-only information reach keyboard and touch users? Tooltips show on keyboard focus too (handoff).
- [x] What fits on Home at 1440px without scrolling, and in what order? Three content cards, then the status line (H1 to H5, 2 Dec).
- [x] How should Proposals, Automation and the past weekly briefs look in the design system? Designed in the handoff.
- [ ] Final column list: Shaun's decision (Decisions, BD Automation Review).

## Current UI

The redesign is in the [handoff package](handoff/README.md) of 28 Oct, with screenshots of every screen in handoff/screenshots; the build follows [redesign-plan.md](redesign-plan.md). The snapshot below is the dashboard before it.

Shaun's round of 2 Dec is in [shaun-round/](shaun-round/README.md): six boards, screenshots, the assumptions and David's [answers](shaun-round/ANSWERS.md). Every value on its boards and screenshots is sample data ([SAMPLE_DATA.md](shaun-round/SAMPLE_DATA.md)).

The [BD Dashboard Snapshot](dashboard-snapshot/README.md) is a working copy of all seven pages as of 25 Oct, with their real markup and styling, plus ten screenshots. It shows the pages from before the 26 Oct restructure: Home has no page there, and the Monday brief is the closest to it. The code is in [dashboard/](../../dashboard/) in this repo.

- Data: the 122 calls from public portals. Vulcan SOF is left out because its pages sit behind a login.
- Samples: decisions by Analyst A and Analyst B, two proposals and two change requests, to show decided and waiting states.
- Static: links between pages work, menus open and Settings opens; nothing saves.
- The live dashboard is not on the web: it reads the live ledger, records decisions, and has no sign-in until hosting (PRO-477).

![Review queue at 1440px: metric cards, the filter bar, then rows with both judges' verdicts, details, tags, Claude's reason and the decide buttons](dashboard-snapshot/screens/queue-1440.png)

![All calls with the Claude / Grok header menu open: Claude's verdict and whether the judges agree; Due sorted closing soonest](dashboard-snapshot/screens/calls-header-menu.png)

## Decision log

Every decision that shaped the dashboard, newest first.

| Date | Decision | Ticket |
| --- | --- | --- |
| 9 Dec | Sitewide v2: grey by default with color only where it says something; one filter row with quick filters and removable chips in place of Calls' and Proposals' extra views; Home's cards say whose turn each draft is; a call stays in the Top 10 until its closing day, in place of 7 days before; the Decide menu takes an optional fit rating; Proposals' rows show where each draft stands and its color team gates; Automation becomes Requests, Health and Fit settings, and every old address redirects; the package is in sitewide-v2/ | PRO-944 to PRO-950 |
| 2 Dec | Shaun's round: Home becomes three cards and records nothing; Calls, Top 10 becomes a live ranking by fit score with Show top and a row menu, while /brief keeps the Monday list; drafts get a review stage in the order of Shaun's color team white paper, and a blocker; Results gains win rate, submission rate and started not finished, with no dollar figure yet; Automation gains Fit review, and Top 10 reviews stays for past weeks; the package is in shaun-round/ | PRO-889 |
| 28 Oct | The app is BD Team; sign-in is Google inside the dashboard, with IAP dropped; Profile settings are kept in the ledger per person; the handoff package is committed to docs/design/handoff | PRO-566 |
| 28 Oct | From the complete skills: a six-part submission checklist with an internal submit-by date; a decision brief with Go with conditions at go or no-go; seven final checks. Submitting stays with the owner on the portal | PRO-566 |
| 28 Oct | One owner per pursuit, with people working with them; Lisa and Alec added as decision makers; the result expected by date is researched in Discovery, else 90 days after the deadline | PRO-566 |
| 27 Oct | View cards replace tabs and page titles in every section; Home becomes five link cards and the Top 10 table | PRO-566 |
| 27 Oct | The proposal workspace: a step-by-step page per pursued call, Claude doing each step and the owner approving each step or only key gates | PRO-566 |
| 27 Oct | Draft and submitted badges on a call wherever it appears; a draft can start from any row once the call is pursued | PRO-566 |
| 27 Oct | Submitted and waiting tracks a result expected by date, with No news yet and Record result (won, lost, withdrawn, cancelled by the agency) | PRO-566 |
| 27 Oct | A Description column on the Top 10 and Calls tables | PRO-566 |
| 26 Oct | The Portals menu lists every portal that has scanned, with its call count, so a portal with nothing open no longer looks missing | PRO-563 |
| 26 Oct | Pursuing splits into Ready to draft, with a Draft button per call, and Drafting, with progress and finished drafts; a call is ready when it is pursued, still open, without a draft and with readable solicitation text | PRO-562 |
| 26 Oct | The fourth section is Automation, not Admin, with tabs Requests, Scans (today's Runs) and Judges; an account menu replaces the Deciding as picker and the Settings button, with Profile settings (name, where the dashboard opens, default filters, time zone); deciding on To review uses a Decide menu in place of four buttons | PRO-561 |
| 26 Oct | Seven pages become four sections: Home (a new landing page in place of the Monday brief page, whose weeks stay at /brief), Calls (To review and All), Proposals (Pursuing, Submitted, Results) and Admin (Requests, Runs, Judges); submissions waiting on a response come from calls marked Submitted | PRO-560 |
| 24 Oct | The left filter panel became a bar above the table; column headers sort and filter; choices apply at once, the Portals menu on close | PRO-558 |
| 24 Oct | Tags show under each title, type first in blue; a Tag filter; Settings can hide them | PRO-557 |
| 24 Oct | A tag list in four groups, one type per call; rules, Claude and Grok tag; the customer catch-all is Other buyer | PRO-556 |
| 24 Oct | A Settings dialog chooses each table's columns per browser; Tier hidden by default; Call and Decide always show | PRO-555 |
| 24 Oct | After a vote, the notice says the call left your queue and links to everyone's votes | PRO-554 |
| 24 Oct | Choosing a name applies at once; Set became Clear User Selection | PRO-553 |
| 24 Oct | Pages fill the window with fixed 24px margins; no sideways scroll or hidden columns from 1024 to 2560px | PRO-552 |
| 24 Oct | A contact naming someone else shows name and address apart; set-aside to be determined; empty deadlines say why; no repeated type | PRO-551 |
| 24 Oct | Details for the DOE, NASA, Space Florida and APFIT rows | PRO-549 |
| 24 Oct | A cycle's open date and its services on AFWERX and SpaceWERX rows | PRO-542 |
| 23 Oct | Each portal's details on the call rows; ISO deadlines in the dashboard's zone | PRO-535 |
| 21 Oct | A container for hosting, with Google sign-in through IAP | PRO-511 |
| 21 Oct | The Monday brief on the dashboard, with a Top 10 across portals | PRO-492 |
| 20 Oct | Everyone decides every call in the queue while the judges are trained | PRO-508 |
| 20 Oct | Claude and Grok scored against each person's decisions | PRO-501 |
| 20 Oct | Each judge's verdict kept and shown side by side | PRO-500 |
| 20 Oct | A filter panel with portals, open or closed and closing soonest (replaced by PRO-558) | PRO-488 |
| 17 Oct | Decisions move to the dashboard; Slack cards show them and reactions are no longer read |  |
| 17 Oct | An approval queue for the portal assistant's change requests |  |
| 17 Oct | The Next.js triage dashboard over the ledger |  |
