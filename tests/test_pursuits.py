"""The proposal workspace's ledger (migration 008, PRO-568): a pursuit per call, one row per attempt at
a step, and every change guarded by the state it expects, so the worker and the owner never both win."""
from __future__ import annotations

import json

import pytest

from ledger import queries as lq


def _call(call_id: str = "sam-1", **overrides: object) -> str:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": call_id, "portal": "sam_gov", "title": f"Title for {call_id}", "due_date": "2026-12-01",
                    **overrides}, run_id)
    return call_id


def _started(call_id: str = "sam-1", **options: object) -> int:
    return lq.start_pursuit(_call(call_id), "David Wood", **options)


def _ready(pursuit_id: int, cost: float = 0.0) -> dict:
    """Let the worker take the queued step and save it, as the worker will."""
    step = lq.claim_next_step()
    assert step is not None and step["pursuit_id"] == pursuit_id
    assert lq.finish_step(step["id"], summary="Key points", files=[{"name": "Discovery.docx", "id": "f1"}], cost_usd=cost)
    return lq.get_step(step["id"])


def _kinds(pursuit_id: int) -> list[str]:
    return [e["kind"] for e in lq.pursuit_events(pursuit_id)]


# ------------------------------------------------------------------------------ starting

def test_start_the_draft_queues_discovery_and_records_who_started_it(ledger_db: str) -> None:
    pursuit_id = _started(format="white paper", mode="semi_auto", direction="Lead with Echo C2",
                          collaborators=["Shaun Jones"], builds_on=[{"id": "d1", "name": "C2 prototype"}])
    pursuit = lq.get_pursuit(pursuit_id)
    assert pursuit is not None
    assert (pursuit["call_id"], pursuit["owner"], pursuit["state"], pursuit["current_step"]) == ("sam-1", "David Wood", "working",
                                                                                                    "discovery")
    assert (pursuit["format"], pursuit["mode"], pursuit["direction"]) == ("white paper", "semi_auto", "Lead with Echo C2")
    assert json.loads(pursuit["collaborators"]) == ["Shaun Jones"]
    assert json.loads(pursuit["builds_on"]) == [{"id": "d1", "name": "C2 prototype"}]
    assert (pursuit["cost_usd"], pursuit["budget_usd"]) == (0, 200)
    assert lq.pursuit_for_call("sam-1")["id"] == pursuit_id

    [step] = lq.pursuit_steps(pursuit_id)
    assert (step["step"], step["attempt"], step["state"], step["requested_by"]) == ("discovery", 1, "queued", "David Wood")
    [event] = lq.pursuit_events(pursuit_id)
    assert (event["who"], event["kind"], event["text"]) == ("David Wood", "started", "Started the draft: white paper, Semi-Auto")


def test_the_defaults_are_manual_and_a_200_dollar_cap(ledger_db: str) -> None:
    pursuit = lq.get_pursuit(_started())
    assert (pursuit["mode"], pursuit["budget_usd"], pursuit["collaborators"], pursuit["builds_on"]) == ("manual", 200, None, None)


def test_a_call_is_pursued_once(ledger_db: str) -> None:
    _started()
    with pytest.raises(lq.PursuitRefused, match="already has a draft, started by David Wood"):
        lq.start_pursuit("sam-1", "Shaun Jones")


def test_a_call_marked_not_relevant_or_unknown_is_refused(ledger_db: str) -> None:
    _call("sam-2")
    lq.set_human("sam-2", "not_relevant", "Shaun Jones")
    with pytest.raises(lq.PursuitRefused, match="marked Not relevant"):
        lq.start_pursuit("sam-2", "David Wood")
    with pytest.raises(lq.PursuitRefused, match="No call"):
        lq.start_pursuit("sam-404", "David Wood")
    with pytest.raises(ValueError, match="unknown mode"):
        lq.start_pursuit(_call("sam-3"), "David Wood", mode="sometimes")
    assert lq.list_pursuits() == []


def test_a_working_steps_phase_and_spend_are_kept_and_a_saved_one_is_left_alone(ledger_db: str) -> None:
    """PRO-927: the worker records where a running step has got to; once the step is saved, nothing changes it."""
    _started()
    step = lq.claim_next_step()
    assert lq.step_phase(step["id"], "discovery", 2, 3)
    assert lq.step_spent(step["id"], 0.012, [{"label": "discovery", "seconds": 41.5, "cost": 0.012}])
    row = lq.get_step(step["id"])
    assert (row["phase"], row["phase_index"], row["phase_count"]) == ("discovery", 2, 3)
    assert row["spent_usd"] == pytest.approx(0.012) and row["phase_at"]
    assert json.loads(row["phases"]) == [{"label": "discovery", "seconds": 41.5, "cost": 0.012}]
    assert lq.finish_step(step["id"], summary="Done", cost_usd=0.012)
    assert not lq.step_phase(step["id"], "too late", 3, 3)   # saved: its progress is over
    assert not lq.step_spent(step["id"], 1.0, [])
    assert (lq.get_step(step["id"])["phase"], lq.get_step(step["id"])["spent_usd"]) == ("discovery", pytest.approx(0.012))


def test_an_umbrella_or_an_announcement_is_refused(ledger_db: str) -> None:
    """PRO-922: an umbrella's calls are drafted one by one, and an announcement has nothing to submit yet."""
    lq.set_listing(_call("afwerx-umbrella"), "Umbrella")
    with pytest.raises(lq.PursuitRefused, match="This is an umbrella: start the draft on one of its calls."):
        lq.start_pursuit("afwerx-umbrella", "David Wood")
    lq.set_listing(_call("sam-forecast"), "Announcement")
    with pytest.raises(lq.PursuitRefused, match="This is an announcement: there is nothing to submit yet."):
        lq.start_pursuit("sam-forecast", "David Wood")
    assert lq.list_pursuits() == []
    lq.set_listing(_call("sam-call"), "Call")
    assert lq.get_pursuit(lq.start_pursuit("sam-call", "David Wood"))["state"] == "working"


# ------------------------------------------------------------------------------ the worker

def test_the_worker_claims_the_oldest_queued_step_once(ledger_db: str) -> None:
    first, second = _started("sam-1"), _started("sam-2")
    claimed = lq.claim_next_step()
    assert claimed is not None
    assert (claimed["pursuit_id"], claimed["state"]) == (first, "working") and claimed["started_at"]
    assert lq.claim_next_step()["pursuit_id"] == second
    assert lq.claim_next_step() is None


def test_finishing_saves_the_work_and_adds_its_cost(ledger_db: str) -> None:
    pursuit_id = _started()
    step = _ready(pursuit_id, cost=1.25)
    assert step["state"] == "ready" and step["finished_at"] and step["summary"] == "Key points"
    assert json.loads(step["files"]) == [{"name": "Discovery.docx", "id": "f1"}]
    assert step["cost_usd"] == 1.25 and lq.get_pursuit(pursuit_id)["cost_usd"] == 1.25
    assert _kinds(pursuit_id) == ["started", "step_saved"]
    assert not lq.finish_step(step["id"], summary="again")      # only a working step can be saved


def test_task_states_change_only_while_the_step_works(ledger_db: str) -> None:
    pursuit_id = _started()
    step = lq.claim_next_step()
    assert lq.set_task_states(step["id"], {"recheck_page": "done", "attachments": "working"})
    assert json.loads(lq.get_step(step["id"])["task_states"])["attachments"] == "working"
    lq.finish_step(step["id"])
    assert not lq.set_task_states(step["id"], {"recheck_page": "done"})
    assert lq.get_pursuit(pursuit_id)["state"] == "working"


def test_a_failed_step_keeps_its_error_and_retries_as_a_new_attempt(ledger_db: str) -> None:
    pursuit_id = _started()
    step = lq.claim_next_step()
    assert lq.fail_step(step["id"], "The call page did not load", cost_usd=0.4)
    failed = lq.get_step(step["id"])
    assert (failed["state"], failed["error"]) == ("failed", "The call page did not load")
    assert lq.get_pursuit(pursuit_id)["cost_usd"] == 0.4

    retry = lq.retry_step(step["id"], "David Wood")
    assert retry is not None
    assert lq.retry_step(step["id"], "David Wood") is None       # a second click does not queue a third attempt
    again = lq.get_step(retry)
    assert (again["step"], again["attempt"], again["state"]) == ("discovery", 2, "queued")
    assert lq.get_step(step["id"])["state"] == "failed"
    assert _kinds(pursuit_id) == ["started", "failed", "retried"]


def test_budget_reached_blocks_the_step_until_someone_retries(ledger_db: str) -> None:
    pursuit_id = _started()
    step = lq.claim_next_step()
    assert lq.block_step(step["id"], "budget reached")
    blocked = lq.get_step(step["id"])
    assert (blocked["state"], blocked["error"]) == ("blocked", "budget reached")
    assert lq.claim_next_step() is None
    assert lq.retry_step(step["id"], "David Wood") is not None
    assert lq.claim_next_step()["attempt"] == 2
    assert "blocked" in _kinds(pursuit_id)


# ------------------------------------------------------------------------------ the owner

def test_approving_a_step_queues_the_next_one(ledger_db: str) -> None:
    pursuit_id = _started()
    discovery = _ready(pursuit_id)
    following = lq.approve_step(discovery["id"], "David Wood", note="Looks right")
    assert following is not None
    approved = lq.get_step(discovery["id"])
    assert (approved["state"], approved["decision"], approved["decided_by"], approved["decision_note"]) == (
        "approved", "approved", "David Wood", "Looks right")
    nxt = lq.get_step(following)
    assert (nxt["step"], nxt["attempt"], nxt["state"]) == ("summary", 1, "queued")
    assert lq.get_pursuit(pursuit_id)["current_step"] == "summary"
    assert _kinds(pursuit_id)[-1] == "approved"


def test_a_stale_or_repeated_approval_is_refused(ledger_db: str) -> None:
    pursuit_id = _started()
    queued = lq.pursuit_steps(pursuit_id)[0]
    assert lq.approve_step(queued["id"], "David Wood") is None                  # nothing to approve yet
    step = _ready(pursuit_id)
    assert lq.approve_step(step["id"], "David Wood", expected_updated_at="2000-01-01T00:00:00Z") is None
    assert lq.get_step(step["id"])["state"] == "ready"
    assert lq.approve_step(step["id"], "David Wood", expected_updated_at=step["updated_at"]) is not None
    assert lq.approve_step(step["id"], "Shaun Jones") is None
    assert [s["step"] for s in lq.pursuit_steps(pursuit_id)] == ["discovery", "summary"]


def test_asking_for_changes_redoes_the_step_with_the_note(ledger_db: str) -> None:
    pursuit_id = _started()
    step = _ready(pursuit_id)
    with pytest.raises(ValueError, match="note"):
        lq.ask_changes(step["id"], "David Wood", " ")
    redo = lq.ask_changes(step["id"], "David Wood", "Add the parent BAA")
    assert redo is not None
    assert lq.get_step(step["id"])["state"] == "changes_asked"
    again = lq.get_step(redo)
    assert (again["step"], again["attempt"], again["state"], again["request_note"]) == ("discovery", 2, "queued",
                                                                                        "Add the parent BAA")
    assert lq.ask_changes(step["id"], "David Wood", "twice") is None
    assert lq.latest_steps(pursuit_id)["discovery"]["id"] == redo


def test_the_gate_takes_go_or_go_with_conditions(ledger_db: str) -> None:
    pursuit_id = _started()
    for _ in range(4):                                   # discovery, summary, alignment, requirements
        step = _ready(pursuit_id)
        with pytest.raises(ValueError):
            lq.approve_step(step["id"], "David Wood", decision="go")
        lq.approve_step(step["id"], "David Wood")
    gate = _ready(pursuit_id)
    assert gate["step"] == "go_no_go"
    with pytest.raises(ValueError):
        lq.approve_step(gate["id"], "David Wood", decision="approved")
    outline = lq.approve_step(gate["id"], "David Wood", decision="go_with_conditions", note="Name the partner first")
    assert lq.get_step(gate["id"])["decision"] == "go_with_conditions"
    assert lq.get_step(outline)["step"] == "outline"
    assert _kinds(pursuit_id)[-1] == "go_with_conditions"


GATE_STEPS = {"manual": set(lq.STEPS), "auto": {"submit"},
              "semi_auto": {"alignment", "go_no_go", "outline", "reviews", "final", "submit"}}


@pytest.mark.parametrize("mode", lq.MODES)
def test_each_mode_stops_where_david_said(mode: str) -> None:
    """PRO-969 (David, 10 Dec 2026): Manual after every step; Semi-Auto after each color team review (Blue at Alignment,
    Pink at the Outline, Red and Gold at Reviews, White glove at Final checks), at Go or no-go and at Submit; Auto only at
    Submit when the brief says go."""
    content = {"go_no_go": {"recommendation": "go"}, "reviews": {"gold_team": {"recommendation": "fix_first"}}}
    stops = {step for step in lq.STEPS if lq.needs_owner({"step": step, "content": json.dumps(content.get(step, {}))}, mode)}
    assert stops == GATE_STEPS[mode]


@pytest.mark.parametrize(("step", "content", "waits"), [
    ("go_no_go", {"recommendation": "go"}, False),
    ("go_no_go", {"recommendation": "go_with_conditions"}, False),
    ("go_no_go", {"recommendation": "no_go"}, True),
    ("go_no_go", {"recommendation": None}, True),             # a brief nobody could read is the owner's to read
    ("go_no_go", None, True),
    ("reviews", {"gold_team": {"recommendation": "no_bid"}}, True),
    ("reviews", {"gold_team": {"recommendation": "submit"}}, False),
    ("reviews", {"gold_team": None}, False),
])
def test_auto_stops_when_the_work_says_not_to_bid(step: str, content: dict[str, object] | None, waits: bool) -> None:
    saved = None if content is None else json.dumps(content)
    assert lq.needs_owner({"step": step, "content": saved}, "auto") is waits


def test_a_draft_from_before_the_modes_keeps_what_its_approval_setting_meant() -> None:
    assert lq.draft_mode({"mode": None, "approval_mode": "every_step"}) == "manual"
    assert lq.draft_mode({"mode": None, "approval_mode": "key_gates"}) == "semi_auto"
    assert lq.draft_mode({"mode": "auto", "approval_mode": "key_gates"}) == "auto"


def test_the_owner_changes_the_mode_at_any_step(ledger_db: str) -> None:
    pursuit_id = _started()
    _ready(pursuit_id)
    assert lq.set_mode(pursuit_id, "auto", "David Wood") is True
    assert lq.get_pursuit(pursuit_id)["mode"] == "auto"
    assert [(e["who"], e["text"]) for e in lq.pursuit_events(pursuit_id) if e["kind"] == "mode"] == [
        ("David Wood", "Mode: Auto, was Manual")]
    assert lq.set_mode(pursuit_id, "auto", "David Wood") is False          # already there: nothing to record
    with pytest.raises(ValueError, match="unknown mode"):
        lq.set_mode(pursuit_id, "sometimes", "David Wood")
    lq.close_pursuit(pursuit_id, "David Wood")
    assert lq.set_mode(pursuit_id, "manual", "David Wood") is False        # only a draft being worked


def test_the_worker_goes_on_only_from_the_steps_a_mode_does_not_stop_at(ledger_db: str) -> None:
    _ready(_started())                                                    # a Manual draft waiting for its owner
    _call("sam-2")
    semi = lq.start_pursuit("sam-2", "David Wood", mode="semi_auto")
    step = _ready(semi)
    assert [s["id"] for s in lq.steps_to_go_on()] == [step["id"]]          # never the Manual draft's
    assert lq.approve_step(step["id"], lq.auto_approver("semi_auto")) is not None
    assert lq.get_step(step["id"])["decided_by"] == "worker (Semi-Auto)"
    event = lq.pursuit_events(semi)[-1]
    assert (event["kind"], event["text"]) == ("auto_approved", "Discovery approved automatically (Semi-Auto)")
    assert lq.steps_to_go_on() == []


def test_an_approval_carries_the_direction_and_the_conditions_as_the_owners_click_does(ledger_db: str) -> None:
    pursuit_id = _started(mode="auto")
    by = lq.auto_approver("auto")
    for name in ("discovery", "summary"):
        lq.approve_step(_ready(pursuit_id)["id"], by)
    lq.approve_step(_ready(pursuit_id)["id"], by, direction="Lead with Echo-EDGE")          # Alignment
    assert lq.get_pursuit(pursuit_id)["direction"] == "Lead with Echo-EDGE"
    lq.approve_step(_ready(pursuit_id)["id"], by)                                           # Requirements and checklist
    lq.save_checklist(pursuit_id, [{"part": "documents", "text": "White paper PDF"}], "requirements")
    gate = _ready(pursuit_id)
    lq.approve_step(gate["id"], by, decision="go_with_conditions", conditions=["Register by 11 Dec", " ", "Run the benchmark"])
    assert (lq.get_step(gate["id"])["decision"], lq.get_step(gate["id"])["decision_note"]) == (
        "go_with_conditions", "Register by 11 Dec\nRun the benchmark")
    added = [c for c in lq.checklist(pursuit_id) if c["origin"] == "condition"]
    assert [(c["text"], c["part"], c["source"], c["owner"], c["done"]) for c in added] == [
        ("Register by 11 Dec", "inputs", "Go with conditions", "David Wood", 0),
        ("Run the benchmark", "inputs", "Go with conditions", "David Wood", 0)]
    assert [e["text"] for e in lq.pursuit_events(pursuit_id) if e["kind"] in ("direction", "go_with_conditions")] == [
        "Direction: Lead with Echo-EDGE", "Go with conditions, as the brief recommends (Auto)"]


def test_retry_keeps_the_note_of_the_redo_it_repeats(ledger_db: str) -> None:
    """A redo cut off by a restart used to run again without what the owner had asked for."""
    pursuit_id = _started()
    first = _ready(pursuit_id)
    redo = lq.ask_changes(first["id"], "David Wood", "Check the topic page")
    lq.claim_next_step()
    lq.fail_step(redo, "The worker stopped while it worked on this step. Retry runs it again.")
    again = lq.retry_step(redo, "David Wood")
    assert lq.get_step(again)["request_note"] == "Check the topic page"


def test_a_note_is_removed_by_its_author_or_the_owner_and_stays_in_the_history(ledger_db: str) -> None:
    """PRO-971: a note added twice or in error was in every later prompt for good."""
    pursuit_id = _started()
    for who, text in (("David Wood", "The benchmark is due 18 Dec"), ("Shaun Jones", "Ask the program office"), ("Shaun Jones", "The BAA link")):
        lq.add_event(pursuit_id, who, "material", text)
    ids = [e["id"] for e in lq.pursuit_events(pursuit_id) if e["kind"] == "material"]
    assert lq.remove_material(ids[0], "Shaun Jones") is False          # someone else's
    assert lq.remove_material(ids[1], "Shaun Jones") is True           # their own
    assert lq.remove_material(ids[2], "David Wood") is True            # the owner may remove any
    assert lq.remove_material(ids[2], "David Wood") is False           # once
    events = lq.pursuit_events(pursuit_id)
    assert [e["text"] for e in events if e["kind"] == "material"] == ["The benchmark is due 18 Dec"]
    assert [e["text"] for e in events if e["kind"] == "material_off"] == ["Ask the program office", "The BAA link"]
    assert [(e["who"], e["text"]) for e in events if e["kind"] == "material_removed"] == [
        ("Shaun Jones", "Removed added material: Ask the program office"), ("David Wood", "Removed added material: The BAA link")]
    lq.close_pursuit(pursuit_id, "David Wood")
    assert lq.remove_material(ids[0], "David Wood") is False           # a draft no longer worked keeps what it had


def test_submit_is_not_approved_like_a_step(ledger_db: str) -> None:
    assert lq.STEPS[-1] == "submit" and lq.next_step("final") == "submit" and lq.next_step("submit") is None
    pursuit_id = _started()
    for _ in range(10):
        lq.approve_step(_ready(pursuit_id)["id"], "David Wood", decision=None)
    submit = _ready(pursuit_id)
    assert submit["step"] == "submit"
    with pytest.raises(ValueError, match="Mark submitted"):
        lq.approve_step(submit["id"], "David Wood")


def test_no_go_stops_the_pursuit(ledger_db: str) -> None:
    pursuit_id = _started()
    step = _ready(pursuit_id)
    assert lq.no_go(step["id"], "David Wood", "Needs a cleared facility; ask again if they drop it")
    stopped = lq.get_step(step["id"])
    assert (stopped["state"], stopped["decision"]) == ("stopped", "no_go")
    assert lq.get_pursuit(pursuit_id)["state"] == "no_go"
    assert lq.claim_next_step() is None and _kinds(pursuit_id)[-1] == "no_go"
    assert not lq.no_go(step["id"], "David Wood", "again")


def test_no_go_is_only_offered_up_to_the_gate(ledger_db: str) -> None:
    pursuit_id = _started()
    for _ in range(4):
        lq.approve_step(_ready(pursuit_id)["id"], "David Wood")
    lq.approve_step(_ready(pursuit_id)["id"], "David Wood", decision="go")
    outline = _ready(pursuit_id)
    with pytest.raises(ValueError, match="no-go"):
        lq.no_go(outline["id"], "David Wood", "too late")
    with pytest.raises(ValueError, match="reason"):
        lq.no_go(lq.pursuit_steps(pursuit_id)[0]["id"], "David Wood", "")


def test_closing_stops_waiting_steps_and_the_worker_stops_its_own(ledger_db: str) -> None:
    first, second = _started("sam-1"), _started("sam-2")
    working = lq.claim_next_step()                       # the first pursuit's Discovery, now working
    assert lq.close_pursuit(first, "David Wood", "Partner pulled out")
    assert lq.get_pursuit(first)["state"] == "closed"
    assert not lq.close_pursuit(first, "David Wood")
    assert not lq.finish_step(working["id"], summary="late")       # the worker cannot save into a closed pursuit
    assert lq.stop_step(working["id"], cost_usd=0.3)
    assert lq.get_step(working["id"])["state"] == "stopped" and lq.get_pursuit(first)["cost_usd"] == 0.3

    assert lq.close_pursuit(second, "David Wood")        # its Discovery is still queued
    assert [s["state"] for s in lq.pursuit_steps(second)] == ["stopped"]
    assert lq.claim_next_step() is None
    assert [p["state"] for p in lq.list_pursuits(["closed"])] == ["closed", "closed"]


def test_events_are_kept_in_order_with_who_and_when(ledger_db: str) -> None:
    pursuit_id = _started()
    lq.add_event(pursuit_id, "Shaun Jones", "material", "https://example.invalid/parent-baa.pdf")
    with pytest.raises(ValueError):
        lq.add_event(pursuit_id, "Shaun Jones", "gossip", "x")
    events = lq.pursuit_events(pursuit_id)
    assert [(e["who"], e["kind"]) for e in events] == [("David Wood", "started"), ("Shaun Jones", "material")]
    assert all(e["at"] for e in events)


# --------------------------------------------------------------------- the worker's helpers (PRO-577)

def test_the_worker_beats_in_the_workers_table(ledger_db: str) -> None:
    assert lq.get_worker("worker") is None
    lq.worker_started("worker")
    first = lq.get_worker("worker")
    assert (first["state"], first["doing"]) == ("idle", None) and first["started_at"] == first["seen_at"]
    lq.worker_beat("worker", "working", "Discovery (pursuit 1)")
    beat = lq.get_worker("worker")
    assert (beat["state"], beat["doing"], beat["started_at"]) == ("working", "Discovery (pursuit 1)", first["started_at"])
    lq.worker_beat("worker", "stopped")
    assert (lq.get_worker("worker")["state"], lq.get_worker("worker")["doing"]) == ("stopped", None)
    with pytest.raises(ValueError):
        lq.worker_beat("worker", "asleep")


def test_a_step_blocked_mid_way_keeps_what_it_cost(ledger_db: str) -> None:
    pursuit_id = _started()
    step = lq.claim_next_step()
    assert lq.block_step(step["id"], "budget reached", cost_usd=1.25)
    blocked = lq.get_step(step["id"])
    assert (blocked["state"], blocked["error"], blocked["cost_usd"]) == ("blocked", "budget reached", 1.25)
    assert lq.get_pursuit(pursuit_id)["cost_usd"] == 1.25


def test_working_steps_are_listed_for_the_worker_to_recover(ledger_db: str) -> None:
    _started("sam-1"), _started("sam-2")
    claimed = lq.claim_next_step()
    assert [s["id"] for s in lq.steps_in_state("working")] == [claimed["id"]]
    assert len(lq.steps_in_state("queued")) == 1


def test_discovery_sets_when_the_result_is_expected(ledger_db: str) -> None:
    pursuit_id = _started()
    assert lq.set_result_expected(pursuit_id, "2027-03-01", "Section 6.2: selections within 90 days of the close")
    pursuit = lq.get_pursuit(pursuit_id)
    assert (pursuit["result_expected_by"], pursuit["result_expected_source"]) == (
        "2027-03-01", "Section 6.2: selections within 90 days of the close")
    with pytest.raises(ValueError):
        lq.set_result_expected(pursuit_id, "1 March 2027", "words")
    lq.close_pursuit(pursuit_id, "David Wood")
    assert not lq.set_result_expected(pursuit_id, "2027-04-01", "later")


# ------------------------------------------------------------------------------ sending a draft back (PRO-976)

def _to(pursuit_id: int, last: str) -> dict:
    """Every step before `last` saved and approved by the owner, then `last` saved and waiting."""
    for step in lq.STEPS[:lq.STEPS.index(last)]:
        lq.approve_step(_ready(pursuit_id)["id"], "David Wood", decision="go" if step == "go_no_go" else None)
    return _ready(pursuit_id)


def test_the_owner_sends_a_draft_back_to_a_step_it_has_passed(ledger_db: str) -> None:
    """David, 10 Dec 2026, with a draft at Submit that nothing could take back: "Yes, right after the rounds"."""
    pursuit_id = _started()
    waiting = _to(pursuit_id, "submit")
    lq.set_review_stage(pursuit_id, "white_glove", "worker")
    redo = lq.send_back(pursuit_id, "reviews", "David Wood", " Use the benchmark results ", waiting_id=waiting["id"])
    steps = {(s["step"], s["attempt"]): s for s in lq.pursuit_steps(pursuit_id)}
    again = steps[("reviews", 2)]
    assert (again["id"], again["state"], again["requested_by"], again["request_note"]) == (redo, "queued", "David Wood", "Use the benchmark results")
    assert lq.get_pursuit(pursuit_id)["current_step"] == "reviews"
    closed = steps[("submit", 1)]                                                   # what waited is closed as sent back
    assert (closed["state"], closed["decision"], closed["decided_by"], closed["decision_note"]) == (
        "changes_asked", "sent_back", "David Wood", "Use the benchmark results")
    assert {steps[(s, 1)]["state"] for s in ("reviews", "final")} == {"approved"}    # earlier decisions stay as they were
    events = lq.pursuit_events(pursuit_id)
    assert [(e["kind"], e["text"], e["step_id"]) for e in events[-2:]] == [
        ("sent_back", "Sent back to Reviews: Use the benchmark results", redo), ("stage", "Review stage: Pink team", None)]
    assert lq.get_pursuit(pursuit_id)["review_stage"] == "pink"                      # the Red, Gold and White glove look again
    for step in ("reviews", "final"):                                                # and the draft runs forward again
        lq.approve_step(_ready(pursuit_id)["id"], "David Wood")
    assert [(s["step"], s["attempt"]) for s in lq.pursuit_steps(pursuit_id)][-3:] == [("reviews", 2), ("final", 2), ("submit", 2)]


def test_a_draft_goes_back_from_a_step_that_failed_or_met_the_cap(ledger_db: str) -> None:
    pursuit_id = _started()
    _to(pursuit_id, "requirements")
    lq.approve_step(lq.pursuit_steps(pursuit_id)[-1]["id"], "David Wood")
    gate = lq.claim_next_step()
    lq.fail_step(gate["id"], "the model refused")
    assert lq.send_back(pursuit_id, "alignment", "David Wood", "Another angle")
    assert (lq.get_step(gate["id"])["state"], lq.get_step(gate["id"])["decision"]) == ("failed", "sent_back")
    assert lq.retry_step(gate["id"], "David Wood") is None                           # it runs again after Alignment, not by itself


def test_a_draft_does_not_go_back_while_the_worker_is_on_it_or_to_a_step_it_has_not_passed(ledger_db: str) -> None:
    pursuit_id = _started()
    waiting = _to(pursuit_id, "outline")
    assert lq.send_back(pursuit_id, "outline", "David Wood", "x") is None             # where it waits: Ask for changes
    assert lq.send_back(pursuit_id, "reviews", "David Wood", "x") is None             # not passed yet
    assert lq.send_back(pursuit_id, "alignment", "David Wood", "x", waiting_id=waiting["id"] - 1) is None   # a page out of date
    for step in ("submit", "lunch"):
        with pytest.raises(ValueError, match="no step to send a draft back to"):
            lq.send_back(pursuit_id, step, "David Wood", "x")
    with pytest.raises(ValueError, match="needs a note"):
        lq.send_back(pursuit_id, "alignment", "David Wood", "  ")
    lq.approve_step(waiting["id"], "David Wood")
    assert lq.send_back(pursuit_id, "alignment", "David Wood", "x") is None           # queued: the worker has it next
    lq.claim_next_step()
    assert lq.send_back(pursuit_id, "alignment", "David Wood", "x") is None           # and working
    lq.close_pursuit(pursuit_id, "David Wood")
    assert lq.send_back(pursuit_id, "alignment", "David Wood", "x") is None
    assert [e["kind"] for e in lq.pursuit_events(pursuit_id)].count("sent_back") == 0


@pytest.mark.parametrize(("step", "stage"), [("summary", None), ("alignment", None), ("outline", "blue"), ("compliance", "pink"),
                                             ("reviews", "pink"), ("final", "gold")])
def test_the_review_stage_goes_back_to_the_last_gate_before_the_step(ledger_db: str, step: str, stage: str | None) -> None:
    pursuit_id = _started()
    _to(pursuit_id, "submit")
    lq.set_review_stage(pursuit_id, "white_glove", "worker")
    assert lq.send_back(pursuit_id, step, "David Wood", "x")
    assert lq.get_pursuit(pursuit_id)["review_stage"] == stage


def test_requirements_set_target_dates_and_the_checklist(ledger_db: str) -> None:
    pursuit_id = _started()
    assert lq.set_target_dates(pursuit_id, {"submit_by": "2026-11-30", "outline": "2026-11-10"})
    assert json.loads(lq.get_pursuit(pursuit_id)["target_dates"]) == {"submit_by": "2026-11-30", "outline": "2026-11-10"}
    items = [
        {"part": "registrations", "text": "SAM.gov registration active, UEI and CAGE", "source": "per BAA 3.1", "owner": "David Wood",
         "due_date": "2026-11-20", "done": True},
        {"part": "documents", "text": "Technical Volume: 20 pages max, PDF", "source": "per BAA 5.4", "owner": "Claude",
         "due_date": None, "done": False},
    ]
    assert lq.save_checklist(pursuit_id, items, "requirements") == 2
    saved = lq.checklist(pursuit_id)
    assert [(i["part"], i["position"], i["done"], i["origin"]) for i in saved] == [
        ("registrations", 0, 1, "requirements"), ("documents", 1, 0, "requirements")]
    assert saved[0]["done_by"] == lq.WORKER and saved[1]["done_by"] is None

    # A redo replaces the open items it wrote and keeps what was ticked, without repeating it.
    redo = [items[0], {"part": "submission", "text": "Portal login tested", "source": None, "owner": "David Wood",
                       "due_date": "2026-11-29", "done": False}]
    assert lq.save_checklist(pursuit_id, redo, "requirements") == 1
    assert [(i["text"], i["position"]) for i in lq.checklist(pursuit_id)] == [
        ("SAM.gov registration active, UEI and CAGE", 0), ("Portal login tested", 1)]
    with pytest.raises(ValueError):
        lq.save_checklist(pursuit_id, [{"part": "snacks", "text": "x"}], "requirements")


def test_clash_checks_find_the_same_title_and_other_pursued_calls(ledger_db: str) -> None:
    _call("sam-1", title="Edge AI for C2")
    _call("ssc-9", title="  edge ai for c2 ", portal="ssc_front_door")
    _call("sam-2", title="Something else")
    assert [c["id"] for c in lq.calls_titled("Edge AI for C2", exclude_id="sam-1")] == ["ssc-9"]
    lq.set_human("sam-2", "pursue", "Shaun Jones")
    assert [c["id"] for c in lq.pursued_calls(exclude_id="sam-1")] == ["sam-2"]


# ------------------------------------------------------------- reviews and the AI slop check (phase 8a)

SCAN = {"band": "light", "confidence": "full", "points": 2.5, "words": 420, "thresholds": {"calibrated": False},
        "families": {}, "findings": [], "hot_paragraphs": []}


def test_each_scan_of_a_draft_is_kept_with_its_verdict(ledger_db: str) -> None:
    pursuit_id = _started()
    step = lq.claim_next_step()
    scan_id = lq.save_slop_scan(pursuit_id, step["id"], "draft_v1.md", SCAN, verdict="Ready: band light (provisional)",
                                ready=True, fixed_count=2, text="line one\nline two")
    row = lq.latest_slop_scan(pursuit_id)
    assert (row["id"], row["draft_name"], row["band"], row["points"], row["confidence"], row["words"]) == (
        scan_id, "draft_v1.md", "light", 2.5, "full", 420)
    assert (row["provisional"], row["ready"], row["fixed_count"], row["verdict"]) == (1, 1, 2, "Ready: band light (provisional)")
    assert json.loads(row["result_json"])["band"] == "light" and row["text_lines"] == "line one\nline two"
    lq.save_slop_scan(pursuit_id, step["id"], "draft_v2.md", {**SCAN, "words": 120, "thresholds": {"calibrated": True}},
                      verdict="Not ready: band light", ready=False, fixed_count=0, text="short")
    newest = lq.latest_slop_scan(pursuit_id)
    assert (newest["draft_name"], newest["band"], newest["provisional"]) == ("draft_v2.md", None, 0)   # no band under 150 words


def test_a_reviewers_change_is_decided_once(ledger_db: str) -> None:
    _started()
    step = lq.claim_next_step()
    first = lq.add_step_changes(step["id"], "evaluator_1", [
        {"section": "1. Approach", "before": "We will try.", "after": "We will deliver X by month 3.", "reason": "Vague"}])
    second = lq.add_step_changes(step["id"], "leadership", [
        {"section": "2. Team", "before": "a", "after": "b", "reason": "c"},
        {"section": "3. Cost", "before": "d", "after": "e", "reason": "f"}])
    assert len(first) == 1 and len(second) == 2
    assert lq.decide_change(first[0], "David Wood", "accepted")
    assert not lq.decide_change(first[0], "David Wood", "rejected")          # decided already
    assert lq.decide_change(second[0], "David Wood", "edited", edited_text="b, better")
    with pytest.raises(ValueError):
        lq.decide_change(second[1], "David Wood", "maybe")
    rows = lq.step_changes(step["id"])
    assert [(r["reviewer"], r["state"], r["edited_text"], r["decided_by"]) for r in rows] == [
        ("evaluator_1", "accepted", None, "David Wood"), ("leadership", "edited", "b, better", "David Wood"),
        ("leadership", "proposed", None, None)]
    assert lq.accept_open_changes(step["id"], lq.auto_approver("auto")) == 1
    assert [r["state"] for r in lq.step_changes(step["id"])] == ["accepted", "edited", "accepted"]


def test_worker_jobs_are_claimed_once_and_finished(ledger_db: str) -> None:
    pursuit_id = _started()
    job_id = lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    claimed = lq.claim_next_job()
    assert (claimed["id"], claimed["state"], claimed["kind"]) == (job_id, "working", "slop_scan")
    assert lq.claim_next_job() is None
    assert lq.finish_job(job_id, "done", "Ready: band light (provisional)")
    assert not lq.finish_job(job_id, "failed", "again")
    job = lq.get_job(job_id)
    assert (job["state"], job["result"]) == ("done", "Ready: band light (provisional)") and job["finished_at"]
    with pytest.raises(ValueError):
        lq.queue_job("make_coffee", pursuit_id, None, "David Wood")


def test_a_result_maps_to_the_registers_outcome_with_cancelled_as_no_award() -> None:
    assert [lq.register_outcome(r) for r in ("won", "lost", "withdrawn", "cancelled_by_agency")] == [
        "won", "lost", "withdrawn", "no_award"]
    assert lq.register_outcome(None) is None
    with pytest.raises(ValueError):
        lq.register_outcome("shortlisted")
