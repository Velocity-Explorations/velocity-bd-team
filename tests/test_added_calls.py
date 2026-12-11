"""A call a person adds on the dashboard (PRO-985): Ask Grok's assistant has both judges rate it, then it is tagged and
scored as a scan's new call is. The models are scripted; nothing here reaches Anthropic or xAI."""
from __future__ import annotations

import json
from typing import Any

import pytest

import run
from drafting import worker
from ledger import queries as lq
from tests.test_reviewer import FakeModel

ANSWER = "VERDICT: yes\nREASON: Software for operators.\nTAGS: Software\nMAIN WORK: Software\nSUMMARY: The command wants software."
TEXT = "The command wants an application that shows every radio net on one page. " * 60


def add(call_id: str = "vulcan-00000000-0000-0000-0000-000000000001", portal: str = "Vulcan SOF", by: str = "Dana Lee") -> int:
    """As the dashboard's form writes it (dashboard/lib/queries.ts, addCall)."""
    run_id = lq.start_run(portal, component="dashboard_manual")
    lq.upsert_call({"id": call_id, "portal": portal, "title": "Radio net display", "type": "RFI", "description": TEXT, "due_date": "2099-01-31",
                    "source_type": "manual", "extra": {"manual_added_by": by}}, run_id)
    lq.set_filter(call_id, "kept")
    lq.finish_run(run_id, "completed", {"added": 1})
    return lq.queue_job("judge_call", None, {"call_id": call_id}, by)


@pytest.fixture
def judges(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    models: dict[str, Any] = {"claude": FakeModel([ANSWER] * 3), "grok": FakeModel([ANSWER.replace("yes", "maybe")] * 3)}
    models["grok"].model = "grok-4.7"
    monkeypatch.setattr(run, "review_model", lambda: models["claude"])
    monkeypatch.setattr(run, "grok_model", lambda: models["grok"])
    monkeypatch.setattr(run, "grok_enabled", lambda: True)
    return models


def test_both_judges_rate_an_added_call_and_it_is_tagged(ledger_db: str, judges: dict[str, Any]) -> None:
    job_id = add()
    assert run.run_assistant(model=object(), max_questions=1, poll_s=0) == 0
    job = lq.get_job(job_id)
    assert job and (job["state"], job["result"]) == ("done", "Claude: yes; Grok: maybe.")
    row = lq.get_call("vulcan-00000000-0000-0000-0000-000000000001")
    assert row and (row["ai_verdict"], row["ai_summary"]) == ("yes", "The command wants software.")
    assert row["filter_result"] == "kept" and row["source_type"] == "manual"
    assert {judge: j["verdict"] for judge, j in lq.latest_judgments(row["id"]).items()} == {"claude": "yes", "grok": "maybe"}
    assert TEXT.strip() in judges["claude"].prompts[0]
    assert "Software" in lq.tags_on(row["id"])["claude"] and "RFI" in lq.tags_on(row["id"])["rule"]
    assert isinstance(json.loads(row["matched_keywords"] or "null"), list)   # the fit score reads them


def test_the_drafting_worker_leaves_a_call_to_judge_for_the_assistant(ledger_db: str, judges: dict[str, Any]) -> None:
    job_id = add()
    assert worker.work_once(generate=lambda *a, **k: "") is False
    assert lq.get_job(job_id)["state"] == "queued" and lq.claim_next_job() is None   # type: ignore[index]


def test_a_call_from_a_portal_nobody_scans_is_judged_too(ledger_db: str, judges: dict[str, Any]) -> None:
    job_id = add("added-0123456789abcdef", portal="Email from a program office")
    assert run.run_assistant(model=object(), max_questions=1, poll_s=0) == 0
    assert lq.get_job(job_id)["state"] == "done" and lq.get_call("added-0123456789abcdef")["ai_verdict"] == "yes"   # type: ignore[index]


def test_a_judge_that_does_not_answer_is_said_and_a_failure_does_not_stop_the_assistant(
        ledger_db: str, judges: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "grok_enabled", lambda: False)
    judges["claude"].script = [RuntimeError("down"), RuntimeError("down")]
    monkeypatch.setattr("review.reviewer.time.sleep", lambda s: None)
    first = add()
    assert run.run_assistant(model=object(), max_questions=1, poll_s=0) == 0
    assert lq.get_job(first)["result"] == "Claude did not answer; Grok did not answer."   # type: ignore[index]

    def broken() -> Any:
        raise RuntimeError("no key")

    monkeypatch.setattr(run, "review_model", broken)
    second, gone = add("added-1"), lq.queue_job("judge_call", None, {"call_id": "nothing"}, "Dana Lee")
    assert run.run_assistant(model=object(), max_questions=2, poll_s=0) == 0
    assert lq.get_job(second)["state"] == "failed" and "could not rate it" in lq.get_job(second)["result"]   # type: ignore[index]
    assert lq.get_job(gone)["result"] == "That call is no longer in the ledger."   # type: ignore[index]


def test_judging_the_open_calls_again_takes_an_added_call_nobody_judged(
        ledger_db: str, judges: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    add("added-1")
    assert run.rejudge_open() == 0
    assert "Claude judged 1 of 1 call(s); Grok judged 1 of 1." in capsys.readouterr().out
    assert lq.get_call("added-1")["ai_verdict"] == "yes"   # type: ignore[index]


def test_a_call_left_half_judged_waits_again_when_the_assistant_starts(ledger_db: str, judges: dict[str, Any]) -> None:
    job_id = add()
    taken = lq.claim_next_job(lq.ASSISTANT_JOBS)
    assert taken and taken["id"] == job_id and lq.get_job(job_id)["state"] == "working"   # type: ignore[index]
    assert run.run_assistant(model=object(), max_questions=1, poll_s=0) == 0
    assert lq.get_job(job_id)["state"] == "done"   # type: ignore[index]


def test_filtering_the_stored_calls_again_keeps_an_added_one(ledger_db: str, judges: dict[str, Any], capsys: pytest.CaptureFixture[str]) -> None:
    add()
    lq.set_review("vulcan-00000000-0000-0000-0000-000000000001", "yes", "Software.")
    lq.upsert_call({"id": "vulcan-00000000-0000-0000-0000-000000000001", "description": "Spare parts and repair."}, lq.start_run("x"))
    assert run.refilter() == 0
    assert lq.get_call("vulcan-00000000-0000-0000-0000-000000000001")["filter_result"] == "kept"   # type: ignore[index]
