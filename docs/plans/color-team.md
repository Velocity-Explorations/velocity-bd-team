# Color team: seven gates and the role agents behind them

Proposal, 18 Nov 2026; rewritten on 2 Dec 2026 to follow Shaun's color team white paper (PRO-890). What is built: the
review stage on each draft (spec RS1, Proposals, Drafting), which its owner sets by hand and which follows these seven
gates in this order, and the four steps below: each role's text in its own file, the Pink team's review of the outline,
the volume writers of the First draft, and a built gate moving the review stage; the Blue team's review at the end of
Alignment (gate 1, PRO-908); the two evaluators scoring as the Red team in Reviews (gate 4, PRO-911); the Gold team's
recommendation at the end of Reviews (gate 6, PRO-910); and the White glove's review at the end of Final checks (gate 7,
PRO-909). The Black hat and Green team agents are not built yet: they wait on the open questions below.

On 2 Dec 2026 David chose Shaun's white paper on Shipley-style color reviews as the guide for the color team review
process and for each color team agent. The paper stays outside this public repo; this plan restates its gates in our
own words. Each step is built once David gives it the go-ahead; he gave it for steps 1 to 4 on 2 Dec 2026.

## The rule every gate follows

A review earns its time only when it reads the proposal the way the buyer will, under the buyer's own rules, and ends in
findings the writers can act on before the deadline. So each gate first learns which rules govern this buyer. For DoD
and many civilian agencies that is FAR Part 15 as the Revolutionary FAR Overhaul renumbered it (evaluation at 15.202,
evaluation factors at 15.104, instructions and evaluation factors in the solicitation at 15.109-4), adopted through each
agency's own class deviation on its own date. State, local and commercial buyers have their own rules, and a gate reads
them fresh each time.

## Where the Writer is today

A pursuit runs as a list of steps (`drafting/steps.py`), each queued for the worker (`worker_jobs`):

1. Discovery
2. Opportunity summary
3. Alignment
4. Requirements and checklist
5. **Go or no-go** (a gate)
6. Outline
7. First draft
8. Compliance check
9. Reviews: external evaluator, second evaluator, Velocity leadership
10. Final checks
11. **Submit** (a gate)

Most steps are one model call whose system prompt already names a role: a senior BD analyst, a capture strategist, a
capture manager, a proposal writer, the evaluators, a compliance reviewer. Since 2 Dec 2026 the twelve role texts the
code held live in `drafting/roles/`, one file each (PRO-903); Alignment ends with the Blue team's review (PRO-908);
the Outline ends with the Pink team's review (PRO-904); the First draft is written by three volume writers when
the outline gives them sections (PRO-905); Reviews' two evaluators score as the Red team (PRO-911) and the step ends
with the Gold team's recommendation (PRO-910); and Final checks
ends with the White glove's review (PRO-909). So the roles exist in words, and one Writer still plays them all in turn.
Only the Blue team, the Pink team, the Red team, the Gold team, the White glove and the
volume writers have a checklist of their own, and no role keeps what it learned on the last pursuit.

## The seven gates

Each gate below says what it checks, what it hands on, where it sits among the workspace steps, and what stays with a
person. The facts rule applies to every gate: Velocity's facts come only from 01 Company Reference, and anything it
lacks is written `NEEDS FACT`. When a gate's agent is built, finishing its review moves the draft's review stage to that
gate (`pursuits.review_stage`, with a line in `pursuit_events`), as the owner does by hand today.

### 1. Blue team: strategy and win themes

**It checks:** that each discriminator is something this customer values and a competitor cannot also claim, and that
every win theme starts from the customer's stated priorities. A theme stays only if an evaluator could record it as a
strength against a stated evaluation factor; anything else is cut, since what an evaluator cannot record they cannot
score.

**It hands on:** the win themes and discriminators, each tied to the factor it scores under and to the Velocity evidence
behind it.

**In the workspace:** Alignment (step 3), where the capture strategist works today, before the Go or no-go gate, whose
brief carries the themes. **Built** on 2 Dec 2026 (PRO-908) as a pass at the end of Alignment
(`drafting/roles/blue-team.md`, `drafting/qualify.py` blue_team). Its review sits beside the alignment, with its pass or
the themes it cut on the Alignment card. The Go or no-go brief reads it and keeps only the themes it kept, and the
review stage moves forward to Blue team.

**Stays with a person:** the Go or no-go decision.

### 2. Black hat: competitor assessment

**It checks:** the likely field as it really is, not as the writers imagine it: the strengths each rival actually has,
and the weak spots of ours a rival would press, played against the buyer's own rating method (on DoD work, the DoD
Source Selection Procedures). It works from public records only: award history, registrations and protest decisions,
never protected procurement information. Every claim about a rival is cited or marked unverified, and every finding ends
in a countermove.

**It hands on:** the likely rivals with their sources, and the countermoves the themes and the outline should carry.

**In the workspace:** new, after Alignment (step 3) and before the Go or no-go gate (step 5), so the decision sees the
field. Nothing does this today.

**Stays with a person:** anything off the public record, and any approach to a rival or a teaming partner.

### 3. Pink team: plan and compliance

**It checks:** the plan before anyone writes, not the prose: that every requirement in the solicitation's instructions
and evaluation factors has a home in the outline, every section fits its page budget, and every theme sits where it is
scored. It confirms first which rules govern the solicitation. It is a compliance gate, not an opinion poll; drafting to
find the story only surfaces the gaps at the Red team, when they cost a rewrite.

**It hands on:** a pass, or the gaps against the requirements matrix, each with the section that should answer it.

**In the workspace:** after the Outline (step 6) and before the First draft (step 7). Requirements and checklist (step 4)
builds the matrix it checks against; the review itself is new.

**Stays with a person:** approving the outline, as today.

### 4. Red team: the full draft, scored

**It checks:** the full draft as a stranger with the scoresheet reads it: scored only on the solicitation's own factors
and subfactors, in the buyer's own rating scale, recording strengths, weaknesses, significant weaknesses, deficiencies
and risks. Every finding cites the page and the criterion, and a deficiency stays disqualifying until it is fixed. It
scores as the evaluator, never as the author.

**It hands on:** the scored findings, as suggested changes the owners accept or reject (`step_changes`, as Reviews works
today).

**In the workspace:** Reviews (step 9), where the external and second evaluators read today, after the Compliance check
(step 8). **Built** on 2 Dec 2026 (PRO-911): `drafting/roles/red-team.md` is added to the two evaluators' prompts, which
are Velocity's own text, not the reference pipeline's. Their ratings record strengths, weaknesses and significant
weaknesses, deficiencies and risks, each citing its page, and their findings stay suggested changes the owner decides.
The Reviews card counts the deficiencies, disqualifying until fixed, and shows them under each rating's Findings. The
review stage moves forward to Red team, and the Gold team reads the deficiencies.

**Rounds of fixes** since 10 Dec 2026 (PRO-973, David): what the Red and the Gold team find that the text can fix goes back
to the Writer (`drafting/roles/reviser.md`), and the two evaluators and the Gold team read the fixed draft; up to three
times in Auto, once for each Ask for changes otherwise. What only a person can do becomes a checklist task. The Blue and
the Pink team's findings go back the same way, to Alignment and the Outline.

**Stays with a person:** accepting or rejecting the changes, as the step's owner does now.

### 5. Green team: price and cost realism

**It checks:** that the price buys the technical approach. Every rate and hour traces to the technical volume and its
support, and every assumption can be verified. On cost-reimbursement work evaluators build a probable cost and judge
best value on it, so an unsupported rate can erase a technical lead; fixed-price offers are not adjusted for realism;
some state buyers score price by formula. Gaps are flagged, never filled.

**It hands on:** the trace from each rate and hour to the technical volume, and the gaps.

**In the workspace:** new, after the Red team's changes and before the Gold team. Nothing prices a bid today, and the
workspace has no cost volume step.

**Stays with a person:** labor rates, past prices and contract values, which are sensitive (see the open questions).

### 6. Gold team: the submit decision

**It checks:** whether to submit, fix first, or stop, and nothing else: it runs no new review and gives no new score. It
weighs whether the offer is ready, compliant and worth the risk that remains, and the hard blockers, such as a late
proposal not being considered.

**It hands on:** a recommendation, submit, fix first or no-bid, with its reasons cited, for the person who decides. The
remaining risk stays with that person.

**In the workspace:** the end of Reviews (step 9), where Velocity leadership reads today, before Final checks (step 10).
**Built** on 2 Dec 2026 (PRO-910) as a pass after the three reviewers (`drafting/roles/gold-team.md`, `drafting/write.py`
gold_team). It reads the reviews, their ratings, the changes proposed, the open placeholders, the compliance report, the
Go or no-go brief and the days left, and recommends submit, fix first or no-bid with cited reasons. Its review sits
beside the reviews, its line is on the Reviews card, and it moves the review stage forward to Gold team. A pass that
fails says so, and Reviews stands.

**Stays with a person:** the decision itself.

### 7. White glove: final production and delivery

**It checks:** what the evaluator will actually receive, not what we meant to send: the files, fonts, page counts,
required forms and markings, and the path to the government's receipt through the portal, including every step the
portal needs to finish, done early enough to fix what it finds.

**It hands on:** the final findings, the portal's steps and the time left before closing.

**In the workspace:** Final checks (step 10) and the Submit gate (step 11), where Mark submitted records the confirmation.
**Built** on 2 Dec 2026 (PRO-909) as a pass at the end of Final checks (`drafting/roles/white-glove.md`, `drafting/write.py`
white_glove). It reads the final version, the requirements analysis, the live checklist, the call and the days left,
and its review sits beside the final version. Its result is Final checks' ninth check, what to fix before submitting
with the days left, and it moves the review stage forward to White glove. A pass that fails reports that it did not run,
and Final checks stands.

**Stays with a person:** the submission itself, which speaks for Velocity to the government.

## The roles that write, and the gates that review them

Writers produce a document; a gate reviews it and suggests changes. Here is a starting map from today's steps:

| Role | Owns | Today | Reviewed at |
|---|---|---|---|
| Capture manager | the opportunity summary and the go or no-go brief | Discovery, Opportunity summary, Go or no-go | Blue team |
| Capture strategist | alignment, the win themes and discriminators | Alignment | Blue team |
| Competitive analyst | the likely field and the countermoves | none yet | Black hat |
| Compliance manager | the requirements matrix, the checklist, both compliance passes | Requirements and checklist, Compliance check, part of Final checks | Pink team, White glove |
| Proposal manager | the outline, the page budget per volume, the schedule and hand-offs | Outline | Pink team |
| Technical volume writer | the technical approach | First draft | Red team |
| Management volume writer | management, staffing, schedule | First draft | Red team |
| Past performance writer | relevant contracts, from the Proposal Register and the library | First draft | Red team |
| Pricing volume analyst | the cost or price volume and its basis of estimate | none yet | Green team |
| Production | formatting, page fit, the submission package | part of Final checks | White glove |

Each role, and each gate's reviewer, gets a file, `drafting/roles/<role>.md`, holding who it is and what it owns, what it
reads, the one document it produces, its checklist, and when it must stop and hand to a person. A step names the role
that runs it, and the prompt text moves out of `prompts.py` into the role files. The AI slop check, the page budget and
the cost cap apply to every role, as they do to every step now.

## How a draft moves through the gates

Every role reads the pursuit's files and saves its document in the pursuit's folder, as steps do now. A role never
rewrites another role's document; it suggests changes, and the owner accepts or rejects them. When a role or gate
finishes, the worker queues the next, and `pursuit_events` keeps who did what and when.

1. Alignment, reviewed by the Blue team; then the Black hat. A person decides Go or no-go.
2. The Outline, then the Pink team.
3. The volume writers, each on its own sections, assembled into Draft v1 (built inside the First draft, PRO-905).
4. The Compliance check, then the Red team's scored suggestions; the owners' revisions make Draft v2.
5. The Green team on the price.
6. The Gold team's recommendation; a person decides.
7. The White glove at Final checks and the Submit gate; a person submits.

## Two points stay with people

The 9 Nov review named two, and the gates keep them:

- **The decisions.** Go or no-go after the Black hat, and the submit decision after the Gold team's recommendation. A
  person also writes each opening paragraph (the `PERSON WRITES` rule).
- **Vendor-facing work.** Anything that speaks for Velocity outside the company: teaming partners, subcontractor quotes,
  questions to the contracting officer, registrations, and the submission itself. Agents draft these as checklist items
  (the email, the question list, the partner ask), and a person sends them.

## Open questions for Shaun and David

- The role list, and what each role signs off before the next starts.
- The Black hat's sources: which public records the agent may read (award history, registrations, protest decisions),
  and whether any of them needs a login.
- Whether the pricing analyst and the Green team may see labor rates and past prices. Contract values are marked
  sensitive, so this may stay with a person.
- Whether a gate's agent moves the review stage itself or proposes it for the draft's owner to confirm. Answered on
  2 Dec 2026: it moves the stage itself, forward only (step 4, PRO-907).
- One model for every role, or a different one for some, such as the Red team.
- Cost. Today a pursuit makes about one call per step. Seven gates and the volume writers multiply that, so the
  per-pursuit cap needs a new figure.
- How to judge it. Rerun the 4 Nov trial on a past winning topic with the gates and compare scores on the same eleven
  criteria.

## First steps, once approved

1. Move today's prompts into role files with no change in behavior, so the tests stay as they are. **Built** on 2 Dec
   2026 (PRO-903): the twelve role texts in `drafting/prompts.py` and `drafting/write.py` are in `drafting/roles/`, read
   by `prompts.role()`, word for word as before. The steps that build their text in `drafting/steps.py` move later.
2. Add the Pink team review after the Outline. **Built** on 2 Dec 2026 (PRO-904) as a pass at the end of the Outline
   step, as David chose: the review is saved beside the outline and its pass or gaps show on the Outline card; the
   owner still approves the outline, and the review stage stayed theirs to move until step 4.
3. Split the first draft into volume writers. **Built** on 2 Dec 2026 (PRO-905) inside the First draft step. The
   Outline names each section's writer: technical, management or past performance; for an outline that names none, the
   section's title decides, and the technical volume writer takes whatever no other writer owns. Each writer drafts its
   own sections in turn, under its role file (`technical-writer.md`, `management-writer.md`,
   `past-performance-writer.md`) after the reference proposal writer's text, and Draft v1 puts them together in the
   outline's order after one title page. The Outline card names each section's writer before the outline is approved
   (PRO-906). When one writer has every section, the draft runs in one call as before. The
   writers run in turn rather than as separate worker jobs, the shape David chose for the Pink team; separate jobs
   could let them run side by side later.
4. Let each gate, once built, move the draft's review stage. **Built** on 2 Dec 2026 (PRO-907): when a built gate
   finishes its review, the worker moves the draft's review stage to that gate, with its line in the history and one on
   the step's card. It moves the stage only forward, so a stage the owner set at that gate or later stays, and the owner
   can still set it by hand. The Pink team, at the end of the Outline, is the first; each gate built later calls the same
   function (`drafting/steps.py`, gate_reached), as the Blue team does at the end of Alignment (PRO-908).

Each is one pull request.
