"""The Writer's worker (PRO-577): its own lock, the heartbeat, claiming and running steps, what they cost
against the pursuit's cap, the draft's mode, Ask for changes, cancel, and steps a stopped worker left.
The model is a stand-in; nothing here reaches Anthropic."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

import pytest

import run
from drafting import llm, slop_rewrite, worker, write
from drafting.prompts import Prompt
from drafting.steps import StepContext, StepResult, text_words
from ledger import queries as lq

FENCE = "`" * 3
REPLIES = {
    "discovery": f'# Discovery summary\nFound the notice.\n{FENCE}json\n{{"key_points": ["Found the notice"], "tasks": {{}}}}\n{FENCE}',
    "opportunity summary": f'# Opportunity summary\nArmy edge AI.\n{FENCE}json\n{{"key_points": ["Army"], "worth_it": "yes"}}\n{FENCE}',
    "alignment": f'# Alignment\nStrong.\n{FENCE}json\n{{"key_points": ["Strong"], "verdict": "Strong fit"}}\n{FENCE}',
    "blue team review": f'# Blue team review\nPass.\n{FENCE}json\n{{"verdict": "pass", "themes": [], "cut": []}}\n{FENCE}',
    "analyzing requirements": "# Requirements analysis\nKEYWORDS: edge AI",
    "submission checklist": json.dumps({"key_points": ["PDF"], "checklist": [], "submit_by": "2026-11-30",
                                        "format": {"font": "Arial", "size": 11}}),
    "go or no-go brief": f'# Go or no-go brief\nGo.\n{FENCE}json\n{{"key_points": ["Go"], "fit": "Strong fit", "recommendation": "go"}}\n{FENCE}',
    "building outline": f'# Outline\n## 1. Technical Approach\n{FENCE}json\n{{"key_points": ["One section"], "sections": []}}\n{FENCE}',
    "pink team review": f'# Pink team review\nPass.\n{FENCE}json\n{{"verdict": "pass", "gaps": []}}\n{FENCE}',
    "drafting response": "# White paper\n\nEcho C2 runs offline " + chr(0x2014) + " on laptops. [NEEDS INPUT: rates]",
    "compliance check": "## 1. Keywords\n- ok\n---CORRECTED DRAFT---\n# White paper v2",
    "building checklist": "# Checklist\n- [ ] rates",
    "formatting document": "# White paper, final\n\nBody.",
    "final compliance re-check": "## 1. Keywords\n- ok",
    "white glove review": f'# White glove review\nReady.\n{FENCE}json\n{{"verdict": "ready", "findings": [], "portal_steps": []}}\n{FENCE}',
    "fixing what the reviews found": f'{FENCE}json\n{{"findings": [{{"number": 1, "fixed": true, "how": "Fixed it"}}]}}\n{FENCE}\n'
                                     "---CORRECTED DRAFT---\n# White paper v2, reviewed and fixed",
    "gold team review": f'# Gold team review\nSubmit.\n{FENCE}json\n{{"recommendation": "submit", "reasons": ["Ready"], "blockers": []}}\n{FENCE}',
    "writing the submission packet": f'# Submission packet\nEmail it.\n{FENCE}json\n{{"key_points": ["Email"], "files": [{{"file": "PDF", "slot": "email"}}]}}\n{FENCE}',
}


class Model:
    """Stands in for llm.generate: a canned reply per call label, each call reporting the tokens it is told."""

    def __init__(self, tokens: dict[str, tuple[int, int]] | None = None, fail: set[str] | None = None,
                 on_call: Callable[[str], None] | None = None) -> None:
        self.tokens = tokens or {}
        self.fail = fail or set()
        self.on_call = on_call
        self.calls: list[dict[str, Any]] = []

    def __call__(self, prompt: str, system: str = "", model: str | None = None, max_tokens: int = 8000,
                 timeout: float = 600, phase_label: str = "", *, abort: llm.AbortToken | None = None,
                 on_usage: Callable[[llm.Usage], None] | None = None, prefix: str = "", **_: Any) -> str:
        if abort is not None and abort.is_set():
            raise llm.DraftCancelled(f"{phase_label}: cancelled")
        self.calls.append({"label": phase_label, "prompt": prompt, "system": system, "model": model, "prefix": prefix})
        if self.on_call:
            self.on_call(phase_label)
        if phase_label in self.fail:
            raise llm.PhaseError(f"{phase_label}: the model refused this request")
        tokens_in, tokens_out = self.tokens.get(phase_label, (1_000, 500))
        if on_usage:
            on_usage(llm.Usage(phase_label=phase_label, model=model or llm.DEFAULT_MODEL, input_tokens=tokens_in,
                               output_tokens=tokens_out, cache_read_tokens=0, cache_write_tokens=0, seconds=1.0,
                               truncated=False, request_id=""))
        if phase_label.startswith("review "):
            change = {"section": "Title", "now": "# White paper v2", "suggested": "# White paper v2, reviewed", "why": "Clearer"}
            return f"# Review\n{FENCE}json\n{json.dumps({'key_points': ['One change'], 'changes': [change] if phase_label.startswith('review 1 ') else []})}\n{FENCE}"
        if phase_label.startswith("facts used: "):
            return f'{FENCE}json\n{{"used": [{{"id": "F-02", "claims": ["the UEI"]}}], "unsupported": []}}\n{FENCE}'
        return REPLIES[phase_label]

    def labels(self) -> list[str]:
        return [c["label"] for c in self.calls]


@pytest.fixture
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The worker's files, lock and logs under tmp_path."""
    monkeypatch.setattr(worker, "DATA_DIR", tmp_path / "drafting")
    monkeypatch.setattr(worker, "LOCK_FILE", tmp_path / "drafting" / "worker.lock")
    monkeypatch.setattr(worker, "WORK_ROOT", tmp_path / "drafting" / "pursuits")
    return tmp_path


def _pursuit(call_id: str = "sam-1", **options: Any) -> int:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Edge AI {call_id}", "type": "Sources Sought",
                    "department": "DEPT OF THE ARMY", "due_date": "2026-12-01", "description": "The Army seeks edge AI."}, run_id)
    lq.set_human(call_id, "pursue", "David Wood")
    return lq.start_pursuit(call_id, "David Wood", format="White paper", **options)


def _steps(pursuit_id: int) -> list[tuple[str, int, str]]:
    return [(s["step"], s["attempt"], s["state"]) for s in lq.pursuit_steps(pursuit_id)]


def _scans(pursuit_id: int) -> list[dict[str, Any]]:
    from ledger.db import q, rows, tx

    with tx() as conn:
        return rows(q(conn, "SELECT * FROM slop_scans WHERE pursuit_id = ? ORDER BY id", (pursuit_id,)))


def _drain(model: Model) -> int:
    ran = 0
    while worker.work_once(generate=model):
        ran += 1
    return ran


# ------------------------------------------------------------------------------ the lock

def test_the_worker_has_its_own_lock_apart_from_the_pipeline() -> None:
    assert worker.LOCK_FILE.name == "worker.lock" and worker.LOCK_FILE.parent.name == "drafting"
    assert worker.LOCK_FILE != run.LOCK_FILE


def test_one_worker_at_a_time_and_a_dead_ones_lock_is_taken_over(local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock = worker.LOCK_FILE
    run.acquire_lock(local / "pipeline.lock")             # Sunday's scan holds its own lock...
    worker.take_lock()                                    # ...and the worker still starts
    assert lock.read_text(encoding="utf-8").split()[0] == str(os.getpid())
    with pytest.raises(worker.WorkerRunning, match="Another worker is running"):
        worker.take_lock()
    worker.release_lock()
    assert not lock.exists()
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("4242 2026-10-01T00:00:00+00:00\n", encoding="utf-8")
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: False)
    worker.take_lock()
    assert lock.read_text(encoding="utf-8").split()[0] == str(os.getpid())
    worker.release_lock()
    run.release_lock(local / "pipeline.lock")


# ------------------------------------------------------------------------------ the loop

def test_nothing_queued_means_nothing_to_do(ledger_db: str, local: Path) -> None:
    model = Model()
    assert worker.work_once(generate=model) is False and model.calls == []


def test_the_worker_drafts_with_the_model_WRITER_MODEL_names(ledger_db: str, local: Path,
                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WRITER_MODEL", "grok-4.7")
    _pursuit()
    model = Model()
    assert worker.work_once(generate=model) is True
    assert model.calls[0]["model"] == "grok-4.7"


def test_every_call_sends_velocitys_facts_first_so_the_api_caches_them(ledger_db: str, local: Path) -> None:
    """The facts, read from Drive for the step, go first and the same in each call; the prompt only says where."""
    _pursuit()
    model = Model()
    assert worker.work_once(generate=model) is True
    [call] = model.calls
    assert call["prefix"].startswith("VELOCITY FACTS") and "F-02 | UEI: TESTUEI00001" in call["prefix"]
    assert "F-02 | UEI" not in call["prompt"] and "VELOCITY FACTS, read from 01 Company Reference" in call["prompt"]


def test_a_step_is_saved_ready_with_what_it_cost_and_waits_for_the_owner(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    model = Model()
    assert worker.work_once(generate=model) is True
    assert model.labels() == ["discovery"] and model.calls[0]["model"] == llm.DEFAULT_MODEL
    [step] = lq.pursuit_steps(pursuit_id)
    assert (step["state"], step["summary"]) == ("ready", "- Found the notice")
    assert json.loads(step["files"]) == [{"name": "Discovery summary", "local": f"pursuit-{pursuit_id}/discovery.md",
                                          "word": f"pursuit-{pursuit_id}/discovery.docx"}]
    assert (local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}" / "discovery.md").exists()
    assert json.loads(step["content"])["document"].startswith("# Discovery summary")
    assert json.loads(step["task_states"])["summary"] == "done"
    assert step["cost_usd"] == pytest.approx(0.014)          # 1,000 tokens in and 500 out on Opus 5.5 (PRO-953)
    assert lq.get_pursuit(pursuit_id)["cost_usd"] == pytest.approx(0.014)
    assert [e["kind"] for e in lq.pursuit_events(pursuit_id)] == ["started", "step_saved"]
    assert lq.get_worker(lq.WORKER)["state"] == "idle"
    assert worker.work_once(generate=model) is False         # every step approved: it waits for David


def test_in_semi_auto_the_worker_runs_on_to_the_blue_team(ledger_db: str, local: Path) -> None:
    """PRO-969: Discovery and the summary go on by themselves; Alignment ends with the Blue team, so it waits."""
    pursuit_id = _pursuit(mode="semi_auto")
    model = Model()
    assert _drain(model) == 3
    assert _steps(pursuit_id) == [("discovery", 1, "approved"), ("summary", 1, "approved"), ("alignment", 1, "ready")]
    assert {s["decided_by"] for s in lq.pursuit_steps(pursuit_id)[:2]} == {"worker (Semi-Auto)"}
    assert [e["kind"] for e in lq.pursuit_events(pursuit_id)].count("auto_approved") == 2
    assert model.labels() == ["discovery", "opportunity summary", "alignment", "blue team review"]
    lq.approve_step(lq.pursuit_steps(pursuit_id)[-1]["id"], "David Wood")
    _drain(model)
    assert _steps(pursuit_id)[3:] == [("requirements", 1, "approved"), ("go_no_go", 1, "ready")]   # the bid is the owner's


def test_switching_the_mode_takes_effect_while_a_step_runs_and_while_one_waits(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    model = Model(on_call=lambda label: label == "discovery" and lq.set_mode(pursuit_id, "semi_auto", "David Wood"))
    assert _drain(model) == 3                                   # Semi-Auto from the middle of Discovery
    assert _steps(pursuit_id)[-1] == ("alignment", 1, "ready")
    lq.set_mode(pursuit_id, "manual", "David Wood")
    assert worker.work_once(generate=model) is False            # Manual: it still waits
    lq.set_mode(pursuit_id, "auto", "David Wood")
    assert worker.work_once(generate=model) is True             # Auto approves what waits and goes on
    assert lq.latest_steps(pursuit_id)["alignment"]["decided_by"] == "worker (Auto)"
    lq.set_mode(pursuit_id, "manual", "David Wood")
    assert _steps(pursuit_id)[-1] == ("requirements", 1, "ready") and worker.work_once(generate=model) is False


def test_auto_carries_the_writers_angle_and_the_briefs_conditions(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """What the owner's clicks record at Alignment and at Go: three drafts run by the worker had no direction at all."""
    monkeypatch.setitem(REPLIES, "alignment",
                        f'# Alignment\nStrong.\n{FENCE}json\n{{"verdict": "Strong fit", "angle": "Lead with Echo-EDGE"}}\n{FENCE}')
    monkeypatch.setitem(REPLIES, "go or no-go brief",
                        f'# Go or no-go brief\nGo.\n{FENCE}json\n{{"recommendation": "go_with_conditions", "conditions": ["Register first"]}}\n{FENCE}')
    mine, none = _pursuit(mode="auto", direction="Lead with Chatter to Clarity"), _pursuit("sam-2", mode="auto")
    _drain(Model())
    assert lq.get_pursuit(none)["direction"] == "Lead with Echo-EDGE"
    assert lq.get_pursuit(mine)["direction"] == "Lead with Chatter to Clarity"      # the owner's own direction stands
    gate = lq.latest_steps(none)["go_no_go"]
    assert (gate["decision"], gate["decided_by"]) == ("go_with_conditions", "worker (Auto)")
    assert [c["text"] for c in lq.checklist(none) if c["origin"] == "condition"] == ["Register first"]
    assert lq.latest_steps(none)["submit"]["state"] == "ready"


BLUE_CUTS = (f'# Blue team review\nOne cut.\n{FENCE}json\n{{"verdict": "cuts", "themes": [{{"theme": "Fielded at the edge", "factor": "Technical merit", '
             f'"evidence": "PR-02"}}], "cut": [{{"theme": "Weeks, not years", "why": "No factor scores speed"}}]}}\n{FENCE}')
PINK_GAPS = (f'# Pink team review\nOne gap.\n{FENCE}json\n{{"verdict": "gaps", "gaps": [{{"requirement": "Four transition elements", '
             f'"section": "2.4", "why": "Nobody named them"}}]}}\n{FENCE}')


class Reviewed(Model):
    """A model whose color teams answer differently the second time they look."""

    def __init__(self, replies: dict[str, list[str]]) -> None:
        super().__init__()
        self.replies = replies

    def __call__(self, prompt: str, system: str = "", **kwargs: Any) -> str:
        usual = super().__call__(prompt, system, **kwargs)
        left = self.replies.get(kwargs.get("phase_label", ""))
        return left.pop(0) if left else usual


def _gaps(n: int, person: int = 0) -> str:
    """The Pink team's answer with n gaps the outline can close, then those only a person can."""
    found = [{"requirement": f"Requirement {i}", "section": f"2.{i}", "why": "Nobody placed it"} for i in range(1, n + 1)]
    found += [{"requirement": f"Fact {i}", "section": "1.1", "why": "Nobody gave it", "person": f"Give fact {i}"} for i in range(1, person + 1)]
    return f"# Pink team review\nGaps.\n{FENCE}json\n{json.dumps({'verdict': 'gaps' if found else 'pass', 'gaps': found})}\n{FENCE}"


def _blocked(*blockers: str) -> str:
    return (f"# Gold team review\nFix first.\n{FENCE}json\n"
            f"{json.dumps({'recommendation': 'fix_first', 'reasons': [], 'blockers': list(blockers)})}\n{FENCE}")


def _said(pursuit_id: int, step: str) -> list[str]:
    """What the history says of a step sent back and gone on from."""
    return [e["text"] for e in lq.pursuit_events(pursuit_id) if e["kind"] in ("changes_asked", "auto_approved") and e["text"].startswith(step)]


def test_in_auto_a_color_teams_findings_send_its_step_back(ledger_db: str, local: Path) -> None:
    """PRO-970 (David, 10 Dec 2026): the Outline of the first draft run by hand was approved with six gaps nobody had fixed,
    and no later step reads the Pink team. Here the second attempt passes, so there is no second round."""
    pursuit_id = _pursuit(mode="auto")
    model = Reviewed({"blue team review": [BLUE_CUTS], "pink team review": [PINK_GAPS]})
    _drain(model)
    assert [s for s in _steps(pursuit_id) if s[0] in ("alignment", "outline")] == [
        ("alignment", 1, "changes_asked"), ("alignment", 2, "approved"), ("outline", 1, "changes_asked"), ("outline", 2, "approved")]
    redone = next(c["prompt"] for c in model.calls[::-1] if c["label"] == "building outline")
    for expected in ("YOUR LAST VERSION CAME BACK FOR CHANGES", "Fix the 1 gap the Pink team found (round 1 of 3).",
                     "WHAT THE PINK TEAM FOUND IN IT", "- Four transition elements (2.4): Nobody named them", "YOUR LAST VERSION\n# Outline"):
        assert expected in redone, expected
    again = next(c["prompt"] for c in model.calls[::-1] if c["label"] == "alignment")
    assert "Drop the 1 win theme the Blue team cut (round 1 of 3)." in again and "- Weeks, not years: No factor scores speed" in again
    assert _said(pursuit_id, "Outline") == [
        "Outline sent back: Fix the 1 gap the Pink team found (round 1 of 3).",
        "Outline (attempt 2) approved automatically (Auto), nothing left for the text to fix after 1 round"]
    assert lq.latest_steps(pursuit_id)["submit"]["state"] == "ready"


def test_the_rounds_go_on_while_each_leaves_fewer_findings_up_to_three(ledger_db: str, local: Path) -> None:
    """PRO-973 (David, 10 Dec 2026: "why only fix once though? what if it takes multiple fixes?", then "Up to 3 rounds")."""
    pursuit_id = _pursuit(mode="auto")
    _drain(Reviewed({"pink team review": [_gaps(4), _gaps(3), _gaps(2), _gaps(1)]}))
    assert [s for s in _steps(pursuit_id) if s[0] == "outline"] == [
        ("outline", 1, "changes_asked"), ("outline", 2, "changes_asked"), ("outline", 3, "changes_asked"), ("outline", 4, "approved")]
    assert _said(pursuit_id, "Outline") == [
        "Outline sent back: Fix the 4 gaps the Pink team found (round 1 of 3).",
        "Outline (attempt 2) sent back: Fix the 3 gaps the Pink team still finds, down from 4 (round 2 of 3).",
        "Outline (attempt 3) sent back: Fix the 2 gaps the Pink team still finds, down from 3 (round 3 of 3).",
        "Outline (attempt 4) approved automatically (Auto), after 3 rounds, 1 still open: Requirement 1 (2.1): Nobody placed it"]


def test_a_round_that_leaves_as_many_as_before_is_the_last(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(REPLIES, "blue team review", BLUE_CUTS)                  # cut both times
    monkeypatch.setitem(REPLIES, "alignment", f'# Alignment\nStrong.\n{FENCE}json\n{{"angle": "Lead with Echo-EDGE."}}\n{FENCE}')
    pursuit_id = _pursuit(mode="auto")
    _drain(Reviewed({"pink team review": [_gaps(3), _gaps(3, person=1)]}))
    assert [s for s in _steps(pursuit_id) if s[0] in ("alignment", "outline")] == [
        ("alignment", 1, "changes_asked"), ("alignment", 2, "approved"), ("outline", 1, "changes_asked"), ("outline", 2, "approved")]
    assert _said(pursuit_id, "Outline")[-1] == (
        "Outline (attempt 2) approved automatically (Auto), round 1 left no fewer, 3 still open: Requirement 1 (2.1): Nobody placed it; "
        "Requirement 2 (2.2): Nobody placed it; Requirement 3 (2.3): Nobody placed it; 1 waits for a person, on the submission checklist")
    assert lq.get_pursuit(pursuit_id)["direction"] == "Lead with Echo-EDGE. Leave out what the Blue team cut: Weeks, not years."
    assert lq.latest_steps(pursuit_id)["submit"]["state"] == "ready"


def test_what_only_a_person_can_fix_sends_nothing_back(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto")
    _drain(Reviewed({"pink team review": [_gaps(0, person=2)]}))
    assert _said(pursuit_id, "Outline") == ["Outline approved automatically (Auto), 2 wait for a person, on the submission checklist"]
    assert [i["text"] for i in lq.checklist(pursuit_id) if i["origin"] == "outline"] == ["Give fact 1", "Give fact 2"]


def test_in_auto_reviews_fix_what_they_found_and_look_again(ledger_db: str, local: Path) -> None:
    """The Red and the Gold team's findings: on the first draft run by hand they went no further than the card."""
    pursuit_id = _pursuit(mode="auto")
    model = Reviewed({"gold team review": [_blocked("No cost section", "No schedule"), _blocked("No schedule")]})   # then: submit
    _drain(model)
    looks = [s for s in lq.pursuit_steps(pursuit_id) if s["step"] == "reviews"]
    assert [(s["attempt"], s["state"], s["requested_by"]) for s in looks] == [
        (1, "changes_asked", "worker (Auto)"), (2, "changes_asked", "worker (Auto)"), (3, "approved", "worker (Auto)")]
    assert all(c["state"] == "accepted" for s in looks for c in lq.step_changes(s["id"]))           # each look's changes go in
    assert _said(pursuit_id, "Reviews") == [
        "Reviews sent back: Fix the 2 problems the reviews found (round 1 of 3).",
        "Reviews (attempt 2) sent back: Fix the 1 problem the reviews still find, down from 2 (round 2 of 3).",
        "Reviews (attempt 3) approved automatically (Auto), nothing left for the text to fix after 2 rounds"]
    assert [label for label in model.labels() if label.startswith(("fixing", "review ", "gold"))] == [
        "review 1 of 3: External evaluator", "review 2 of 3: Second independent evaluator", "review 3 of 3: Velocity leadership", "gold team review",
        *["fixing what the reviews found", "review 1 of 2: External evaluator", "review 2 of 2: Second independent evaluator", "gold team review"] * 2]
    work = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    assert [(work / f"draft_{v}.md").exists() for v in ("v2", "v2.1", "v2.2", "v2.3", "v3", "final")] == [True, True, True, False, True, True]
    assert lq.latest_steps(pursuit_id)["submit"]["state"] == "ready"


def test_a_no_bid_stops_the_rounds_for_the_owner(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto")
    no_bid = _blocked("No way to make the deadline").replace("fix_first", "no_bid")
    _drain(Reviewed({"gold team review": [_blocked("a", "b", "c"), no_bid]}))
    assert _steps(pursuit_id)[-1] == ("reviews", 2, "ready")


def test_asking_for_changes_on_reviews_does_one_round(ledger_db: str, local: Path) -> None:
    """In Manual and Semi-Auto the owner decides the changes, then Ask for changes has the Writer fix the rest."""
    pursuit_id = _pursuit(mode="semi_auto")
    model = Reviewed({"gold team review": [_blocked("No schedule"), _blocked("No schedule")]})
    _drain(model)
    while (waiting := lq.pursuit_steps(pursuit_id)[-1])["step"] != "reviews":
        lq.approve_step(waiting["id"], "David Wood")
        _drain(model)
    [change] = lq.step_changes(waiting["id"])
    lq.decide_change(change["id"], "David Wood", "accepted")
    lq.ask_changes(waiting["id"], "David Wood", "Fix what they found")
    _drain(model)
    assert _steps(pursuit_id)[-2:] == [("reviews", 1, "changes_asked"), ("reviews", 2, "ready")]    # one round, then it waits again
    fixing = next(c["prompt"] for c in model.calls if c["label"] == "fixing what the reviews found")
    assert "WHAT WAS ASKED FOR WHEN IT CAME BACK\nFix what they found" in fixing and "1. No schedule" in fixing
    assert "# White paper v2, reviewed" in fixing


def test_semi_auto_leaves_a_color_teams_findings_to_the_owner_whose_redo_carries_them(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="semi_auto")
    model = Reviewed({"blue team review": [BLUE_CUTS]})
    _drain(model)
    waiting = lq.pursuit_steps(pursuit_id)[-1]
    assert (waiting["step"], waiting["attempt"], waiting["state"]) == ("alignment", 1, "ready")
    lq.ask_changes(waiting["id"], "David Wood", "Lead with the edge server")
    _drain(model)
    redone = next(c["prompt"] for c in model.calls[::-1] if c["label"] == "alignment")
    assert "Lead with the edge server" in redone and "WHAT THE BLUE TEAM FOUND IN IT" in redone
    assert "- Weeks, not years: No factor scores speed" in redone


def test_auto_waits_for_the_owner_when_the_brief_says_no_go(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(REPLIES, "go or no-go brief", f'# Brief\nPass.\n{FENCE}json\n{{"recommendation": "no_go"}}\n{FENCE}')
    pursuit_id = _pursuit(mode="auto")
    _drain(Model())
    assert _steps(pursuit_id)[-1] == ("go_no_go", 1, "ready")


def test_ask_for_changes_reruns_the_step_with_the_note_and_the_last_version(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    model = Model()
    worker.work_once(generate=model)
    first = lq.pursuit_steps(pursuit_id)[0]
    assert lq.ask_changes(first["id"], "David Wood", "Check the DSIP topic page too")
    worker.work_once(generate=model)
    assert _steps(pursuit_id) == [("discovery", 1, "changes_asked"), ("discovery", 2, "ready")]
    prompt = model.calls[-1]["prompt"]
    assert "Check the DSIP topic page too" in prompt and "Found the notice." in prompt


def test_a_step_that_would_start_over_the_cap_waits_for_the_owner(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(budget_usd=0.0)
    model = Model()
    assert worker.work_once(generate=model) is True
    [step] = lq.pursuit_steps(pursuit_id)
    assert (step["state"], step["error"], step["cost_usd"]) == ("blocked", "budget reached", 0)
    assert model.calls == []
    assert [e["kind"] for e in lq.pursuit_events(pursuit_id)][-1] == "blocked"


def test_spending_that_crosses_the_cap_stops_the_step_there(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto", budget_usd=1.0)
    model = Model(tokens={"analyzing requirements": (1_000_000, 0)})       # $4 on Opus 5.5 (PRO-953)
    _drain(model)
    requirements = lq.pursuit_steps(pursuit_id)[-1]
    assert (requirements["step"], requirements["state"], requirements["error"]) == ("requirements", "blocked", "budget reached")
    assert requirements["cost_usd"] == pytest.approx(4.0)
    assert lq.get_pursuit(pursuit_id)["cost_usd"] == pytest.approx(4.0 + 4 * 0.014)   # three steps and the Blue team
    assert "submission checklist" not in model.labels()                   # the second call never went out
    assert worker.work_once(generate=model) is False


def test_closing_the_pursuit_stops_its_step_and_keeps_the_cost(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    model = Model(on_call=lambda label: lq.close_pursuit(pursuit_id, "David Wood", "Partner pulled out"))
    worker.work_once(generate=model)
    [step] = lq.pursuit_steps(pursuit_id)
    assert (step["state"], step["cost_usd"]) == ("stopped", pytest.approx(0.014))
    assert [e["kind"] for e in lq.pursuit_events(pursuit_id)][-2:] == ["closed", "stopped"]


def test_a_running_step_records_its_phase_its_place_and_its_spend(ledger_db: str, local: Path) -> None:
    """PRO-927 (David, 7 Dec 2026): reading the record, each model call by its label, then saving to Drive, with what the
    step has spent and each finished phase's time and cost, so the workspace can show where it has got to."""
    pursuit_id = _pursuit(mode="auto")
    seen: list[tuple[Any, ...]] = []

    def look(label: str) -> None:
        [row] = [s for s in lq.pursuit_steps(pursuit_id) if s["state"] == "working"]
        seen.append((row["step"], row["phase"], row["phase_index"], row["phase_count"]))

    worker.work_once(generate=Model(on_call=look))   # Discovery: one call
    assert seen == [("discovery", "discovery", 2, 3)]
    discovery = lq.pursuit_steps(pursuit_id)[0]
    assert (discovery["phase"], discovery["phase_index"], discovery["phase_count"]) == ("Saving to Drive", 3, 3)
    assert discovery["spent_usd"] == pytest.approx(discovery["cost_usd"])
    assert [(p["label"], p["seconds"]) for p in json.loads(discovery["phases"])] == [("discovery", 1.0)]
    worker.work_once(generate=Model(on_call=look))   # Opportunity summary
    seen.clear()
    worker.work_once(generate=Model(on_call=look))   # Alignment: two calls
    assert seen == [("alignment", "alignment", 2, 4), ("alignment", "blue team review", 3, 4)]


def test_a_step_that_makes_more_calls_than_expected_never_shows_a_phase_past_its_count(ledger_db: str, local: Path) -> None:
    from drafting.worker import Progress

    step_id = lq.claim_next_step()["id"] if _pursuit() else 0
    progress = Progress(step_id, "summary", None, "Opportunity summary (pursuit 1)")   # one call expected
    progress.begin("Reading the record")
    progress.begin("first call")
    progress.begin("second call")
    row = lq.get_step(step_id)
    assert (row["phase"], row["phase_index"], row["phase_count"]) == ("second call", 3, 4)   # the count grows
    progress.begin("Saving to Drive", saving=True)
    row = lq.get_step(step_id)
    assert (row["phase_index"], row["phase_count"]) == (4, 4)


def test_only_the_page_trim_and_the_slop_rewrite_run_below_the_writers_effort(ledger_db: str, local: Path,
                                                                             monkeypatch: pytest.MonkeyPatch) -> None:
    """Cutting to a word count is counting, which at max effort ran 18 minutes on 10 Dec 2026 and gave no answer (PRO-979); a few
    flagged passages came out the same at high as at max (PRO-954)."""
    monkeypatch.setenv("WRITER_EFFORT", "max")
    asked: dict[str, str | None] = {}

    def two_calls(ctx: StepContext) -> StepResult:
        for label in ("drafting response", write.TIGHTENING, slop_rewrite.LABEL):
            ctx.ask(Prompt("system", "prompt"), label, 1_000)
        return StepResult(summary="- done")

    def generate(prompt: str, system: str = "", **kwargs: Any) -> str:
        asked[kwargs["phase_label"]] = kwargs["effort"]
        return "ok"

    monkeypatch.setitem(worker.RUNNERS, "discovery", two_calls)
    _pursuit()
    assert worker.work_once(generate=generate) is True
    assert asked == {"drafting response": None, "tightening to the page budget": "high",   # None is the Writer's own effort
                     "rewriting what the AI slop check flagged": "high"}
    monkeypatch.setenv("WRITER_EFFORT", "medium")
    assert write.call_effort(write.TIGHTENING) == "medium"   # never above what the Writer is set to


def _deadline(call_id: str, due: str | None, extra: dict[str, Any] | None = None) -> None:
    from ledger.db import q, tx

    with tx() as conn:
        q(conn, "UPDATE calls SET due_date = ?, extra = ? WHERE id = ?", (due, json.dumps(extra) if extra else None, call_id))


def test_a_draft_whose_call_has_closed_is_closed_the_day_after_and_its_decision_kept(ledger_db: str, local: Path) -> None:
    """PRO-924 (David, 7 Dec 2026): the day after its deadline day in Denver, or once its portal marks the call closed,
    the worker closes the draft as Stop does. A draft at the Submit gate stays: it may have gone in on the day."""
    from datetime import date

    from ledger.db import q, tx

    cases = {   # call: (deadline as the portal wrote it, portal flags, closed on 2 Dec 2026?)
        "sam-past": ("2026-12-01", None, True),
        "sam-today": ("2026-12-02", None, False),
        "sam-mdt": ("1 DEC 2026 : 21:59 MDT", None, True),
        "sam-hst": ("1 DEC 2026 : 23:59 HST", None, False),   # 02:59 on 2 Dec in Denver: its day is today
        "sam-flagged": ("2027-01-06", {"sam_closed": True}, True),
        "sam-no-deadline": (None, None, False),
        "sam-at-submit": ("2026-12-01", None, False),
    }
    drafts = {}
    for call_id, (due, extra, _) in cases.items():
        drafts[call_id] = _pursuit(call_id)
        _deadline(call_id, due, extra)
    with tx() as conn:
        q(conn, "UPDATE pursuits SET current_step = 'submit' WHERE id = ?", (drafts["sam-at-submit"],))
    gone = _pursuit("sam-submitted")
    _deadline("sam-submitted", "2026-11-20")
    with tx() as conn:
        q(conn, "UPDATE pursuits SET state = 'submitted' WHERE id = ?", (gone,))

    assert worker.close_drafts_of_closed_calls(date(2026, 12, 2)) == 3
    for call_id, (_, _, closed) in cases.items():
        assert lq.get_pursuit(drafts[call_id])["state"] == ("closed" if closed else "working"), call_id
    assert lq.get_pursuit(gone)["state"] == "submitted"
    events = [e["text"] for e in lq.pursuit_events(drafts["sam-past"]) if e["kind"] == "closed"]
    assert events == ["Closed: the call closed on 1 Dec 2026"]
    assert [e["who"] for e in lq.pursuit_events(drafts["sam-past"]) if e["kind"] == "closed"] == [lq.WORKER]
    assert [e["text"] for e in lq.pursuit_events(drafts["sam-flagged"]) if e["kind"] == "closed"] == [
        "Closed: the call's portal marked it closed"]
    assert [s["state"] for s in lq.pursuit_steps(drafts["sam-past"])] == ["stopped"]   # its queued Discovery stops
    assert lq.get_call("sam-past")["human_status"] == "pursue"                          # no decision written
    assert worker.close_drafts_of_closed_calls(date(2026, 12, 2)) == 0                  # once


def test_the_idle_worker_closes_drafts_of_closed_calls_even_without_drive(ledger_db: str, local: Path,
                                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date

    monkeypatch.setattr(worker, "_drive", lambda: None)
    pursuit_id = _pursuit()   # due 2026-12-01
    assert worker.housekeeping(0.0, today=date(2026, 12, 2))["closed"] == 1
    assert lq.get_pursuit(pursuit_id)["state"] == "closed"


def test_a_pursuit_closed_between_two_calls_makes_no_more(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto")
    model = Model(on_call=lambda label: label == "analyzing requirements" and lq.close_pursuit(pursuit_id, "David Wood"))
    _drain(model)
    assert lq.pursuit_steps(pursuit_id)[-1]["state"] == "stopped"
    assert model.labels()[-1] == "analyzing requirements"


def test_a_failed_step_says_why(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    worker.work_once(generate=Model(fail={"discovery"}))
    [step] = lq.pursuit_steps(pursuit_id)
    assert (step["state"], step["error"]) == ("failed", "discovery: the model refused this request")
    assert lq.retry_step(step["id"], "David Wood")                        # and Retry queues it again


def test_a_step_the_worker_cannot_run_yet_fails_with_the_reason(ledger_db: str, local: Path,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "RUNNERS", {step: run for step, run in worker.RUNNERS.items() if step != "outline"})
    pursuit_id = _pursuit(mode="auto")
    model = Model()
    _drain(model)
    outline = lq.pursuit_steps(pursuit_id)[-1]
    assert (outline["step"], outline["state"], outline["error"]) == ("outline", "failed", "The worker cannot run Outline yet.")


def test_every_step_has_its_work() -> None:
    assert set(worker.RUNNERS) == set(lq.STEPS)


def test_in_auto_a_draft_runs_from_discovery_to_the_submit_gate(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto")
    model = Model()
    _drain(model)
    assert [(step, state) for step, _, state in _steps(pursuit_id)] == [(step, "approved") for step in lq.STEPS[:-1]] + [("submit", "ready")]
    assert worker.work_once(generate=model) is False            # a person submits
    work = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    saved = {path.name for path in work.iterdir()}
    assert {"outline.md", "draft_v1.md", "draft_v2.md", "draft_v3.md", "draft_final.md", "submission_packet.md"} <= saved
    for path in work.glob("*.md"):
        assert chr(0x2013) not in path.read_text(encoding="utf-8") and chr(0x2014) not in path.read_text(encoding="utf-8")
    draft = next(s for s in lq.pursuit_steps(pursuit_id) if s["step"] == "draft")
    assert chr(0x2014) not in draft["content"] and "Echo C2 runs offline, on laptops" in json.loads(draft["content"])["document"]
    reviews = next(s for s in lq.pursuit_steps(pursuit_id) if s["step"] == "reviews")
    changes = lq.step_changes(reviews["id"])
    assert len(changes) == 1 and {(c["state"], c["decided_by"]) for c in changes} == {("accepted", "worker (Auto)")}
    assert "# White paper v2, reviewed" in (work / "draft_v3.md").read_text(encoding="utf-8")
    assert [s["draft_name"] for s in _scans(pursuit_id)] == ["draft_v1.md", "draft_v2.md", "draft_final.md"]
    submit = json.loads(lq.pursuit_steps(pursuit_id)[-1]["content"])
    assert [c["check"] for c in submit["checks"]] == ["Checklist", "Placeholders", "Page fit", "AI slop check", "Dashes",
                                                      "Internal submit-by date"]
    assert submit["files"] == [{"file": "PDF", "slot": "email"}]
    from docx import Document
    first_draft = Document(str(work / "draft_v1.docx"))      # the solicitation's format, from Requirements and checklist
    assert (first_draft.styles["Normal"].font.name, first_draft.styles["Normal"].font.size.pt) == ("Arial", 11.0)
    assert {"draft_final.docx", "checklist.docx", "slop_report.docx", "submission_packet.docx"} <= saved


# ---------------------------------------------------------------------------- serving

def test_serving_once_beats_recovers_left_steps_and_stops_cleanly(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    left = lq.claim_next_step()                       # a worker stopped while it worked on Discovery
    assert worker.serve(once=True, generate=Model()) == 0
    step = lq.get_step(left["id"])
    assert (step["state"], step["error"]) == ("failed", worker.LEFT_WORKING)
    beat = lq.get_worker(lq.WORKER)
    assert (beat["state"], beat["doing"]) == ("stopped", None)
    assert not worker.LOCK_FILE.exists()
    assert _steps(pursuit_id) == [("discovery", 1, "failed")]


@pytest.mark.parametrize("mode", ["semi_auto", "auto"])
def test_a_step_a_restart_cut_off_runs_again_by_itself_once(mode: str, ledger_db: str, local: Path) -> None:
    """PRO-969: the power cut of 10 Dec 2026 stopped the Outline until someone pressed Retry. What the step had spent
    counts against the cap, which nobody is there to watch."""
    pursuit_id = _pursuit(mode=mode)
    left = lq.claim_next_step()
    lq.step_spent(left["id"], 0.75, [])
    assert worker.recover() == 1
    assert _steps(pursuit_id) == [("discovery", 1, "failed"), ("discovery", 2, "queued")]
    assert lq.get_pursuit(pursuit_id)["cost_usd"] == pytest.approx(0.75)
    assert lq.get_step(left["id"])["decided_by"] == lq.auto_approver(mode)
    lq.claim_next_step()
    worker.recover()                                            # cut off again: now it waits for the owner
    assert _steps(pursuit_id) == [("discovery", 1, "failed"), ("discovery", 2, "failed")]


def test_a_step_that_failed_on_its_own_waits_for_the_owner_in_every_mode(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit(mode="auto")
    _drain(Model(fail={"opportunity summary"}))
    assert _steps(pursuit_id) == [("discovery", 1, "approved"), ("summary", 1, "failed")]


def test_a_retried_redo_still_has_the_note_and_the_version_it_is_about(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    model = Model()
    worker.work_once(generate=model)
    redo = lq.ask_changes(lq.pursuit_steps(pursuit_id)[0]["id"], "David Wood", "Check the DSIP topic page too")
    lq.claim_next_step()
    lq.fail_step(redo, worker.LEFT_WORKING)                     # cut off before it saved anything
    lq.retry_step(redo, "David Wood")
    worker.work_once(generate=model)
    prompt = model.calls[-1]["prompt"]
    assert "Check the DSIP topic page too" in prompt and "Found the notice." in prompt


def test_a_step_records_which_added_notes_were_in_what_it_sent(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """PRO-971: on 10 Dec the Outline ran without two notes and nothing showed it. The worker looks in the prompts it sends,
    so a step whose prompts leave a note out says so."""
    pursuit_id = _pursuit()
    for text in ("The benchmark is due 18 Dec", "The parent BAA: https://example.invalid/baa.pdf"):
        lq.add_event(pursuit_id, "David Wood", "material", text)
    first, second = (e["id"] for e in lq.pursuit_events(pursuit_id) if e["kind"] == "material")
    worker.work_once(generate=Model())
    discovery = lq.pursuit_steps(pursuit_id)[0]
    assert json.loads(discovery["content"])["material_read"] == [first, second]
    assert lq.remove_material(first, "David Wood")
    lq.approve_step(discovery["id"], "David Wood")
    monkeypatch.setattr("drafting.inputs.material_lines", lambda record: [])          # a prompt that drops the notes
    worker.work_once(generate=Model())
    assert json.loads(lq.latest_steps(pursuit_id)["summary"]["content"])["material_read"] == []


def test_a_second_worker_leaves_quietly(ledger_db: str, local: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    worker.LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    worker.LOCK_FILE.write_text("4242 2026-10-28T00:00:00+00:00\n", encoding="utf-8")
    monkeypatch.setattr(worker, "_pid_alive", lambda pid: True)
    assert worker.serve(once=True, generate=Model()) == 0
    assert lq.get_worker(lq.WORKER) is None
    assert worker.LOCK_FILE.read_text(encoding="utf-8").startswith("4242")


def test_check_again_scans_the_newest_draft_when_no_step_is_waiting(ledger_db: str, local: Path) -> None:
    pursuit_id = _pursuit()
    worker.work_once(generate=Model())                       # Discovery is ready; nothing is queued now
    work = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    (work / "draft_v1.md").write_text("# White paper\n\n[NEEDS INPUT: rates] " + "Words. " * 200, encoding="utf-8")
    job_id = lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    assert worker.work_once(generate=Model()) is True
    job = lq.get_job(job_id)
    assert (job["state"], job["result"]) == ("done", "Not ready: 1 NEEDS INPUT; band clean (provisional)")
    scan = lq.latest_slop_scan(pursuit_id)
    assert (scan["draft_name"], scan["step_id"]) == ("draft_v1.md", None)
    made = {"passages": [{"section": "1. A", "before": "Old.", "after": "New.", "state": "rewritten", "why": "x", "found": []}]}
    lq.save_slop_scan(pursuit_id, None, "draft_v1.md", {"band": "clean", "words": 200, "rewrites": made}, verdict="v", ready=False,
                      fixed_count=0, text="x")
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    assert worker.work_once(generate=Model()) is True        # the same draft again: what was rewritten in it stays on the page (PRO-954)
    assert json.loads(lq.latest_slop_scan(pursuit_id)["result_json"])["rewrites"] == made
    other = lq.queue_job("slop_scan", _pursuit("sam-2"), None, "David Wood")    # a pursuit with no draft yet
    while worker.work_once(generate=Model()):
        pass
    assert (lq.get_job(other)["state"], lq.get_job(other)["result"]) == ("failed", "There is no draft to check yet.")


def test_check_again_measures_the_page_fit_of_the_version_it_scans(ledger_db: str, local: Path) -> None:
    """The owner fills placeholders in the pursuit's folder and chooses Check again; the scan carries the page fit that
    Final checks then shows in place of the step's (on 2 Nov the final version had about 340 words of room for 92)."""
    from tests.test_drafting_pages import OUTLINE, outline_step

    pursuit_id = _pursuit()
    worker.work_once(generate=Model())
    outline_step(pursuit_id, OUTLINE)
    work = local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"
    filled = "# White paper\n\n" + "Words fill the page. " * 1_300 + "A dash " + chr(0x2014) + " replaced before the scan."
    (work / "draft_final.md").write_text(filled, encoding="utf-8")
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    assert worker.work_once(generate=Model()) is True
    fit = json.loads(lq.latest_slop_scan(pursuit_id)["result_json"])["page_fit"]
    words = text_words(filled)                                 # the dash goes before the scan, as Final checks counts
    assert (fit["check"], fit["ok"], fit["result"]) == ("Page fit", False, "over")
    assert fit["detail"] == (f"about {words / 350:.0f} pages of proposal text ({words:,} words at 350 a page) for a limit "
                             f"of 13 pages: cut about {words - 4_550:,} words; 1 section is outside the limit")
