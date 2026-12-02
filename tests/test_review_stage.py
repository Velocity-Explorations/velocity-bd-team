"""Shaun's round (PRO-891): a draft's review stage and next blocker, set by hand on a working pursuit, and the feedback
people give on a call's rank (Calls, Top 10) and fit (Automation, Fit review), one row per call, person and kind."""
from __future__ import annotations

import pytest

from ledger import queries as lq


def _pursuit(call_id: str = "sam-1") -> int:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": call_id, "portal": "sam_gov", "title": f"Title for {call_id}", "due_date": "2027-01-06"}, run_id)
    return lq.start_pursuit(call_id, "David Wood")


def _events(pursuit_id: int) -> list[tuple[str, str, str]]:
    return [(e["who"], e["kind"], e["text"]) for e in lq.pursuit_events(pursuit_id)]


def test_the_stages_are_the_seven_color_team_gates_in_the_white_papers_order() -> None:
    assert lq.REVIEW_STAGES == ("blue", "black_hat", "pink", "red", "green", "gold", "white_glove")
    assert [lq.REVIEW_STAGE_LABELS[s] for s in lq.REVIEW_STAGES] == [
        "Blue team", "Black hat", "Pink team", "Red team", "Green team", "Gold team", "White glove"]


def test_setting_the_stage_records_it_and_a_history_line(ledger_db: str) -> None:
    pursuit_id = _pursuit()
    assert lq.get_pursuit(pursuit_id)["review_stage"] is None
    assert lq.set_review_stage(pursuit_id, "pink", "David Wood")
    assert lq.get_pursuit(pursuit_id)["review_stage"] == "pink"
    assert _events(pursuit_id)[-1] == ("David Wood", "stage", "Review stage: Pink team")
    assert lq.set_review_stage(pursuit_id, None, "David Wood")   # back to no stage
    assert lq.get_pursuit(pursuit_id)["review_stage"] is None
    assert _events(pursuit_id)[-1] == ("David Wood", "stage", "Review stage cleared")


def test_an_unknown_stage_is_refused(ledger_db: str) -> None:
    pursuit_id = _pursuit()
    with pytest.raises(ValueError):
        lq.set_review_stage(pursuit_id, "submitted", "David Wood")
    assert lq.get_pursuit(pursuit_id)["review_stage"] is None


def test_the_blocker_is_free_text_and_blank_clears_it(ledger_db: str) -> None:
    pursuit_id = _pursuit()
    assert lq.set_blocker(pursuit_id, "  Signed cover letter  ", "David Wood")
    assert lq.get_pursuit(pursuit_id)["blocker"] == "Signed cover letter"
    assert _events(pursuit_id)[-1] == ("David Wood", "blocker", "Next blocker: Signed cover letter")
    assert lq.set_blocker(pursuit_id, "   ", "David Wood")
    assert lq.get_pursuit(pursuit_id)["blocker"] is None
    assert _events(pursuit_id)[-1] == ("David Wood", "blocker", "Next blocker cleared")


def test_a_blocker_longer_than_the_limit_is_refused(ledger_db: str) -> None:
    pursuit_id = _pursuit()
    with pytest.raises(ValueError):
        lq.set_blocker(pursuit_id, "x" * (lq.BLOCKER_MAX + 1), "David Wood")
    assert lq.get_pursuit(pursuit_id)["blocker"] is None


def test_only_a_working_pursuit_changes(ledger_db: str) -> None:
    pursuit_id = _pursuit()
    assert lq.close_pursuit(pursuit_id, "David Wood")
    assert not lq.set_review_stage(pursuit_id, "blue", "David Wood")
    assert not lq.set_blocker(pursuit_id, "Too late", "David Wood")
    pursuit = lq.get_pursuit(pursuit_id)
    assert (pursuit["review_stage"], pursuit["blocker"]) == (None, None)


def test_feedback_is_one_row_per_call_person_and_kind(ledger_db: str) -> None:
    _pursuit("sam-1")
    lq.save_call_feedback("sam-1", "David Wood", "rank", note="Ranks above a better fit", week_of="2026-11-30")
    lq.save_call_feedback("sam-1", "David Wood", "fit", rating="good_fit", note="Core software work", week_of="2026-11-30")
    lq.save_call_feedback("sam-1", "David Wood", "fit", rating="unsure", note=None, week_of="2026-11-30")   # replaces
    rows = lq.call_feedback_for_week("2026-11-30")
    assert [(r["given_by"], r["kind"], r["rating"], r["note"]) for r in rows] == [
        ("David Wood", "fit", "unsure", None), ("David Wood", "rank", None, "Ranks above a better fit")]
    assert lq.call_feedback_for_week("2026-11-23") == []


def test_feedback_is_checked_before_it_is_saved(ledger_db: str) -> None:
    _pursuit("sam-1")
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "rank", note="  ", week_of="2026-11-30")   # a rank note needs text
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "fit", rating=None, week_of="2026-11-30")   # a fit rating needs a rating
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "fit", rating="good_pick", week_of="2026-11-30")
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "vote", note="x", week_of="2026-11-30")
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "rank", note="x" * (lq.FEEDBACK_NOTE_MAX + 1), week_of="2026-11-30")
    with pytest.raises(ValueError):
        lq.save_call_feedback("sam-1", "David Wood", "rank", note="x", week_of="2026-12-01")   # a Tuesday, not a week's start
    assert lq.call_feedback_for_week("2026-11-30") == []


def test_the_dashboard_lists_the_same_stages_and_limit() -> None:
    """dashboard/lib/stages.ts mirrors REVIEW_STAGES and BLOCKER_MAX, so the page and the ledger never disagree (PRO-895)."""
    import re
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / "dashboard" / "lib" / "stages.ts").read_text(encoding="utf-8")
    listed = re.search(r"export const REVIEW_STAGES = \[([^\]]*)\]", text)
    assert listed, "REVIEW_STAGES not found in stages.ts"
    assert tuple(re.findall(r'"([a-z_]+)"', listed.group(1))) == lq.REVIEW_STAGES
    limit = re.search(r"export const BLOCKER_MAX = (\d+);", text)
    assert limit and int(limit.group(1)) == lq.BLOCKER_MAX
