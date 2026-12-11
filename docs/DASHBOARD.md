# Dashboard

A Next.js app in `dashboard/` that reads the ledger directly, using the same DATABASE_URL as
the pipeline. No API layer sits between them. Since 2026-10-17 it is the only place triage
decisions are made; Slack posts the cards and carries the discussion. How to run and deploy
it is in [dashboard/README.md](../dashboard/README.md).

The brief for redesigning it in the Velocity Theme, including the move from seven pages
to four sections (Home, Calls, Proposals, Automation), is in [docs/design/](design/README.md). The second round,
sitewide v2 (PRO-944 to PRO-950, built 9 Dec 2026), is in [docs/design/sitewide-v2/](design/sitewide-v2/README.md):
its README is the contract (SV, HV, CV, PV and AV items) and ASSUMPTIONS.md records David's decisions.

## Look

The dashboard is dark only and wears the BD Team theme from Claude Design's handoff (PRO-569).

- **Tokens:** `dashboard/app/theme.css` copies the handoff's `tokens-app.css` and `card.css`
  (`docs/design/handoff/velocity-theme/`), and `tests/test_dashboard_theme.py` keeps the two equal.
  `app/globals.css` takes every colour, size and font from those tokens.
- **Fonts:** Inter Tight and Chakra Petch are served from `dashboard/public/fonts/`, so no page
  reaches Google Fonts. The container image copies `public/` beside the standalone build.
- **Icons:** `lucide-react`, pinned to one version.
- **Color (sitewide v2, SV1, PRO-945):** grey by default, and color only where it says something, one meaning each:
  - yellow (`--accent`): someone must act. A view card's count while it needs the viewer, Your turn, not rated counts,
    plus selection marks, focus rings and link hover.
  - green (`--approve`): moving a call forward, or a win. Approve, Go, Start the draft, Record result, Mark submitted,
    the toast's Done, the word won and the won bars.
  - orange (`--caution`): late or at risk. Days left within 7 days, result overdue, no answer past its result date, a
    portal with no scan for over 8 days, a late checklist item, pursued calls a judge said no to.
  - red (`--conflict`, `--stop`): failed or blocked. Failed and timed-out scans and their errors, review gaps and
    deficiencies, no-go and stop.
  - grey: everything else, among them done, working, decisions, types, tags and most results. The gates' own colors mark
    only their diamonds, and no state or type is blue.
- **Statuses are words:** a status is a word in its tone (`StateWord`, `lib/values.ts` wordTone), with no box:
  decisions grey, Pursue and Submitted in white. A judge's verdict is a word with a shape (yes a filled dot, maybe a
  ring, no a dash beside a grey word). The fit is text (`FitText`): the score in bold and the band, strong in white,
  the rest grey. Draft badges are grey.
- **Components:** each follows its guide in `docs/design/handoff/velocity-theme/components/`.
  - Forward actions (Approve, Go, Start the draft, Record result, Mark submitted) are green before any hover; stop and
    reject actions turn red on hover. The Decide button is neutral on every row.
  - Tags sit on their own line; the type tag wears a grey outline a shade brighter than the others.
  - Notices (Done, Refused) have a close button that also drops the notice from the address.
  - Dropdowns (SV2, PRO-944): every select and every menu button has 12 px inside each side and one 12 px chevron, at
    the field height.
  - Inset metric cards (SV5, `InsetCards`): numbers inside a content card sit on flat cards (`vt-card--inset`, no rule
    under the label, no lift); one with a detail lightens on hover and opens it.
  - Help notes (SV7): an explanation sits behind an info button (`InfoTip`, a 20 px circle named by its label), its
    words in the tooltip on keyboard focus or a click. Headings inside card bodies read as sentences in the body face.
- **Numbers:** percents are whole everywhere (SV6, `percent()` in `lib/outcomes.ts`); n/a stays for nothing decided.
- **Keyboard:** menus take focus when they open, the arrow keys move between items, and Escape
  hands focus back to the menu's button. Hover-only text (a detail's source, a tag's setter) shows
  as a tooltip on keyboard focus too. `tests/test_dashboard_components.py` checks both against a
  running dashboard.

## Pages

The top bar holds the Velocity mark and BD Team (a link to Home), four sections with their icons,
and the account menu (PRO-570). The open section is marked, and each section shows a count chip
labelled with what it counts:
- **Calls:** calls waiting for you.
- **Proposals:** pursued calls with no draft, workspace steps ready for you, and overdue results (kept as it was by
  sitewide v2, B1).
- **Automation:** requests waiting.

While a page reads the ledger it shows a loading screen (`app/loading.tsx`): the top bar without its counts and a few
placeholder rows, streamed before anything else, so a click shows at once. Each page starts its frame's queries (the
counts, the people, the library list) at the same time as its own (`preloadShell`), and the client keeps up to eight
connections to the ledger, each query a round trip of about 60 ms to Supabase. Measured on 5 Nov against the live
ledger, Needs review fell from 1.2 to 1.7 s to about 0.8 s, Home from 0.7 to 0.9 s to 0.4 s. Reads that change only
when a scan runs, someone signs in or a setting is saved (the portal list, tags, this week's Top 10, judge agreement,
the library list, profiles, people, the worker's state, requests waiting) are kept for a minute in the server
(`lib/remember.ts`; DASHBOARD_CACHE_SECONDS, 0 to keep none), and the writes that change them drop them at once.
Decisions, queues and drafts are always read fresh.
Needs review and All calls read each row's votes, judges, tags and drafts in the same round as the rows, from a
subquery of the page's ids (`callsPage`, `queuePage`), rather than after them.

Each section opens on a row of view cards in place of a page title: four on Calls, four on Proposals, three on
Automation (sitewide v2, CV1, PV1, AV1). The open view's card is marked, and switching cards keeps the portal, tag and
open or closed filters while dropping the sort, the view's own menus and the quick filters. A card's count is yellow
only while it needs the viewer (SV3): Needs review, To draft, Submitted and waiting while a result is overdue, Requests
while any wait, Fit settings while anything is not rated. Only a card that opens another page carries an arrow (Calls'
All calls).

On Calls and Proposals every filter sits in one row above the table (SV4, PRO-946; `components/FilterBar.tsx`): title
search on All calls, Portals, Tag, the view's own menus and controls (Verdict, Decision, Filter result, Show top,
Period), its switch (Open, Closed and All; Top 10's call types; Results' results), a divider, the quick filters, then
the count and, on Needs review, Unsure and All calls, Add a call (PRO-985: a form for a call no scan reads; docs/RUNBOOK.md, Adding a call no scan reads) and Table settings. Quick filters are pill buttons with their counts,
toggled on and off, combinable, and kept in the address as repeated `?quick=`. While any filter other than the view's
defaults is on, a Filtered by line under the row shows each as a chip (`Kind: value`, searches included, its x
removing it) and Clear all, which returns the view to its defaults. Column header menus hold only sorts, a keyword
search, Hide column and Table settings; the filters they held moved to the row.

The account menu shows who is deciding.
- **Its items:** Table settings (on Calls), Switch user (the other people in DASHBOARD_USERS, until
  Google sign-in) and Log out.
- **Log out** clears the name and returns to Home with "You are logged out of BD Team."
- **With nobody chosen,** the bar shows Log in, which lists the people to choose from.

| Path | What it shows |
|---|---|
| `/` | **Home** (section Home; option A of Shaun's round since 2 Dec 2026, H1 to H5, PRO-899; sitewide v2 since 9 Dec 2026, HV1 to HV5, PRO-947; `components/HomeCards.tsx`). Three content cards, each read live, each heading plain text and its footer link its one way into its view (HV1); no header row (A4). **Qualified pipeline** (footer: Top 10 in Calls): the ranking pool's size (RK1), open calls nobody has decided, ranked by fit, with How the rank is built behind an info button; at its right, Updated and the last scan's day and time, linking to Automation, Health, orange when that scan failed or is over 8 days old (the scan runs weekly, so HV2's 24 hours became the 8-day scan gap, 9 Dec 2026); Proposals, RFIs and Events (RK2) as inset cards, each opening Top 10 on its group, RFIs and Events grey (counted, not ranked); the proposals' fit mix as one bar and one line of counts (strong white, possible mid grey, weak the line grey), no badges; and the first five proposals by rank (RK3), each with its portal, days left (orange within 7 days) and fit as text, linking to its row in the ranking, the first two tagged not started (in place of Drafting's old note on the top proposals nobody has pursued). The footer's This week's brief button opens /brief. The line saying a call drops off 7 days before it closes is gone (A6), as is the rule (A1). **Drafting** (footer: Drafting in Proposals): how many drafts are started, not submitted, and when the next is due; Your turn (yellow above zero, opening Drafting with the Your turn quick filter on), Claude working and Waiting on others as inset cards, counted from each draft's current step with the workspace's words for the viewer (C1; in place of the review-stage counts); then up to five drafts, soonest first, each with its title linking to its workspace, days left (orange within 7 days), portal, type and owner, its status tag and step (`Outline: approve or ask for changes`, or `First draft, 21%` with a moving bar while Claude works), the five built color team gates as diamonds, filled once passed, and the blocker when there is one; and N more in Proposals, Drafting counts the rest. The footer note reads Diamonds: color team gates, filled when passed. The stage track, the stage word and the note "Stages are set by hand for now" are gone. **Submitted and results** (footer: Results in Proposals): the period's win rate in whole percent with won of decided, the Period menu (`?period=`, as on Results); Submission rate (submitted of started) and Started, not finished as inset cards, each opening Results; then a table of Waiting on a result (to Submitted and waiting), No answer, Lost and Won (each to Results with that period and result), colored as SV1 says, No answer with past the result date in orange when any; all counts, no dollar figure. The foot counts the submissions in the period. It counts every submission once, through the same function as Results (`listSubmissions`). The status line under the cards (requests waiting, the last scan, how often Claude and Grok agree) and the link to the briefs left on 9 Dec 2026 (HV5, A5): requests stay on the top bar's Automation count, the last scan is the pipeline's Updated line, and the judges' agreement is on Automation, Health. Home records nothing (H5): its Top 10, Top 10 to watch, Decide menus and Good pick ratings left on 2 Dec 2026; /brief keeps the Monday Top 10, the list to watch and, under Pick ratings, the past ratings, and new calls are rated in the Decide menu (CV4). |
| `/review` | **Needs review**, **Unsure** and **Top 10** (section Calls; the queue was `/` until PRO-570). Calls has four view cards (sitewide v2, CV1, PRO-946): Needs review (its count in yellow, the signal that calls wait for you), Unsure (`?view=unsure`), Top 10 (`?view=top10`: the live ranking by fit score, with its own switch, table and cards; section The live ranking) and All calls, which opens `/calls` and carries the arrow. Each card counts under the bar's filters. Needs review lists the calls with ai_verdict yes or maybe, still kept by the keyword filter, that you have not decided yet (with DASHBOARD_QUEUE=shared, that nobody has decided), best fit first (calls with no score last, then the nearest deadline; PRO-487, `review/fit.py`), 100 at a time with Previous and Next under the table as on All calls. Unsure lists the calls someone holds as Unsure (The write actions); its First seen column is Held by: who holds the call, when, and their note, shown whatever First seen's Table setting (CV5, PRO-948). Due soon, New this week, Judges agree and Judges disagree, views of their own from PRO-571 until 9 Dec 2026, are quick filters on Needs review, Unsure and All calls (SV4, CV1): Due soon (closing within 14 days, soonest first), New this week (first seen in the last 7 days), Judges agree and Judges disagree (never both; under disagree, yes against no comes first), each counting its calls under the bar's filters. Columns: Call (the portal's logo, the title with its external-link icon, the details line with the portal's facts separated by dots, badges on their own line, with Monday brief, #N for a call in the Monday brief's Top 10 and the draft badge for a call with a draft, then tags), Votes (the fit as text, with what it rests on as the hover text, sorted from the header's menu; Claude's and Grok's verdicts, each a word with its shape and a note button that opens the reasons panel under the row: Why this score (Task 4, 18 Nov 2026: the score and band, each part `review/fit.py` rated as it stored them in `fit_why`, and the keywords the filter matched; for a call in this week's Top 10, its place and how the Top 10's rule ranked it, from both verdicts and the days left; nothing is scored anew, and the judges cite no past proposals, so none are listed), both reasons, The call's text (PRO-961: the whole text as the scan keeps it, read from `/api/calltext` when it is opened), and where the details come from; then each person's latest vote, with a note button beside it for anyone who left a note, and a line of their own, with no vote, for anyone who left a note without voting; hovering the button, or reaching it from the keyboard, shows that person's notes in a box beside their vote, each with its time and Slack thread reply where it came from one, and a click keeps the box open until a second click, a click elsewhere or Escape (David, 16 Nov 2026; until then the button opened a Notes panel under the row with everyone's notes); flagged people disagree), Summary description (Claude's executive summary of the call, shown whole with no label, where the review wrote one; otherwise 300 characters of the description over four lines, Scanner summary where an adapter wrote it, Members only for NSTXL's placeholder; the portal's own words in full on hover and keyboard focus. Before migration 009 the cell shows the description as before), AI reason (Claude's), Due (the deadline and the days left, orange within 7 days), First seen (hidden by default) and Decide (PRO-572): the Decide menu opens with Fit for Velocity (CV4, PRO-948): Good fit, Not a fit and Unsure as neutral toggles, the chosen one white, the viewer's last rating on the call already chosen; choosing a decision saves the rating too when one is chosen, and none when not (B3; The write actions). Then it lists Pursue, Not relevant, Unsure, Submitted and Dismiss, Pursue and start the draft, which records Pursue and opens Start the draft on Proposals (held back until the worker has run, and on a call that cannot be drafted), and the listing item last; Add a note opens a note box that saves itself under the person signed in, a second after the typing stops or on leaving the box, with no decision needed and the call's decision left alone (David, 16 Nov 2026; The write actions). Under the menu, a pursued call with no draft shows Start the draft, and a call with a draft shows Open workspace with its current step (Q17, PRO-576). Marking a call Submitted while its draft is under way is refused: it is marked submitted at the Submit gate in its workspace (P7). The button is neutral on every row (SV1, PRO-945): the Needs review card's yellow count is the signal. Every header menu holds the column's sorts in words, a keyword search for the title, description or AI reason (`q`, `desc`, `why`), Hide column, and Table settings, and no filters (SV4). Below 1280px the description hides and Claude's reason folds under the call. The filter row (PRO-558; one row since sitewide v2, SV4): Portals (none ticked shows every portal; the menu lists every portal that has completed a scan, with its number of calls, greyed at 0, PRO-563), Tag (grouped Type, Capability area, Customer, Access and Listing; Listing's Call, Umbrella and Announcement match the call's kind, with no kind yet counting as a call, PRO-929, David, 7 Dec 2026), Verdict (Yes and maybe, Yes or Maybe; it was the Votes header's filter, as the judges' agreement was), Open, Closed and All (closed means a portal adapter flagged the call as closed or its deadline has passed (David, 18 Nov 2026)), the quick filters, the count and Table settings, with the Filtered by chips under it. Needs review and All calls open on Open, so a closed call leaves their lists until All or Closed is chosen (PRO-923, David, 7 Dec 2026); Open stays out of the address, and All is `state=all`. Each column header sorts by its column, and a second click reverses it. Closing soonest puts upcoming deadlines first and past ones last. |
| `/brief` | **Past weekly briefs** (section Home, linked from Home's This week's brief button, with a breadcrumb back to Home; PRO-573). The week as the Monday 9:00 job posted it to Slack, from the briefs table: the Top 10 across portals (each call's logo, deadline and days left, the fit, both verdicts, its decision now and both judges' reasons; read only, as Home's Top 10 left Home on 2 Dec 2026), then Pick ratings (`#pick-ratings`; sitewide v2, AV6, PRO-950, in place of the Top 10 reviews page; migration 022): how each person rated that week's Top 10 picks on Home, which took ratings until 2 Dec 2026, as a table of the place, the call and its portal, a column per person who rated with their rating and reason, and Agreement (agree, split, one rating or not rated), with a line counting the picks rated and where people agree or split, and who rated them. A week nobody rated says so and links the weeks someone did. Nothing is rated here; new calls are rated in the Decide menu. Then the Top 10 to watch, then one board per portal, a content card whose label band links to that portal's calls on All calls, with its new calls by verdict, the calls waiting, top picks, pursued calls closing within 14 days, the week's decisions and the scraper line. The judges' line at the foot links to Automation, Health. Earlier weeks are linked at the top. Before migration 005 it says to apply it. |
| `/calls` | **All calls** (section Calls), newest first, 100 at a time with Previous and Next under the table (`?page=`; a page past the last opens the last), and Showing N of M, or Showing 101 to 200 of M, at the bar's right. 200 rows made a 4 MB page that took two to three seconds to arrive; 100 make about 2 MB and a second. The filter row (SV4, CV2, PRO-946) has title search, Portals, Tag, Verdict (yes, maybe, no or not reviewed), Decision (Any, undecided, Pursue, Not relevant, Unsure, Submitted, Dismissed; Unsure picks the calls someone holds as Unsure), Filter result, Open, Closed and All, starting on Open (PRO-923), and the quick filters Due soon, New this week, Judges agree and Judges disagree; the verdict, judges, filter result and decision filters were header filters until 9 Dec 2026. Columns (PRO-571, PRO-572): Call, Filter (filter_result as passed for kept, rejected in the faintest grey (CV7), the tier, and the reject reason), Votes (the fit and both judges, then each person's latest vote, flagged people disagree, with the same reasons panel, and notes beside each vote, as the queue), Summary description, AI reason, Due, First seen (hidden by default) and Decide. The headers sort. Decide shows the call's decision as a word (Pursue and Submitted in white, the rest grey, undecided fainter) with who made it and when, your status (needs your decision on a kept yes or maybe call you have not decided, or You: and yours), and the Decide menu, with Fit for Velocity as on Needs review, whose button reads Decide, Change or Add yours: Change moves your decision, for example from Pursue to Submitted, and Add a note under it saves a note on its own; Add yours appears on a call someone else decided, so your decision is kept beside theirs. The header menus work as on Needs review. |
| `/requests` | **Requests** (section Automation, its first card and where Automation opens since 9 Dec 2026; Agent update requests and Decided requests until then; sitewide v2, AV1 and AV2, PRO-950): change requests from the portal assistant (docs/ASSISTANT.md, "Approvals"). A Waiting and Decided switch, each with its count, takes the place of the two cards. Waiting shows the requests waiting for approval, oldest first, each with who asked, why, and the preview of what approving would do, plus Approve (green) and Reject buttons and an optional note. Decided (`?view=decided`, PRO-573) lists the last 50 decided, with their status as a word (approved white, rejected grey, failed red), who decided, and the result, or what an approved request is waiting for. Automation's three cards (AV1): Requests (how many wait, yellow while any do, its line naming their kinds), Health (of each portal's newest scan, how many completed in the last 8 days, and how often Claude matches the team's decisions) and Fit settings (the tags and codes nobody has rated, yellow above zero). Automation's chip in the top bar shows how many requests are waiting. |
| `/health` | **Health** (section Automation, its second card; sitewide v2, AV3, PRO-950, 9 Dec 2026, in place of the Scans, Scan problems and Judge scoreboard pages). The heading asks Can we trust what the dashboard shows?, with an info button saying how each measure is counted. Four cards: Portals scanned (N of M: the portals whose newest scan completed in the last 8 days, of every portal with a scan; C2 said 24 hours, but the scan runs weekly, 9 Dec 2026), Scan problems (runs that failed, timed out or never recorded a finish, started in the last 7 days; red above zero), Claude matches the team (a whole percent, with N of M decided calls and Grok's percent: of the decided calls a judge gave a verdict on before anyone decided them, how many it called as the team decided) and Claude and Grok agree (N of M calls both judged). Then Latest scan by portal (Task 6 of the 9 Nov review, 18 Nov 2026): one row per portal from its newest scan that wrote to the ledger (dry runs and calls added by hand, component `<slug>_manual`, left out), with when it ran (a short day and time in the team's zone), its status as a word, what it fetched, filtered, reviewed and added, how many of this week's Top 10 came from that portal, and what to look at: failed, timed out or no finish recorded (red), no scan for over eight days (orange), running now or found nothing (grey); found nothing is a look, not a failure, since a portal with nothing open finds nothing (`lib/runs.ts` portalScan). Then folds, each a card with a count or hint at the right. Run history (`#runs`): the last 100 runs, with the Portals filter, an All runs and Problems switch with counts (`?runs=problems`: the runs that failed, timed out, or still say running two hours after they started, since the process probably died) and a Started column that sorts newest or oldest first (`?dir=asc`); each run's number (marked dry run when it was), portal and logo, status, start, finish, time taken, stage counts, error in red and log link. It opens on arrival when the address carries any of these. The Scans page's Most recent run card is gone, since it repeated the first row. Judges against the team's decisions (`#judges`): how Claude and Grok compare with your decisions, counting only verdicts given before anyone decided the call, because decided calls become examples in the judges' prompt; pursue and submitted count as yes, not relevant and dismissed as no. Per judge: how many it matched, its misses (a no on a call the team pursued), false alarms (a yes on a call the team passed on) and maybes. Then By person (calls decided and how often each judge matched them), Between people (how often two people agree on the calls both decided), Calls where people disagree, and Pursued calls a judge said no to, open with its count in orange when it holds any. Before migration 004 the judges' part says to apply it. |
| `/fit` | **Fit settings** (section Automation, its third card; Fit ratings until sitewide v2 renamed it on 9 Dec 2026, AV1 and AV4, PRO-950; Automation opened here from 9 Nov to 9 Dec 2026; PRO-487). The team's rating of each tag, keyword and NAICS code, in six sections (Capability area, Customer, Type, Access, Keywords, NAICS; Capability area was called Work until 9 Nov 2026), and the scale. Under the heading, one lead line says what the page rates and how the scores stand: scoring again with the latest ratings, or when they were last updated, a change updating them within about a minute. The heading's info button, How the fit score works (David, 18 Nov 2026), holds the rest for anyone to review: how every call's score is built from these ratings, how the slider and the note save, the open calls' bands, and the score's rules: the rating values, each part's weight and what it takes from the call, the bands, what rules a call out, the two caps and when a call has no score yet. Its numbers (`lib/fitratings.ts` FIT_WEIGHTS, FIT_VALUES, FIT_STRONG and FIT_POSSIBLE, read by fitRulesLines) are held equal to `review/fit.py`'s by tests/test_fit.py, so the page never explains a score the scoring does not give. The scale is one line of grey text: each stop's name, its points and what it means. Disagreements to review (FR2, moved here from the Fit review page) is a fold: the last 7 days' fit ratings, which come from the Decide menu (CV4), counted by choice, then each rating the fit score contradicts (Good fit on a weak or ruled out call, Not a fit on a strong one), newest first, with the call linked, its fit, who rated it what and the note; the weekly review of the fit ratings reads them, and nothing here changes a score. The sections are tabs in a segmented switch, one table at a time (`/fit?section=keyword`), each tab counting its rows and showing how many are not rated as a small yellow tag, with the section's rule on one line under the tabs (David, 9 Nov 2026). Each table runs: the tag, Rating and note (the slider saves when let go; the note saves as it is typed, a second after the last key or on leaving the box, and waits until the row is rated; its box is three lines tall and grows with a longer note), Calls, Judges and Team (David, 9 Nov 2026). On the Capability area section, the Calls column also says how many of a tag's calls a judge named it the primary focus of, the work that is most of what the buyer wants, with a bar for the share; every column header explains itself on hover or keyboard focus (David, 9 Nov 2026). Each row shows how many calls carry it, how many have it as their primary focus (Capability area), both judges' verdicts, the team's decisions and up to three examples. A rating is a slider that saves when let go, with Clear; its stops are neutral and the chosen one filled, with no tone colors (AV4); the page stays where it is. Anything the ledger holds that nobody has rated shows first in its section, marked not rated. A change queues a job and the worker scores every call again within about a minute. Above the tabs, Find narrows every section to the rows holding every word typed (in the name, what it covers, the note, or a NAICS code or its title, in any case) once the typing stops, each tab counting what matches, and Sort orders every section: Not rated first (the list's own order), Name, Rating from Core to Never with the unrated last, or Calls, most first; both stay in the address (`q`, `sort`; Task 3 of the 9 Nov review, 18 Nov 2026; `lib/fitratings.ts` arrangeFitRows). A rating says Saving... while it saves, then Saved for a few seconds, and a save that fails comes back to its row with the reason under the slider as well as at the top of the page. The card counts the tags and codes nobody has rated. Before migration 013 it says to apply it. |
| `/proposals` | **Proposals** (section Proposals; PRO-575): four view cards over the pursued, drafting and submitted calls and the Proposal Register (sitewide v2, PV1, PRO-946): To draft (its count yellow), Drafting (N waiting on you), Submitted and waiting (N results overdue, its count yellow while any is, or else the longest wait) and Results (N won, N lost, N no answer). The filter row is as on Calls, with no Table settings: Portals, Tag, and Open, Closed and All, starting on All since Submitted and waiting and Results hold calls past their deadline (PRO-923), then the view's quick filters; each view's key column is sortable. To draft (`/proposals`): pursued calls with no draft whose deadline has not passed and that no portal flagged closed (PRO-923), nearest deadline first. Its columns (PV3, PRO-949): Call, Due, Fit (as text, in place of Claude and Grok), Pursued (who and when) and Draft: Start the draft in green (PRO-576), or Cannot draft yet: and the reason in grey (an umbrella or an announcement, PRO-922; closed; or needs the solicitation first). Quick filter: Closing in 14 days (open and due within 14 days), a view of its own (`?view=closing`) until 9 Dec 2026. Drafting (`?view=drafting`): each pursuit being worked, soonest due first. Its columns (PV4, PRO-949): Call (the title opens the call's page on its portal, as on every table, since PRO-955; a Drive folder tag with the Drive icon beside the type opens the folder), Due, Where it stands (the workspace's status tag and step, as on Home, with the moving bar and percent while Claude works, then the step's state in words with the worker's phase, as `working: building outline, 2 of 4`; Open workspace (PRO-955), and for the owner, past the last gate, Mark submitted, which opens the workspace's Submit gate), Color team (the five built gates as diamonds, filled once passed, and N of 5 passed), Blocker (its text, or none; the owner's pencil opens the blocker box, saved on Enter or on leaving it, empty clearing it) and Owner. The review stage is one of the seven gates of Shaun's color team white paper, in order (Blue team, Black hat, Pink team, Red team, Green team, Gold team, White glove; `lib/stages.ts`, held equal to ledger/queries.py's REVIEW_STAGES by tests/test_review_stage.py; Shaun's round, RS1 and RS2, PRO-895); Black hat and Green team are not built, so the row draws five. Only the owner sees the controls, as with the workspace's other decisions (PW17), and each change adds a line to the workspace's history. Move to the next gate, Stop, Open workspace and Open Drive folder left the row on 9 Dec 2026, and the stage track gave way to the diamonds: the owner moves a draft past a gate, and stops it, from the workspace's Add material or stop menu (B2). Quick filters: Closing in 14 days, and Your turn (drafts whose current step waits on the viewer as owner). Submitted and waiting (`/proposals/submitted`; PV5): the calls submitted here with no result, and below them the Proposal Register's submissions still waiting on a result, each with its portal, a Proposal Register tag, the day it went in, a result expected 90 days later and the days waiting, its result recorded in the Register (PRO-952); a filed draft whose Register row records its result has left for Results. Columns: Call; Submitted (the date, by whom, and the confirmation number); Result expected (the result expected by date with where it came from on hover, the one Discovery found, else 90 days after the deadline; the days waiting; and an orange result overdue tag once the date passes); and Result (Record result in green, and No news yet). Due and the judges' verdicts left the view, since the deadline has passed. Overdue results come first, then the longest waiting. Anyone logged in can choose No news yet (the date moves 30 or 60 days on, guarded on the date the page showed, and the history notes it) or Record result (Won, Lost, Withdrawn or Cancelled by the agency, with an optional debrief and an optional What to do differently next time, which the next alignment check reads; Lost adds a reminder to ask for a debrief). A call marked Submitted outside the workspace gets a pursuit the first time either is used, so its result is kept too. Overdue results count on the Submitted and waiting card and in the top bar's Proposals number. Quick filter: Result overdue. Results (`/proposals/results`, Shaun's round, OC1 and OC2, PRO-896; `lib/outcomes.ts`; sitewide v2, PV6, PRO-949): every decided submission once (never a Register row marked not submitted, PRO-952), the calls submitted here (with their debrief and note for next time) and the Register's rows, a draft filed in the Register being listed as its pursuit with the Register's strength and exemplar. The Register's portal and type codes read as Calls names them (DSIP, SBIR Phase I; `lib/outcomes.ts` REGISTER_PORTALS and REGISTER_TYPES), on the table and in Win rate by portal, and the Portals filter matches either. Submissions waiting on a result have their own view: `/proposals/results?result=waiting` answers a 308 to Submitted and waiting. Each has its result in words: won (green), lost, withdrawn and cancelled by the agency as recorded, the Register's own outcome words, or no answer (a submission past its result expected by date with no result, or a Register row with no outcome 90 days after it went in; an undated Register row with no outcome counts as no answer). A filed draft with no result recorded here takes the Register's outcome. The Period menu (Last 12 months by default, Last 90 days, the current federal fiscal year from 1 Oct, All time; `?period=`) counts submissions by the day they went in, in the viewer's time zone; a Register row with no submitted date shows under All time only. This period shows three cards, whole percents and counts with no dollar figure until a value source exists: Win rate (won over won plus lost; no answer is not counted as lost), Submission rate (drafts submitted over drafts started, each draft counted from the day it started) and Not finished (drafts closed with Stop; a no-go is not counted), with How these are counted behind an info button. The result switch (All, No answer, Lost, Won, each with its count in the period; `?result=`) narrows the list, not the cards. The table: Submission (the portal's logo, the title, portal and agency), Type (grey outline), Submitted, Result, and Strength and Exemplar in plain grey. Beside the list: Win rate by portal, all time, as a small table, All portals (or Chosen portals) first, counting every submission once, then each of the Register's portals with something decided, with a bar, the whole percent and N of M, the portals with nothing decided left out and a line saying so; then submitted and won by calendar quarter for the current year (bars in mid grey and green, each count labelled, a tooltip per quarter and a table for screen readers). The Results card counts the decided submissions, all time. |
| `/proposals/{call id}` | **The proposal workspace** (PRO-580): one pursuit step by step, with its header, stage strip, step list and the open step's card and actions; `&view=slop` opens the AI slop check's result. See The proposal workspace below. |

Old addresses answer permanent redirects (308) from the proxy before anything else runs (`lib/moved.ts`; David took
B4's default on 9 Dec 2026):

- `/review?view=due-soon`, `new`, `judges-agree` and `judges-disagree`: Needs review with that quick filter on, the
  rest of the address kept.
- `judges=agree` or `judges=disagree` on `/review` or `/calls` (the old header filter): the Judges agree or Judges
  disagree quick filter, the rest kept.
- `/proposals?view=closing`: Drafting with Closing in 14 days on, the rest kept.
- `/proposals/results?result=waiting`: Submitted and waiting, keeping only the portal, tag and open or closed filters.
- `/runs` and `/runs?view=problems`: Health's run history, open (`/health?runs=all#runs`, or `runs=problems`), keeping
  only the Portals filter and the oldest first sort.
- `/judges`: `/health#judges`.
- `/fit-review`: Needs review with New this week on (`/review?quick=new`), since calls are rated in the Decide menu.
- `/top10-reviews`: `/brief#pick-ratings`.

`/requests` and `/fit` keep their addresses as Requests and Fit settings, and `/runs/<id>/log` still serves a run's log.

The queue and Results' win rate by portal use the "Triage backlog" and "Win rate by portal" queries
from [LEDGER_SCHEMA.md](LEDGER_SCHEMA.md); the New this week quick filter uses its "New calls this
week" predicate; Health's judges folds use its "Judge scoreboard" query.

A call is closed when a portal adapter flagged it closed (any `calls.extra` key ending in `_closed` set to true; Vulcan
SOF writes `vulcan_closed`) or its deadline has passed (David, 18 Nov 2026; `lib/queries.ts` openWhere and closedWhere).
A closed call stays in the ledger and on All calls, where the Closed filter finds it, but it leaves this week's Top 10,
Needs review and its quick filters, the Unsure view, the bar's Open filter and the counts built on them. A call with no
deadline, or one the dashboard cannot read, is open unless flagged. A future portal adapter gets the badge and the
filter by setting its own `_closed` key.

Under each call's title, the meta line shows its portal, then the details `lib/details.ts` reads
from its columns and `calls.extra` (PRO-535): the type, unless the portal name ends with it (NASA
Forecast's "Forecast"); the office (SAM.gov's agency path is shortened to its sub-tier, with the
whole path on hover); the set-aside ("set-aside to be determined" where NASA writes "To Be
Determined") and NAICS code when the portal gives them; SAM.gov's solicitation number, first
contact and attachment count; NSTXL's
members-only badge; Front Door's location, with a link when it reposts a SAM.gov notice; and for
AFWERX and SpaceWERX a badge per service whose topics a cycle includes, plus "opens <date>" until
submissions open, with the pre-release date on hover (PRO-542); NASA Forecast's expected
solicitation quarter (award quarter on hover), estimated value and first contact; DOE SBIR's
"upcoming" badge; and Space Florida's document count, linked to the first, with an "intent to
award" badge (PRO-549). Deadlines written as ISO timestamps (SAM.gov, DIU) show in the dashboard's
time zone, and hovering a due date shows where it came from when the portal says (NSTXL's or DOE's
sentence, DIU's wording), or why there is none: a Get Funded listing with no close date, a NASA
forecast (with its expected solicitation quarter), or an APFIT cycle, whose deadlines each
organization sets. An empty due cell says why in a word or two (forecast, members only, see
documents, no close date, set by sponsor), with the whole reason on hover.

Below the details, each call's tags show as badges (PRO-557): its one type first, in a grey outline (blue until
sitewide v2, SV1), then
its work, customer and access tags in the list's order. The type is the one the call's own data
sets, else Claude's, else Grok's. Hovering a tag says who set it ("the call's data", Claude,
Grok), and on the type, any other type a judge picked. A detail that repeats a tag, such as
NSTXL's "members only" badge, is left out. The review queue and All calls have a Tag filter,
grouped as the list is, and Settings can hide the tags. The tags come from `call_tags` and the
tag list from `tag_list` (migrations 006 and 007); before those exist the pages show no tags.

A contact is linked to its address unless no word of the name appears in the address. NASA's
forecast lists one person's name with another person's address on some rows, so there the name and
the address show apart, and a click never emails someone else by surprise (PRO-551).

Log links in Health's run history open `/runs/<id>/log`, which serves the file named in runs.log_path, but only from
the pipeline's log directory on the same machine. On any other host it says the log is not
there.

Every page follows the window's width, with 24px on each side. Tables wrap their text to fit
rather than hide columns behind a sideways scroll. The filters sit in a bar above the table,
which wraps on a narrow window. `tests/test_dashboard_layout.py` checks each page at widths from 1024 to 2560px against a
running dashboard, and is skipped without one (PRO-552):

```powershell
$env:DASHBOARD_TEST_URL = "http://localhost:8000"; pytest tests/test_dashboard_layout.py
```

Every filter and sort is a link, so a filtered view can be shared. Choices in the bar and the
header menus apply at once; the Portals menu applies when it closes (`components/MenuController.tsx`
also closes an open menu on a click outside it or Escape). `tests/test_dashboard_filters.py`
checks the bar and the headers against a running dashboard, the same way; it only reads.

Table settings, at the right of the Calls filter row (except on Top 10) and in the account menu on Calls, opens a
dialog where each person turns Needs review's and All calls' columns on or off; Call and Decide (Decision on All calls) always show. The choice is
kept in a cookie for that browser, and Reset to defaults clears it. By default Tier, the keyword
filter's match strength, is hidden (PRO-555). `tests/test_dashboard_settings.py` checks the dialog
against a running dashboard, the same way.

## The live ranking

Shaun's round (spec RK1 to RK6, PRO-893) ranks calls live by fit score; the Monday brief and /brief keep their own
frozen Top 10. `lib/ranking.ts` holds the rule and `lib/queries.ts` rankingCandidates reads its calls: every open
call with a fit score, with its days left and whether it has a pursuit.

- The pool (RK1): open (not flagged closed, deadline not passed), a fit score that does not rule the call out
  (David, 2 Dec 2026), no team decision, no pursuit, a call rather than an umbrella or announcement, and not yet at
  its closing day. A call leaves the pool on its closing day (`DROP_DAYS = 0`; David, 8 Dec 2026, A1 of the sitewide
  v2 package, PRO-948), in place of Shaun's rule that dropped it 7 days before its deadline. A call with no deadline
  stays in. `poolExclusion` names the reason a call is out, `closes today` for one on its closing day.
- The groups (RK2): `TYPE_GROUPS` maps the portal's type to Proposals, RFIs or Events (David's interim mapping of
  2 Dec 2026, which Shaun refines; edit that table); NSTXL's OTA opportunities are Proposals (PRO-951). Presolicitations, special notices, the SBIR and STTR cycles and
  any type not listed rank under All only.
- The order (RK3): fit score, highest first; then the nearest deadline, a call with none after any date; then the
  newest; then the id. Show top is 5, 10, 15 or 20 (`?top=`, 10 by default); the tab is `?group=`, Proposals by
  default.
- This week's pool (RK6), over the last 7 days as the New this week quick filter counts them (David, 2 Dec 2026: the
  weekly scan runs Sunday night, so a week from Monday would count its calls as carried over): carried over, new
  (first seen in them), closed (every call that would be in the pool but closes today, `poolCounts`; until 9 Dec
  2026, dropped, the calls inside 7 days of their deadline) and pursued (pursued in them). Feedback is still dated to
  the Monday its week starts on (`weekStart`).

Calls, Top 10 (`/review?view=top10`, PRO-894) shows it. Its lead line reads "Ranked by fit across every open call
nobody has decided, carried over and new. A call leaves the ranking on its closing day.", with How the rank is built
(`HOW_THE_RANK_IS_BUILT`) behind an info button beside it (sitewide v2, CV6, SV7). The filter row holds Portals, Tag,
Show top (5, 10, 15 or 20, `?top=`, applied when chosen), the call types as a switch, Proposals, RFIs, Events and All,
each with its count (`?group=`; tabs until 9 Dec 2026), and the quick filters Due soon and New this week, which
narrow the ranking; it has no Open or closed choice, since the pool holds open calls only, and no Table settings. Then
the table (`components/RankingTable.tsx`): the rank in grey, the call with its portal, agency and type and a grey new
this week tag on a call first seen in the last 7 days, the deadline and days left (orange within 7 days), the fit as
text, and the reasons behind the score (`fit_why`), with no verdicts, votes or Decide menu. Each row's options menu (`details.row-menu`) holds Give feedback
on this rank, which opens a box under the reasons (`?feedback=<id>`) and saves the viewer's note in `call_feedback`
(kind rank, one per call and person, dated to the week's Monday; `rankFeedbackAction`), after which the row says
feedback sent; Pursue: move to Proposals, which records Pursue through the decide action, says the call moved to
Proposals, To draft, and takes it out of the ranking; and Open on the portal. Under the table, This week's pool as
four inset cards: Carried over, New this week, Closed (left on their closing day) and Pursued. The Top 10 card counts the first ten proposals and names the pool's
size, on every Calls view and on All calls. Other Calls views mark a call in the Monday brief's Top 10 with Monday
brief, #N, since Top 10 now means the live ranking.

## Start the draft and the draft badges

Start the draft (P6, PRO-576) opens a dialog from a pursued call's Start the draft button on To
draft or in its Decide cell, or on arrival at `/proposals?start=<call id>` after Pursue and start
the draft. It shows the call, its portal and deadline, and asks for:

- **Format:** read from the call's type (a Sources Sought or RFI gives RFI response; SBIR or STTR
  the technical volume; a solicitation, RFP or BAA a full proposal; anything else a white paper),
  and changeable.
- **Mode:** how far the draft runs before it stops for its owner (PRO-969): Manual, Semi-Auto or Auto, each with where
  it stops. The owner can change it later, at any step, from the workspace's Progress panel.
- **Working with (optional):** anyone else in DASHBOARD_USERS. The owner is the viewer.
- **Direction (optional):** up to 2,000 characters for the worker.
- **Builds on (optional):** past work from the Proposal Library, as the worker last indexed it
  (`drive_items`): past submissions newest first, then the company reference files. Until the
  library is indexed the dialog says so. Only items the index holds are kept.

The dialog also names the Drive folder the worker will create,
`02 Submissions/YYYY-MM-DD_portal_short-title/` as in docs/LIBRARY_CONVENTIONS.md. Start is the
person's approval to spend: it writes
the pursuit, its Discovery step queued for the worker, and the first line of its history, in one
transaction that locks the call. Proposals' Drafting view opens next.

It is refused, with the reason, when:

- the worker has never run (Drafting is not set up yet: the dialog says so and holds Start back;
  P8);
- the call already has a draft (who started it, and when);
- the call is an umbrella (its calls are drafted one by one) or an announcement (nothing to submit
  yet), whatever its decision (PRO-922, David, 7 Dec 2026: an umbrella was drafted from the 9 Nov
  demo); Pursue stays allowed on both;
- the call is marked Not relevant, or is not pursued;
- the call is closed (its portal flagged it, or its deadline has passed: PRO-923), or its page is members
  only so the worker cannot read the solicitation.

A worker that has gone quiet for ten minutes does not refuse: the dialog says when it was last seen,
and Discovery waits in the queue.

While the dialog waits on the server (Task 2 of the 9 Nov review, 18 Nov 2026; on 9 Nov the draft was started 15
seconds before its suggestion came):

- **Suggest:** from the click it says Asking Claude... with a turning ring, then Claude is reading the call and your
  past work. Start is held back, with Start waits for Claude's suggestion beside it, until the suggestion lands, fails
  or is given up after three minutes (one took 31 seconds on 9 Nov). A request parked while the assistant is offline
  (no heartbeat for two minutes) holds nothing back, so a draft can start without it (`lib/suggest.ts`
  suggestionInFlight).
- **Errors:** a request that does not go through, a failed suggestion and one that never came each say so, with Retry,
  which asks again.
- **Start:** it says Starting... with a turning ring while the form posts, and Suggest and Retry wait for it. The notice
  on Drafting says where the draft shows up: under Drafting, in its workspace, and in its own folder in the Proposal
  Library's 02 Submissions on Drive (`lib/proposals.ts` startedNotice).

`tests/test_dashboard_draft_loading.py` drives these in a browser against a throwaway Postgres (WORKSPACE_TESTS=1).

Wherever a call with a draft is listed (the briefs' Top 10, every Calls view, every Proposals view), a
badge on its own line under its details says where the draft stands (DB1, DB2): draft started, step
N, Go or no-go, draft finished at the Submit gate, submitted with its date, no-go, or draft closed. Every draft badge
is grey (sitewide v2, SV1, PRO-945).
The badge opens a menu (DB3): who owns the draft and its step, or who submitted it, when and when the
result is expected; the draft in Google Drive once the worker has made its folder; and View in
Proposals.

## The proposal workspace

`/proposals/{call id}` (PW1 to PW25, PRO-580) follows one pursuit step by step. Open workspace on Proposals'
Drafting rows (PRO-955), the call's title on Home's Drafting card, Open workspace in a call's Decide cell, and its
draft badge's menu all lead here; the header's "On <portal>" link opens the call's page on its portal. The Writer is the
worker's model, Claude Opus 5.5 at max effort (PRO-953) unless WRITER_MODEL or WRITER_EFFORT names another on the scan PC, so the page calls
it the Writer rather than naming a model.

Since 8 Dec 2026 the page follows layout v2 (docs/design/workspace-v2, its README the specification, WV1 to WV21;
PRO-930 to PRO-936), in which each part has one job: the header says what the proposal is, the step list where it
stands and the way between its steps, the card's header the open step's state and its decision, the card's body what
the Writer prepared or is doing, and a toast confirms an action. David decided on 8 Dec 2026 that decisions leave the
step list's rows (B1), that the spend leaves the header while the cap still stops a step (B2), that the menu is named
Add material or stop and holds the no-go (B4), and that Approve stays green (B5). Screenshots, from the browser suite's
seeded drafts: [a step waiting on its owner](design/workspace-v2/screenshots/waiting.png),
[a step running](design/workspace-v2/screenshots/running.png),
[Reviews with its gate reviews](design/workspace-v2/screenshots/reviews.png) and
[the stacked layout below 1,100 px](design/workspace-v2/screenshots/stacked.png).

- **Page (layout v2, WV1 and WV5, PRO-930):** the workspace keeps the app's page rule, as Home does: it spans the window with 24 px each side (David, 8 Dec 2026, in place of WV1's 2,200 px cap). The step list is a 480 px card beside the step card and stays in view while the card scrolls, scrolling itself when taller than the window; below 1,100 px the two stack, the step list first.
- **Header (PW1, PW19, PW24; WV2 and WV3):**
  - the portal's logo, the breadcrumb with the stage (Qualifying to Not submitted yet, or No-go, Submitted or Closed), and the title;
  - the facts, each only when it has a value: the portal and the format (`DSIP / SBIR or STTR technical volume`), the deadline with the days left, the owner, the people working with them, and the Drive folder: the Drive icon and the folder's path, `Google Drive / 02 Submissions / <folder>`, one link that opens it in a new tab, the folder's own name cut short with an ellipsis when long (on the scan PC until Drive is set up). The mode is in the Progress panel; the spend is not shown, and the cap still stops a step;
  - at the right, People and History, each opening a panel under the header; the Checklist panel opens from the step list.
- **Notices (WV4):** a success, such as `Go recorded. The outline is queued.`, shows as a toast at the bottom right with Done and Dismiss, until dismissed or the page is left; Dismiss also drops it from the address. An error shows in the card's header, beside the action that failed.
- **Step list (PW1 to PW3; layout v2, WV6 to WV10 and WV16, PRO-931):** where the draft stands and the way between its steps; nothing in it decides (David, 8 Dec 2026: the row decisions of PRO-925 left with layout v2, and the card decides).
  - **Progress:** `Step 5 of 9` (or the gate it waits at, or how it ended), then the track: six stages, each its name (the current one bold white), a bar and its gates. A done step fills its share of its stage's bar in grey, a step waiting on its owner its share in yellow, a working step its share times its percent in moving grey stripes; a queued step fills nothing (Qualify has four steps, Plan one, Draft two, Review one, Finalize one; Submit fills when submitted). Under each stage its color team gates as diamonds in the gate's color, filled once passed and hollow still to come (`lib/stages.ts` GATE_PLACES): Blue and the white Go diamond under Qualify, Pink under Plan, Red and Gold under Review, White glove under Finalize, and the deadline under Submit. Black hat and Green team are not drawn until built; the track's label says so.
  - **Mode (PRO-969, David, 10 Dec 2026):** under the track while the draft is worked, how far it runs before it stops for its owner, with a line saying where. Only the owner switches it, at any step, while a step runs or waits; everyone else reads it.
    - **Manual:** after every step, for the owner to review and start the next.
    - **Semi-Auto:** after each color team review (Alignment with the Blue team, the Outline with the Pink team, Reviews with the Red and Gold teams, Final checks with the White glove), at Go or no-go, and once the submission packet is ready.
    - **Auto:** once the submission packet is ready, since a person fills in what is marked for a person and submits on the portal; nothing here can submit. It stops sooner only where the work says not to bid: a brief that recommends No-go or that nobody could read, or a Gold team that says no-bid.
    - Every mode stops on a failed step and at the spending cap. In Semi-Auto and Auto, a step cut off when the worker or the PC restarted runs again by itself, once; in Manual it waits for Retry.
    - Where the mode does not stop, the worker approves the step at its next look, within about 20 seconds, recording what the owner's click would: the Writer's angle as the direction when there is none, the brief's recommendation with its conditions on the checklist, and the reviewers' changes accepted. The history says `approved automatically (Auto)`.
    - In Auto, what a color team finds goes back to the Writer before the draft goes on, up to three rounds (PRO-970, PRO-973, David, 10 Dec 2026). Alignment goes back with the themes the Blue team cut, the Outline with the Pink team's gaps, and Reviews with the evaluators' deficiencies, the Gold team's blockers and the claims no fact supports, its reviewers' changes accepted first. Only what the text can fix counts: each team says which of its findings wait for a person. The rounds stop when nothing is left for the text, when one leaves as many as the one before, or after three. The history gives each round's number and count (`Outline sent back: Fix the 4 gaps the Pink team found (round 1 of 3).`), then why they stopped and what is still open. The White glove's findings wait with the rest at Submit.
    - A switch to a mode that would not stop at the step waiting now approves that step, so it says so and asks first.
    - A draft started before 10 Dec 2026 keeps what its approval setting meant: every step is Manual, key gates only is Semi-Auto.
  - **Stages:** one group per stage, open for the current step's stage, the open step's and any stage with a step queued or working; the rest closed, opened and closed by hand. Each says when it was done (its last decision), its target from the milestones Requirements and checklist set (orange once passed), or for Submit the deadline.
  - **Rows:** the steps with the gates they run, in order: Discovery, Opportunity summary, Alignment, Blue team review, Requirements and checklist, Go or no-go; Outline, Pink team review; First draft, Compliance check; Reviews, Red team scoring, Gold team decision; Final checks, White glove review; Submission packet. Each has its number (or a diamond), its name and its state in words: not started, queued, working, your turn (yellow) for the owner and waiting on the owner for anyone else, done, failed (red), budget reached, stopped. A gate reads passed once it ran clean, or what it found in red (`3 gaps`, `2 deficiencies`, `fix first`); still to come it has no word. A line of detail shows on the open row, a running one, and on hover or focus: who approved a step and when, with its key result (the direction, the checklist's size, the gate's decision and first condition); when a waiting step was prepared and its target; a gate's one-line result, or where it runs. A reached step opens with `?step=` (a done step read only); a gate row opens the step that runs it at its review.
  - **Added material (PRO-971, David, 10 Dec 2026):** under the checklist once anyone has added some: how many notes, and for each its first line, who added it and when, and the steps that read it. A step is named when its prompts held the note, which the worker records as it sends them; a step from before 10 Dec 2026 recorded nothing, and the note says so. Opened, a note shows its full text with its links, and Remove, for the owner and the person who added it: later steps stop reading it, and the history keeps it.
  - **Changes made in Word (PRO-983, David, 10 Dec 2026):** under the added material once the worker has read any: each reading of a draft's Word file on Drive, the newest first, with the draft, how many changes, who saved the file and when, and when it was read. Opened, it lists each change under its section with the words before and now, says how many comments and pictures stay in the Word file alone and how many dashes the new words have, and links to the file. While a draft waits at Final checks or the Submit gate, Needs you links to its Word file, and both cards count what is left as the worker last read it. How the worker reads them: docs/RUNBOOK.md, Editing a draft in Word.
  - **Color Team Review, at the top (PRO-975, David, 10 Dec 2026):** a bar under the stage track at every step, also while the worker runs, from the first color team's review on: how many of the five teams have finished, the newest one's word ("Gold team: fix first"), what the draft's text still has open once Reviews has read it, and how many tasks the teams left for people. The whole bar opens the full report.
  - **Color Team Review (PRO-975, David, 10 Dec 2026):** again above the checklist at every step, from the first color team's review on: how many of the five teams have reviewed the draft, when it was brought up to date, and Read the full report. The report opens in place of the step's card (`?view=review`), with the steps beside it, links to its parts, and Open the Word file in Drive; the submission packet's card has a Color Team Review button for it too. It says where the proposal stands (each team's verdict, and how much it found at its first and its last look), what is still open once with who has it and by when, then for each team what it checked against, what it found at each look, what changed because of it, and its final analysis in its own words, and last the changes the reviewers proposed. The worker puts it together after each color team review from what every attempt saved, asking the model nothing (`drafting/review_report.py`). `lib/markdown.ts` reads its text and `components/Markdown.tsx` draws it, as elements only.
  - **Submission checklist:** once Requirements and checklist has made one, done of total with a bar, up to three items still open (late ones first, in orange, then by due date) and All n items, which opens the Checklist panel.
- **The worker, live (PRO-927, David, 7 Dec 2026; in place since layout v2, WV9, WV13, WV14, PRO-933):** while a step of the draft waits for the worker or is worked, the page asks again every 10 seconds (`components/WorkspaceLive.tsx`, reading `GET /api/workspace?call=<id>`, no-store, the same steps the page shows and no title or document), and the time so far moves each second. There is no band: what it knows shows where the step is.
  - **In the step list:** the step's row reads queued or working. Queued, its line says its place in line (the worker takes steps by id, one at a time, across every draft being worked) and when it is likely to start: what is left of the step the worker is on, the usual time of each step ahead and the worker's next look, 20 seconds. Working, its line reads `Phase 2 of 4, 50%. Building outline, 2 min so far`, with a bar under the row, and the stage track's bar moves with it.
  - **In the card's header:** for the open step, the same queued line, or `Working: building outline, phase 2 of 4. 2 min so far, usually about 5 min. $0.21 spent so far.` with a full-width bar and its share done. A done step open while another runs shows a compact Working line with that step, its phase and share, and Open.
  - **In the card's body:** What Claude is doing, for the open step while it runs: the phases finished with their times, the one running with its usual time, and how many are still to come.
  - The phase is what the worker records (`Reading the record`, each model call by its label, `Saving to Drive`); the share done is the phases done plus the current one's share by its usual time, held at 95% until the step is saved. The usual times are the medians of finished attempts and calls (`lib/progress.ts`), with defaults until there is history. With the worker offline the line says when it was last seen and gives no estimate. When any step's state changes the page reloads its data on its own, so what the worker saved shows without a reload. Proposals, Drafting shows the running step's phase too, as `working: building outline, 2 of 4`.
- **The step card's header (PW4, PW15, PW19; layout v2, WV11, WV12, WV19, PRO-932):** the first thing in the card, and it stays at the top of the window while the card scrolls, so the decision is always in view.
  - The step's name and its state as a tag: Your turn (yellow) for the owner, Waiting on the owner for anyone else, Working, Queued, Done, Failed (red), Budget reached (yellow) or Stopped.
  - At the right, the owner's decisions, in order: the primary one filled in green (Approve and continue, Go at the gate, Mark submitted at Submit), then Go with conditions and Ask for changes, outlined in grey, then Add material or stop, a menu with Add material, the stop the step allows (Stop here, no-go on steps 1 to 4; No-go at the gate) and, for the owner while the draft is worked, Move to the next gate (named for the gate, such as Move to pink team; absent past the last gate) and Stop the draft (B2, PRO-949: they left Proposals' Drafting rows on 9 Dec 2026), each a form that opens inside it. Holding Add material alone, the menu says so; that is all anyone working with the owner sees. Ask for changes, Go with conditions, Mark submitted and Alignment's Approve (with the direction to carry forward) open their form under the header. Reviews keeps Approve disabled until every change is decided, and Final checks until the final version is Ready, with the reason in words; Final checks has Check again beside it.
  - Under them, a line by state: Your call and the step's question, with what its gate found (The Pink team passed it.); Waiting on the owner to decide; the worker's queue; working; the reason a step failed, with Retry; the cap a step would pass and what was spent, with Raise the cap; or Approved, when and by whom, read only.
  - An action's error shows in the header, beside what failed; a success shows as the toast.
- **Needs you (PRO-974, David, 10 Dec 2026):** while the draft waits for its owner, or a step failed or met the cap, the card it stopped at opens with what it needs: where it got to and why it stopped; what to decide; what to supply, as counts of each kind of placeholder with a link to where they are; the next four tasks on the checklist with who and by when, late ones first; what is still wrong after the rounds of fixes, claims with no fact first, with the rest in the Color Team Review; and the dates. Anyone but the owner reads it as Needs and the owner's name. It is left out when there is nothing to say beyond Your call (`lib/needs.ts`, `components/NeedsYou.tsx`). In Semi-Auto and Auto, #bd-team gets the short version (docs/RUNBOOK.md, Workspace notices in Slack).
- **The step card's body:** what the step is for, the note when it was redone after Ask for changes, the files saved, the step's own screen, what the Writer prepared (the key points), and the full document.
- **Color team reviews (layout v2, WV15, PRO-935):** a step that ran a gate shows its review as one row near the top of its card, after the files: the Blue team on Alignment, the Pink team on the Outline, the Red team then the Gold team on Reviews, the White glove on Final checks. Closed, the row has the gate's color on its left edge, its diamond, its name and verdict (passed, `3 gaps`, `1 theme cut`, `2 deficiencies`, submit, fix first, no-bid, `2 to fix`, or read the review), its one-line result and Show review. Open, the rules it checked against and its checks, each pass or fail with its evidence, when the review names them (PRO-934); the Blue team's starts with its verdict, and each of its checks reads before and after the cuts, such as "7 of 9 before the cuts; the 6 kept all pass", failing only when a theme it kept does (PRO-965); what it found (the themes kept and cut; the gaps, each with the section that should answer it; each evaluator's factors with strengths, weaknesses, deficiencies and risks; the recommendation, its reasons and blockers; what to fix before submitting), with `for a person` and what that person must do beside a finding no change to the text can fix (PRO-973); and a footer with when it ran, its time and spend from its own phases, and its saved review in Drive (on the scan PC until Drive is set up). A gate that found problems starts open, and a gate row in the step list opens its review on arrival.
- **Actions.** Only the owner decides (PW17); everyone else sees whom the step waits on. Each is guarded by the step's state and the time the page showed it, so a page left open while the step changed saves nothing and says so.
  - **Approve and continue:** the step is done and the next is queued for the worker.
  - **Ask for changes:** takes a note; the step is queued again with it, and the Writer redoes it with the note, its last version and, for Alignment and the Outline, what the color team found in it (PRO-970). On Reviews it does one round of fixes (PRO-973): the changes decided so far go into the next draft (Draft v2.1), the Writer fixes what the Red and the Gold team found, and both score that draft.
  - **Send back (PRO-976, David, 10 Dec 2026):** Send back here, on the card of any step the draft has passed, and Send back on the submission packet's card, with the step to choose (Reviews first). Takes a note saying why; the step is queued again with it, then the steps after it run as the mode has it. The form says which steps run again and what they cost last time. They go on from the newest text of the draft, with what people changed in its Word file, every earlier version is kept, and the review stage returns to the last gate before the step. Until they run, the later steps read `runs again`, their cards say they are from before, and the track counts them as still to come. Disabled while the worker has a step.
  - **Stop here, no-go:** steps 1 to 4, in Add material or stop. Takes the reason and what would change the answer; the draft stops and the call is marked Not relevant with that reason (P7).
  - **At the gate:** Go; Go with conditions, one per line, each joining the checklist as an item the owner owns; or No-go with its reason, in Add material or stop.
  - **Move to the next gate and Stop the draft:** in Add material or stop, the owner's while the draft is worked (B2, David, 9 Dec 2026, until the color team agents run every gate). The first moves the review stage one gate on, refused when the stage changed since the page loaded; the second closes the draft, stops its waiting steps and counts it as started, not finished. Each adds a line to the history.
  - **Retry:** queues a failed step again, with the note when it was a redo.
  - **Raise the cap:** sets a higher budget and queues the step that reached the cap again.
- **Colors and type (WV17, WV18, PRO-936):** grey by default, and color only where it says something. Yellow is for what needs the owner: Your turn, Your call, a ready step's share of its stage, the open row's edge, changes still to decide and Discovery's tasks for the owner, plus focus rings and link hover. Green moves a proposal forward and is on nothing else: Approve, Go, Mark submitted and the toast's Done. Orange is late or at risk: a late checklist item, a target that has passed, a Marginal rating, a moderate or stretch fit, a point that depends or is a risk, a draft the AI slop check calls not ready. Red is a failure or a problem: Failed, gaps, deficiencies, blockers, what to fix, a check to fix, an Unacceptable rating, a poor fit, the no-go. The gates' own colors mark only their diamonds and their review rows' edges. Work in progress is a light grey, in moving stripes on its bars; blue is not used for it. Headings inside the card read as sentences in the body face (What Claude is doing, Sections, Checks); uppercase labels stay for table headers, the step list's Progress, stage names and Submission checklist, tags and state words.
- **Accessibility (WV21):** every control is a button, a link or a details summary, and icon-only buttons have a label. Status is always a word as well as a color. The open row carries `aria-current="page"` and the current stage's column `aria-current="step"`. A bar that shows a number is a `progressbar` with its value; the rest are hidden from screen readers. The toast is a status and an error an alert. Anchors and focus in the card land below its sticky header. Motion stops under `prefers-reduced-motion`.
- **What the people working with the owner do (PW24):** they add material (a note or a link, which the Writer reads from the next step on) and tick checklist items; the owner can too.
- **History (PW16):** every event with its time and who, newest first.

Each step also has its own screen (PRO-581):

- **Discovery (PW6):** the eight tasks with their states (done, working, for you) and a progress line, the pages and files left for the owner to fetch, and when the result is expected.
- **Opportunity summary (PW7):** the summary's opening paragraph with the call's agency, type, deadline and portal; the button reads Continue to Alignment.
- **Alignment (PW8):** the verdict and how the call aligns for Velocity, as tagged points (fits, past work, depends, risk, needs, no clash) with their sources; the owner's direction from Start the draft beside the Writer's proposed angle. Your call offers Keep mine, Use the Writer's angle or Write a new one; approving saves the chosen direction, which carries forward. Since 2 Dec 2026 the step ends with the Blue team's review of the win themes (PRO-908; docs/plans/color-team.md, gate 1): its file, Blue team review, sits beside the alignment; the card's summary says Blue team: pass, or how many themes were cut and why; and the review stage moves forward to Blue team. What it cut is named at the end of the Writer's angle, under the choice of direction, beside the direction at the Outline, and in the alignment document itself, which tells the later steps to leave it out whichever direction the owner keeps (PRO-965).
- **Requirements and checklist (PW9):** the volumes, page limit and format, evaluation, eligibility and keywords, the internal submit-by date, and the checklist in its six parts, tickable here as in the header's panel.
- **Go or no-go (PW10):** the decision brief (fit rating, win themes, critical gaps with how to address each, effort and timing, the recommendation) and what each choice does; Go with conditions starts with the Writer's conditions filled in. The brief reads the Blue team's review, and its win themes are the ones the Blue team kept (PRO-908).
- **Outline (PW11):** the direction and the past work, each a last chance to change (the owner edits the direction; the owner and the people working with them add past work from the Proposal Library's index, or by name or link, and remove it; Refresh the list asks the worker to index the library again, one refresh at a time), then the sections with the criterion each answers, their share and what they draw on, and any criterion with no section. When the sections fall to more than one volume writer, the table adds a Writer column naming who drafts each one at the First draft (PRO-906); an outline with one writer has no Writer column. Since 2 Dec 2026 the step ends with the Pink team's review of the plan (PRO-904; docs/plans/color-team.md, gate 3): its file, Pink team review, sits beside the outline, and the card's summary says Pink team: pass, or lists each gap with the section that should answer it. Approving the Outline locks the direction and the past work. When the Pink team's review finishes, the draft's review stage on Drafting moves to Pink team, with the worker's line in its history and a line on the card, unless the owner has set it at Pink team or later (PRO-907); the owner can still set it by hand.
- **First draft and Compliance check:** the draft's words and what is left to fill; what the check corrected and how many warnings to check; and the AI slop check's verdict on the draft the step saved, with a link to the latest result. When the outline gives sections to more than one volume writer (PRO-905; docs/plans/color-team.md, step 3), the First draft's summary names the writers and how many sections each wrote, and any section that came back without its heading. A section's writer is the one the outline named (technical, management or past performance), or its title decides.
- **Reviews (PW12, PW25):** the AI slop check's row (the newest verdict, See the result, automatic), then the three reviewers in turn: the external evaluator and the second evaluator, each with their ratings in words per criterion (Marginal in orange, Unacceptable in red, the rest grey) and their strengths and weaknesses, then Velocity leadership, who does not rate. Each row says how many changes it suggested and how many are still to decide. Under them, each reviewer's changes: the section, the text now (struck through), the suggestion and why, with Accept, Reject and Edit at the right, and Accept all per reviewer. A decided change shows who decided it and when, with Undo while Reviews is still ready. Only the owner decides; the people working with the owner see the changes. Approve and continue stays disabled until every change is decided (the server refuses too), and approving queues Final checks, which puts the accepted and edited changes into Draft v3. The history and the notice say how many were accepted, edited and rejected. Since 2 Dec 2026 the two evaluators score as the Red team (PRO-911; docs/plans/color-team.md, gate 4): each rating's Findings show strengths, weaknesses and significant weaknesses, deficiencies (disqualifying until fixed) and risks, each citing its page; the summary counts the deficiencies; and the review stage moves forward to Red team. The step then ends with the Gold team's recommendation (PRO-910; docs/plans/color-team.md, gate 6): submit, fix first or no-bid, weighed from the reviews with cited reasons, in its file Gold team review and on the card with its first reason; the review stage moves forward to Gold team, and the decision stays the owner's. After a round of fixes (PRO-973), the screen opens with the round: its number, the draft it made and what became of each finding (fixed, for a person, or not fixed, each with how), and the file What round 1 fixed holds the same. The two evaluators and the Gold team read that draft; Velocity leadership, whose changes were decided at the first look, does not read again. Claims with no fact behind them are listed, and what only a person can do joins the submission checklist.

- **Final checks (PW13):** the nine checks with their result in words (formatting, the page fit against the outline's page limit, the compliance re-check, the placeholder sweep, the AI slop check's final pass with the dash check, the submission package check, the White glove review of what the evaluator will receive with the days left, the checklist, the final version saved; the White glove's review, PRO-909, also moves the review stage forward to White glove), what is still open in the final version with its section, kind, whom it is for and a link to its line, then the checklist to tick. Approve and continue stays disabled until the newest scan of the final version says Ready, and the server refuses too; Check again sits beside it. A newer scan from Check again updates the placeholder sweep, the page fit and the final pass, and what is still open here and in Needs you, so what people fill in in the Word file on Drive comes off the list (PRO-983).
- **The Submit gate (PW14), shown as Submission packet:** the worker runs the gate's checks and writes the packet, and the page says nothing is sent while it does; the stage reads Not submitted yet until Mark submitted (PRO-977). Then the files with their portal slots, the portal and deadline with Open the call page at the end of its row, the checklist, what the gate checked, and the portal's steps. Your call takes the confirmation number, when it was submitted (in the viewer's time zone) and the result expected by date, which starts as the pursuit's, else Discovery's, else 90 days after the deadline. Mark submitted ends the workflow: the pursuit waits in Submitted and waiting and the call is recorded as Submitted (P7); the worker then files it in the Proposal Library, with its Register row (docs/RUNBOOK.md). A page left open while the call's decision changed saves nothing and says what the call is now (C8).

From People, the owner changes who works with them (PW24).

### The AI slop check's result

`?step=<step>&view=slop` (PW20 to PW23) opens the newest scan of the pursuit's drafts in the step's card,
from See the result in Reviews or the link on First draft and Compliance check. The worker runs the
scanner and saves each scan in `slop_scans`; the page only reads the newest row and never runs it.

- **The verdict line:** ready or not ready, the verdict as the worker's gate wrote it (for example "Not ready: 1 PERSON WRITES, 2 NEEDS INPUT; band light (provisional)"), the band, its points, the confidence and the words, and the time of the scan and the draft it ran on. Under 150 words there is no band; under 300 the band has low confidence; until the band lines are calibrated, every band is provisional (PW21).
- **Fixed on its own:** how many fixes the worker made before the scan (dashes, and tracking parameters in links).
- **Rewritten after the first scan (PRO-954):** the verdict and band before and now, then each passage the Writer rewrote: what was marked in it, its old text, its new text and why. Under them, the marked passages left as they are, each with the reason: the Writer left it (a deliverable the call names, say), or the new text was not used (it lost a figure, say). Without it, the scan marked nothing a rewrite can fix.
- **Open placeholders** by kind (PERSON WRITES, NEEDS INPUT, NEEDS FACT, NEEDS EVIDENCE, other), each with its section and line. NEEDS FACT marks a company fact 01 Company Reference does not hold (docs/RUNBOOK.md, Company facts).
- **Paragraphs to revise first,** up to five, each with its section, its findings and its line range.
- **Findings by family,** with the family's tier, hits, rate per 1,000 words, points (or under its line), its fix and each finding by line and column; then the tiers with nothing left. The dated word lists read as one family, Overused words, and no label names a model or a chatbot.
- **Proposal faults,** listed apart: they do not count toward the band. Findings the solicitation's own words exempt are left out and counted.
- **Line links:** `&lines=88` or `&lines=86-94` shows the text as scanned beside the list, the linked lines marked and what was found on each line, and returns to the item that was clicked.
- **Check again (PW22):** the owner or anyone working with them queues a scan of the newest draft (a `worker_jobs` row), one at a time per pursuit. The page shows it queued or working with its start time, keeps the last result until the new one is saved, and says when a Check again did not run. It reads the draft's Word file on Drive first, and the worker queues one by itself once a file someone changed has been left alone for five minutes (PRO-983).
- **Words (PW23):** the page reports writing patterns and their fixes only, never who or what wrote the text; a unit test fails if any dashboard source speaks of AI authorship or a probability of it.

## How a call's text and files reach a draft

What a draft reads, as of 10 Dec 2026 (PRO-957 to PRO-959; PRO-956 plans the rest):

- **The scan saves the call's page text and details.** Each portal's scanner keeps the call's whole page or API text (up to 50,000 characters, more than any call has needed; PRO-961), and the portal's details: SAM.gov's attachment links, Space Florida's, NSTXL's and DOE SBIR's document names with their links, and Vulcan SOF's document names (its scan is paused since 11 Dec 2026). No scanner downloads an attachment. The one exception is DSIP's topic Word files, which a person downloads from DSIP into `data/dsip/inbox` for the next scan to read.
- **The worker cannot open a portal,** but it fetches the files SAM.gov, Space Florida, NSTXL and DOE SBIR post into the draft's folder as each step starts. Every step reads the call's whole saved text and the portal's details, the files in the draft's `00_solicitation` folder, whole (docs/RUNBOOK.md, The call's files in drafts), both judges' reasons, the team's votes and notes, the owner's direction, the past work chosen at Start the draft, the Proposal Register, Velocity's facts from 01 Company Reference, and what the owner adds with Add material (a note, or a link the Writer cannot open).
- **Discovery says what it could not read.** Its tasks read the saved page and the files in the folder, and find the parent instructions; what needs a page, a login or a file that is not there shows under For you to fetch, and, while Drive is not set up, the attachments the scan kept show under "The call's attachments on its portal", with their links.
- **The call's files,** a block under the step list, lists each file in `00_solicitation`. One a step has read shows as soon as the step has read it, not when the step ends; one that came or changed since says the next step reads it, which the idle worker sees within two minutes. Each has its name, linked to Drive, how it was read ("PDF, 50 pages", "scanned PDF, read from its transcript", with a link to the transcript), its size and, for one the worker fetched, the portal it came from; or in orange why it was not read. One the worker could not fetch is yours to fetch, with its link and the reason; so are the files no robot may have, DSIP's, Vulcan SOF's and NSTXL's Key Documents, each with where it is (PRO-960). One leaves the list once a file with its name is in the folder, and the count beside the heading gives the files read and the number left to fetch. It says when Requirements and checklist was written before some of them came, since later steps work from that analysis, and where to put a file. Each step keeps its own list (`call_files`, with its phases while it runs and in its content when it ends); what stands in the folder between steps is in `drive_items`.
- **The Drive folder.** A draft's folder, `02 Submissions/<date>_<portal>_<short title>/` in the BD Proposal Library, is made as its first step starts, with `00_solicitation`, `01_submitted`, `02_working` and `03_outcome` inside. Steps save their documents to `02_working`. The call's files go in `00_solicitation`, fetched by the worker or put there by people, and every step reads them; the worker also saves a scan's transcript there.

## Sign-in

`/login` (U7, phase 11) is the BD Team sign-in page: the Velocity mark, Sign in with Google, Reset
password (Google's account recovery) and Need access? Ask an admin. It says in words why someone is
there: signed out, timed out (the 12-hour session ended), not allowed (a Google account that is not
the company's), or cancelled. Dark only.

- **Who gets in:** Auth.js (`dashboard/auth.ts`) runs Google's sign-in for the velocityexplorations.com
  Workspace. Since 29 Oct any verified company account gets in, with nothing to sign up for; anyone
  else is refused (`lib/signin.ts`). Each sign-in is recorded in the ledger's people table, so the
  person can be chosen for Working with and the people panels from then on (`lib/team.ts`).
- **Their name:** DASHBOARD_USERS's name for their email when they are on it (which also gives their
  Slack id), else their Google name as first recorded; a name somebody else has gets the email after
  it, so two people's decisions are never mixed up.
- **Every page:** signed out, every page goes to `/login`, and back to the page asked for after
  sign-in (`proxy.ts`). The sign-in page, its files, Auth.js's routes and `/healthz` need no session.
  Before that, the proxy answers the permanent redirects for addresses that moved (Pages; `lib/moved.ts`).
  The proxy also answers 404 for a draft page (`/proposals/<call id>`) whose call the ledger does not
  hold (9 Nov 2026): every page streams from the start (`app/loading.tsx`), which fixes the status at
  200, so the page's own `notFound()` could show the 404 page but not send the code.
- **Who decides:** the session alone says who is deciding, checked on every page and action. The name
  picker and its cookie count for nothing, so owner-only actions are enforced rather than courtesy
  checks. Log out is in the account menu and ends the session.
- **Until it is set up:** without `AUTH_GOOGLE_ID`, `AUTH_GOOGLE_SECRET` and `AUTH_SECRET`, the dashboard
  keeps the name picker, and `/login` says sign-in is not set up. Setup is in docs/RUNBOOK.md, Google
  sign-in.

## Profile settings

`/profile` (PRO-574), from Profile settings in the account menu, keeps each person's settings in
the ledger's `profiles` table, one row per name in DASHBOARD_USERS, so they follow the person to any
device (U6). Each person edits their own row; until Google sign-in that is whoever chose the name.
Every change saves as it is made, with no Save button (David, 9 Nov 2026): a choice at once, a typed
field a moment after the typing stops or when it is left, and Enter saves now. A note at the corner
of the window says Saving, Saved or what went wrong (`components/AutoSaveForm.tsx`).
- **Display name and initials** show on votes, notes, decisions and the account menu. Decisions are
  still recorded under the name in DASHBOARD_USERS.
- **Picture** (David, 9 Nov 2026) shows in place of the initials in the account button, the account
  menu, Switch user and this page, and small beside the person's name on votes, notes, the briefs'
  decided-by lines and Pick ratings, Fit settings' Changed by and a draft's owner and Working with (`PersonName`;
  someone without a picture shows their initials there, drawn by CSS so they stay out of the text). Choosing a JPEG, PNG, WebP or GIF saves it at once, apart from
  Save: the browser crops the middle square and shrinks it, then the server checks its first bytes
  and re-encodes it with sharp to a 256 by 256 WebP, so nothing of the file but its pixels is kept.
  It lives in `profile_pictures` (migration 018) and is served from `/api/picture?name=...&v=...`,
  cached until it changes. Remove brings the initials back; Reset to defaults leaves the picture.
- **Top bar animation** (David, 9 Nov 2026): Deep field (the default), Line clear or Ground drift, a
  quiet loop behind the top bar from Claude Design's handoff (`docs/design/topbar-animation/handoff/
  bar-themes`, built in `components/bar-themes/`). Stored as `profiles.bar_theme` (migration 019);
  Deep field, no value or an unknown one shows the default (`lib/barthemes.ts`). The bar is the
  preview: a choice saves at once and the bar switches without a reload. Every theme times its loop
  from one clock that runs while the tab is visible, so moving between pages, or the loading
  screen's copy of the bar, carries on from the same frame; reduced motion shows a still frame.
  Deep field's stars and craft paint opaque greys blended with lighten, so where they overlap the
  brighter shows, never the sum, and the satellite flies bright (45%) only in a lane clear of every
  label (not on a phone, where the bar's first row starts at the top). Silver labels keep at least
  4.5:1 on every frame.
- **Deep field's planets** (David, 10 Nov 2026; not in the handoff): two or three planets on a
  desktop bar, one on a phone, drift left at 3 px a second, slower than the farthest stars. Each
  visit lays out a new sky (`lib/sky.ts`): a random size, kind (rocky with craters, banded, banded
  with a storm, or ice with a polar cap) and place, and at random rings (some with a gap), a slowly
  turning cloud of gas, or one to three moons that pass behind the planet and out in front. The sky
  stays the same while moving between pages. Planets paint opaque greys of at most 20% ink in normal
  blending, so they cover the stars behind them and keep silver labels above 4.5:1; the craft fly in
  front of them. Every number to tune is `PLANETS` in `lib/sky.ts`.
- **Deep field's shooting stars, meteor showers and comets** (David, 10 Nov 2026): the first about
  9 seconds after a page loads, then one every 6 to 20 seconds, picked at random: a shooting star
  (one quick streak), a meteor shower (4 to 14 streaks falling the same way over a few seconds,
  across part of the bar) or, more rarely, a comet (a head, glow and two tails crossing the whole bar
  in 28 to 60 seconds; never two at once). Size, density and place are random each time. They fly in
  front of the stars, planets and craft, blended with lighten, at most 22% ink, so labels keep 4.5:1.
  None with reduced motion; none start while the tab is hidden. Tune them with `METEORS` in
  `lib/sky.ts`.
- **Where the dashboard opens:** Home, or Calls. Opening `/` from outside the dashboard (a bookmark,
  a typed address, a Slack link) takes a person who chose Calls to Needs review. Home stays one
  click away (U3).
- **Default filters for Calls:** portals, tag, and open or closed. The Calls link in the top bar
  carries them, and Needs review or All calls opened from outside the dashboard with no portal, tag
  or open or closed in its address gets them. A shared link's own filters win, and Clear filters
  shows everything (U4) that is open. Open or closed offers All, Open and Closed; Open is the pages'
  own default, so choosing it saves no filter (PRO-923).
- **Time zone:** every time shows in it, in place of the dashboard's America/Denver. Deadlines a
  portal wrote as text stay as written (U5).
- **Reset to defaults** removes the row, so every default applies again. It is a form of its own, so
  Enter in a field never resets.

## The write actions

`dashboard/app/actions.ts` holds the dashboard's writes, each a server action; the main ones follow. The dashboard never
calls Drive or Slack itself: a write that needs either queues a job, and the worker or the scan machine carries it out.

`decideRequestAction` approves or rejects a change request on `/requests`: one UPDATE on
`change_requests` setting `status` (approved or rejected), `decided_by` (the viewer),
`decided_at`, `decision_note` and `updated_at`, only while the request is still `proposed`.
A request decided in another tab is not overwritten; the page says who decided it. The scan
machine carries out approved requests twice a day, at 12:07 and 17:07 (`run.py --apply-requests`).

`decide` records triage decisions, used by the queue's buttons and by the control on
`/calls`. One transaction: an UPDATE on `calls`, and a row in `decisions` (migration 004) with
who decided, what, when and the note, so every person's decision is kept. On `calls`:

- `human_status`: pursue, not_relevant, submitted or dismissed
- `human_by`: the viewer's name (see below)
- `human_at` and `updated_at`: now, in the ledger's ISO-8601 UTC format
- `human_notes`: when a note is typed, one line appended in the pipeline's `[at by] text`
  format, the same as `append_note()` and Slack thread replies

With Fit for Velocity chosen in the Decide menu (sitewide v2, CV4, PRO-948), the same choice also saves the rating
through `saveFitReview`: a `call_feedback` row (kind `fit`, one per call and person, dated to this week's Monday in
the dashboard's time zone) with Add a note's words. It is optional (David took B3's default on 9 Dec 2026): with no
fit chosen, or the viewer's last rating left as it was and no words typed, nothing more is written, so an earlier
reason stays. The decision stands if the rating does not save. The weekly review of the fit ratings and Fit settings'
Disagreements to review read these rows.

While a choice saves, the Decide button reads Saving... with a turning ring (still under reduced motion) and every
choice in the menu is disabled, so a second click cannot send it again (Task 1 of the 9 Nov review, 18 Nov 2026; on
9 Nov a Pursue saved on the first click but showed nothing while it went over the slow link, and its answer came back
at the top of the page). The page then comes back to the call's row (`#call-<id>`, `lib/decide.ts` rowAnchor, with
`row=<id>` in the address), and under the button the cell says Saved, Already saved, or why nothing was saved, in the
tone of the notice at the top. A call that has left the list, as one does from Needs review once decided, has no row to
come back to, so the notice brings itself into view. Choosing the vote you already have, with no note, writes nothing
and says Already saved, even from a page that had not reloaded since the first choice (`lib/values.ts` alreadySaved);
the person's vote is read after the call's row is locked, so a second click that waited on the first sees it. A call
someone else changed since the page showed it is still refused, at the row, so the person sees what it is now.
`tests/test_dashboard_decide.py` drives this in a browser against a throwaway Postgres (WORKSPACE_TESTS=1).

`saveNoteAction` saves the note box under Add a note (David, 16 Nov 2026), on Needs
review and All calls, a second after the typing stops or when the box is left, with no Save button
and no decision: one `[at by] text` line on `human_notes` under the person signed in, and nothing
else on the call changes (no row in `decisions`, the call's decision as it was). Signed out, the box
says to log in and nothing is saved. Each later save from the same box sends back the stamp the first
returned and edits that line in place; emptying the box takes the line away (`lib/text.ts`
writeNoteLine). The saves go one after another, and the page is not drawn again after each, so the
box shows Note saved, and the note shows beside the person's vote in Votes on the next visit. Someone
who left a note without voting gets a line of their own there, with no vote and the note button.
The box stays in the Decide form:
a decision chosen while it holds a note carries the note as before (after a Not relevant reason),
and the line the box saved gives way to the decision's, so the note is kept once
(`lib/text.ts` withoutTypedNote).

On a call Claude rated yes or maybe, Not relevant opens its reasons (David, 5 Nov 2026; six added 16 Nov from his notes
on that week's Top 10), in order of the work, the customer, the listing and the time: Too large for Velocity, Too
specialized for Velocity, Mostly hardware, Cyber or enterprise IT, Staffing or IT support, Wrong customer or eligibility,
Too broad with no clear fit, Planning only with no award, Award or sole-source notice, Too little time to respond, or
another reason typed in (`lib/decide.ts` NOT_RELEVANT_REASONS).

Umbrella announcement only (David, 16 Nov 2026) is not a reason but a listing tag, the last item in the Decide menu
below a rule. Umbrellas and announcements are not rated, so Needs review, its quick filters and their counts leave out every
call whose kind (`calls.listing`) is Umbrella or Announcement, whoever said so; All calls and the briefs' Top 10 to watch
still list them. The item tags a call Umbrella under source `team` (call_tags, migration 021), which `review/tags.py`
listing_of reads before the rule's and the judges', so the next run keeps it. On a call already tagged an umbrella or
announcement it reads This is a call and puts the call back. Nothing is voted, and the judges learn nothing from it.

Unsure (David, 16 Nov 2026, migration 020) sits in the Decide menu after Not relevant, for a call the person can't
decide. It holds the call for the team: the person's vote is Unsure, with any note on what is unclear, and it never
becomes the call's decision. If the call's decision was the person's own, Unsure takes it off the call, which waits
again. The call leaves that person's Needs review and lists under Calls' Unsure card (second, after Needs review)
until someone decides it, with the vote as a grey word (amber until sitewide v2, SV1) and the person, the time and the
note under Held by (CV5). Judges and people are never scored against an Unsure vote, and it
does not start the judges' cutoff (the first real decision does). Unsure is refused while a draft is under way; the
draft's go/no-go gate settles those. The reason, with any note typed after it, is the decision's note.
Start the draft suggests what to include (David, 7 Nov 2026), once migration 017 is applied: Suggest what to include asks
`run.py --assistant` for Claude's recommendation (`drafting/suggest.py`), and the dialog reads it from
`GET /api/suggestion?call=<id>` every two seconds until it arrives, about half a minute. It fills in the format, the
mode, the Direction and the past work to build on (first, under Suggested by Claude, each with its reason), all
for the person to change before Start the draft. The newest suggestion for a call fills the dialog in when it opens
again; Suggest again asks for a new one.

Ask Grok (David, 7 Nov 2026): an Ask Grok button in the top bar, on every page once migration 016 is applied, opens a
panel docked at the right, from the top of the window to the bottom. Since 16 Nov the page, top bar and all, narrows
beside it rather than lying under it (from a 960 px window; narrower, the panel lies over the page), and a table in the
narrowed page scrolls sideways once the page is under 1024 px. The panel lives in the root layout (`app/layout.tsx`), not
in each page's Shell, so it stays open as the page changes, keeping its conversation, an unsent question and any answer
on its way; the `ask_panel` cookie reopens it, already docked, after a reload. Links in an answer change the page beside
it. Its left edge drags wider or narrower, between 320 and 760 px and always leaving the page 480 px (the arrow keys move
the edge once it has focus, Shift for bigger steps); a double-click puts back the usual width, and the `ask_width` cookie
keeps the width for the browser. Since a media query cannot read the width, the panel writes it as a style element
(`askWidthCss` in lib/ask.ts) with the window width under which the page beside it is under 1024 px. A question goes to `chat_messages` (`askGrokAction`, one waiting
question a person), `run.py --assistant` answers it with read-only tools (docs/ASSISTANT.md, Ask Grok), and the panel reads
its thread from `GET /api/ask` every two seconds while an answer is on its way. Each answer shows the change requests Grok filed
for the person (to Requests, where someone approves them), the calls it names (to All calls) and the Company Reference
ids it cites, then the model, the tools it called and about what it cost. A person
sees only their own conversations; New conversation starts another. The panel says Grok is offline when the assistant's
heartbeat is over two minutes old. The close button, the top bar's button again, or Escape from inside the panel closes
it; Escape on the page is left to the page's menus and dialogs.

The judges' examples of recent decisions (`review/feedback.py`) show that note in place of Claude's own reasoning,
so the reason is what tells both judges which part made the whole call wrong for Velocity. With no note, Claude's
reasoning appears only if Claude also said no, because its case for a call the team passed on would teach the judges
the opposite. On a pursued call Claude's reasoning stays where it said yes or maybe, and a note follows it as a team
note, since a note there is often a side remark (David, 6 Nov 2026).

Choosing the decision a call already has, when someone else made it, adds your row in
`decisions` and leaves the call's decision, its author and its time alone (a note is still
appended). Saving your own current decision again with a note only appends the note; with no
note it changes nothing. Choosing a different decision changes the call's decision: the
newest change wins on `calls`, and both people's decisions stay in `decisions`.

On the review queue while everyone decides every call (the default; DASHBOARD_QUEUE=each), the
first decision becomes the call's decision and every later one is added beside it without
changing it, whatever it says. A call's decision changes only from All calls. A vote from the
queue takes the call out of your queue, so the notice says so and links to the call on All
calls, where every person's vote shows (PRO-554).

Every form carries the decision the page showed. On All calls, and on a shared queue, if the
call was decided or changed by someone else after the page loaded, nothing is written and the
page says what the call is now. While everyone decides every call, a queue button adds your
decision beside the one made meanwhile. Either way, a queue row cannot overwrite a decision
made in another tab.

The reviewer's RECENT HUMAN DECISIONS block reads these columns, so every decision made here
shapes the next review.

## Who is deciding

With Google sign-in set up, the session alone says who is deciding (Sign-in). Without it, decisions are attributed by one
of two means:

1. **Allowlist** (default). DASHBOARD_USERS lists the people who may decide. With one name,
   that person is assumed; with several, choosing a name in the account menu (Log in, or
   Switch user) sets a cookie at once, and Log out removes it (PRO-553, PRO-570).
   The cookie belongs to the host name, not the port, so two dashboards on one machine share it
   unless they are opened under different names (localhost and 127.0.0.1). Anyone who can reach
   the dashboard can pick any listed name, so keep it on the local machine or behind an access
   proxy. `tests/test_dashboard_viewer.py` checks the account menu against a running dashboard,
   the same way as the layout test.
2. **Header**. With DASHBOARD_USER_HEADER set, the viewer is taken from that request header
   only, as set by an access proxy, and must be on the allowlist when there is one.

`human_by` and `decisions.decided_by` hold the person's name. Calls decided with Slack
reactions before 2026-10-17 hold a Slack user id instead; writing `Name=<Slack id>` in
DASHBOARD_USERS shows those under the name too, and counts them as that person's in Health's judges
folds.

Several people can decide. Each person's decisions are kept separately, so adding someone is
one more `Name=<Slack id>` entry in DASHBOARD_USERS (comma separated) and a restart of the
dashboard.

## Slack's role

Slack informs; it does not decide.

- Each run posts a summary that says to decide on the dashboard, linked to it with DASHBOARD_URL
  set in the repo's `.env`. Until 4 Nov 2026 each run also posted one card per new yes or maybe
  call; since then it posts none (David).
- Reactions on cards are not read.
- Every reply in a card's thread becomes a note on that call, before or after a decision.
- Each feedback pass (at the start of every pipeline run, and the daily 18:00 task) edits any
  card whose decision differs from the ledger. The card gains a first line such as
  "Decision: Not relevant by David Wood" with the time, or loses it if a decision is cleared.
  Cards are never deleted; a dismissed call's card says Dismissed.

Until the dashboard is hosted, only people who can open it can decide. Everyone else can
still read the cards and add notes in their threads.
