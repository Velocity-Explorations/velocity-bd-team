# Assumptions made in these designs

The designs were built on 2 Dec 2026 against `Velocity-Explorations/velocity-bd-team` at commit `76f087f`
(30 Nov 2026), from Shaun's scope notes on the design canvas. Where the scope or the code did not settle a point, the
design made an assumption. Each one is listed here with what the repo says today and what to do until someone
confirms it.

**Rule for the build:** an assumption is not a decision. Before building anything that rests on an assumption marked
**Blocking**, ask David and wait for the answer. Assumptions marked **Default** can be built as written; flag them
in the pull request so David can overrule them.

The design's values are sample data throughout: see [SAMPLE_DATA.md](SAMPLE_DATA.md).

## Structure and placement

| ID | Assumption | What the repo says | Until confirmed |
| --- | --- | --- | --- |
| A1 | The new views live inside the four live sections: the three-panel landing is Home; the ranked pipeline is Calls, Top 10; In progress is Proposals, Drafting; Submitted and outcomes is Proposals, Results; the fit review queue is a new Automation view. | `lib/nav.ts` has four sections; Proposals and Automation views are in `lib/proposals.ts` and `lib/views.ts`. | **Default.** Build into the existing sections and addresses. |
| A2 | Home has two candidate layouts: option A (three content cards) and option B (six link cards, then the same three cards with more detail). Shaun's own mockup was still expected ("Panel layout will be matched to his mockup when it arrives"). | Home today is five link cards and the Top 10 table (spec H1 to H5). | **Blocking.** Ask David which option, or whether Shaun's mockup has arrived, before building Home. |
| A3 | The new Home replaces the Top 10 table, its Decide menus and its Good pick ratings. Home records nothing again. | H5 says Home records the Top 10's decisions (5 Nov). `top10_ratings` is written from Home's Top 10. | **Blocking** with A2. Removing the table removes the only place `top10_ratings` is written; see A18. |
| A4 | Home's "Top 10 to watch" tab (umbrellas and announcements) has no place in the new design. | `app/page.tsx` shows it beside "Top 10 calls". | **Blocking** with A2. Ask whether it moves to Calls or is dropped. |
| A5 | The status line and the link to the weekly briefs stay on Home as they are. | Spec H3 and H4. | **Default.** Keep them unchanged. |
| A6 | Fit review is an eighth Automation view card, placed first. | Automation has seven cards; the section opens on Fit ratings (`lib/nav.ts`, 9 Nov). | **Default.** Add the card; keep Automation opening on Fit ratings unless David says otherwise. |
| A7 | The top bar, Ask Grok, the account menu and the count chips are unchanged and drawn only for context. | `components/Shell.tsx`. | **Default.** Do not change them. |

## Calls, Top 10: the ranked pipeline

| ID | Assumption | What the repo says | Until confirmed |
| --- | --- | --- | --- |
| A8 | Calls, Top 10 becomes a live ranking by fit score across the whole pool, no longer the Monday brief's frozen list. The Monday brief and `/brief` keep their own frozen Top 10. | `/review?view=top10` shows this week's Top 10 in brief order (`briefs` table). The Monday Slack post links to `/brief`. | **Blocking.** Confirm before changing what Top 10 means, since the Slack post and `/brief` use the brief's list. |
| A9 | The pool is every call that is open (deadline in the future), has a fit score, has no team decision of pursue, submitted, not relevant or dismissed, has no pursuit, and is not within 7 days of its deadline. Umbrellas and announcements (`calls.listing`) are left out, as in Needs review. | Shaun: "Ranking covers every open item not yet responded to. Items drop off 7 days before close." | **Default.** Build this rule in one tested function; name each condition in the pull request. |
| A10 | Calls fall into three groups: Proposals (RFP, solicitation, CSO, SBIR, STTR, BAA, OTA), RFIs (RFI, sources sought) and Events (industry day, webinar, conference, event). Presolicitations and special notices are in no group. | `calls.type` is the portal's own text; SAM.gov writes Solicitation, Presolicitation, Sources sought or Special notice; the review already rates events. The canvas note lists "Confirm which types count as Proposals" as open for Shaun. | **Blocking** for the type tabs. Ask for Shaun's list; until then build the grouping as one mapping table that is easy to change. |
| A11 | "One weighted score" is the existing `calls.fit_score` (0 to 100) with `fit_band`. The bands are the live cutoffs: strong 70 or more, possible 50 to 69, weak under 50, ruled out at 0. | `review/fit.py`; `docs/LEDGER_SCHEMA.md`, calls.fit_band. The boards first used a guessed cutoff of 80 and 60; it was corrected to the live cutoffs before this handoff. | **Default.** Use `FitBadge` as it is. |
| A12 | Claude and Grok verdicts, people's votes and the Decide menu leave the Top 10 view only. Needs review and All calls keep them. | `components/TopTenTable.tsx` and the Calls tables show them. | **Default.** |
| A13 | "Show top" is a control on the page (5, 10, 15 or 20), kept in the address (`?top=`), with 10 as the default. Shaun called it "a setting". | `lib/settings.ts` and Profile settings hold other defaults. | **Default** for the control. Ask whether the default is team wide or per person. |
| A14 | The row menu's "Pursue: move to Proposals" is Shaun's "Move to Responding". It records the existing `pursue` decision, so the call moves to Proposals, To draft. It does not start a draft. | The decide action writes `decisions` and `calls.human_status`; Start the draft is separate (P6). | **Default.** Ask whether Pursue should also open Start the draft. |
| A15 | "Give feedback on this rank" stores a free-text note per call and person, reviewed weekly with the fit ratings. No table holds it today. | `top10_ratings` is keyed by the brief's week and only covers brief picks. | **Blocking** for storage. Open a Coordinator issue for a new table (AGENTS.md rule 3); a shared table with Fit review (A18) is one option. |
| A16 | "Carried over", "new this week" and "dropped" are counted per week starting Monday: new means first seen this week; carried over means in the pool and first seen earlier; dropped means it left the pool this week by coming within 7 days of its deadline. | `calls.first_seen_at`; `briefs.week_of` is a Monday. | **Default.** |

## Proposals, Drafting: response stage

| ID | Assumption | What the repo says | Until confirmed |
| --- | --- | --- | --- |
| A17 | Each draft has a review stage set by hand (Pink team, Blue team, Final review, Submitted) and a free-text next blocker. Neither exists. Shaun: "Stage changes are manual for now; the field accepts automated updates later." | `pursuits.current_step` tracks the workspace steps, a different track. `docs/plans/color-team.md` (not built) plans automated color teams. | **Blocking** for storage. Open a Coordinator issue for two `pursuits` columns, for example `review_stage` and `blocker` (additive migration, LEDGER_SCHEMA.md in the same commit). |
| A18 | The stage order is Pink, Blue, Final, Submit, as in Shaun's earlier mockup. | `docs/plans/color-team.md` puts the blue team at Alignment, before the pink team's outline review. | **Blocking.** Ask Shaun for the order before building the stage track. |
| A19 | The Drafting table gains the stage and blocker columns and keeps everything the live view shows: the workspace step and its state, Open workspace and the Drive folder. The board leaves those out to keep the mockup short. | Spec P3. | **Default.** Add columns; do not remove live ones. |
| A20 | "Stop" closes the pursuit (`pursuits.state = closed`) and counts as started, not finished. "Mark submitted" opens the existing Submit gate; it does not bypass it. | Pursuit lifecycle in LEDGER_SCHEMA.md; spec P7 and the Submit gate. | **Default.** |
| A21 | The owner is `pursuits.owner`. | LEDGER_SCHEMA.md, pursuits. | **Default.** |

## Proposals, Results and the measures

| ID | Assumption | What the repo says | Until confirmed |
| --- | --- | --- | --- |
| A22 | Dollar values appear per draft, per submission and as totals ($ in active drafts, waiting on a result, won). | `calls` and `pursuits` have no value column. Only Register rows have `proposals.requested_value` and `award_value` (text). | **Blocking** for every dollar figure. Ask whether to add a value to pursuits (entered at Start the draft) or hide values until a source exists. Never parse `ai_summary` for it. |
| A23 | Results use five words: waiting, no answer, lost, won (contract to come), won (contracted). | `pursuits.result`: won, lost, withdrawn, cancelled_by_agency. `proposals.outcome`: won, lost, no_award, pending, withdrawn, shortlisted, not_submitted. | **Blocking** for "no answer" and the two kinds of won. Suggested reading: no answer is a submission past its result expected by date with no result; the two kinds of won need a new value or collapse to "won". |
| A24 | Win rate is won over decided, and "no answer" counts as lost (the sample's 3 of 8). | The live Results card shows won over won plus lost. | **Blocking.** Ask which definition; show it in words on the page either way. |
| A25 | Submission rate is submitted over started, where started is every pursuit created in the period, and "started, not finished" is a pursuit closed by Stop. Whether a no-go counts as not finished is open. | Pursuit states: working, no_go, submitted, closed. | **Blocking** for the no-go question; the rest is **Default**. |
| A26 | The period menu offers Last 12 months, Last 90 days, FY26 and All time. FY is the US federal fiscal year (1 Oct to 30 Sep). The quarter chart uses calendar quarters. | Nothing defines a period today. | **Default.** Ask whether quarters should be fiscal. |
| A27 | Results keeps the live win rate by portal and the Register's past submissions; the board adds tiles, a result filter and the quarter chart. | Spec P5. | **Default.** Add; do not remove. |

## Automation, Fit review

| ID | Assumption | What the repo says | Until confirmed |
| --- | --- | --- | --- |
| A28 | Scorers rate each call first seen this week, one at a time: Good fit, Not a fit or Unsure, with a reason. | `top10_ratings` holds Good pick, Not a fit and Unsure for brief picks only. | **Blocking** for storage, with A15: a new table through the Coordinator. |
| A29 | "Scorers only" means the people in `DASHBOARD_USERS`. No scorer role exists. | `lib/viewer.ts`, `DASHBOARD_USERS`. | **Default.** Ask whether a narrower list is wanted. |
| A30 | A disagreement is a rating that contradicts the band: Good fit on a weak or ruled out call, or Not a fit on a strong call. Disagreements feed the weekly review of the fit ratings; nothing changes a score automatically. | Fit ratings are edited by hand on `/fit`. | **Default.** |

## How the design files are built (not to be copied)

| ID | Note |
| --- | --- |
| A31 | The design files style everything through `design/bd-team.css`, which copies the tokens from `dashboard/app/theme.css` and the rules from `dashboard/app/globals.css` unchanged. The section headed "Mockup additions" at its end is new. Build with the app's own classes and tokens; move a mockup addition into `globals.css` only when a screen needs it. |
| A32 | Tables with repeating rows are drawn with divs and table roles because the design runtime cannot loop rows inside a real `<tbody>`. Build them as ordinary `<table>` markup with the existing table rules. |
| A33 | The boards were drawn at 1440 px only. Follow the app's existing responsive rules (for example `.wide` columns hidden below 1280 px). |
| A34 | Icons are inline copies of the Lucide icons the app already uses (house, inbox, file-text, workflow, bot, arrow-right, chevron-down, ellipsis-vertical, external-link, settings-2). Use `lucide-react` as the app does. |
