"""The Color Team Review (PRO-975, David, 10 Dec 2026: "a combined Color Team Review synopsis ... what each of the color teams
did, what they found, what they updated, etc, as well as their final analysis"). It is put together from what every attempt
saved, asks the model nothing, and is there from the first team's review on."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from drafting import review_report, worker
from drafting.steps import StepResult
from ledger import queries as lq
from tests.test_drafting_worker import (BLUE_CUTS, FENCE, REPLIES, Model, Reviewed, _blocked, _drain, _gaps, _pursuit,   # noqa: F401
                                        local)
from tests.test_drafting_write import EARLIER, _context

BLUE = {"blue_team": {"verdict": "cuts", "rules": "The buyer's three factors", "themes": [{"theme": "Fielded"}, {"theme": "Phase III"}],
                      "checks": [{"name": "Themes score", "pass": False, "evidence": "2 of 3"}],
                      "cut": [{"theme": "Weeks, not years", "why": "No factor scores speed"}]}}
PINK = [{"pink_team": {"verdict": "gaps", "gaps": [{"requirement": f"Requirement {i}", "section": "2.1", "why": "No home"} for i in range(1, 4)]}},
        {"pink_team": {"verdict": "gaps", "gaps": [{"requirement": "Status", "section": "1.1", "why": "Nobody said", "person": "Confirm the status"}]}}]


def _reviews(deficiencies: list[str], waiting: list[dict[str, str]], gold: str, blockers: list[str], **more: Any) -> dict[str, Any]:
    return {"passes": [
        {"pass": 1, "code": "evaluator_1", "reviewer": "External evaluator", "status": "done", "rules": "The call's factors", "changes": 2,
         "ratings": [{"criterion": "Technical merit", "rating": "Marginal", "deficiencies": deficiencies, "waiting": waiting},
                     {"criterion": "Cost | price", "rating": "Good", "deficiencies": []}]},
        {"pass": 2, "code": "evaluator_2", "reviewer": "Second independent evaluator", "status": "failed"},
        {"pass": 3, "code": "leadership", "reviewer": "Velocity leadership", "status": "done", "ratings": []}],
        "gold_team": {"recommendation": gold, "reasons": [], "blockers": blockers}, **more}


def _step(pursuit_id: int, step: str, attempt: int, content: dict[str, Any], decision: str, who: str, note: str = "") -> int:
    """An attempt at a step, saved and decided, made directly in the ledger."""
    from ledger.db import q, tx

    state = {"approved": "approved", "changes_asked": "changes_asked"}[decision]
    at = f"2026-12-0{attempt}T15:00:00Z"
    with tx() as conn:
        cur = q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, content, decision, decided_by, decision_note, "
                      "finished_at, queued_at, updated_at) VALUES (?, ?, ?, ?, 'David Wood', ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (pursuit_id, step, attempt, state, json.dumps(content), decision, who, note or None, at, at, at))
        return int(cur.fetchone()[0])


@pytest.fixture
def drafted(ledger_db: str, tmp_path: Path) -> tuple[Any, int]:
    """A draft past Reviews: the Outline went back once, Reviews twice, and people have tasks."""
    ctx = _context(tmp_path, None, "final", {**EARLIER, "blue_team_review.md": "# Blue team review\n\n**1 theme cut**\n\n## Themes\n\nMany.\n\n"
                   "## Factors no surviving theme scores yet\n\nFactor 3 has nothing to record yet, so the pitch has to carry it alone. " + "x" * 60,
                   "gold_team_review.md": "**Fix first**\n\nThe draft is not ready today, and every deficiency has a fix that fits before the deadline.\n\n"
                                          "## Rules\n\nNot quoted."})
    pid = ctx.pursuit["id"]
    _step(pid, "alignment", 1, BLUE, "approved", "David Wood")
    _step(pid, "outline", 1, PINK[0], "changes_asked", "worker (Auto)", "Fix the 3 gaps the Pink team found (round 1 of 3).")
    _step(pid, "outline", 2, PINK[1], "approved", "worker (Auto)", "nothing left for the text to fix after 1 round; 1 waits for a person, on the submission checklist")
    first = _step(pid, "reviews", 1, _reviews(["No schedule (page 2)", "No test data (page 1)"], [], "fix_first", ["No price"]), "changes_asked",
                  "worker (Auto)", "Fix the 3 problems the reviews found (round 1 of 3).")
    ids = lq.add_step_changes(first, "evaluator_1", [{"section": "2. Plan", "before": "a", "after": "b", "reason": "Names the milestones."},
                                                     {"section": None, "before": "c", "after": "d", "reason": "Shorter"}])
    lq.decide_change(ids[0], "David Wood", "accepted")
    lq.decide_change(ids[1], "David Wood", "rejected")
    _step(pid, "reviews", 2, _reviews(["No test data (page 1)"], [{"finding": "No test data (page 1)", "person": "Run the benchmark"}], "fix_first", [],
                                      round=1, draft="draft_v2.1.md", unsupported=["The team has run the test"],
                                      fixes=[{"finding": "Technical merit: No schedule (page 2)", "fixed": True, "how": "Added Table 2"},
                                             {"finding": "No price", "fixed": False, "how": "Give the price"}]),
          "approved", "worker (Auto)", "round 1 left no fewer, 1 still open: No fact behind this claim: The team has run the test")
    lq.save_checklist(pid, [{"part": "inputs", "text": "Run the benchmark | log it", "owner": "Shaun Jones", "due_date": "2026-12-18"},
                            {"part": "inputs", "text": "Done already", "owner": "David Wood", "done": True}], "reviews")
    lq.save_checklist(pid, [{"part": "documents", "text": "White paper PDF"}], "requirements")
    return ctx, pid


def _build(ctx: Any, pid: int) -> tuple[str, int]:
    return review_report.build("Edge AI for C2", lq.pursuit_steps(pid), lq.checklist(pid), ctx.work_dir, "2026-12-03T15:00:00Z", "Lead with Echo C2")


def test_the_report_opens_with_where_the_proposal_stands(drafted: tuple[Any, int]) -> None:
    text, done = _build(*drafted)
    assert done == 4 and "4 of 5 teams have reviewed this draft." in text
    assert "**The Gold team recommends: fix first.** Still open: 1 claim with no fact behind it, 1 task for a person." in text
    for row in ("| Team | What it read | Looks | Found at first | Found at last | Verdict |",
                "| Blue team | the win themes | 1 | 1 | 1 | 1 win theme cut, 2 kept |", "| Pink team | the plan | 2 | 3 | 1 | 1 gap |",
                "| Red team | the full draft | 2 | 2 | 1 | 1 deficiency |", "| Gold team | whether to submit | 2 | 1 | 0 | Fix first |",
                "| White glove | what the evaluator will receive | none yet |  |  | Has not reviewed it yet |"):
        assert row in text, row


def test_it_lists_what_is_still_open_once_with_who_and_by_when(drafted: tuple[Any, int]) -> None:
    text, _ = _build(*drafted)
    still = text.split("## What is still open", 1)[1].split("\n## ", 1)[0]
    assert "### Claims with no fact behind them\n\n- The team has run the test" in still
    assert "| Run the benchmark / log it | Shaun Jones | 2026-12-18 |" in still
    assert "Done already" not in still and "White paper PDF" not in still      # done, or the call's own list
    assert "No test data" not in still                                        # it waits for a person: the task says so


def test_each_team_says_what_it_found_at_each_look_what_changed_and_its_own_analysis(drafted: tuple[Any, int]) -> None:
    text, _ = _build(*drafted)
    parts = {name: text.split(f"## {name}", 1)[1].split("\n## ", 1)[0] for name in ("Blue team", "Pink team", "Red team", "Gold team", "White glove")}
    blue = parts["Blue team"]
    for expected in ("**Checked against.** The buyer's three factors", "- Pass: Themes score, 2 of 3 before the cuts; what it kept passes. 2 of 3", "- Weeks, not years: No factor scores speed",
                     "Then the draft went on when David Wood approved it.", "The direction that went forward: Lead with Echo C2",
                     "### Its final analysis, in its own words", "**Factors no surviving theme scores yet**", "*From blue_team_review.docx, which has the whole review.*"):
        assert expected in blue, expected
    assert "Many." not in blue
    pink = parts["Pink team"]
    assert "### Look 1 of 2, " in pink and "**3 gaps.**" in pink and "Then it went back to the Writer: Fix the 3 gaps the Pink team found (round 1 of 3)." in pink
    assert "### Look 2 of 2, " in pink and "- Status (1.1): Nobody said. Needs a person: Confirm the status" in pink
    assert "Then the draft went on by itself (Auto), nothing left for the text to fix after 1 round" in pink and "in its own words" not in pink
    red = parts["Red team"]
    for expected in ("| Technical merit | Marginal | 2 |", "| Cost / price | Good | none |", "- Technical merit: No schedule (page 2)",
                     "The reviewers proposed 2 changes of text: 1 accepted, 1 turned down. Then it went back to the Writer",
                     "Before this look, round 1 of fixes made Draft v2.1: 1 of 2 findings fixed in the text.",
                     "- Fixed: Technical merit: No schedule (page 2). Added Table 2", "Needs a person: Run the benchmark",
                     "Then the draft went on by itself (Auto), round 1 left no fewer, 1 still open."):
        assert expected in red, expected
    assert "The draft is not ready today" in parts["Gold team"] and "Not quoted." not in parts["Gold team"]
    assert "It has not reviewed this draft yet." in parts["White glove"]
    changes = text.split("## The changes the reviewers proposed", 1)[1]
    assert "### Put in the draft, 1\n\n- 2. Plan: Names the milestones. (External evaluator)" in changes
    assert "### Turned down, 1\n\n- The draft: Shorter. (External evaluator)" in changes


def test_the_first_look_alone_needs_no_first_and_last(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, None, "outline", EARLIER)
    _step(ctx.pursuit["id"], "alignment", 1, {"blue_team": {"verdict": "pass", "themes": [{"theme": "a"}], "cut": []}}, "approved", "David Wood")
    text, done = _build(ctx, ctx.pursuit["id"])
    assert done == 1 and "| Team | What it read | Found | Verdict |" in text and "| Blue team | the win themes | 0 | Passed, 1 win theme kept |" in text
    assert "The Gold team has made no recommendation yet. Nothing is listed as still open." in text
    assert "## The changes the reviewers proposed" not in text


def test_a_final_version_checked_before_the_claims_were_saved_gives_them_from_its_notes(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, None, "submit", {**EARLIER, "facts_used_final.md": "# Facts used\n\n## Claims with no fact behind them\nEach should rest.\n- The test ran\n"})
    _step(ctx.pursuit["id"], "final", 1, {"white_glove": {"verdict": "fixes", "findings": [{"item": "No legend", "fix": "Add it", "person": "Get it"}]},
                                          "placeholders": [{"kind": "NEEDS FACT"}, {"kind": "NEEDS FACT"}, {"kind": "PERSON WRITES"}]}, "approved", "David Wood")
    text, _ = _build(ctx, ctx.pursuit["id"])
    assert "- The test ran" in text and "The final version has 3 placeholders to fill: 2 NEEDS FACT, 1 PERSON WRITES." in text
    assert "- No legend: Add it. Needs a person: Get it" in text and "1 to fix before submitting" in text


# ------------------------------------------------------------------------------ through the worker

def test_every_color_team_step_brings_the_report_up_to_date(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:   # noqa: F811
    pursuit_id = _pursuit(mode="auto")
    _drain(Reviewed({"blue team review": [BLUE_CUTS], "pink team review": [_gaps(2)], "gold team review": [_blocked("No price")]}))
    reports = [(s["step"], s["attempt"], lq.step_content(s).get("color_team_review", {}).get("done")) for s in lq.pursuit_steps(pursuit_id)]
    assert [r for r in reports if r[2] is not None] == [
        ("alignment", 1, 1), ("alignment", 2, 1), ("outline", 1, 2), ("outline", 2, 2), ("reviews", 1, 4), ("reviews", 2, 4), ("final", 1, 5)]
    final = lq.latest_steps(pursuit_id)["final"]
    text = lq.step_content(final)["color_team_review"]["text"]
    assert "5 of 5 teams have reviewed this draft." in text and "| Red team | the full draft | 2 |" in text
    assert json.loads(final["files"])[-1]["name"] == "Color Team Review"
    folder = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    assert (folder / "color_team_review.md").read_text(encoding="utf-8").strip() == text.strip() and (folder / "color_team_review.docx").exists()


def test_a_report_that_cannot_be_made_leaves_its_step_standing(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:   # noqa: F811
    monkeypatch.setattr(review_report, "build", lambda *a, **k: 1 / 0)
    pursuit_id = _pursuit(mode="auto")
    _drain(Model())
    assert lq.latest_steps(pursuit_id)["submit"]["state"] == "ready"
    assert "color_team_review" not in lq.step_content(lq.latest_steps(pursuit_id)["final"])
