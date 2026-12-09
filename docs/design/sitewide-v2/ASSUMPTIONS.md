# Decisions and open questions

## A. Decided (David Wood, 8 Dec 2026)

| ID | Decision | Affects |
| --- | --- | --- |
| A1 | Calls leave the Top 10 on their closing day, not 7 days before. This reverses Shaun's 7-day rule (RK1 in `docs/design/dashboard-design-spec.md`). Update RK1 and tell Shaun in the pull request description. | CV6, HV2 |
| A2 | Approve stays green, with Go, Start the draft, Record result and Mark submitted. | SV1 |
| A3 | Automation is regrouped in full: Requests, Health, Fit settings. Fit review becomes part of Decide. Past Top 10 reviews move to the briefs. | AV1 to AV6 |
| A4 | Home has no header row. "This week's brief" is a button in the pipeline card footer. | HV2 |
| A5 | Requests and the last scan leave Home: requests stay on the top bar badge, the last scan moves into the pipeline headline. | HV2, HV5 |
| A6 | The "drops off 7 days before it closes" line on Home is removed. | HV2 |
| A7 | Calls keeps its current row height and two text columns (the "shorter rows" option was declined). | CV3 |
| A8 | The mockups are representative. Live pages keep every row, column, filter, section and action unless the README removes it by name. | all |
| A9 | Win rate stays won over won plus lost (A24); no answer is not a loss. | HV4, PV6 |

## B. Open: ask David before building the part named

| ID | Question | Default if no answer |
| --- | --- | --- |
| B1 | The top bar's Proposals badge: count of drafts waiting on the viewer, or every draft in progress? | Waiting on the viewer (matches the yellow rule). |
| B2 | Some gates are not built yet. Without the Move to the next gate button (PV4), how does a draft move past them? | Keep `moveStageAction` reachable from the workspace's "Add material or stop" menu, owner only, until those agents exist. |
| B3 | Is the fit rating in the Decide menu optional? | Optional. Saving a decision without a fit choice writes no `call_feedback` row. |
| B4 | Should the old routes (`/fit-review`, `/top10-reviews`, `/runs`, `/judges`, `/requests`, `/fit`) redirect for good or show a short "moved" notice first? | Permanent redirects (308) with the query mapped as AV1 says. |
| B5 | Fit review showed a weekly list of calls to rate. With rating inside Decide, is a reminder needed for calls nobody rated? | No reminder; the New this week quick filter on Needs review covers it. |

Answered 9 Dec 2026, when David approved the build plan: B2 to B5 take the defaults above. B1 keeps today's badge,
which counts calls to draft, steps on the viewer's turn and overdue results.

## C. Assumptions made in the designs

- C1. "Your turn", "Claude working" and "waiting on others" on Home are counted with `stateWord(r, viewer)` from workspace v2, one word per draft.
- C2. Health's "Portals scanned" counts portals whose latest scan in the last 24 hours completed. "Scan problems" counts failed or timed-out runs in the last 7 days.
  As built (9 Dec 2026): within the last 8 days, since the scan runs weekly (Sunday 22:00) and 24 hours read 0 six days
  a week; 8 days is when a portal already shows "no scan for N days". Home's Updated (HV2) turns orange on the same rule.
- C3. "Claude matches the team" uses the Judges page's current match measure on decided calls; nothing new is computed.
- C4. Win rate by portal is all time, every portal with at least one decided result.
- C5. Times show in the team's zone (America/New_York), as the dashboard does today.
- C6. Sample names, numbers and dates in the mockups are made up.
