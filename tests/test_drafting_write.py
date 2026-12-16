"""The steps after Go (PW11 to PW14, PRO-578): Outline, First draft, Compliance check, Reviews, Final checks
and the Submit gate, each run with a stand-in model. The slop scanner is the stand-in in conftest.py."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from drafting import inputs, llm, steps, write
from drafting.prompts import Prompt
from ledger import queries as lq

FENCE = "`" * 3
EM, EN = chr(0x2014), chr(0x2013)
OUTLINE = f"""# Proposal outline

## 1. SUBMISSION FORMAT
10 pages, PDF.

{FENCE}json
{{"key_points": ["Three sections in 10 pages"], "page_limit": "10 pages",
  "sections": [{{"title": "1. Technical Approach", "criteria": ["Technical merit"], "share": "5 pages", "evidence": ["Cobra Gold 2026"]}},
               {{"title": "2. Past Performance", "criteria": [], "share": "3 pages", "evidence": []}},
               {{"title": ""}}],
  "unmapped_criteria": ["Cost realism"], "evidence": ["Cobra Gold 2026 after-action report"]}}
{FENCE}"""
DRAFT = (f"# Edge AI white paper\n\n[PERSON WRITES: the opening]\n\nVelocity built Echo C2 {EM} it runs offline. "
         f"Pages 3{EN}5 show it. [NEEDS INPUT: rates] [NEEDS INPUT: bios] [NEEDS EVIDENCE: latency]")
COMPLIANCE = "## 1. Keyword Verification\n- ❌ edge AI paraphrased\n- ⚠️ check CDIF\n---CORRECTED DRAFT---\n# Edge AI white paper v2"
FINAL = ("# Edge AI white paper\n\nVelocity proposes an edge AI decision aid for brigade staffs " + EM +
         " it runs on rugged laptops without a cloud link and explains each recommendation it makes.")
PACKET = f"""# Submission packet

Email the PDF to the contracting officer.

{FENCE}json
{{"key_points": ["One PDF by email"], "files": [{{"file": "White paper (PDF)", "slot": "email attachment"}}],
  "portal_steps": ["Email the PDF to the contracting officer"], "deadline": "2026-12-01, time not given"}}
{FENCE}"""
PINK = f"""# Pink team review

Two gaps.

{FENCE}json
{{"verdict": "gaps", "gaps": [{{"requirement": "Cost realism", "section": "a new section, 3. Cost", "why": "No section answers it"}},
                             {{"requirement": "Data rights", "section": "1. Technical Approach", "why": "Not placed where it is scored"}},
                             {{"requirement": "", "section": "x", "why": "dropped: no requirement"}}]}}
{FENCE}"""
WHITE_GLOVE = f"""# White glove review

Two to fix.

{FENCE}json
{{"verdict": "fixes", "findings": [{{"item": "No distribution statement on the cover", "fix": "Add the statement the call names"}},
                                  {{"item": "The file name does not follow the portal's rule", "fix": "Rename it to the topic number"}},
                                  {{"item": "", "fix": "dropped: no item"}}],
  "portal_steps": ["Sign in to the portal", "Upload the PDF", ""]}}
{FENCE}"""
GOLD = f"""# Gold team review

Fix first.

{FENCE}json
{{"recommendation": "fix first", "reasons": ["Both evaluators rate technical merit Good, citing thin evidence (review 1)"],
  "blockers": ["Cost realism has no section (compliance report)"]}}
{FENCE}"""
REPLIES = {"building outline": OUTLINE, "pink team review": PINK, "white glove review": WHITE_GLOVE, "gold team review": GOLD,
           "drafting response": DRAFT, "compliance check": COMPLIANCE,
           "building checklist": "# Checklist\n- [ ] rates", "formatting document": FINAL,
           "framing the opening": "PLACE 1:\n- the customer's problem\n- our discriminator", "writing the submission packet": PACKET,
           "final compliance re-check": "## 1. Keyword Verification\n- ❌ edge AI paraphrased\n- ⚠️ check CDIF"}
FACTS_USED = (f"{FENCE}json\n" + json.dumps({"used": [{"id": "F-02", "claims": ["the UEI on the cover page"]},
                                                     {"id": "F-12", "claims": ["the facility clearance"]}],
                                            "unsupported": ["Velocity has 40 staff"]}) + f"\n{FENCE}")


def review_reply(n: int) -> str:
    """A reviewer's evaluation: one change whose text is in the draft, one whose text is not; evaluators rate."""
    data = {"key_points": [f"Pass {n} found one fix"],
            "ratings": [{"criterion": "Technical merit", "rating": "Good", "strengths": "Clear", "weaknesses": "Thin evidence",
                         "deficiencies": ["No baseline measurement (page 4)"] if n == 1 else [], "risks": "Schedule (page 6)"}]
                       if n < 3 else [],
            "changes": [{"section": "1. Approach", "now": f"Claim {n}.", "suggested": f"Claim {n}, with evidence.", "why": "Unsupported"},
                        {"section": "2. Team", "now": "Text that is not in the draft", "suggested": "x", "why": "y"}]}
    return f"# Review {n}\n\nThe evaluation.\n\n{FENCE}json\n{json.dumps(data)}\n{FENCE}"


def _reviews_step(pursuit_id: int) -> int:
    """A Reviews attempt the owner has decided, made directly in the ledger for the Final checks tests."""
    from ledger.db import now_iso, q, tx

    now = now_iso()
    with tx() as conn:
        cur = q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, queued_at, updated_at) "
                      "VALUES (?, 'reviews', 1, 'approved', 'David Wood', ?, ?) RETURNING id", (pursuit_id, now, now))
        return int(cur.fetchone()[0])


class Model:
    def __init__(self, fail: set[str] | None = None) -> None:
        self.asked: list[tuple[str, Prompt, int]] = []
        self.fail = fail or set()

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        self.asked.append((label, prompt, max_tokens))
        if any(label.startswith(f) for f in self.fail):
            raise llm.PhaseError(f"{label}: the model refused this request")
        if label.startswith("review "):
            return review_reply(int(label.split()[1]))
        if label.startswith("facts used: "):
            return FACTS_USED
        return REPLIES[label]

    def labels(self) -> list[str]:
        return [label for label, _, _ in self.asked]

    def prompt(self, label: str) -> Prompt:
        return next(p for asked, p, _ in self.asked if asked == label)


def _context(tmp_path: Path, model: Model, step: str, files: dict[str, str] | None = None,
             target_dates: dict[str, str] | None = None) -> steps.StepContext:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": "sam-1", "portal": "SAM.gov", "title": "Edge AI for C2", "type": "Sources Sought",
                    "department": "DEPT OF THE ARMY", "due_date": "2026-12-01", "url": "https://sam.gov/opp/1",
                    "description": "The Army seeks edge AI."}, run_id)
    lq.set_human("sam-1", "pursue", "David Wood")
    pursuit_id = lq.start_pursuit("sam-1", "David Wood", format="White paper", direction="Lead with Echo C2",
                                  builds_on=[{"id": "d1", "name": "C2 prototype white paper"}])
    if target_dates:
        lq.set_target_dates(pursuit_id, target_dates)
    row = lq.claim_next_step()
    work_dir = tmp_path / f"pursuit-{pursuit_id}"
    work_dir.mkdir(parents=True)
    for name, text in (files or {}).items():
        (work_dir / name).write_text(text, encoding="utf-8")
    return steps.StepContext(pursuit=lq.get_pursuit(pursuit_id), step={**row, "step": step}, record=inputs.gather(pursuit_id),
                             work_dir=work_dir, ask=model, progress=lambda states: None, today=date(2026, 11, 28))


EARLIER = {"requirements.md": "# Requirements analysis\nKEYWORDS: edge AI", "alignment.md": "# Alignment\nStrong on C2",
           "opportunity_summary.md": "# Opportunity summary\nArmy edge AI"}


CORRECTION = "The four elements are the pathway, the partners, the traction and the strategy"
V2 = "# Edge AI white paper\n\nClaim 1. Claim 2. Claim 3."


@pytest.mark.parametrize(("step", "files", "labels"), [
    ("outline", {}, ["building outline", "pink team review"]),
    ("draft", {"outline.md": "# Outline"}, ["drafting response"]),
    ("compliance", {"draft_v1.md": V2}, ["compliance check"]),
    ("reviews", {"draft_v2.md": V2}, ["review 1 of 3: External evaluator", "review 2 of 3: Second independent evaluator",
                                      "review 3 of 3: Velocity leadership", "gold team review"]),
    ("final", {"outline.md": "# Outline", "draft_v3.md": V2}, ["building checklist", "final compliance re-check",
                                                               "white glove review"]),
    ("submit", {"draft_final.md": V2}, ["writing the submission packet"]),
])
def test_what_people_add_is_in_every_prompt_that_writes_or_checks_the_proposal(
        step: str, files: dict[str, str], labels: list[str], ledger_db: str, tmp_path: Path) -> None:
    """PRO-968 (10 Dec 2026): two notes correcting the requirements never reached the Outline, whose prompt is not built
    from the call facts. The readiness checklist reads only the start of the requirements, so the notes go first there."""
    model = Model()
    ctx = _context(tmp_path, model, step, {**EARLIER, "requirements.md": "# Requirements analysis\n" + "KEYWORDS: edge AI. " * 1_500,
                                           **files})
    lq.add_event(ctx.pursuit["id"], "David Wood", "material", CORRECTION)
    ctx.record = inputs.gather(ctx.pursuit["id"])
    write.RUNNERS[step](ctx)
    assert set(labels) <= set(model.labels())
    for label in labels:
        user = model.prompt(label).user
        assert f"David Wood: {CORRECTION}" in user and "newer than the documents from earlier steps" in user, label


LONG = "# Requirements analysis\n" + "A requirement of the call. " * 2_500          # 67,500 characters, as none has been yet
KEYWORDS = "## 6. SOLICITATION TERMINOLOGY & KEYWORDS: SOURCE OF TRUTH\nsuper intelligence"


@pytest.mark.parametrize(("step", "files", "labels"), [
    ("outline", {}, ["building outline", "pink team review"]),
    ("draft", {"outline.md": "# Outline"}, ["drafting response"]),
    ("compliance", {"draft_v1.md": V2}, ["compliance check"]),
    ("reviews", {"draft_v2.md": V2}, ["review 1 of 3: External evaluator", "review 3 of 3: Velocity leadership"]),
    ("final", {"outline.md": "# Outline", "draft_v3.md": V2}, ["building checklist", "final compliance re-check", "white glove review"]),
    ("submit", {"draft_final.md": V2}, ["submission packet"]),
])
def test_every_step_reads_the_whole_requirements_analysis(step: str, files: dict[str, str], labels: list[str], ledger_db: str, tmp_path: Path) -> None:
    """PRO-978 (10 Dec 2026): the analysis's last section, the call's keywords, is what the Compliance check checks against.
    The check read the analysis's first 25,000 characters, and on the Tradewinds draft that section began at 28,022."""
    model = Model()
    ctx = _context(tmp_path, model, step, {**EARLIER, "requirements.md": f"{LONG}\n\n{KEYWORDS}", **files})
    write.RUNNERS[step](ctx)
    for label in labels:
        assert KEYWORDS in next(p.user for asked, p, _ in model.asked if label in asked), label


def test_the_gold_team_reads_each_review_and_the_brief_whole(ledger_db: str, tmp_path: Path) -> None:
    long = "Word. " * 5_000
    model = Model()
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": V2, "compliance_report.md": long + "LAST OF THE REPORT",
                                                "go_no_go_brief.md": long + "LAST OF THE BRIEF"})
    write.gold_team(ctx, V2, [], [long + "LAST OF THE REVIEW"])
    user = model.prompt("gold team review").user
    for last in ("LAST OF THE REPORT", "LAST OF THE BRIEF", "LAST OF THE REVIEW"):
        assert last in user, last


@pytest.mark.parametrize(("step", "label"), [("outline", "building outline"), ("draft", "drafting response"), ("compliance", "compliance check")])
def test_the_drafting_prompts_have_the_whole_alignment(ledger_db: str, tmp_path: Path, step: str, label: str) -> None:
    files = {**EARLIER, "alignment.md": "# Alignment\n" + "It fits. " * 4_000 + "LAST OF THE ALIGNMENT", "outline.md": "# Outline", "draft_v1.md": V2}
    model = Model()
    write.RUNNERS[step](_context(tmp_path, model, step, files))
    assert "LAST OF THE ALIGNMENT" in model.prompt(label).user + model.prompt(label).system


def test_dashes_are_replaced_in_words_ranges_and_lists() -> None:
    assert steps.fix_dashes(f"Echo C2 {EM} offline") == "Echo C2, offline"
    assert steps.fix_dashes(f"pages 3{EN}5 and 2026{EM}2027") == "pages 3 to 5 and 2026 to 2027"
    assert steps.fix_dashes(f"{EM} first item\n  {EN} second") == "- first item\n  - second"
    assert steps.count_dashes(f"a{EM}b{EN}c") == 2 and steps.count_dashes("plain - hyphen") == 0


def test_the_outline_follows_the_direction_and_lists_its_sections(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "outline", EARLIER)
    result = write.outline(ctx)
    saved = (ctx.work_dir / "outline.md").read_text(encoding="utf-8")
    assert saved.startswith("# Proposal outline") and "json" not in saved
    assert result.content["sections"] == [   # each with the writer the First draft will use, read from its title (PRO-906)
        {"title": "1. Technical Approach", "criteria": ["Technical merit"], "share": "5 pages", "evidence": ["Cobra Gold 2026"],
         "writer": "technical"},
        {"title": "2. Past Performance", "criteria": [], "share": "3 pages", "evidence": [], "writer": "past performance"}]
    assert (result.content["page_limit"], result.content["unmapped_criteria"]) == ("10 pages", ["Cost realism"])
    assert result.content["direction"] == "Lead with Echo C2"
    system, user = model.prompt("building outline")
    assert "capture manager and proposal strategist" in system
    for expected in ("KEYWORDS: edge AI", "Strong on C2", "Lead with Echo C2", "C2 prototype white paper",
                     "## Phase 1: Research and evidence gathering", "## Phase 2: Document structure and outline"):
        assert expected in user, expected


def test_the_outline_ends_with_a_pink_team_review_of_the_plan(ledger_db: str, tmp_path: Path) -> None:
    """Color team plan, step 2 (PRO-904): after the outline, the Pink team checks the plan against the requirements
    analysis; its review is saved beside the outline, and the card's summary lists each gap with the section that should
    answer it. The owner still approves the outline."""
    model = Model()
    ctx = _context(tmp_path, model, "outline", EARLIER)
    result = write.outline(ctx)
    assert model.labels() == ["building outline", "pink team review"]
    review = (ctx.work_dir / "pink_team_review.md").read_text(encoding="utf-8")
    assert review.startswith("# Pink team review") and "json" not in review
    assert [f["name"] for f in result.files][:2] == ["Outline", "Pink team review"]
    assert result.content["pink_team"] == {"verdict": "gaps", "gaps": [
        {"requirement": "Cost realism", "section": "a new section, 3. Cost", "why": "No section answers it"},
        {"requirement": "Data rights", "section": "1. Technical Approach", "why": "Not placed where it is scored"}]}
    assert "- Pink team: 2 gaps, each with the section that should answer it" in result.summary
    assert "- Cost realism: a new section, 3. Cost" in result.summary
    system, user = model.prompt("pink team review")
    assert "Pink team" in system and "{company_name}" not in system
    assert "# Proposal outline" in user and "KEYWORDS: edge AI" in user


RULES = {"rules": "The call's instructions and its evaluation criteria",
         "checks": [{"name": "The first check", "pass": True, "evidence": "3 of 3"},
                    {"name": "The second check", "pass": False, "evidence": "one short (page 4)"}]}


def _with_rules(reply: str) -> str:
    """A gate's reply with the rules it applied and its checks added to its json block (assumption A1)."""
    document, data = reply.rsplit(f"{FENCE}json", 1)
    found = json.loads(data.rsplit(FENCE, 1)[0])
    return f"{document}{FENCE}json\n{json.dumps({**found, **RULES})}\n{FENCE}"


class Ruled(Model):
    """The stand-in model, its Pink team, Gold team and White glove replies naming their rules and checks (A1)."""

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        replies = {"pink team review": PINK, "gold team review": GOLD, "white glove review": WHITE_GLOVE}
        if label in replies:
            self.asked.append((label, prompt, max_tokens))
            return _with_rules(replies[label])
        return super().__call__(prompt, label, max_tokens)


def test_the_pink_team_keeps_the_rules_it_applied_and_its_checks(ledger_db: str, tmp_path: Path) -> None:
    """Layout v2, assumption A1 (David, 8 Dec 2026): each gate's content holds what it checked against and each check."""
    pink = write.outline(_context(tmp_path, Ruled(), "outline", EARLIER)).content["pink_team"]
    assert (pink["rules"], pink["checks"]) == (RULES["rules"], RULES["checks"])
    assert pink["verdict"] == "gaps" and len(pink["gaps"]) == 2   # the rest reads as before


def test_the_gold_team_keeps_the_rules_it_applied_and_its_checks(ledger_db: str, tmp_path: Path) -> None:
    draft = {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 2. Claim 3."}
    gold = write.reviews(_context(tmp_path, Ruled(), "reviews", draft)).content["gold_team"]
    assert (gold["rules"], gold["checks"]) == (RULES["rules"], RULES["checks"])
    assert gold["recommendation"] == "fix_first"


def test_the_white_glove_keeps_the_rules_it_applied_and_its_checks(ledger_db: str, tmp_path: Path) -> None:
    _, _, glove = write.white_glove(_context(tmp_path, Ruled(), "final", EARLIER), "# Final. The final version.")
    assert glove is not None and (glove["rules"], glove["checks"]) == (RULES["rules"], RULES["checks"])
    assert glove["verdict"] == "fixes" and len(glove["findings"]) == 2


def test_each_evaluator_keeps_the_rules_it_scored_against_and_a_check_per_factor(ledger_db: str, tmp_path: Path) -> None:
    """The two evaluators score as the Red team (PRO-911); since layout v2 each pass also keeps its rules and checks (A1)."""
    class Ruled(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if label.startswith("review 1 of 3") or label.startswith("review 2 of 3"):
                self.asked.append((label, prompt, max_tokens))
                return _with_rules(review_reply(1 if label.startswith("review 1") else 2))
            return super().__call__(prompt, label, max_tokens)

    passes = write.reviews(_context(tmp_path, Ruled(), "reviews", {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 2. Claim 3."})).content["passes"]
    assert [(p.get("rules"), p.get("checks")) for p in passes[:2]] == [(RULES["rules"], RULES["checks"])] * 2
    assert "rules" not in passes[2] and "checks" not in passes[2]   # leadership is not a gate


def test_a_plan_with_no_gaps_passes_the_pink_team(ledger_db: str, tmp_path: Path) -> None:
    passing = f'# Pink team review\n\nPass.\n\n{FENCE}json\n{{"verdict": "pass", "gaps": []}}\n{FENCE}'

    class Passing(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if label == "pink team review":
                self.asked.append((label, prompt, max_tokens))
                return passing
            return super().__call__(prompt, label, max_tokens)

    model = Passing()
    result = write.outline(_context(tmp_path, model, "outline", EARLIER))
    assert result.content["pink_team"] == {"verdict": "pass", "gaps": []}
    assert "- Pink team: pass, every requirement has a home in the outline" in result.summary


def test_a_pink_team_reply_without_a_verdict_says_to_read_the_review(ledger_db: str, tmp_path: Path) -> None:
    class Unread(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if label == "pink team review":
                self.asked.append((label, prompt, max_tokens))
                return "# Pink team review\n\nThe plan looks thin in places."
            return super().__call__(prompt, label, max_tokens)

    result = write.outline(_context(tmp_path, Unread(), "outline", EARLIER))
    assert result.content["pink_team"] == {"verdict": "unread", "gaps": []}
    assert "- Pink team: read its review; it gave no verdict the dashboard could read" in result.summary


def test_the_pink_team_moves_the_review_stage_to_pink_team(ledger_db: str, tmp_path: Path) -> None:
    """Color team plan, step 4 (PRO-907): a built gate's finished review moves the draft's review stage to its gate,
    as the owner would by hand, with a line in the history and one on the card."""
    ctx = _context(tmp_path, Model(), "outline", EARLIER)
    result = write.outline(ctx)
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == "pink"
    last = lq.pursuit_events(ctx.pursuit["id"])[-1]
    assert (last["who"], last["kind"], last["text"]) == (lq.WORKER, "stage", "Review stage: Pink team")
    assert "- Review stage moved to Pink team" in result.summary.splitlines()


@pytest.mark.parametrize("before, after", [("blue", "pink"), ("pink", "pink"), ("red", "red"), ("white_glove", "white_glove")])
def test_a_gate_only_moves_the_review_stage_forward(ledger_db: str, tmp_path: Path, before: str, after: str) -> None:
    """A stage at the gate or later stays where the owner put it, with no second line in the history."""
    ctx = _context(tmp_path, Model(), "outline", EARLIER)
    lq.set_review_stage(ctx.pursuit["id"], before, "David Wood")
    result = write.outline(ctx)
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == after
    movers = [e["who"] for e in lq.pursuit_events(ctx.pursuit["id"]) if e["kind"] == "stage"]
    assert movers == (["David Wood", lq.WORKER] if after != before else ["David Wood"])
    assert ("- Review stage moved to Pink team" in result.summary.splitlines()) == (after != before)


def test_the_first_draft_follows_the_outline_and_counts_its_placeholders(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Proposal outline\n## 1. Technical Approach"})
    result = write.draft(ctx)
    saved = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert "Echo C2, it runs offline" in saved and "Pages 3 to 5" in saved and steps.count_dashes(saved) == 0
    assert result.content["placeholders"] == {"PERSON WRITES": 1, "NEEDS INPUT": 2, "NEEDS FACT": 0, "NEEDS EVIDENCE": 1, "other": 0}
    assert result.summary.splitlines()[1] == "- Placeholders to fill: 1 PERSON WRITES, 2 NEEDS INPUT, 1 NEEDS EVIDENCE"
    assert result.content["slop"] == "Not ready: 1 PERSON WRITES, 2 NEEDS INPUT, 1 NEEDS EVIDENCE; band clean (provisional)"
    assert lq.latest_slop_scan(ctx.pursuit["id"])["draft_name"] == "draft_v1.md"
    system, user = model.prompt("drafting response")
    assert system.startswith("You are a proposal writer at Velocity Explorations")
    assert "## 1. Technical Approach" in user and "## Phase 3: Drafting" in user and "Lead with Echo C2" in user


def test_each_draft_is_written_from_the_facts_and_gets_its_facts_used_notes(ledger_db: str, tmp_path: Path) -> None:
    """The facts come from 01 Company Reference at draft time (here a made-up one); each draft's notes list the ids
    it rests on and what needs review (PRO-565)."""
    model = Model()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Proposal outline\n## 1. Technical Approach"})
    result = write.draft(ctx)
    sent = "\n".join(model.prompt("drafting response"))   # the facts themselves go first in the call (worker)
    assert ctx.record.facts.where() in sent and "[NEEDS FACT:" in sent
    assert "Velocity built Echo C2" in model.prompt("facts used: Draft v1").user
    notes = (ctx.work_dir / "facts_used_v1.md").read_text(encoding="utf-8")
    assert notes.startswith("# Facts used, Draft v1") and "| F-02 | the UEI on the cover page |" in notes
    assert "F-12 is SENSITIVE" in notes and "Velocity has 40 staff" in notes
    assert [f["name"] for f in result.files] == ["Draft v1", "Facts used, Draft v1"]
    assert result.summary.splitlines()[-1] == "- Facts used: 2 cited, 1 to review, 1 with no fact"


def test_the_facts_check_reads_the_owners_direction_and_notes_and_lists_what_rests_on_them_apart(ledger_db: str, tmp_path: Path) -> None:
    """PRO-980: what people told the Writer is no claim without a fact, so it starts no round of fixes."""
    class Told(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if not label.startswith("facts used: "):
                return super().__call__(prompt, label, max_tokens)
            self.asked.append((label, prompt, max_tokens))
            return f"{FENCE}json\n" + json.dumps({"used": [], "told": ["The benchmark due 18 Dec (David's note)"], "unsupported": []}) + f"\n{FENCE}"

    model = Told()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Proposal outline"})
    lq.add_event(ctx.pursuit["id"], "David Wood", "material", "The benchmark is due Fri 18 Dec")
    ctx.record = inputs.gather(ctx.pursuit["id"])
    result = write.draft(ctx)
    asked = model.prompt("facts used: Draft v1").user
    assert asked.index("The owner's direction:\nLead with Echo C2") < asked.index("The benchmark is due Fri 18 Dec") < asked.index("THE DRAFT")
    assert result.summary.splitlines()[-1] == "- Facts used: 0 cited, 0 to review, 1 from what the team told the Writer, 0 with no fact"
    assert result.content["unsupported"] == []
    notes = (ctx.work_dir / "facts_used_v1.md").read_text(encoding="utf-8")
    assert "- The benchmark due 18 Dec (David's note)" in notes and "## Claims with no fact behind them" not in notes


def test_a_failed_facts_check_leaves_the_draft_and_says_so(ledger_db: str, tmp_path: Path) -> None:
    model = Model(fail={"facts used: "})
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Proposal outline"})
    result = write.draft(ctx)
    assert (ctx.work_dir / "draft_v1.md").exists() and not (ctx.work_dir / "facts_used_v1.md").exists()
    assert result.summary.splitlines()[-1].startswith("- Facts used: the check did not run")


# Color team plan, step 3 (PRO-905): the volume writers. Section 2 names no writer, so its title decides.
SPLIT_OUTLINE = {"pages": 10, "page_limit": "10 pages",
                 "sections": [{"title": "1. Technical Approach", "writer": "technical", "pages": 5, "share": "5 pages"},
                              {"title": "2. Related Work", "share": "2 pages"},
                              {"title": "3. Key Personnel", "writer": "management", "pages": 1, "share": "1 page"},
                              {"title": "4. Commercialization", "writer": "technical", "pages": 1, "share": "1 page"}]}
WRITTEN = {"drafting the technical volume": ("# Edge AI white paper\n\nCompany: Velocity Explorations\n\n---\n\n"
                                             "## 1. Technical Approach\n\nThe approach. [NEEDS INPUT: rates]\n\n"
                                             "## 4. Commercialization\n\nThe market."),
           "drafting past performance": "## 2. Related Work\n\nCobra Gold 2026. [NEEDS FACT: the result]",
           "drafting the management volume": "## 3. Key Personnel\n\nThe team."}
WRITER_LABELS = ["drafting the technical volume", "drafting past performance", "drafting the management volume"]


class Writers(Model):
    """The volume writers' replies, by their calls' labels."""

    def __init__(self, written: dict[str, str] | None = None, fail: set[str] | None = None) -> None:
        super().__init__(fail)
        self.written = WRITTEN if written is None else written

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        if label in self.written and not any(label.startswith(f) for f in self.fail):
            self.asked.append((label, prompt, max_tokens))
            return self.written[label]
        return super().__call__(prompt, label, max_tokens)


def _split(tmp_path: Path, model: Model, outline: dict[str, Any] | None = None) -> steps.StepContext:
    """A First draft whose approved Outline gives its sections to the volume writers."""
    from tests.test_drafting_pages import outline_step   # here: that module imports this one

    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Proposal outline"})
    outline_step(ctx.pursuit["id"], SPLIT_OUTLINE if outline is None else outline)
    return ctx


def test_the_outline_names_who_writes_each_section() -> None:
    """The proposal manager hands each section to a volume writer; a name the code does not know is left out."""
    assert '"writer"' in write.OUTLINE_SPEC and "past performance" in write.OUTLINE_SPEC
    found = write._sections([{"title": "1. Approach", "writer": "Technical volume writer"},
                             {"title": "2. Related Work", "writer": "past_performance"},
                             {"title": "3. Team", "writer": "Management"},
                             {"title": "4. Cost", "writer": "the pricing analyst"}])
    assert [s.get("writer") for s in found] == ["technical", "past performance", "management", None]
    assert "writer" not in found[3]


@pytest.mark.parametrize("title, writer", [
    ("2. Related Work", "past performance"), ("Prior, Current or Pending Support", "past performance"),
    ("Past Performance", "past performance"), ("3. Key Personnel", "management"), ("Management Approach", "management"),
    ("Project Schedule and Milestones", "management"), ("Facilities and Equipment", "management"),
    ("Subcontractors and Consultants", "management"), ("The Project Team", "management"),
    ("1. Technical Approach and Team", "technical"), ("Commercialization Strategy", "technical"),
    ("Executive Summary", "technical"), ("Cost Summary", "technical")])
def test_a_section_the_outline_gave_no_writer_is_read_from_its_title(title: str, writer: str) -> None:
    assert write.writer_of({"title": title}) == writer
    assert write.writer_of({"title": title, "writer": "management"}) == "management"   # the outline's word comes first


def test_the_first_draft_shares_the_sections_out_among_the_volume_writers(ledger_db: str, tmp_path: Path) -> None:
    """Each writer drafts only its own sections, and Draft v1 puts them back in the outline's order after one title
    page; the card says who wrote what."""
    model = Writers()
    ctx = _split(tmp_path, model)
    result = write.draft(ctx)
    assert model.labels() == [*WRITER_LABELS, "facts used: Draft v1"]
    saved = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    places = [saved.find(h) for h in ("# Edge AI white paper", "## 1. Technical Approach", "## 2. Related Work",
                                      "## 3. Key Personnel", "## 4. Commercialization")]
    assert -1 not in places and places == sorted(places), places
    assert saved.count("Edge AI white paper") == 1 and "The market." in saved and "The team." in saved
    assert result.content["writers"] == [
        {"writer": "Technical volume writer", "sections": ["1. Technical Approach", "4. Commercialization"]},
        {"writer": "Past performance writer", "sections": ["2. Related Work"]},
        {"writer": "Management volume writer", "sections": ["3. Key Personnel"]}]
    assert ("- Volume writers: technical, 2 sections; past performance, 1 section; management, 1 section"
            in result.summary.splitlines())
    assert (result.content["placeholders"]["NEEDS INPUT"], result.content["placeholders"]["NEEDS FACT"]) == (1, 1)
    assert [f["name"] for f in result.files] == ["Draft v1", "Facts used, Draft v1"]


def test_each_volume_writer_works_from_its_role_and_knows_the_other_writers_sections(ledger_db: str, tmp_path: Path) -> None:
    model = Writers()
    write.draft(_split(tmp_path, model))
    technical, past, management = (model.prompt(label) for label in WRITER_LABELS)
    assert technical.system.startswith("You are a proposal writer at Velocity Explorations")
    assert "You are the technical volume writer at Velocity Explorations" in technical.system
    assert "You are the past performance writer at Velocity Explorations" in past.system
    assert "You are the management volume writer at Velocity Explorations" in management.system
    part = technical.user.split("YOUR PART OF THE DRAFT", 1)[1]
    assert "- 1. Technical Approach\n- 4. Commercialization\n" in part
    assert "- 2. Related Work (the past performance writer)" in part and "- 3. Key Personnel (the management volume writer)" in part
    assert "6 pages, about 2,100 words" in part and "write the title page" in part
    other = management.user.split("YOUR PART OF THE DRAFT", 1)[1]
    assert "Do not write a title page" in other and "1 page, about 350 words" in other and "- 3. Key Personnel\n" in other
    for label, prompt in zip(WRITER_LABELS, (technical, past, management)):
        assert "Lead with Echo C2" in prompt.user and write.PLACEHOLDER_RULE in prompt.user, label
        assert "MATERIAL THE TEAM ADDED" not in prompt.user, label   # nobody added any
        assert "{company_name}" not in prompt.system and steps.count_dashes(prompt.system + prompt.user) == 0, label
    assert write.TARGETS_RULE in technical.user                       # success measures are the technical writer's
    assert write.TARGETS_RULE not in past.user and write.TARGETS_RULE not in management.user


def test_an_outline_with_one_writer_is_drafted_in_one_call_as_before(ledger_db: str, tmp_path: Path) -> None:
    model = Writers()
    result = write.draft(_split(tmp_path, model, {"pages": 5, "sections": [
        {"title": "1. Technical Approach"}, {"title": "2. Commercialization", "writer": "technical"}]}))
    assert model.labels() == ["drafting response", "facts used: Draft v1"]
    assert result.content["writers"] == []
    assert not any(line.startswith("- Volume writers") for line in result.summary.splitlines())


def test_a_writer_that_leaves_out_a_heading_keeps_its_text_and_the_card_says_so(ledger_db: str, tmp_path: Path) -> None:
    """A writer's opening words stay in its own section, a lone section gets its heading, and a heading left out of a
    longer part is named on the card, with its text still in Draft v1."""
    model = Writers({"drafting the technical volume": "# Edge AI white paper\n\n## 1. Technical Approach\n\nThe approach.\n\nThe market.",
                     "drafting past performance": "Here is the past performance.\n\n## 2. Related Work\n\nCobra Gold 2026.",
                     "drafting the management volume": "The team is three people."})
    ctx = _split(tmp_path, model)
    result = write.draft(ctx)
    saved = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert "## 2. Related Work\n\nHere is the past performance.\n\nCobra Gold 2026." in saved
    assert "## 3. Key Personnel\n\nThe team is three people." in saved
    assert "The market." in saved and "## 4. Commercialization" not in saved
    assert ("- Missing headings: 4. Commercialization; the writer's text is in Draft v1, without the heading"
            in result.summary.splitlines())


def test_a_volume_writer_that_fails_fails_the_first_draft(ledger_db: str, tmp_path: Path) -> None:
    ctx = _split(tmp_path, Writers(fail={"drafting the management volume"}))
    with pytest.raises(llm.PhaseError, match="drafting the management volume"):
        write.draft(ctx)
    assert not (ctx.work_dir / "draft_v1.md").exists()


def test_the_compliance_check_saves_its_report_and_the_next_draft(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(), "compliance", {**EARLIER, "draft_v1.md": "# Edge AI white paper"})
    result = write.compliance(ctx)
    assert (ctx.work_dir / "compliance_report.md").read_text(encoding="utf-8").startswith("## 1. Keyword Verification")
    assert (ctx.work_dir / "draft_v2.md").read_text(encoding="utf-8").startswith("# Edge AI white paper v2")
    assert (result.content["corrections"], result.content["warnings"]) == (1, 1)
    assert [f["name"] for f in result.files] == ["Compliance report", "Draft v2", "Facts used, Draft v2"]


def test_the_compliance_check_needs_a_draft(ledger_db: str, tmp_path: Path) -> None:
    with pytest.raises(llm.PhaseError, match="no draft"):
        write.compliance(_context(tmp_path, Model(), "compliance", EARLIER))


def test_reviews_propose_changes_one_per_row_and_the_evaluators_rate_the_criteria(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": "# Edge AI white paper\n\nClaim 1. Claim 2. Claim 3."})
    result = write.reviews(ctx)
    assert model.labels() == ["review 1 of 3: External evaluator", "review 2 of 3: Second independent evaluator",
                              "review 3 of 3: Velocity leadership", "gold team review"]
    rows = lq.step_changes(ctx.step["id"])
    assert [(r["reviewer"], r["section"], r["before_text"], r["after_text"], r["state"]) for r in rows] == [
        ("evaluator_1", "1. Approach", "Claim 1.", "Claim 1, with evidence.", "proposed"),
        ("evaluator_2", "1. Approach", "Claim 2.", "Claim 2, with evidence.", "proposed"),
        ("leadership", "1. Approach", "Claim 3.", "Claim 3, with evidence.", "proposed")]
    assert [(p["reviewer"], p["changes"], p["dropped"], len(p["ratings"])) for p in result.content["passes"]] == [
        ("External evaluator", 1, 1, 1), ("Second independent evaluator", 1, 1, 1), ("Velocity leadership", 1, 1, 0)]
    assert result.content["changes"] == 3 and result.content["question"] == write.QUESTIONS["reviews"]
    assert "Claim 1, with evidence." in model.prompt("review 2 of 3: Second independent evaluator").user
    assert "### Review 3: Internal Velocity leadership" in model.prompt("review 3 of 3: Velocity leadership").system
    assert not (ctx.work_dir / "draft_v3.md").exists()            # the draft changes once the owner has decided
    assert [f["name"] for f in result.files] == ["Review 1, External evaluator", "Review 2, Second independent evaluator",
                                                 "Review 3, Velocity leadership", "Gold team review"]


def test_reviews_end_with_a_gold_team_recommendation(ledger_db: str, tmp_path: Path) -> None:
    """Color team gate 6 (PRO-910): after the reviewers, the Gold team weighs what they found into one recommendation,
    submit, fix first or no-bid, with cited reasons and any blockers; it runs no new review. The review stage moves
    forward to Gold team, and the decision stays with a person."""
    model = Model()
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "compliance_report.md": "## 1. Keyword Verification\n- ok",
                                               "go_no_go_brief.md": "# Go or no-go brief\nModerate fit.",
                                               "draft_v2.md": "# Edge AI white paper\n\nClaim 1. Claim 2. Claim 3. [NEEDS INPUT: rates]"})
    result = write.reviews(ctx)
    assert model.labels()[-1] == "gold team review"
    assert result.content["gold_team"] == {
        "recommendation": "fix_first", "reasons": ["Both evaluators rate technical merit Good, citing thin evidence (review 1)"],
        "blockers": ["Cost realism has no section (compliance report)"]}
    assert (ctx.work_dir / "gold_team_review.md").read_text(encoding="utf-8").startswith("# Gold team review")
    lines = result.summary.splitlines()
    assert "- Gold team: fix first: Cost realism has no section (compliance report)" in lines
    assert "- Review stage moved to Gold team" in lines
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == "gold"
    system, user = model.prompt("gold team review")
    assert "Gold team" in system and "{company_name}" not in system
    for expected in ("TIME LEFT: 3 days to the deadline, 2026-12-01.", "The evaluation.", "External evaluator: Technical merit: Good",
                     "Placeholders to fill: 1 NEEDS INPUT", "## 1. Keyword Verification", "Moderate fit.", "Edge AI for C2",
                     "External evaluator: Technical merit: No baseline measurement (page 4)"):
        assert expected in user, expected
    assert steps.count_dashes(system + user) == 0


def test_the_two_evaluators_score_as_the_red_team(ledger_db: str, tmp_path: Path) -> None:
    """Color team gate 4 (PRO-911): the two evaluators score on the call's own factors and scale, recording strengths,
    weaknesses and significant weaknesses, deficiencies and risks, each citing its page; a deficiency is disqualifying
    until it is fixed. The leadership pass is unchanged. The stage moves to Red team, then to Gold team."""
    model = Model()
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": "# Edge AI white paper\n\nClaim 1. Claim 2. Claim 3."})
    result = write.reviews(ctx)
    for label in ("review 1 of 3: External evaluator", "review 2 of 3: Second independent evaluator"):
        system = model.prompt(label).system
        assert "as the Red team" in system and '"deficiencies"' in system and '"risks"' in system, label
        assert "{company_name}" not in system and steps.count_dashes(system) == 0, label
    leadership = model.prompt("review 3 of 3: Velocity leadership").system
    assert "as the Red team" not in leadership and '"ratings"' not in leadership
    first = result.content["passes"][0]["ratings"][0]
    assert (first["deficiencies"], first["risks"]) == (["No baseline measurement (page 4)"], "Schedule (page 6)")
    assert "- Red team: 1 deficiency, disqualifying until fixed" in result.summary.splitlines()
    movers = [e["text"] for e in lq.pursuit_events(ctx.pursuit["id"]) if e["kind"] == "stage"]
    assert movers == ["Review stage: Red team", "Review stage: Gold team"]


def test_the_red_team_line_counts_the_evaluators_deficiencies() -> None:
    def passes(*found: list[str], status: str = "done") -> list[dict[str, Any]]:
        return [{"code": "evaluator_1", "status": status, "ratings": [{"deficiencies": d} for d in found]},
                {"code": "leadership", "status": "done", "ratings": []}]

    assert write.red_team_line(passes([])) == "Red team: no deficiencies"
    assert write.red_team_line(passes(["a"])) == "Red team: 1 deficiency, disqualifying until fixed"
    assert write.red_team_line(passes(["a"], ["b", "c"])) == "Red team: 3 deficiencies, disqualifying until fixed"
    assert write.red_team_line(passes(status="failed")) == ""   # no evaluator ran: no line


def test_a_gold_team_reply_without_a_recommendation_says_to_read_it(ledger_db: str, tmp_path: Path) -> None:
    class Unread(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if label == "gold team review":
                return "# Gold team review\n\nHard to say."
            return super().__call__(prompt, label, max_tokens)

    ctx = _context(tmp_path, Unread(), "reviews", {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 2. Claim 3."})
    result = write.reviews(ctx)
    assert result.content["gold_team"] == {"recommendation": None, "reasons": [], "blockers": []}
    assert "- Gold team: read its review; it gave no recommendation the dashboard could read" in result.summary.splitlines()


def test_a_gold_team_that_fails_leaves_the_reviews_standing(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(fail={"gold team review"}), "reviews", {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 2. Claim 3."})
    result = write.reviews(ctx)
    assert [p["status"] for p in result.content["passes"]] == ["done", "done", "done"]
    assert result.content["gold_team"] is None and not (ctx.work_dir / "gold_team_review.md").exists()
    assert "- Gold team: did not run (gold team review: the model refused this request)" in result.summary.splitlines()
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == "red"   # the Red team ran (PRO-911); the Gold team moved nothing
    assert "- Review stage moved to Red team" in result.summary.splitlines()


def test_every_step_reads_the_whole_draft_and_a_rewrite_has_room_for_all_of_it(ledger_db: str, tmp_path: Path) -> None:
    """Compliance, Reviews, Final checks and the re-check read only a draft's first 50,000 or 60,000 characters,
    so a long draft lost its end; the rewrites now also have output room for the whole draft."""
    long_draft = "# Edge AI white paper\n\nClaim 1. " + "The approach is sound. " * 6_000 + "\n\n## 9. Glossary"

    class Long(Model):   # the formatting pass gives back the whole draft, so the re-check reads it too
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            reply = super().__call__(prompt, label, max_tokens)
            return long_draft if label == "formatting document" else reply

    model = Long()
    ctx = _context(tmp_path, model, "compliance", {**EARLIER, "outline.md": "# Outline", "draft_v1.md": long_draft})
    write.compliance(ctx)
    (ctx.work_dir / "draft_v2.md").write_text(long_draft, encoding="utf-8")
    write.reviews(ctx)
    (ctx.work_dir / "draft_v3.md").write_text(long_draft, encoding="utf-8")
    write.final(ctx)
    readers = [(label, p, room) for label, p, room in model.asked
               if label.startswith(("compliance check", "review ", "building checklist", "formatting document", "final compliance"))]
    assert len(readers) == 7 and all("## 9. Glossary" in p.user for _, p, _ in readers)
    assert all(room >= len(long_draft) // 2 for label, _, room in readers if label in ("compliance check", "formatting document"))


def test_a_review_cut_off_before_its_changes_fails_rather_than_proposing_none(ledger_db: str, tmp_path: Path) -> None:
    """The 29 Oct trial: every reviewer hit max_tokens inside its json, and the step said "0 changes proposed"."""
    class CutOff(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            reply = super().__call__(prompt, label, max_tokens)
            if label.startswith("review 2"):
                return reply[:reply.index('"changes"')]
            if label.startswith("review 3"):
                return f"# Review 3\n\nNothing to change.\n\n{FENCE}json\n{json.dumps({'key_points': ['Ready'], 'changes': []})}\n{FENCE}"
            return reply

    ctx = _context(tmp_path, CutOff(), "reviews", {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 2. Claim 3."})
    result = write.reviews(ctx)
    assert [(p["status"], p.get("changes"), p.get("error")) for p in result.content["passes"]] == [
        ("done", 1, None), ("failed", None, "its answer had no readable list of changes"), ("done", 0, None)]
    assert [r["reviewer"] for r in lq.step_changes(ctx.step["id"])] == ["evaluator_1"]
    assert result.summary.splitlines() == ["- External evaluator: 1 change proposed", "- Second independent evaluator: failed",
                                           "- Velocity leadership: 0 changes proposed",
                                           "- Red team: 1 deficiency, disqualifying until fixed",
                                           "- Gold team: fix first: Cost realism has no section (compliance report)",
                                           "- Review stage moved to Gold team"]


def test_a_failed_review_pass_lets_the_others_run(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(fail={"review 2 of 3"}), "reviews", {**EARLIER, "draft_v2.md": "# Draft\nClaim 1. Claim 3."})
    result = write.reviews(ctx)
    assert [p["status"] for p in result.content["passes"]] == ["done", "failed", "done"]
    with pytest.raises(llm.PhaseError, match="every review pass failed"):
        write.reviews(steps.StepContext(**{**ctx.__dict__, "ask": Model(fail={"review "})}))


def test_final_checks_polish_hold_the_opening_fix_dashes_and_scan(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(), "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"})
    result = write.final(ctx)
    final = (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8")
    assert "[PERSON WRITES:" in final and steps.count_dashes(final) == 0
    assert (ctx.work_dir / "checklist.md").exists() and (ctx.work_dir / "slop_report.md").exists()
    assert result.content["verdict"] == "Not ready: 1 PERSON WRITES; band clean (provisional)"
    assert (result.content["ready"], result.content["dashes_fixed"], result.content["person_writes"]) == (False, 1, 1)
    assert [f["name"] for f in result.files] == ["Final version", "Submission readiness checklist", "AI slop check report",
                                                 "Final compliance re-check", "White glove review", "Facts used, final version"]
    assert "written by AI" not in json.dumps(result.content)


def test_final_checks_end_with_a_white_glove_review_of_what_the_evaluator_will_receive(ledger_db: str, tmp_path: Path) -> None:
    """Color team gate 7 (PRO-909): the White glove reads the final version against the call's delivery rules, with the
    days left, and says what to fix before submitting; its check sits beside the Drive one, and the review stage moves
    forward to White glove."""
    model = Model()
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"},
                   target_dates={"submit_by": "2026-11-30"})
    lq.save_checklist(ctx.pursuit["id"], [{"part": "documents", "text": "White paper PDF", "done": True}], "requirements")
    result = write.final(ctx)
    check = next(c for c in result.content["checks"] if c["check"] == "White glove review")
    assert (check["ok"], check["result"]) == (False, "2 to fix")
    assert check["detail"] == ("2 to fix before submitting: No distribution statement on the cover; The file name does not "
                               "follow the portal's rule; 3 days to the deadline; the review is white_glove_review.md")
    assert result.content["white_glove"] == {
        "verdict": "fixes", "days_left": 3, "portal_steps": ["Sign in to the portal", "Upload the PDF"],
        "findings": [{"item": "No distribution statement on the cover", "fix": "Add the statement the call names"},
                     {"item": "The file name does not follow the portal's rule", "fix": "Rename it to the topic number"}]}
    assert (ctx.work_dir / "white_glove_review.md").read_text(encoding="utf-8").startswith("# White glove review")
    system, user = model.prompt("white glove review")
    assert "White glove" in system and "{company_name}" not in system
    assert "TIME LEFT: 3 days to the deadline, 2026-12-01; the internal submit-by date is 2026-11-30." in user
    for expected in ("[PERSON WRITES:", "KEYWORDS: edge AI", "- [x] White paper PDF", "Edge AI for C2"):
        assert expected in user, expected
    assert steps.count_dashes(system + user) == 0
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == "white_glove"
    assert "- Review stage moved to White glove" in result.summary.splitlines()


def test_a_ready_package_passes_the_white_glove(ledger_db: str, tmp_path: Path) -> None:
    ready = f'# White glove review\n\nReady.\n\n{FENCE}json\n{{"verdict": "ready", "findings": [], "portal_steps": []}}\n{FENCE}'

    class Ready(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            return ready if label == "white glove review" else super().__call__(prompt, label, max_tokens)

    ctx = _context(tmp_path, Ready(), "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"})
    check = next(c for c in write.final(ctx).content["checks"] if c["check"] == "White glove review")
    assert (check["ok"], check["result"]) == (True, "ready")
    assert check["detail"] == "nothing to fix before submitting; 3 days to the deadline; the review is white_glove_review.md"


def test_a_white_glove_that_fails_leaves_final_checks_standing(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(fail={"white glove review"}), "final",
                   {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"})
    result = write.final(ctx)
    check = next(c for c in result.content["checks"] if c["check"] == "White glove review")
    assert (check["ok"], check["result"]) == (None, "not run") and check["detail"].startswith("did not run:")
    assert result.content["white_glove"] is None and (ctx.work_dir / "draft_final.md").exists()
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] is None   # no review, no move


def test_final_checks_apply_the_owners_decided_changes_first(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(), "final", {**EARLIER, "outline.md": "# Outline",
                                                "draft_v2.md": "# Edge AI white paper\n\nWe will try. Old line. Keep this."})
    reviews_id = _reviews_step(ctx.pursuit["id"])
    ids = lq.add_step_changes(reviews_id, "evaluator_1", [
        {"section": "1", "before": "We will try.", "after": "We will deliver X.", "reason": "Vague"},
        {"section": "1", "before": "Old line.", "after": "New line.", "reason": "Dated"},
        {"section": "1", "before": "Keep this.", "after": "Drop this.", "reason": "Wrong"},
        {"section": "2", "before": "Not in the draft.", "after": "y", "reason": "z"}])
    lq.decide_change(ids[0], "David Wood", "accepted")
    lq.decide_change(ids[1], "David Wood", "edited", edited_text="Edited line.")
    lq.decide_change(ids[2], "David Wood", "rejected")
    lq.decide_change(ids[3], "David Wood", "accepted")
    result = write.final(ctx)
    assert (ctx.work_dir / "draft_v3.md").read_text(encoding="utf-8") == "# Edge AI white paper\n\nWe will deliver X. Edited line. Keep this.\n"
    assert (result.content["changes_applied"], result.content["changes_missed"]) == (2, 1)
    assert "2 changes applied in Draft v3; 1 no longer matched the draft" in result.summary
    assert [f["name"] for f in result.files][:2] == ["Final version", "Draft v3"]    # the draft it made goes to Drive too (PRO-991)
    assert result.files[1]["word"].endswith("/draft_v3.docx")


def test_final_checks_need_a_draft(ledger_db: str, tmp_path: Path) -> None:
    with pytest.raises(llm.PhaseError, match="no draft"):
        write.final(_context(tmp_path, Model(), "final", EARLIER))


def test_the_submit_gate_says_what_is_not_yet_true_and_lists_the_files(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    final = "# Edge AI white paper\n\n[PERSON WRITES: the opening]\n\nBody."
    ctx = _context(tmp_path, model, "submit", {**EARLIER, "draft_final.md": final,
                                              "slop_scan.json": json.dumps({"band": "light", "findings": []})},
                   target_dates={"submit_by": "2026-11-27"})
    lq.save_checklist(ctx.pursuit["id"], [{"part": "documents", "text": "White paper PDF", "done": True},
                                          {"part": "inputs", "text": "Bios", "done": False}], "requirements")
    result = write.submit(ctx)
    checks = {c["check"]: (c["ok"], c["detail"]) for c in result.content["checks"]}
    assert checks["Checklist"] == (False, "1 item is still open")
    assert checks["Placeholders"] == (False, "Placeholders to fill: 1 PERSON WRITES")
    assert checks["AI slop check"] == (True, "Ready: band light (provisional)")
    assert checks["Dashes"] == (True, "none in the final version")
    assert checks["Internal submit-by date"] == (False, "2026-11-27 has passed")
    assert result.content["files"] == [{"file": "White paper (PDF)", "slot": "email attachment"}]
    assert result.content["call_page"] == "https://sam.gov/opp/1"
    assert (ctx.work_dir / "submission_packet.md").exists()
    assert "Body." in model.prompt("writing the submission packet").user and "## Phase 6: Submission and archival" in model.prompt(
        "writing the submission packet").system


@pytest.mark.parametrize("step", list(write.RUNNERS))
def test_no_prompt_carries_a_dash(ledger_db: str, tmp_path: Path, step: str) -> None:
    model = Model()
    files = {**EARLIER, "outline.md": "# Outline", "draft_v1.md": "# D1", "draft_v2.md": "# D2", "draft_v3.md": "# D3",
             "draft_final.md": "# Final", "slop_scan.json": json.dumps({"band": "clean", "findings": []})}
    write.RUNNERS[step](_context(tmp_path, model, step, files))
    for _, prompt, _ in model.asked:
        assert steps.count_dashes(prompt.system + prompt.user) == 0


def test_each_step_asks_the_question_its_part_of_the_skill_asks() -> None:
    skill = write.SKILL.read_text(encoding="utf-8")
    for step in ("outline", "draft", "compliance", "final"):
        assert write.QUESTIONS[step] in skill, step


def test_other_bracketed_notes_count_as_open_items_too() -> None:
    text = ("[PERSON WRITES: the opening] [NEEDS INPUT: rates] [CONFIRM the size standard] [UNVERIFIED] "
            "[REVIEW NEEDED: check the order] [DATE] [ADD one line]\n[INTERNAL PRE-SUBMISSION NOTE, delete this box\nbefore export.] "
            "[Insert the legend] [status. none verified] [x] [ ] [the notice](https://sam.gov/opp/1) [TBD](https://example.invalid)")
    counts = steps.placeholder_counts(text)
    assert counts == {"PERSON WRITES": 1, "NEEDS INPUT": 1, "NEEDS FACT": 0, "NEEDS EVIDENCE": 0, "other": 6}
    assert steps.placeholder_line(counts) == "Placeholders to fill: 1 PERSON WRITES, 1 NEEDS INPUT, 6 other bracketed notes"
    assert steps.placeholder_line(steps.placeholder_counts("[DATE]")) == "Placeholders to fill: 1 other bracketed note"


def test_drafting_and_review_prompts_keep_open_items_in_the_four_counted_forms(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Outline", "draft_v1.md": "# D1", "draft_v2.md": "# D2"})
    write.draft(ctx)
    write.compliance(ctx)
    write.reviews(ctx)
    asked = {label: prompt for label, prompt, _ in model.asked if not label.startswith(("facts used: ", "gold team"))}
    assert len(asked) == 5   # the Gold team writes no proposal text, so it has no placeholders to keep
    for label, prompt in asked.items():
        assert write.PLACEHOLDER_RULE in prompt.user, label
    assert "[NEEDS FACT: ...]" in write.PLACEHOLDER_RULE and "four forms" in write.PLACEHOLDER_RULE


def test_the_first_draft_proposes_targets_for_the_owner_to_confirm(ledger_db: str, tmp_path: Path) -> None:
    """On 4 Nov the trial left every Phase I threshold to the stakeholder, while the winner set its own (at least 90%
    word accuracy, at most 500 ms); drafts now propose a target for each measure, confirmed by the owner."""
    model = Model()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Outline", "draft_v1.md": "# D1", "draft_v2.md": "# D2"})
    write.draft(ctx)
    write.compliance(ctx)
    write.reviews(ctx)
    assert write.TARGETS_RULE in model.prompt("drafting response").user
    assert "[NEEDS INPUT: confirm the proposed targets" in write.TARGETS_RULE and "DO NOT USE" in write.TARGETS_RULE
    assert "never as a result already achieved" in write.TARGETS_RULE
    later = [label for label, prompt, _ in model.asked if write.TARGETS_RULE in prompt.user and label != "drafting response"]
    assert later == []   # the later steps keep the targets the draft set; only the owner changes them


def test_a_company_fact_the_files_lack_is_a_counted_placeholder() -> None:
    text = "Velocity is certified. [NEEDS FACT: the certification date] [NEEDS INPUT: rates]\n**CAGE**: [F-03: CAGE]"
    counts = steps.placeholder_counts(text)
    assert counts == {"PERSON WRITES": 0, "NEEDS INPUT": 1, "NEEDS FACT": 1, "NEEDS EVIDENCE": 0, "other": 1}
    assert steps.placeholder_line(counts) == "Placeholders to fill: 1 NEEDS INPUT, 1 NEEDS FACT, 1 other bracketed note"
    assert [(p["kind"], p["line"]) for p in write.placeholder_list(text)] == [("NEEDS FACT", 1), ("NEEDS INPUT", 1), ("other", 2)]


def test_final_checks_report_nine_checks_in_words(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"},
                   target_dates={"submit_by": "2026-11-30"})
    lq.save_checklist(ctx.pursuit["id"], [
        {"part": "documents", "text": "White paper PDF", "done": True},
        {"part": "inputs", "text": "Bios", "owner": "Shaun Jones", "due_date": "2026-11-29", "done": False}], "requirements")
    result = write.final(ctx)
    assert [(c["check"], c["result"], c["ok"]) for c in result.content["checks"]] == [
        ("Formatting check", "done", True),
        ("Page fit", "not run", None),   # no outline with a page limit
        ("Final compliance re-check", "1 to fix", False),
        ("Placeholder sweep", "1 left", False),
        ("AI slop check, final pass", "not ready", False),
        ("Submission package check", "not run", None),
        ("White glove review", "2 to fix", False),   # color team gate 7 (PRO-909)
        ("Checklist updated", "updated", True),
        ("Final version saved", "saved", True),
    ]
    detail = {c["check"]: c["detail"] for c in result.content["checks"]}
    assert detail["Final compliance re-check"] == ("1 to fix, 1 to check; it gave no corrected version; "
                                                   "the report is final_compliance.md")
    assert detail["Placeholder sweep"] == "1 PERSON WRITES, for David Wood"
    assert detail["AI slop check, final pass"] == ("Not ready: 1 PERSON WRITES; band clean (provisional). "
                                                   "Dash check passed: no en or em dashes")
    assert detail["Submission package check"].startswith("Runs once Drive is set up")
    assert detail["Checklist updated"] == "1 of 3 done; every open item has an owner and a date"
    assert detail["Final version saved"] == "draft_final.md and its Word file; the numbered drafts are kept"
    final = (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8").splitlines()
    line = next(n for n, text in enumerate(final, start=1) if "[PERSON WRITES" in text)
    [placeholder] = result.content["placeholders"]
    assert (placeholder["kind"], placeholder["line"], placeholder["section"]) == ("PERSON WRITES", line, "Edge AI white paper")
    assert placeholder["text"].startswith("[PERSON WRITES")
    # The re-check reads the final version and asks for what it can fix in place; with no corrected version back,
    # the final version stays as it is.
    recheck = model.prompt("final compliance re-check")
    assert final[line - 1][:60] in recheck.user and "fix only what can be fixed where it stands" in recheck.user
    assert (ctx.work_dir / "final_compliance.md").read_text(encoding="utf-8").startswith("## 1. Keyword Verification")
    assert "Final compliance re-check" in [f["name"] for f in result.files]
    # What is left to fill joins the checklist for the owner, due by the internal submit-by date.
    assert [(i["part"], i["text"], i["owner"], i["due_date"]) for i in lq.checklist(ctx.pursuit["id"]) if i["origin"] == "final"] == [
        ("inputs", "Write the place marked PERSON WRITES in the final version, in your own words", "David Wood", "2026-11-30")]


def test_a_failed_compliance_re_check_says_so_and_the_other_checks_stand(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(fail={"final compliance re-check"}), "final",
                   {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"})
    result = write.final(ctx)
    recheck = next(c for c in result.content["checks"] if c["check"] == "Final compliance re-check")
    assert (recheck["result"], recheck["ok"]) == ("not run", None)
    assert recheck["detail"] == "did not run: final compliance re-check: the model refused this request"
    assert len(result.content["checks"]) == 9   # with the White glove review (PRO-909)


BODY = "# Edge AI white paper v3\n\nThe opening.\n\n## 1. Approach\n\n" + "\n\n".join(["The approach is sound. " * 10] * 20)


class Fixing(Model):
    """A Final checks model: the formatting pass keeps the draft as it is, and the re-check gives its report and a
    corrected version made from the final version as it stands, changed by `fix` (no corrected version without one)."""

    def __init__(self, fix: Callable[[str], str] | None) -> None:
        super().__init__()
        self.fix, self.final, self.seen = fix, Path(), ""

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        reply = super().__call__(prompt, label, max_tokens)
        if label == "formatting document":
            return prompt.user.split("DOCUMENT TO FORMAT:\n", 1)[-1]
        if label == "final compliance re-check":
            self.seen = self.final.read_text(encoding="utf-8")
            if self.fix is not None:
                return f"{reply}\n---CORRECTED DRAFT---\n{self.fix(self.seen)}"
        return reply


def _final_with(tmp_path: Path, model: Fixing, outline: dict[str, Any] | None = None) -> tuple[steps.StepContext, dict[str, Any]]:
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": BODY})
    model.final = ctx.work_dir / "draft_final.md"
    if outline:
        from tests.test_drafting_pages import outline_step   # here: that module imports this one

        outline_step(ctx.pursuit["id"], outline)
    result = write.final(ctx)
    return ctx, {"result": result, "check": next(c for c in result.content["checks"] if c["check"] == "Final compliance re-check")}


def test_final_checks_put_what_the_re_check_can_fix_into_the_final_version(ledger_db: str, tmp_path: Path) -> None:
    """On 4 Nov the re-check found 13 small misses on the final version (two keywords, three references the template
    names, glossary terms) and only reported them; what it can fix where it stands now goes in."""
    model = Fixing(lambda text: text + "\n\nThe approach is disruptive at the edge.")
    ctx, found = _final_with(tmp_path, model)
    assert (found["check"]["ok"], found["check"]["result"]) == (True, "1 fixed")
    assert found["check"]["detail"] == "1 fixed in the final version, 1 to check; the report is final_compliance.md"
    assert "The approach is disruptive at the edge." in (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8")
    assert "The approach is disruptive at the edge." in found["result"].content["document"]
    asked = model.prompt("final compliance re-check")
    assert "fix only what can be fixed where it stands" in asked.user and "Give only the report" not in asked.user
    assert "---CORRECTED DRAFT---" not in (ctx.work_dir / "final_compliance.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("fix, outline, why", [
    (None, None, "it gave no corrected version"),
    (lambda text: re.sub(r"\[PERSON WRITES[^\]]*\]", "", text), None,
     "its corrected version was not used: it dropped 1 PERSON WRITES placeholder"),
    (lambda text: text.replace("## 1. Approach", "1. Approach"), None, "its corrected version was not used: it dropped a heading"),
    (lambda text: text.replace("The approach is sound. " * 10, "", 19), None,   # a reply cut short, every placeholder kept
     "its corrected version was not used: it lost text"),
    (lambda text: text + " word" * 2_000, {"pages": 5, "sections": []},
     "its corrected version was not used: it would run over the page budget"),
], ids=["none given", "placeholder", "heading", "text lost", "page budget"])
def test_a_corrected_final_version_that_loses_anything_is_not_used(ledger_db: str, tmp_path: Path, fix: Callable[[str], str] | None,
                                                                    outline: dict[str, Any] | None, why: str) -> None:
    model = Fixing(fix)
    ctx, found = _final_with(tmp_path, model, outline)
    assert (found["check"]["ok"], found["check"]["result"]) == (False, "1 to fix")
    assert found["check"]["detail"] == f"1 to fix, 1 to check; {why}; the report is final_compliance.md"
    assert (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8") == model.seen   # the final version as it was


def test_the_checklist_check_names_open_items_without_an_owner_or_a_date() -> None:
    def item(done: bool, owner: str | None = "David Wood", due: str | None = "2026-11-30") -> dict:
        return {"done": 1 if done else 0, "owner": owner, "due_date": due}

    assert write.checklist_check([]) == {"check": "Checklist updated", "ok": None, "result": "not run", "detail": "no checklist yet"}
    assert write.checklist_check([item(True), item(False)])["detail"] == "1 of 2 done; every open item has an owner and a date"
    missing = write.checklist_check([item(True, None, None), item(False, None), item(False, due=None), item(False)])
    assert (missing["ok"], missing["detail"]) == (False, "1 of 4 done; 2 open items have no owner or no date")
