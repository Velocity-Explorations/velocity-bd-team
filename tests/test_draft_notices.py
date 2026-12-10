"""A draft that needs its owner says so in Slack (PRO-974, David, 10 Dec 2026: "slack message in the #bd-team channel with the
owner tagged"): one message per stop in Semi-Auto and Auto, with why it stopped, what is still open in counts, and links; and
one heads-up when the rounds end with something the text should have fixed. It has its own switch, DRAFT_SLACK, so the cards
and the morning digest stay off."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

import run
from ledger import queries as lq
from slack import workspace
from tests.test_workspace_slack import FakeSlack, pursuit

NOW = datetime.now(timezone.utc)
LINK = "https://bd.example.invalid/proposals/sam-1"


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("SLACK_CHANNEL_ID", "C0TEAM")
    monkeypatch.setenv("DRAFT_SLACK", "on")
    monkeypatch.setenv("WORKSPACE_SLACK", "")
    monkeypatch.setenv("DASHBOARD_USERS", "David Wood=U0DAVID01, Shaun Jones=U0SHAUN01")
    monkeypatch.setenv("DASHBOARD_URL", "https://bd.example.invalid/")
    monkeypatch.setattr(workspace, "WORK_ROOT", tmp_path / "pursuits")


def _to(pursuit_id: int, last: str, content: dict[str, Any] | None = None) -> dict[str, Any]:
    """Every step before `last` saved and approved, then `last` saved with this content."""
    for step in lq.STEPS[:lq.STEPS.index(last) + 1]:
        row = lq.claim_next_step()
        assert row is not None and row["step"] == step, row
        assert lq.finish_step(row["id"], summary="- done", content=(content or {}) if step == last else {"document": "# x"})
        if step != last:
            lq.approve_step(row["id"], "worker (Auto)", decision="go" if step == "go_no_go" else None)
    return lq.latest_steps(pursuit_id)[last]


def _posts() -> tuple[list[str], dict[str, Any]]:
    slack = FakeSlack()
    done = workspace.drafts_needing_owners(slack, NOW)
    assert all(set(p) == {"channel", "text", "unfurl_links"} and p["channel"] == "C0TEAM" for p in slack.posts)
    return [p["text"] for p in slack.posts], done


def test_nothing_posts_until_it_is_switched_on(ledger_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    _to(pursuit("sam-1", mode="auto", card=False), "submit")
    monkeypatch.setenv("DRAFT_SLACK", "")
    monkeypatch.setenv("WORKSPACE_SLACK", "on")                              # the cards' switch is not this one
    assert _posts() == ([], {"off": True})


def test_a_draft_at_its_submission_packet_tags_its_owner_once_with_what_is_open(ledger_db: str) -> None:
    pursuit_id = pursuit("sam-1", mode="auto", card=False)
    first, later, past = (NOW.astimezone().date() + timedelta(days=n) for n in (2, 9, -3))
    lq.save_checklist(pursuit_id, [{"part": "inputs", "text": "Run the test", "owner": "Shaun Jones", "due_date": later.isoformat()},
                                   {"part": "inputs", "text": "Sign the letter", "owner": "David Wood", "due_date": first.isoformat()},
                                   {"part": "inputs", "text": "Done already", "owner": "David Wood", "due_date": past.isoformat(), "done": True}], "reviews")
    for step in lq.STEPS[:-2]:
        row = lq.claim_next_step()
        content = {"passes": [], "gold_team": {"recommendation": "fix_first", "blockers": ["No price"]}} if step == "reviews" else {}
        lq.finish_step(row["id"], content=content)
        lq.approve_step(row["id"], "worker (Auto)", decision="go" if step == "go_no_go" else None)
    row = lq.claim_next_step()
    lq.finish_step(row["id"], content={"unsupported": ["The test ran", "It is signed"], "color_team_review": {"text": "# Color Team Review", "done": 5, "of": 5},
                                       "placeholders": [{"kind": "NEEDS FACT", "text": "[NEEDS FACT: secret]"}] * 3})
    lq.approve_step(row["id"], "worker (Auto)")
    lq.finish_step(lq.claim_next_step()["id"], content={"document": "# The packet"})
    [text], done = _posts()
    assert text == ("<@U0DAVID01> *Edge AI sam-1* needs you: its submission packet is ready, and only you can submit it.\n"
                    "Still open: 1 finding in the text, 2 claims with no fact behind them, 2 tasks for a person, 3 placeholders to fill. "
                    f"Next due: {first.day} {first:%b}, 1 item.\n"
                    f"<{LINK}?step=submit|Open the draft>   <{LINK}?step=submit&view=review|Color Team Review>")
    assert "secret" not in text and "The test ran" not in text                # counts, never the proposal's words
    assert done == {"needs": 1, "rounds": 0}
    assert _posts() == ([], {"needs": 0, "rounds": 0})                        # once per stop
    assert [e["text"] for e in lq.pursuit_events(pursuit_id) if e["kind"] == "slack_needs_you"] == ["Posted to Slack: the draft needs David Wood"]


@pytest.mark.parametrize(("step", "content", "said"), [
    ("go_no_go", {"recommendation": "no_go"}, "its Go or no-go brief recommends No-go."),
    ("go_no_go", {}, "nobody could read what its Go or no-go brief recommends."),
    ("reviews", {"passes": [], "gold_team": {"recommendation": "no_bid", "blockers": []}}, "the Gold team says no-bid."),
])
def test_auto_stopping_early_says_why(ledger_db: str, step: str, content: dict[str, Any], said: str) -> None:
    _to(pursuit("sam-1", mode="auto", card=False), step, content)
    [text], _ = _posts()
    assert text.splitlines()[0] == f"<@U0DAVID01> *Edge AI sam-1* needs you: {said}"


def test_semi_auto_says_which_color_team_finished(ledger_db: str) -> None:
    _to(pursuit("sam-1", mode="semi_auto", card=False, owner="Shaun Jones"), "outline",
        {"pink_team": {"verdict": "gaps", "gaps": [{"requirement": "a"}, {"requirement": "b"}]}})
    [text], _ = _posts()
    assert text.startswith("<@U0SHAUN01> *Edge AI sam-1* needs you: the Outline is ready, and the Pink team found 2 gaps.")


def test_a_failed_step_and_the_cap_say_so(ledger_db: str) -> None:
    pursuit("sam-1", mode="auto", card=False)
    lq.fail_step(lq.claim_next_step()["id"], "discovery: the model refused this request")
    pursuit("sam-2", mode="semi_auto", card=False)
    lq.block_step(lq.claim_next_step()["id"], "budget reached", 200.0)
    first, second = _posts()[0]
    assert "needs you: Discovery failed and waits for Retry." in first and "refused" not in first
    assert "needs you: it has reached its $200 cap at Discovery." in second


def test_a_manual_draft_and_one_the_worker_goes_on_from_post_nothing(ledger_db: str) -> None:
    _to(pursuit("sam-1", card=False), "discovery")                            # its owner is at the page
    _to(pursuit("sam-2", mode="auto", card=False), "discovery")               # approved at the worker's next look
    assert _posts()[0] == []


def test_switching_it_on_does_not_post_the_stops_of_days_ago(ledger_db: str) -> None:
    from ledger.db import q, tx

    row = _to(pursuit("sam-1", mode="auto", card=False), "submit")
    with tx() as conn:
        q(conn, "UPDATE pursuit_steps SET finished_at = ? WHERE id = ?", ((NOW - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ"), row["id"]))
    assert _posts()[0] == []


def test_rounds_that_leave_a_problem_give_one_heads_up_while_the_draft_goes_on(ledger_db: str) -> None:
    pursuit_id = pursuit("sam-1", mode="auto", card=False)
    row = _to(pursuit_id, "outline", {"pink_team": {"verdict": "gaps", "gaps": [{"requirement": "a"}]}})
    lq.approve_step(row["id"], "worker (Auto)", note="after 3 rounds, 2 still open: a; b")
    [text], done = _posts()
    assert text == ("<@U0DAVID01> Heads-up on *Edge AI sam-1*: 2 problems the text should have fixed are still there after 3 rounds at the Outline. "
                    "The draft went on.\n"
                    f"<{LINK}?step=outline|Open the draft>")
    assert done == {"needs": 0, "rounds": 1} and _posts()[0] == []
    other = pursuit("sam-2", mode="auto", card=False)
    while (step := lq.claim_next_step())["pursuit_id"] != other:              # the first draft's queued step is not this one's
        lq.finish_step(step["id"], content={})
    lq.finish_step(step["id"], content={})
    lq.approve_step(step["id"], "worker (Auto)")                              # nothing left, so nothing to say
    assert _posts()[0] == []


def test_a_title_is_shortened_and_kept_from_reading_as_markup(ledger_db: str) -> None:
    assert workspace.short_title("R&D <now>") == "R&amp;D &lt;now&gt;"
    long = workspace.short_title("Accelerating " * 12)
    assert len(long) <= 93 and long.endswith("Accelerating...")


def test_the_people_come_from_the_dashboards_settings_when_the_pipeline_has_none(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DASHBOARD_USERS", "")
    local = tmp_path / ".env.local"
    local.write_text("AUTH_URL=x\nDASHBOARD_USERS=David Wood <david@example.invalid>=U0DAVID01, Lisa Hall\n", encoding="utf-8")
    monkeypatch.setattr(workspace, "DASHBOARD_ENV", local)
    assert workspace.slack_ids() == {"David Wood": "U0DAVID01"}
    monkeypatch.setattr(workspace, "DASHBOARD_ENV", tmp_path / "missing")
    assert workspace.slack_ids() == {}


def test_the_five_minute_job_posts_them_with_the_cards_off(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(workspace, "announce", lambda client=None: {"off": True})
    monkeypatch.setattr(workspace, "drafts_needing_owners", lambda client=None, now=None: {"needs": 1, "rounds": 0})
    assert run.workspace_notices() == 0
    said = capsys.readouterr().out
    assert "Drafts that need their owners: 1 needs, 0 rounds" in said and "Workspace notices in Slack are off" in said


def test_no_query_holds_a_percent_sign_that_postgres_takes_for_its_own() -> None:
    """The live ledger is Postgres, whose driver reads a % in the query's text as a placeholder; SQLite, here, does not."""
    import re

    assert not re.findall(r"LIKE '[^'?]*%", Path(lq.__file__).read_text(encoding="utf-8"))
