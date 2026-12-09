# Home, Calls, Proposals and Automation, layout v2: handover for the build

David Wood, 8 Dec 2026. This package hands Claude Code the second round of the dashboard redesign: the same rules the
proposal workspace got in `docs/design/workspace-v2/`, now applied to Home, Calls, Proposals and Automation, plus a
regroup of Automation. Read this file first, then [ASSUMPTIONS.md](ASSUMPTIONS.md), then [CODE_MAP.md](CODE_MAP.md).
[CLAUDE_CODE_PROMPT.md](CLAUDE_CODE_PROMPT.md) starts the build.

- **The designs:** four pages on the design canvas "Velocity BD Dashboard Redesign"
  (https://claude.ai/artifact/9M5VuYtHnqiTBVEpLrSFsg): "Home, layout v2", "Calls, layout v2", "Proposals, layout v2"
  and "Automation, layout v2". Their sources are in `design/` here; they render only inside the canvas. On Calls,
  Proposals and Automation the view cards switch views in place so one page can show every view.
- **Built against:** `velocity-bd-team` at `17bb727` (8 Dec 2026), after the workspace v2 pull requests (PRO-930 to
  PRO-935). Reuse what those added: `stateWord` and `stateTone` in `lib/workspace.ts`, `.ws-working-fill`, the
  diamonds and the `Toast` component.
- **This file is the contract.** The designs are sketches with sample data. Where they differ from this file, this
  file wins.

## The rule that matters most: nothing is removed unless this file names it

The mockups show five rows where the live page has three hundred, two requests where it has fifty, one week where it
has twenty. **Every existing row, column, filter, sort, action, guard, empty state and link stays** unless an item
below removes or moves it by name. A shorter sample is never a cue to cut. When a feature moves, it moves whole.

House rules apply as in AGENTS.md: no en or em dash anywhere, ranges with "to", sentence-case labels, status always
a word as well as a color, tests first.

## Why these pages change

The same problems the workspace had, across the rest of the dashboard:

1. **Color meant several things.** Green was strong fit, yes, won, done and completed; orange was possible fit,
   maybe, due soon and no answer; blue was a type badge, a waiting result, a note and working; yellow was the Decide
   button on every row and a stage track. Nothing stood out because everything was colored.
2. **Views and filters were mixed.** Eight Calls cards held two queues, four filters on one queue, a different page
   and another route. Proposals had a deadline filter posing as a stage. Automation split three subjects into pairs.
3. **Filters lived in two places**, the bar and the column header menus, with no visible sign a header filter was on.
4. **Things repeated:** two links per Home card, counts in cells and again in tables, explanations in an intro, a card
   and an empty state.
5. **Automation did too much:** team work (rating new calls) sat beside settings and system health.

## Sitewide rules (SV)

### SV1. Color: grey by default, color only where it says something

| Color | Token | Means | Used for, and nothing else |
| --- | --- | --- | --- |
| Greys and white | `--ink`, `--ink-2`, `--ink-3`, `--line` | everything else | text; done; completed; working; type badges; tags; decisions; most results |
| Yellow | `--accent` | needs someone | a view card's count when it needs the viewer (`needsYou`); "Your turn"; "not rated" counts; selection marks; focus rings; link hover |
| Green | `--approve` | moving it forward, or a win | Approve, Go, Start the draft, Record result, Mark submitted; the toast's Done; the word "won" and won bars in charts |
| Orange | `--caution` | late or at risk | closing within 7 days; result overdue; "no answer" past its result date; a portal with no scan for over 8 days; late checklist items; judge misses |
| Red | `--conflict`, `--stop` | failed or blocked | failed and timed-out scans and their errors; review gaps and deficiencies; no-go and stop actions |
| Gate colors | `.gate-*` | which color team gate | the diamonds only |

Applied:

- **Fit:** "strong" in `--ink`, bold score ("**92** strong"); possible, weak and ruled out in `--ink-2`. The fit bar
  on Home: strong `--ink`, possible `#757575`, weak `--line`. `FitBadge` becomes text, not a toned badge.
- **Judges' verdicts:** a word with a shape, no fill: yes a filled `--ink` dot, maybe a hollow ring, no a short grey
  dash with the word in `--ink-3`. `Badge` for verdicts stops using tones.
- **Type badges** (SBIR, CSO, Event): a grey outline, `--ink` text, a shade brighter than tag chips. No `tone-info`.
- **Decide buttons:** neutral (`--surface`, `#555555` border). The Needs review card's yellow count is the signal.
- **Decisions** (All calls): Pursue and Submitted in `--ink` 600; Not relevant and Dismissed `--ink-2`; undecided
  `--ink-4`.
- **Results:** won in `--approve` 600; lost `--ink-2`; no answer `--ink-3`, plus an orange "past the result date"
  when its date has passed; waiting `--ink`.
- **Scans:** completed is a grey word; failed and timeout are red words; their error text red.
- **Draft badges** (`draftBadge` in `lib/proposals.ts`): grey, except the WV16 "your turn" in yellow.
- **No blue** for states or types anywhere. `--info` stays only where the workspace uses it, if anywhere.

### SV2. Dropdowns

Every `<select>` gets equal inner spacing and one chevron (`app/globals.css`, the `select` rule in the fields block):

```css
select {
  -webkit-appearance: none;
  appearance: none;
  height: var(--field-height);
  padding: 0 36px 0 12px;
  background: var(--field) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12' fill='none' stroke='%23BEBEBE' stroke-width='1.5'%3E%3Cpath d='M3 4.5l3 3 3-3'/%3E%3C/svg%3E") no-repeat right 12px center / 12px 12px;
  cursor: pointer;
}
select option { background: var(--surface); color: var(--ink); }
```

Remove the height overrides in `.start-draft select` and `.profile-form select`. The menu-button triggers (Portals,
Tag, Verdict, Decision in the filter bar, the `<details><summary>` menus) get the same 12 px left and right padding,
a 12 px chevron 8 px after the value, and the same height.

### SV3. View cards

- Keep `ViewCards` and the house card (`vt-card`). The count is yellow only while it needs the viewer.
- A card that switches the list on the same route is `aria-current="page"` when open and has no arrow. A card that
  opens another route (Calls' All calls, today on `/calls`) keeps its arrow.
- Each section's card set is in CV1, PV1 and AV1.

### SV4. One filter area

On Calls and Proposals (and the Requests and Health switches in Automation):

1. **One row**, in order: Portals, Tag, the view's own menus (Verdict, Decision, Show top, Period), the view's
   segmented switch (Open, Closed, All; or call type on Top 10; or result on Results), a 1 px divider, the
   **quick filters**, then at the right the summary ("1 to 50 of 412 calls, best fit first") and Table settings.
2. **Quick filters** are pill buttons with their count (`aria-pressed`), toggled on and off, combinable, kept in the
   address (`?quick=due-soon&quick=new`). Pressed: `--ink` fill, `#1E1E1E` text.
3. **"Filtered by" chips:** when any filter other than the defaults is on, a second line lists each as a chip
   (`Kind: value`, 28 px, `#2E2E2E` fill, an × button with `aria-label="Remove {value}"`) and a "Clear all" link.
   This includes title, description and reason searches ("Search: swarm").
4. **Column headers keep only sort and search.** The Votes header's Claude's verdict and Judges groups move to the
   bar (Verdict menu; Judges agree and disagree pills). All calls' Filter header's "Filter result" group moves to the
   bar as a "Filter result" menu on All calls. `HeaderCell` keeps `sorts`, `search` and `hide`; drop `groups`.

### SV5. Metric cards inside content cards

A flat variant of the house card for numbers inside a card (Home's cells, Results tiles, Top 10's pool, Health's
summary sits at top level and uses the normal card): `vt-card--inset`: fill `#212121`, 2 px `#333333` border, 4 px
radius, no shadow, no lift; the label band has **no** rule under it; hover lightens the border to `#757575` and the
fill to `#262626`; each is a link to its detail. Cards in a row share three rows through `subgrid`, 12 px apart.

### SV6. Numbers

- **Whole percents everywhere:** `percent()` in `lib/outcomes.ts` returns `Math.round(100 * rate)` and "%"; the
  Results card, the win rate by portal, the view card lines and Judges all follow. "n/a" stays for nothing decided.
- Days left in words, as today (`daysLeftText`), orange within 7 days (SV1).

### SV7. Width, headings and help

- Every section's main uses the workspace's width: `max-width: 2200px`, centred, 28 px side padding.
  Changed on 9 Dec 2026, when David answered the build plan: every page keeps the app's page rule instead, the whole
  window with 24 px each side, as he ruled for the workspace on 8 Dec (PRO-930); there is no 2,200 px cap.
- Headings inside card bodies are sentence case in the body face (WV18's `.ws-heading` style); Chakra Petch caps stay
  for card label bands, table headers and status tags.
- **Explanatory paragraphs become an ⓘ button** (20 px circle, `aria-label` naming it, the text in the existing
  `TooltipController` tooltip, reachable by keyboard): Home's ranking rule, Top 10's "How the rank is built"
  (its card goes, CV8), Results' "How these are counted" (its card goes, PV6), Fit settings' rules (AV4), Health's
  measures (AV3), Fit's disagreement definition. Each page keeps at most one short lead line.

## Home (HV)

### HV1. The cards

- The title band of each card is a plain heading (no link, no arrow). The footer link is the card's only way into
  its view.
- The status line under the cards (requests waiting, last scan, Claude and Grok agreement) and the separate brief
  link paragraph are removed (HV5).

### HV2. Qualified pipeline

- Headline: the pool count and "open calls nobody has decided, ranked by fit". At its right, "Updated {last scan's
  day, time}" in `--ink-3`, linking to Automation, Health; orange when the last scan failed or is over 24 hours old.
- Cells: Proposals, RFIs, Events as inset metric cards (SV5), each linking to Calls, Top 10 on that group. RFIs and
  Events numbers in `--ink-2` (counted, not ranked).
- Proposal fit: the bar and one line of counts (SV1 colors), no badges.
- Top 5 proposals: rank, title (to its row in the ranking), portal and days left, fit as text. The top two proposals
  nobody has pursued carry a grey "not started" tag (this replaces the Drafting card's note, HV3).
- Footer: a "This week's brief" outline button with a document icon at the left (to `/brief`), "Top 10 in Calls" at
  the right. The "drops off 7 days before it closes" line is removed (and the rule changes, CV8).

### HV3. Drafting

- Headline: drafts started, not submitted, and "next due in N days".
- Cells (inset metric cards): **your turn** (count in yellow when above zero), **Claude working**, **waiting on
  others**, counted from each draft's current step with WV16's words for the viewer. These replace the review-stage
  count cells (`stageCounts`).
- Each draft (up to five, soonest first, as today): title linking to its workspace; days left at the right (orange
  within 7 days); portal, type and owner; a line with the WV16 status tag and the step ("Your turn" + "Outline:
  approve or ask for changes"; "Working" + "First draft, 40%" with a mini `.ws-working-fill` bar; "Waiting on
  Analyst A" + "Final checks"); the five built gates as diamonds at the right (filled passed, hollow to come);
  the blocker when there is one.
- Removed: the 7-segment `stage-track`, the `stage-now` word, the unpursued note (moved, HV2) and the "Stages are set
  by hand for now" footer, which is no longer true. Footer: "Diamonds: color team gates, filled when passed." and
  "Drafting in Proposals".
- "and N more in Proposals, Drafting" stays.

### HV4. Submitted and results

- Headline: the period's win rate in whole percent, "N won of M decided" (won over won plus lost, A24 unchanged), and
  the Period dropdown (SV2).
- Cells: submission rate (submitted of started) and "started, not finished". The "waiting on a result" and "won"
  cells are removed: the table below shows both.
- Results table: Waiting on a result, No answer, Lost, Won, each a link to Results with that filter, colored per SV1.
  No answer shows "past the result date" in orange when any is past it.
- Footer: "N submitted in {period}." and "Results in Proposals".

### HV5. Removed from Home

The status line, the brief link paragraph, every card's title-band link and arrow, the Drafting note and the two
footers named above. Requests waiting stays on the Automation badge in the top bar; the last scan moves into the
pipeline card (HV2); the Claude and Grok agreement lives in Automation, Health (AV3).

## Calls (CV)

### CV1. Four view cards

Needs review (yellow count), Unsure, Top 10, All calls (to `/calls`, with its arrow). Due soon, New this week, Judges
agree and Judges disagree become **quick filters** (SV4) on Needs review, Unsure and All calls, with their counts.
The old addresses keep working: `/review?view=due-soon` and the others redirect to Needs review with that quick
filter on (`views.ts` keeps their filter logic; only the cards go).

### CV2. The filter row by view

| View | Menus | Switch | Quick filters |
| --- | --- | --- | --- |
| Needs review | Portals, Tag, Verdict (yes and maybe, yes, maybe) | Open, Closed, All | Due soon, New this week, Judges agree, Judges disagree |
| Unsure | as Needs review | as Needs review | as Needs review |
| Top 10 | Portals, Tag, Show top | Proposals, RFIs, Events, All, each with its count (replaces the tabs) | Due soon, New this week |
| All calls | Portals, Tag, Verdict (adds no), Decision (Any, undecided, Pursue, Not relevant, Unsure, Submitted, Dismissed), Filter result | Open, Closed, All | as Needs review |

Table settings stays at the right on every view but Top 10.

### CV3. Rows

Row content is unchanged (two text columns, tags, First seen, the Monday brief badge), with SV1's colors: verdict
shapes, fit text, grey type badge, orange days left within 7 days, neutral Decide.

### CV4. The Decide menu takes the fit rating

The Decide menu (on Needs review, Unsure and All calls) gains a **Fit for Velocity** choice beside the decision:
Good fit, Not a fit, Unsure, the same values as Fit review (`FIT_CHOICES`), shown as three neutral toggle buttons
with a white selected state. One **Why** box serves both: it is the decision's note as today, and the fit rating's
note. Saving writes the decision through `decide` exactly as now, and when a fit choice is made also calls
`saveFitReview` (kind `fit`, the current week's `week_of`), so the weekly fit review reads it as before.

- Every existing choice stays: Pursue, Pursue and start the draft, Not relevant with its reasons (and "other" with
  text), Unsure, Dismiss, and the listing choices.
- The fit choice is optional (ASSUMPTIONS B3). The menu remembers the viewer's last fit rating on that call.
- This replaces the Fit review page (AV5): each call is judged once, where people already decide.

### CV5. Unsure

The fourth text column becomes **Held by**: who chose Unsure, when, and their note, in place of First seen.

### CV6. Top 10

- The call-type tabs move into the filter row as a segmented switch with counts (CV2).
- **Calls leave the ranking on their closing day** (David, 8 Dec 2026; replaces Shaun's 7 days, RK1): `DROP_DAYS = 0`
  in `lib/ranking.ts`, `days_left <= 0` excluded, the exclusion reason "within 7 days" renamed "closes today".
- The lead line: "Ranked by fit across every open call nobody has decided, carried over and new. A call leaves the
  ranking on its closing day." "How the rank is built" becomes an ⓘ beside it (SV7) with the same bullets, updated
  for the closing-day rule.
- "This week's pool": inset metric cards (SV5): Carried over, New this week, **Closed** ("left on their closing
  day", replacing "dropped, inside 7 days"), Pursued.
- Rows: rank in `--ink-2`, fit as text (SV1), days left orange within 7 days, a grey "new this week" tag. Feedback and
  the row's options menu stay.

### CV7. All calls

- The Decide cell shows the team's decision as a word (SV1) with who and when above the button; the button reads
  Change on a decided call and Decide on an undecided one, as today's `decideLabel`.
- The Filter column shows "passed" in `--ink-2`, "rejected" in `--ink-4`.

## Proposals (PV)

### PV1. Four view cards

To draft (yellow count), Drafting (line: "N waiting on you"), Submitted and waiting (yellow while any result is
overdue; line: "N results overdue" or "longest N days"), Results (line: "N won, N lost, N no answer"). **Closing in 14
days** becomes a quick filter on To draft and Drafting; `?view=closing` redirects to Drafting with it on.

### PV2. The filter row

As SV4: Portals, Tag, Open, Closed, All (All by default, as today), then quick filters: To draft: Closing in 14 days;
Drafting: Closing in 14 days, Your turn; Submitted and waiting: Result overdue. Results: Period and a result switch:
All, No answer, Lost, Won (Waiting leaves Results, PV6).

### PV3. To draft

Columns: Call, Due, **Fit** (replaces Claude / Grok), Pursued (by and when), Draft. Start the draft stays the green
button; "Cannot draft yet: {reason}" in grey.

### PV4. Drafting

- Columns: Call (the title opens the workspace; a small "Drive folder" tag with the Drive icon beside the type),
  Due, **Where it stands** (the WV16 tag and step, the working bar and percent when working, and a detail line:
  prepared or started when, or the phase), **Color team** (the five diamonds and "N of 5 passed"), **Blocker**
  (text, `--ink-4` "none" when empty, with a pencil button that opens today's `BlockerField` inline; owner only),
  Owner.
- Removed from the row: Move to the next gate (`moveStageAction`; the color team agents move the stage now), Open
  workspace (the title does it), Open Drive folder (the tag does it) and Stop (it is in the workspace's "Add
  material or stop" menu, WV12). The intro paragraph, the blue Note and the footer paragraph go.
- Sort: soonest due first, as today.

### PV5. Submitted and waiting

- Columns: Call; **Submitted** (date, "by {name}", "Confirmation {number}"); **Result expected** (the date with its
  source as today's tooltip, "{N} days waiting", and an orange "result overdue" tag when past); **Result** (Record
  result in green and No news yet, with today's forms).
- Removed: Due (the deadline has passed) and Claude / Grok.
- Order: overdue first, then longest waiting (today's `overdueFirst`).

### PV6. Results

- The result switch: All, No answer, Lost, Won. **Waiting** leaves Results (it has its own view); `?result=waiting`
  redirects to Submitted and waiting.
- Metric cards (top-level house cards): Win rate, Submission rate, Not finished, whole percents. The waiting and won
  tiles go. "How these are counted" becomes an ⓘ beside "This period" (SV7).
- Table: Submission (logo, title, portal and agency), Type (grey badge), Submitted, Result (SV1 words), Strength and
  Exemplar as plain grey text.
- Side column: **Win rate by portal, all time** as a small table: portal, a bar, whole percent and "N of M"; "All
  portals" (or "Chosen portals") first; portals with nothing decided left out, with a line saying so. Then the
  quarterly chart (submitted `#757575`, won `--approve`).

## Automation (AV)

### AV1. Three cards

Requests (yellow count while any wait; the line names their kinds), **Health** (line: "N of M portals scanned
cleanly; judges match the team N%"), **Fit settings** (the count of not-rated tags and codes, yellow above zero).
Automation opens on Requests (replaces N1's Fit ratings). The top bar's Automation badge stays the requests count.

Old routes keep working: `/requests` and `/requests?view=decided` are Requests with its switch; `/runs`,
`/runs?view=problems` and `/judges` are Health (with the run history open, filtered to problems, or scrolled to the
judges); `/fit` is Fit settings; `/fit-review` redirects to Calls, Needs review with New this week on (AV5);
`/top10-reviews` redirects to `/brief#pick-ratings` (AV6).

### AV2. Requests

A Waiting and Decided switch (counts) replaces the two cards. Waiting: each request as today (who asked, why, the
preview of what approving does, the note, Approve in green, Reject neutral). Decided: today's last 50 with status
words (approved `--ink`, rejected `--ink-2`), who and when, and the result.

### AV3. Health: scans and judges together

1. Heading "Can we trust what the dashboard shows?" with an ⓘ for how each measure is counted.
2. Four top-level metric cards: **Portals scanned** ("N of M", ran cleanly in the last day), **Scan problems**
   (failed or timed out in the last 7 days, red when above zero), **Claude matches the team** (percent, "N of M
   decided calls; Grok N%"), **Claude and Grok agree** (percent, "N of M calls both judged").
3. **Latest scan by portal** (today's table, every portal): status as words (SV1), "no scan for N days" in orange
   over 8 days, "found nothing" in grey, failures in red. Dates on one line ("Dec 8, 06:06") in the team's zone.
4. Folded sections (`<details>`, a card each, the summary row with a count or hint at the right):
   - **Run history:** today's last 100 runs with the Portals filter, Started sort, the All runs and Problems switch,
     counts separated by " · ", error text in red, the log link. The "Most recent run" card is removed (it repeated
     the first row).
   - **Judges against the team's decisions** (matches, misses, false alarms, maybe), **By person**, **Between
     people**, **Calls where people disagree**, **Pursued calls a judge said no to** (open by default when above zero,
     its count orange).
   Every table and line the Judges page has today stays inside these folds.

### AV4. Fit settings

Today's `/fit`, whole: every section, every row, search, sort, the slider (saves on release), Clear, notes that save
as typed, the scores-updated line, the Calls, Judges and Team columns, and the rules (`FitRules`).

- A heading "Fit settings", one lead line, and an ⓘ holding the rest of today's intro and the rules.
- The scale legend as one line of grey text ("**Core** +2, the work we lead with · **Good** +1 · …").
- Section tabs as a segmented switch with counts; "N not rated" as a small yellow tag.
- Slider stops neutral, the chosen stop `--ink` filled; no tone colors.
- **Disagreements to review** moves here from Fit review (a fold or a side column): a rating the fit score
  contradicts, with the call, its fit, who rated it what, and the note.

### AV5. Fit review is removed as a page

Ratings now come from the Decide menu (CV4). Remove the `/fit-review` page, its card and its nav link; keep
`saveFitReview`, the `call_feedback` rows and everything that reads them (the weekly review, Disagreements). Keep
`fitReviewAction` only if a test or another page needs it; otherwise remove it with its page.

### AV6. Past Top 10 reviews moves to the briefs

`/brief` gains, under each week's Top 10, a "Pick ratings" section with today's Top 10 reviews table for that week
(rank, call, each reviewer's rating, agreement), anchored `#pick-ratings`. The `/top10-reviews` page and card go.

## Build order

One Linear ticket, branch and pull request each (AGENTS.md), tests first:

1. **Sitewide basics:** SV2 dropdowns, SV5 inset cards, SV6 whole percents, SV7 width. Small and safe.
2. **Color pass:** SV1 across `Badge`, `FitBadge`, verdicts, type badges, Decide buttons, results, scans, draft badges.
3. **Filter area:** SV4 (`FilterBar` quick filters and chips, `HeaderCell` without groups) with CV1, CV2, PV1, PV2.
4. **Home:** HV1 to HV5.
5. **Calls:** CV3 to CV7, including the closing-day rule (CV6) and the Decide menu's fit rating (CV4).
6. **Proposals:** PV3 to PV6.
7. **Automation:** AV1 to AV6, then the redirects, the briefs page section and docs/DASHBOARD.md and the spec.

## Acceptance checklist

Ticked on 9 Dec 2026 with the last ticket of the build (PRO-944 to PRO-950); the pull requests' bodies hold each check's result.

- [x] Nothing the live pages do today is missing unless this file names it as removed or moved.
- [x] Green appears only on forward actions, Done, won; yellow only where someone must act, plus selection and focus;
      orange only for late or at risk; red only for failed or blocked; no blue for states or types.
- [x] Every dropdown has 12 px padding on both sides and its chevron 12 px from the right edge.
- [x] Calls has four cards and the quick filters; old view addresses land on the right filter.
- [x] Any active filter shows as a removable chip; Clear all resets to the view's defaults.
- [x] Column header menus hold only sort and search.
- [x] Deciding a call can record its fit rating in the same save, and the weekly review reads it.
- [x] Calls stay in the Top 10 until their closing day.
- [x] Proposals has four cards; Closing in 14 days is a quick filter; Drafting rows show the work, not the gate track.
- [x] Automation has Requests, Health and Fit settings; every old route still lands somewhere sensible.
- [x] Percentages are whole everywhere.
- [x] `pytest`, `npm test`, `npm run build` and the browser suites pass; docs/DASHBOARD.md and the design spec describe
      the new pages.
