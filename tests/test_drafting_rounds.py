"""Color team rounds (PRO-973, David, 10 Dec 2026: "Up to 3 rounds"). The Red and the Gold team's findings went nowhere
unless a reviewer had also proposed a change of text: on the first draft run by hand, 47 changes were accepted and 9
deficiencies and 4 blockers stayed open. Now Reviews, when it comes back, fixes the draft it read and has it scored again,
and what only a person can do becomes a checklist task. The model is a stand-in throughout."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from drafting import inputs, steps, write
from drafting.prompts import CORRECTED_DRAFT_SEPARATOR, Prompt
from ledger import queries as lq
from tests.test_drafting_limit import Answers, part
from tests.test_drafting_pages import outline_step
from tests.test_drafting_write import EARLIER, FENCE, Model, _context

FIXING = "fixing what the reviews found"
NOTE = "Fix the 3 problems the reviews found (round 1 of 3)."
V2 = ("# Edge AI white paper\n\n[PERSON WRITES: the opening]\n\n" + part("1. Approach", 120, "method") + " Claim 1. Claim 2. Claim 3."
      "\n\n" + part("2. Team", 80, "people") + " Velocity has 40 staff.\n")
FIXED = V2.replace("Velocity has 40 staff.", "[NEEDS FACT: the number of staff]").replace("## 2. Team", "The schedule is in Table 1.\n\n## 2. Team")
LOOK = {"draft": "draft_v2.md",
        "passes": [
            {"pass": 1, "code": "evaluator_1", "reviewer": "External evaluator", "status": "done", "ratings": [
                {"criterion": "Technical merit", "rating": "Marginal",
                 "deficiencies": ["No schedule (page 2)", "No test data (page 1)"],
                 "waiting": [{"finding": "No test data (page 1)", "person": "Run the benchmark and log it"}]}]},
            {"pass": 2, "code": "evaluator_2", "reviewer": "Second independent evaluator", "status": "failed"},
            {"pass": 3, "code": "leadership", "reviewer": "Velocity leadership", "status": "done", "ratings": []}],
        "gold_team": {"recommendation": "fix_first", "reasons": [], "blockers": ["No cost summary"]},
        "unsupported": ["Velocity has 40 staff"]}
CHANGES = [("accepted", "Claim 1.", "Claim 1, with evidence.", None), ("edited", "Claim 2.", "x", "Claim 2, as edited."),
           ("rejected", "Claim 3.", "Claim 3, rejected.", None)]


def fixed(draft: str, *outcomes: tuple[int, bool, str]) -> str:
    """The fixing pass's answer: what it did with each finding, then the whole draft."""
    found = [{"number": n, "fixed": ok, "how": how} for n, ok, how in
             outcomes or ((1, True, "Added the schedule"), (2, False, "Give the cost summary"), (3, True, "Made it a placeholder"))]
    return f"{FENCE}json\n{json.dumps({'findings': found})}\n{FENCE}\n{CORRECTED_DRAFT_SEPARATOR}\n{draft}"


def came_back(tmp_path: Path, model: Model, files: dict[str, str] | None = None, look: dict[str, Any] | None = None,
              note: str = NOTE, changes: list[tuple[str, str, str, str | None]] | None = None) -> steps.StepContext:
    """Reviews, sent back: its last attempt with what it found and the changes decided, and a new attempt with the note."""
    from ledger.db import now_iso, one, q, tx

    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v1.md": V2, "draft_v2.md": V2, **(files or {})})
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, decision, requested_by, content, queued_at, updated_at) "
                      "VALUES (?, 'reviews', 1, 'changes_asked', 'changes_asked', 'worker (Auto)', ?, ?, ?) RETURNING id",
                (ctx.pursuit["id"], json.dumps(look or LOOK), now, now))
        last = int(cur.fetchone()[0])
        ctx.previous = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (last,)))
    for decision, before, after, edited in CHANGES if changes is None else changes:
        [made] = lq.add_step_changes(last, "evaluator_1", [{"section": "1. Approach", "before": before, "after": after, "reason": "r"}])
        lq.decide_change(made, "David Wood", decision, edited_text=edited)
    ctx.step = {**ctx.step, "request_note": note}
    return ctx


def keep(ctx: steps.StepContext, step: str, content: dict[str, Any], attempt: int = 1) -> None:
    """A step's work saved and approved, for the steps after it to read."""
    from ledger.db import now_iso, q, tx

    now = now_iso()
    with tx() as conn:
        q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, content, queued_at, updated_at) "
                "VALUES (?, ?, ?, 'approved', 'David Wood', ?, ?, ?)", (ctx.pursuit["id"], step, attempt, json.dumps(content), now, now))


def on(ctx: steps.StepContext, step: str) -> steps.StepContext:
    """The same draft at its next step, run for the first time: no note, and no attempt before it."""
    return replace(ctx, step={**ctx.step, "step": step, "request_note": None}, previous=None)


def text_of(ctx: steps.StepContext, name: str) -> str:
    return (ctx.work_dir / name).read_text(encoding="utf-8")


# ------------------------------------------------------------------------------ what counts toward a round

def test_the_newest_draft_counts_the_rounds(tmp_path: Path) -> None:
    for name in ("draft_v1.md", "draft_v2.md", "draft_v2.1.md", "draft_v2.2.md", "draft_v2.10.md", "draft_v2_notes.md"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    assert steps.latest_draft(tmp_path).name == "draft_v2.10.md"
    (tmp_path / "draft_v3.md").write_text("x", encoding="utf-8")
    assert steps.latest_draft(tmp_path).name == "draft_v3.md"
    (tmp_path / "draft_final.md").write_text("x", encoding="utf-8")
    assert steps.latest_draft(tmp_path).name == "draft_final.md"
    assert steps.latest_draft(tmp_path / "nowhere") is None


def test_findings_split_into_what_the_text_can_fix_and_what_waits_for_a_person() -> None:
    blue = {"blue_team": {"cut": [{"theme": "Weeks, not years", "why": "No factor scores speed"}]}}
    assert steps.gate_findings("alignment", blue) == ("Blue team", ["Weeks, not years: No factor scores speed"], [])
    pink = {"pink_team": {"gaps": [
        {"requirement": "Four elements", "section": "2.4", "why": "Nobody named them"},
        {"requirement": "Marketplace status", "section": "1.1", "why": "Nobody said", "person": "Confirm the status"}]}}
    assert steps.gate_findings("outline", pink) == (
        "Pink team", ["Four elements (2.4): Nobody named them"],
        ["Marketplace status (1.1): Nobody said. Needs a person: Confirm the status"])
    assert steps.gate_findings("reviews", LOOK) == (
        "Red and Gold teams",
        ["Technical merit: No schedule (page 2)", "No cost summary", "No fact behind this claim: Velocity has 40 staff"],
        ["Technical merit: No test data (page 1). Needs a person: Run the benchmark and log it"])
    glove = {"white_glove": {"findings": [{"item": "No cover marking", "fix": "Add it"}]}}
    assert steps.gate_findings("final", glove) == ("White glove", [], ["No cover marking: Add it"])   # whoever submits fixes it
    assert steps.gate_findings("draft", {}) == ("", [], [])


def test_reviews_saved_before_the_rounds_still_read() -> None:
    """Nothing says which findings wait for a person, so they all count for the text."""
    old = {"passes": [{"code": "evaluator_1", "status": "done", "ratings": [{"criterion": "Cost", "rating": "Good", "deficiencies": ["No price"]}]}],
           "gold_team": {"recommendation": "fix_first", "blockers": ["No price"]}}
    assert steps.gate_findings("reviews", old)[1:] == (["Cost: No price", "No price"], [])
    assert steps.gate_findings("reviews", {"gold_team": None, "passes": None}) == ("Red and Gold teams", [], [])


# ------------------------------------------------------------------------------ the first look

def rated(*deficiencies: Any, changes: list[dict[str, str]] | None = None) -> str:
    data = {"key_points": ["Scored"], "ratings": [{"criterion": "Technical merit", "rating": "Good", "deficiencies": list(deficiencies)}],
            "changes": changes or []}
    return f"# Review\n\nThe evaluation.\n\n{FENCE}json\n{json.dumps(data)}\n{FENCE}"


def weighed(recommendation: str = "fix_first", **data: Any) -> str:
    return f"# Gold team review\n\nWeighed.\n\n{FENCE}json\n{json.dumps({'recommendation': recommendation, 'reasons': [], 'blockers': [], **data})}\n{FENCE}"


FIRST = "review 1 of 3: External evaluator"


def test_each_team_says_which_findings_only_a_person_can_close(ledger_db: str, tmp_path: Path) -> None:
    model = Answers(**{
        FIRST: rated({"finding": "No schedule (page 2)", "person": None}, {"finding": "No test data (page 1)", "person": "Run the benchmark"}, "None"),
        "gold team review": weighed(blockers=["Page limit", {"blocker": "No status", "person": "Register by 11 Dec"}])})
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": V2})
    result = write.reviews(ctx)
    rating = result.content["passes"][0]["ratings"][0]
    assert rating["deficiencies"] == ["No schedule (page 2)", "No test data (page 1)"]        # strings, as the page reads them
    assert rating["waiting"] == [{"finding": "No test data (page 1)", "person": "Run the benchmark"}]
    gold = result.content["gold_team"]
    assert gold["blockers"] == ["Page limit", "No status"] and gold["waiting"] == [{"finding": "No status", "person": "Register by 11 Dec"}]
    assert "- Red team: 2 deficiencies, 1 of them for a person, disqualifying until fixed" in result.summary.splitlines()
    assert steps.gate_findings("reviews", result.content)[1] == ["Technical merit: No schedule (page 2)", "Page limit"]
    for label in (FIRST, "gold team review"):
        assert '"person"' in model.prompt(label).system, label


def test_the_pink_team_puts_what_waits_for_a_person_on_the_checklist(ledger_db: str, tmp_path: Path) -> None:
    gaps = [{"requirement": "Four elements", "section": "2.4", "why": "Nobody named them", "person": None},
            {"requirement": "Marketplace status", "section": "1.1", "why": "Nobody said", "person": "Confirm the status on the marketplace"}]
    model = Answers(**{"pink team review": f"# Pink team review\n\nTwo gaps.\n\n{FENCE}json\n{json.dumps({'verdict': 'gaps', 'gaps': gaps})}\n{FENCE}"})
    ctx = _context(tmp_path, model, "outline", EARLIER, target_dates={"submit_by": "2026-11-30"})
    result = write.outline(ctx)
    assert result.content["pink_team"]["gaps"] == [
        {"requirement": "Four elements", "section": "2.4", "why": "Nobody named them"},
        {"requirement": "Marketplace status", "section": "1.1", "why": "Nobody said", "person": "Confirm the status on the marketplace"}]
    assert "- Pink team: 2 gaps, 1 of them for a person, each with the section that should answer it" in result.summary.splitlines()
    [task] = lq.checklist(ctx.pursuit["id"])
    assert (task["text"], task["source"], task["origin"], task["part"], task["owner"], task["due_date"]) == (
        "Confirm the status on the marketplace", "Pink team", "outline", "inputs", "David Wood", "2026-11-30")
    assert '"person"' in model.prompt("pink team review").system


def test_the_gold_team_lists_once_what_only_a_person_can_do(ledger_db: str, tmp_path: Path) -> None:
    tasks = [{"task": "Run the benchmark and log it", "who": "Shaun Jones", "by": "2026-11-29"},
             {"task": "Register on the marketplace", "who": "owner", "by": None}, {"task": " ", "who": "", "by": ""}]
    model = Answers(**{"gold team review": weighed(tasks=tasks)})
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": V2}, target_dates={"submit_by": "2026-11-30"})
    pursuit_id = ctx.pursuit["id"]
    lq.save_checklist(pursuit_id, [{"part": "documents", "text": "White paper PDF"}], "requirements")
    result = write.reviews(ctx)
    mine = [i for i in lq.checklist(pursuit_id) if i["origin"] == "reviews"]
    assert [(i["text"], i["owner"], i["due_date"], i["source"], i["part"]) for i in mine] == [
        ("Run the benchmark and log it", "Shaun Jones", "2026-11-29", "Gold team", "inputs"),
        ("Register on the marketplace", "David Wood", "2026-11-30", "Gold team", "inputs")]
    assert "- 2 tasks for a person, on the submission checklist" in result.summary.splitlines()
    assert "- [ ] White paper PDF" in model.prompt("gold team review").user
    # A second look lists them again: the open ones are replaced, a ticked one stays and the Gold team sees it is done
    from ledger.db import q, tx
    with tx() as conn:
        q(conn, "UPDATE checklist_items SET done = 1 WHERE id = ?", (mine[1]["id"],))
    model.replies["gold team review"] = weighed(tasks=tasks[:1])
    write.reviews(ctx)
    again = model.asked[-1][1].user
    assert "- [x] Register on the marketplace" in again and "- [ ] Run the benchmark" not in again
    assert sorted(i["text"] for i in lq.checklist(pursuit_id) if i["origin"] == "reviews") == [
        "Register on the marketplace", "Run the benchmark and log it"]


def test_without_a_gold_team_the_evaluators_findings_for_a_person_become_the_tasks(ledger_db: str, tmp_path: Path) -> None:
    person = {"finding": "No test data (page 1)", "person": "Run the benchmark"}
    model = Answers(**{FIRST: rated(person), "review 2 of 3: Second independent evaluator": rated(person)})
    model.fail = {"gold team review"}
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": V2})
    write.reviews(ctx)
    assert [(i["text"], i["source"]) for i in lq.checklist(ctx.pursuit["id"])] == [("Run the benchmark", "Red team")]


def test_a_reviewer_may_not_state_as_done_what_no_source_says_was_done(ledger_db: str, tmp_path: Path) -> None:
    """One of the 47 changes accepted on 10 Dec put back a benchmark nobody has run."""
    model = Model()
    write.reviews(_context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": V2}))
    for label in (FIRST, "review 3 of 3: Velocity leadership"):
        assert "Never suggest text that says something was run, tested, signed, approved or delivered" in model.prompt(label).system, label


def test_the_claims_with_no_fact_are_kept_for_the_next_step(ledger_db: str, tmp_path: Path) -> None:
    """The facts check listed them after each draft, and nothing acted on them."""
    model = Model()
    ctx = _context(tmp_path, model, "compliance", {**EARLIER, "outline.md": "# Outline", "draft_v1.md": V2})
    checked = write.compliance(ctx)
    assert checked.content["unsupported"] == ["Velocity has 40 staff"]
    assert write.draft(ctx).content["unsupported"] == ["Velocity has 40 staff"]
    keep(ctx, "compliance", checked.content)
    looked = write.reviews(ctx)
    assert (looked.content["draft"], looked.content["unsupported"]) == ("draft_v2.md", ["Velocity has 40 staff"])
    assert "CLAIMS WITH NO FACT BEHIND THEM\n- Velocity has 40 staff" in model.prompt("gold team review").user
    assert write.final(ctx).content["unsupported"] == ["Velocity has 40 staff"]


# ------------------------------------------------------------------------------ a round

def test_a_round_fixes_the_draft_and_has_it_scored_again(ledger_db: str, tmp_path: Path) -> None:
    model = Answers(**{FIXING: fixed(FIXED), "gold team review": weighed("submit")})
    ctx = came_back(tmp_path, model)
    result = write.reviews(ctx)
    assert model.labels() == [FIXING, "facts used: Draft v2.1", "review 1 of 2: External evaluator",
                              "review 2 of 2: Second independent evaluator", "gold team review"]   # leadership decided already
    system, user = model.prompt(FIXING)
    assert "{company_name}" not in system and steps.count_dashes(system + user) == 0
    assert "Claim 1, with evidence. Claim 2, as edited. Claim 3." in user                          # the decided changes are in
    for expected in ("1. Technical merit: No schedule (page 2)", "2. No cost summary", "3. No fact behind this claim: Velocity has 40 staff",
                     "4. Technical merit: No test data (page 1). Needs a person: Run the benchmark and log it",
                     "change 'Claim 3.' to 'Claim 3, rejected.'"):
        assert expected in user, expected
    assert "YOUR LAST VERSION" not in user and "four forms" in user
    draft = text_of(ctx, "draft_v2.1.md")
    assert "The schedule is in Table 1." in draft and "[NEEDS FACT: the number of staff]" in draft
    assert text_of(ctx, "draft_v2.md") == V2                                                       # the draft it read stays
    report = text_of(ctx, "fixes_v2.1.md")
    assert "## Fixed in the text\n\n- Technical merit: No schedule (page 2). Added the schedule" in report
    assert "## Left for a person\n\n- No cost summary. Give the cost summary\n- Technical merit: No test data (page 1). Run the benchmark" in report
    look = model.prompt("review 1 of 2: External evaluator")
    assert "THIS IS A SECOND LOOK" in look.system and "The schedule is in Table 1." in look.user
    assert "- Technical merit: No schedule (page 2). The Writer says it is fixed: Added the schedule" in look.user
    assert "- No cost summary. The Writer left it for a person: Give the cost summary" in look.user
    assert "YOUR LAST VERSION" not in look.user and "Claim 3, rejected." in look.user               # nor what the owner turned down
    assert (result.content["draft"], result.content["round"], result.content["unsupported"]) == ("draft_v2.1.md", 1, ["Velocity has 40 staff"])
    assert result.content["fixes"][1] == {"finding": "No cost summary", "fixed": False, "how": "Give the cost summary"}
    assert result.content["fixes"][3] == {"finding": "Technical merit: No test data (page 1)", "fixed": False, "how": "Run the benchmark and log it"}
    assert result.summary.splitlines()[0] == "- Round 1: 2 of 4 findings fixed in Draft v2.1, 2 left for a person"
    assert [f["name"] for f in result.files][:3] == ["Draft v2.1", "What round 1 fixed", "Facts used, Draft v2.1"]
    said = [e["text"] for e in lq.pursuit_events(ctx.pursuit["id"]) if e["kind"] == "step_saved"]
    assert said[-1] == "Draft v2.1 saved: 2 of 4 findings fixed, 2 left for a person"


def test_every_call_of_a_round_reads_what_people_added(ledger_db: str, tmp_path: Path) -> None:
    """What people add after the first look, such as a fact a finding waited for, is what a round has to fix it with."""
    model = Answers(**{FIXING: fixed(FIXED)})
    ctx = came_back(tmp_path, model)
    model.replies[FIXING] = fixed(FIXED, (4, True, "Put the measured rate in Table 1"))          # what the finding waited for
    lq.add_event(ctx.pursuit["id"], "Shaun Jones", "material", "The benchmark ran on 18 Dec: 9 percent word error rate")
    ctx.record = inputs.gather(ctx.pursuit["id"])
    result = write.reviews(ctx)
    assert result.content["fixes"][3] == {"finding": "Technical merit: No test data (page 1)", "fixed": True, "how": "Put the measured rate in Table 1"}
    assert "Fix it only if a source in the message now holds it" in model.prompt(FIXING).system
    for label in (FIXING, "review 1 of 2: External evaluator", "review 2 of 2: Second independent evaluator", "gold team review"):
        assert "Shaun Jones: The benchmark ran on 18 Dec" in model.prompt(label).user, label


def test_the_next_round_works_from_the_draft_the_last_review_read(ledger_db: str, tmp_path: Path) -> None:
    """A retry too: its draft was saved, then the step was cut off, and the changes must not go in twice."""
    model = Answers(**{FIXING: lambda p: fixed(p.user.split("THE DRAFT TO FIX\n", 1)[1].split("\n\nITS LENGTH", 1)[0].split("\n\nTHE FINDINGS", 1)[0])})
    ctx = came_back(tmp_path, model, {"draft_v2.1.md": V2.replace("method", "first", 1), "draft_v2.2.md": "# Left by a step cut off"},
                    look={**LOOK, "draft": "draft_v2.1.md"})
    result = write.reviews(ctx)
    assert result.content["draft"] == "draft_v2.2.md" and result.content["round"] == 2
    assert "first method" in text_of(ctx, "draft_v2.2.md") and "Claim 1, with evidence." in text_of(ctx, "draft_v2.2.md")


@pytest.mark.parametrize(("reply", "why"), [
    (lambda draft: fixed(draft[:300]), "it lost text"),
    (lambda draft: fixed(draft.replace("[PERSON WRITES: the opening]", "A written opening.")), "it dropped a place held for a person to write"),
    (lambda draft: f'{FENCE}json\n{{"findings": []}}\n{FENCE}', "it gave no draft"),
], ids=["cut short", "wrote the opening", "no draft"])
def test_a_fixing_pass_that_spoils_the_draft_is_not_used(ledger_db: str, tmp_path: Path, reply: Callable[[str], str], why: str) -> None:
    ctx = came_back(tmp_path, Answers(**{FIXING: reply(FIXED)}))
    result = write.reviews(ctx)
    draft = text_of(ctx, "draft_v2.1.md")
    assert "Claim 1, with evidence." in draft and "The schedule is in Table 1." not in draft       # the decided changes alone
    assert f"- Round 1: the fixes were not used, since {why}; Draft v2.1 has the decided changes" in result.summary.splitlines()
    assert not any(f["fixed"] for f in result.content["fixes"])


def test_a_fixing_pass_that_fails_leaves_the_draft_with_the_decided_changes(ledger_db: str, tmp_path: Path) -> None:
    ctx = came_back(tmp_path, Model(fail={FIXING}))
    result = write.reviews(ctx)
    assert "Claim 2, as edited." in text_of(ctx, "draft_v2.1.md")
    assert "- Round 1: the fixes were not used, since it did not run (" in result.summary
    assert [p["status"] for p in result.content["passes"]] == ["done", "done"]                     # scored again all the same


def test_a_section_the_fixing_pass_leaves_out_goes_back(ledger_db: str, tmp_path: Path) -> None:
    ctx = came_back(tmp_path, Answers(**{FIXING: fixed(FIXED.split("## 2. Team", 1)[0])}))
    result = write.reviews(ctx)
    assert "## 2. Team" in text_of(ctx, "draft_v2.1.md")
    assert "- Put back as it was, since the fixes left it out: 2. Team" in result.summary.splitlines()


def test_a_section_the_owner_asks_to_take_out_stays_out(ledger_db: str, tmp_path: Path) -> None:
    """In Manual and Semi-Auto the owner's note goes to the Writer and the evaluators, and Final checks keeps to it."""
    note = "Take out 2. Team, the partner writes it"
    model = Answers(**{FIXING: fixed(FIXED.split("## 2. Team", 1)[0]), "formatting document": lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1]})
    ctx = came_back(tmp_path, model, note=note, changes=[])
    keep(ctx, "reviews", write.reviews(ctx).content, attempt=2)
    assert "## 2. Team" not in text_of(ctx, "draft_v2.1.md")
    assert f"WHAT WAS ASKED FOR WHEN IT CAME BACK\n{note}" in model.prompt(FIXING).user
    assert note in model.prompt("review 1 of 2: External evaluator").user
    write.final(on(ctx, "final"))
    assert "## 2. Team" not in text_of(ctx, "draft_v3.md") and "The schedule is in Table 1." in text_of(ctx, "draft_v3.md")


def test_fixes_that_run_over_the_page_limit_are_cut_to_it(ledger_db: str, tmp_path: Path) -> None:
    long = FIXED.replace("The schedule is in Table 1.", "The schedule is in Table 1. " + "extra " * 400)
    model = Answers(**{FIXING: fixed(long), "tightening to the page budget": lambda p: p.user.split("THE DRAFT\n", 1)[1].replace("extra " * 400, "")})
    ctx = came_back(tmp_path, model)
    outline_step(ctx.pursuit["id"], {"pages": 1, "sections": []})
    result = write.reviews(ctx)
    assert "extra" not in text_of(ctx, "draft_v2.1.md") and "The schedule is in Table 1." in text_of(ctx, "draft_v2.1.md")
    assert "- Tightened from" in result.summary
    assert "PAGE BUDGET: the call allows 1 pages" in model.prompt(FIXING).user


def test_final_checks_take_the_last_rounds_draft_and_its_changes(ledger_db: str, tmp_path: Path) -> None:
    ctx = came_back(tmp_path, Answers(**{"formatting document": lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1]}),
                    {"draft_v2.1.md": FIXED.replace("Claim 1.", "Claim 1. The round's own words.")}, look={**LOOK, "draft": "draft_v2.1.md"})
    result = write.final(on(ctx, "final"))
    v3 = text_of(ctx, "draft_v3.md")
    assert "The round's own words." in v3 and "Claim 1, with evidence." in v3
    assert result.content["changes_applied"] == 2
