"""A draft sent back to a step it has passed (PRO-976): the steps go on from its newest text, with what people filled in
and added since, and no earlier draft is overwritten. The model is a stand-in throughout."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from drafting import steps, worker, write
from ledger import queries as lq
from tests.test_drafting_rounds import FIXED, FIXING, LOOK, V2, fixed, keep, text_of
from tests.test_drafting_limit import Answers, checked
from tests.test_drafting_worker import FENCE, REPLIES, Model, Reviewed, _blocked, _drain, _pursuit, _said, _steps, local   # noqa: F401
from tests.test_drafting_write import EARLIER, _context

FORMATTED = {"formatting document": lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1]}


def sent_back(tmp_path: Path, model: Any, step: str, files: dict[str, str], content: dict[str, Any], note: str = "Use the results") -> steps.StepContext:
    """A step the owner approved, then sent the draft back to: its approved attempt, and a new one with the note."""
    ctx = _context(tmp_path, model, step, {**EARLIER, "outline.md": "# Outline", **files})
    keep(ctx, step, content)
    ctx.previous = lq.latest_steps(ctx.pursuit["id"])[step]
    ctx.step = {**ctx.step, "request_note": note}
    assert ctx.sent_back
    return ctx


def test_an_ask_for_changes_is_not_a_send_back(ledger_db: str, tmp_path: Path) -> None:
    ctx = sent_back(tmp_path, Model(), "reviews", {"draft_v2.md": V2}, LOOK)
    ctx.previous = {**ctx.previous, "state": "changes_asked"}
    assert not ctx.sent_back
    ctx.previous, ctx.step = {**ctx.previous, "state": "approved"}, {**ctx.step, "request_note": None}
    assert not ctx.sent_back                                                       # a step that runs again after one sent back


def test_the_final_version_becomes_the_next_numbered_draft(ledger_db: str, tmp_path: Path) -> None:
    """With what people filled in it: the RUNBOOK has them edit the final version in the pursuit's folder."""
    ctx = sent_back(tmp_path, Model(), "reviews", {"draft_v1.md": V2, "draft_v2.md": V2, "draft_v3.md": V2,
                                                   "draft_final.md": V2.replace("Claim 3.", "Claim 3, filled in by hand.")}, LOOK)
    keep(ctx, "draft", {})
    keep(ctx, "compliance", {})
    keep(ctx, "final", {})                                                         # saved before its content named its draft
    entry = write.keep_final(ctx)
    assert (entry["name"], ctx.kept.name) == ("Draft v4, the final version before it went back", "draft_v4.md")
    assert "filled in by hand" in text_of(ctx, "draft_v4.md") and (ctx.work_dir / "draft_v4.docx").exists()
    assert not (ctx.work_dir / "draft_final.md").exists() and text_of(ctx, "draft_v3.md") == V2
    ctx.kept = None
    assert write.keep_final(ctx)["name"].startswith("Draft v4") and ctx.kept.name == "draft_v4.md"   # cut off, and run again


def test_a_retry_keeps_the_draft_the_cut_off_attempt_kept(ledger_db: str, tmp_path: Path) -> None:
    """16 Dec 2026 (PRO-1014): an attempt that kept the final version was cut off after its formatting pass wrote a new one,
    and the retry kept that unfinished one over the draft before it."""
    ctx = sent_back(tmp_path, Model(), "final", {"draft_v3.md": V2, "draft_final.md": V2.replace("Claim 3.", "Filled in by hand.")},
                    {"draft": "draft_v3.md"})
    write.keep_final(ctx)
    word_file = ctx.work_dir / "draft_v4.docx"
    word_file.write_bytes(b"the Word file as the first attempt left it")
    (ctx.work_dir / "draft_final.md").write_text("I can't return the full reformatted document.", encoding="utf-8")
    ctx.kept = None
    entry = write.keep_final(ctx)
    assert entry["name"].startswith("Draft v4") and ctx.kept.name == "draft_v4.md"
    assert "Filled in by hand." in text_of(ctx, "draft_v4.md") and word_file.read_bytes() == b"the Word file as the first attempt left it"
    assert not (ctx.work_dir / "draft_final.md").exists()


def test_reviews_sent_back_work_from_the_final_version_and_what_was_found_in_it(ledger_db: str, tmp_path: Path) -> None:
    model = Answers(**{FIXING: fixed(FIXED)})
    final = V2.replace("Claim 1.", "Claim 1, as decided.")
    ctx = sent_back(tmp_path, model, "reviews", {"draft_v1.md": V2, "draft_v2.md": V2, "draft_v3.md": V2, "draft_final.md": final},
                    {**LOOK, "draft": "draft_v2.md"})
    [change] = lq.add_step_changes(ctx.previous["id"], "evaluator_1", [{"section": "1", "before": "Claim 2.", "after": "Twice.", "reason": "r"}])
    lq.decide_change(change, "David Wood", "accepted")
    keep(ctx, "final", {"draft": "draft_v3.md", "unsupported": ["The test has been run"], "white_glove": {"verdict": "fixes", "findings": [
        {"item": "No heading for Part 1", "fix": "Add it"}, {"item": "No portal account", "fix": "Open one", "person": "Open the account"}]}})
    write.keep_final(ctx)
    result = write.reviews(ctx)
    user = model.prompt(FIXING).user
    assert "Claim 1, as decided." in user and "Twice." not in user                 # the decided changes are in it already
    for expected in ("No fact behind this claim: The test has been run", "White glove: No heading for Part 1: Add it",
                     "White glove: No portal account: Open one. Needs a person: Open the account", "1. Technical merit: No schedule (page 2)"):
        assert expected in user, expected
    assert "No fact behind this claim: Velocity has 40 staff" not in user          # the last facts check, not the one before
    assert "WHAT WAS ASKED FOR WHEN IT CAME BACK\nUse the results" in user
    assert (result.content["draft"], ctx.kept.name, result.content["round"]) == ("draft_v4.1.md", "draft_v4.md", 1)


def test_a_final_version_checked_before_the_claims_were_saved_gives_them_from_its_notes(ledger_db: str, tmp_path: Path) -> None:
    """The first draft run by hand: its Final checks saved the claims with no fact only in the Facts used notes."""
    model = Answers(**{FIXING: fixed(FIXED)})
    ctx = sent_back(tmp_path, model, "reviews", {"draft_final.md": V2}, {**LOOK, "unsupported": []})
    keep(ctx, "final", {"white_glove": None})
    found = ctx.record.facts
    (ctx.work_dir / "facts_used_final.md").write_text(
        found.notes([{"id": "F-02", "claims": ["the UEI"]}], ["The test has been run", "The partner has signed"], "final version", False, 2), encoding="utf-8")
    write.keep_final(ctx)
    write.reviews(ctx)
    user = model.prompt(FIXING).user
    assert "No fact behind this claim: The test has been run" in user and "No fact behind this claim: The partner has signed" in user
    assert "placeholders left in the draft" not in user


def test_final_checks_number_on_after_a_send_back(ledger_db: str, tmp_path: Path) -> None:
    """Draft v3 holds what was decided the first time; this time the changes go into Draft v5."""
    ctx = _context(tmp_path, Answers(**FORMATTED), "final", {**EARLIER, "outline.md": "# Outline", "draft_v2.md": V2, "draft_v3.md": "# Old v3",
                                                             "draft_v4.md": V2, "draft_v4.1.md": FIXED})
    keep(ctx, "final", {"draft": "draft_v3.md"})
    keep(ctx, "reviews", {**LOOK, "draft": "draft_v4.1.md", "kept": "draft_v4.md"}, attempt=2)
    result = write.final(ctx)
    assert "The schedule is in Table 1." in text_of(ctx, "draft_v5.md") and text_of(ctx, "draft_v3.md") == "# Old v3"
    assert result.content["draft"] == "draft_v5.md" and (ctx.work_dir / "draft_final.md").exists()


def test_final_checks_sent_back_run_on_the_final_version(ledger_db: str, tmp_path: Path) -> None:
    ctx = sent_back(tmp_path, Answers(**FORMATTED), "final", {"draft_v3.md": V2, "draft_final.md": V2.replace("Claim 3.", "Filled in by hand.")},
                    {"draft": "draft_v3.md"})
    write.keep_final(ctx)
    result = write.final(ctx)
    assert "Filled in by hand." in text_of(ctx, "draft_final.md") and result.content["draft"] == "draft_v4.md"


def test_the_compliance_check_sent_back_reads_the_newest_draft_not_the_first(ledger_db: str, tmp_path: Path) -> None:
    newest = V2.replace("Claim 3.", "Claim 3, fixed since.")
    model = Answers(**{"compliance check": checked(newest)})
    ctx = sent_back(tmp_path, model, "compliance", {"draft_v1.md": V2, "draft_v2.md": V2, "draft_final.md": newest}, {})
    keep(ctx, "draft", {})
    write.keep_final(ctx)
    result = write.compliance(ctx)
    assert "Claim 3, fixed since." in model.prompt("compliance check").user.split("DRAFT TO CHECK:", 1)[1]
    assert (result.content["read"], result.content["draft"]) == ("draft_v3.md", "draft_v4.md")
    assert "corrected in Draft v4" in result.summary and text_of(ctx, "draft_v2.md") == V2
    # Asked for changes, it reads the same draft again, and its own last version is replaced
    keep(ctx, "compliance", result.content, attempt=2)
    ctx.previous = {**lq.latest_steps(ctx.pursuit["id"])["compliance"], "state": "changes_asked"}
    again = write.compliance(ctx)
    assert (again.content["read"], again.content["draft"]) == ("draft_v3.md", "draft_v4.md")


def test_the_first_draft_sent_back_has_the_newest_text_to_work_from(ledger_db: str, tmp_path: Path) -> None:
    newest = V2.replace("Claim 3.", "Claim 3, fixed since.")
    asked = Answers()
    ctx = sent_back(tmp_path, asked, "draft", {"draft_v1.md": V2, "draft_final.md": newest}, {"document": "# The first draft as it was"})
    write.keep_final(ctx)
    result = write.draft(ctx)
    user = asked.prompt("drafting response").user
    assert "YOUR LAST VERSION CAME BACK FOR CHANGES\nUse the results" in user
    assert "Claim 3, fixed since." in user and "The first draft as it was" not in user
    assert result.content["draft"] == "draft_v3.md" and [f["name"] for f in result.files][0] == "Draft v3"


def test_a_first_draft_after_a_new_outline_sees_the_last_version(ledger_db: str, tmp_path: Path) -> None:
    """Sent back to the Outline, the draft is written again from the new one; what people filled in is not lost."""
    asked = Answers()
    ctx = _context(tmp_path, asked, "draft", {**EARLIER, "outline.md": "# The new outline", "draft_v1.md": V2, "draft_v2.md": FIXED})
    keep(ctx, "draft", {"document": V2})
    keep(ctx, "compliance", {})
    keep(ctx, "outline", {"kept": "draft_v2.md"}, attempt=2)
    ctx.step = {**ctx.step, "attempt": 2}
    result = write.draft(ctx)
    user = asked.prompt("drafting response").user
    assert "THE LAST VERSION OF THIS PROPOSAL, Draft v2" in user and "The schedule is in Table 1." in user
    assert "YOUR LAST VERSION CAME BACK" not in user and result.content["draft"] == "draft_v3.md"


def test_a_draft_run_for_the_first_time_is_named_as_before(ledger_db: str, tmp_path: Path) -> None:
    asked = Answers(**{"compliance check": checked(V2)})
    ctx = _context(tmp_path, asked, "draft", {**EARLIER, "outline.md": "# Outline"})
    assert write.draft(ctx).content["draft"] == "draft_v1.md"
    assert "THE LAST VERSION OF THIS PROPOSAL" not in asked.prompt("drafting response").user
    keep(ctx, "draft", {"draft": "draft_v1.md"})
    found = write.compliance(ctx).content
    assert (found["read"], found["draft"]) == ("draft_v1.md", "draft_v2.md")
    keep(ctx, "compliance", found)
    assert steps.saved_drafts(ctx.pursuit["id"]) == ["draft_v2.md", "draft_v1.md"]


# ------------------------------------------------------------------------------ through the worker

def test_a_draft_sent_back_from_submit_runs_forward_again_to_submit(ledger_db: str, local: Path) -> None:   # noqa: F811
    pursuit_id = _pursuit(mode="auto")
    model = Reviewed({"gold team review": [_blocked("No schedule"), _blocked("No schedule")]})
    _drain(model)
    folder = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    final = folder / "draft_final.md"
    final.write_text(final.read_text(encoding="utf-8") + "\nFilled in by hand, the rates.\n", encoding="utf-8")
    waiting = lq.latest_steps(pursuit_id)["submit"]
    assert lq.send_back(pursuit_id, "reviews", "David Wood", "Use the results", waiting_id=waiting["id"])
    _drain(model)
    assert _steps(pursuit_id)[-3:] == [("reviews", 3, "approved"), ("final", 2, "approved"), ("submit", 2, "ready")]
    again = lq.pursuit_steps(pursuit_id)[-3]
    assert (lq.step_content(again)["kept"], lq.step_content(again)["draft"]) == ("draft_v4.md", "draft_v4.1.md")
    kept = json.loads(again["files"])[0]
    assert kept["name"] == "Draft v4, the final version before it went back" and "Filled in by hand" in (folder / "draft_v4.md").read_text(encoding="utf-8")
    fixing = [c["prompt"] for c in model.calls if c["label"] == FIXING][-1]
    assert "Filled in by hand, the rates." in fixing
    assert (folder / "draft_v4.1.md").exists() and (folder / "draft_v5.md").exists() and final.exists()


def test_the_rounds_count_again_after_the_owner_sends_a_draft_back(ledger_db: str, local: Path) -> None:   # noqa: F811
    pursuit_id = _pursuit(mode="auto")
    _drain(Reviewed({"gold team review": [_blocked("a", "b", "c", "d"), _blocked("a", "b", "c"), _blocked("a", "b"), _blocked("a")]}))
    assert [s for s in _steps(pursuit_id) if s[0] == "reviews"][-1] == ("reviews", 4, "approved")    # three rounds
    lq.send_back(pursuit_id, "reviews", "David Wood", "Use the results")
    _drain(Reviewed({"gold team review": [_blocked("a", "b"), _blocked("a")]}))
    assert _said(pursuit_id, "Reviews")[-3:] == [
        "Reviews (attempt 5) sent back: Fix the 2 problems the reviews found (round 1 of 3).",
        "Reviews (attempt 6) sent back: Fix the 1 problem the reviews still find, down from 2 (round 2 of 3).",
        "Reviews (attempt 7) approved automatically (Auto), nothing left for the text to fix after 2 rounds"]
