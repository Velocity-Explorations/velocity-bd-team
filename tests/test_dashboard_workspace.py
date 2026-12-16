"""The proposal workspace (PW1 to PW25, PRO-580), driven in a browser against a throwaway Postgres seeded with
pursuits, never the live ledger: these tests press Approve, Ask for changes, No-go and the rest.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine
container (Docker) and the built dashboard on port 8002 against it, and remove both at the end.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from ledger import migrate
from ledger import queries as lq

pytestmark = pytest.mark.skipif(not os.environ.get("WORKSPACE_TESTS"),
                                reason="set WORKSPACE_TESTS=1 (needs Docker and a built dashboard)")

REPO = Path(__file__).resolve().parent.parent
DASHBOARD = REPO / "dashboard"
DB_PORT, WEB_PORT = 55329, 8002
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones,Lisa Hall"


@contextmanager
def ledger() -> Iterator[None]:
    """The ledger helpers pointed at the throwaway database for a moment."""
    before = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = DB_URL
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = before


def _wait(check: Any, what: str, seconds: int = 90) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            if check():
                return
        except Exception:   # noqa: BLE001 (not up yet)
            pass
        time.sleep(1)
    raise RuntimeError(f"{what} did not come up within {seconds} seconds")


def _db_ready() -> bool:
    import psycopg

    with psycopg.connect(DB_URL, connect_timeout=3) as conn:
        return conn.execute("SELECT 1").fetchone() == (1,)


def _web_ready() -> bool:
    with urllib.request.urlopen(f"{WEB}/healthz", timeout=3) as response:
        return response.status == 200


def _kill(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=60)
    else:
        process.terminate()
    process.wait(timeout=30)


# ------------------------------------------------------------------------------ the seed

def _call(call_id: str, title: str) -> None:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": title, "type": "Sources Sought", "department": "DEPT OF THE ARMY",
                    "due_date": "2027-01-15", "url": f"https://example.invalid/{call_id}",
                    "description": "Seeded for the workspace tests."}, run_id)
    lq.set_human(call_id, "pursue", "David Wood")


def _saved(pursuit_id: int, step: str, summary: str = "- Found the notice\n- Attachments to fetch",
           content: dict[str, Any] | None = None, tasks: dict[str, str] | None = None,
           files: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """The worker takes the queued step and saves it ready, with what its screen shows."""
    row = lq.claim_next_step()
    assert row is not None and row["pursuit_id"] == pursuit_id and row["step"] == step, row
    if tasks:
        lq.set_task_states(row["id"], tasks)
    assert lq.finish_step(row["id"], summary=summary, cost_usd=0.05,
                          files=[{"name": f"{step} document", "local": f"pursuit-{pursuit_id}/{step}.md",
                                  "word": f"pursuit-{pursuit_id}/{step}.docx"}, *(files or [])],
                          content={"document": f"# {step}\nThe full text.", "question": f"Is the {step} right?", **(content or {})})
    return lq.get_step(row["id"])


REPORT = """# Color Team Review

**Workspace report**

## Where the proposal stands

**The Gold team recommends: fix first.** Still open: 1 task for a person.

| Team | What it read | Found | Verdict |
|---|---|---|---|
| Pink team | the plan | 2 | 2 gaps |

## Pink team: the plan

- Pass: Every section fits. 3 of 3 pages
- Nobody named the four elements
"""


def _through(pursuit_id: int, last: str) -> None:
    """Every step before `last` saved and approved, the gate as Go."""
    for step in lq.STEPS[:lq.STEPS.index(last)]:
        lq.approve_step(_saved(pursuit_id, step)["id"], "David Wood", decision="go" if step == "go_no_go" else None)


def _pursuit(call_id: str, title: str, **options: Any) -> int:
    _call(call_id, title)
    return lq.start_pursuit(call_id, "David Wood", format="White paper", collaborators=["Shaun Jones"], **options)


def _call_file(name: str, **values: Any) -> dict[str, Any]:
    return {"id": name, "name": name, "link": f"https://example.invalid/drive/{name.replace(' ', '-')}", "size": 0, "how": "", "why": "",
            "transcript": "", "origin": "", "characters": 900, "sent": 900, **values}


CALL_FILES = {"folder": "https://example.invalid/drive/00_solicitation", "note": "", "characters": 1_800, "to_fetch": [
    {"name": "Attachment 4", "url": "https://example.invalid/files/d/download", "why": "SAM.gov does not give it without a login"},
    {"name": "The topic DON27BZ02-NV099", "url": "https://example.invalid/topics", "why": "search DSIP's topics for DON27BZ02-NV099",
     "named": ["topic don27bz02 nv099"]}], "files": [
    _call_file("BAA preface.pdf", how="PDF, 50 pages", size=805_447, origin="SAM.gov"),
    _call_file("Pricing.xlsx", why="a spreadsheet. Save it as a PDF in the folder and the next step reads it", characters=0, sent=0),
    _call_file("Topic details.pdf", how="scanned PDF, read from its transcript", size=539_413, transcript="https://example.invalid/drive/transcript")]}


def seed() -> dict[str, int]:
    found: dict[str, int] = {}
    for key in ("approve", "stale", "changes", "material"):
        found[key] = _pursuit(f"ws-{key}", f"Workspace {key}")
        _saved(found[key], "discovery")
    found["failed"] = _pursuit("ws-failed", "Workspace failed")
    row = lq.claim_next_step()
    lq.fail_step(row["id"], "discovery: the model refused this request", cost_usd=0.02)
    found["blocked"] = _pursuit("ws-blocked", "Workspace blocked")
    row = lq.claim_next_step()
    lq.block_step(row["id"], "budget reached", cost_usd=200.0)
    found["working"] = _pursuit("ws-working", "Workspace working")
    lq.claim_next_step()
    found["nogo"] = _pursuit("ws-nogo", "Workspace no-go")
    lq.approve_step(_saved(found["nogo"], "discovery")["id"], "David Wood")
    _saved(found["nogo"], "summary")
    found["gate"] = _pursuit("ws-gate", "Workspace gate")
    for step in ("discovery", "summary", "alignment", "requirements"):
        lq.approve_step(_saved(found["gate"], step)["id"], "David Wood")
    _saved(found["gate"], "go_no_go")
    lq.save_checklist(found["gate"], [
        {"part": "registrations", "text": "SAM.gov registration active", "source": "per notice", "owner": "David Wood", "done": True},
        {"part": "inputs", "text": "Key personnel bios", "owner": "Shaun Jones", "due_date": "2027-01-05", "done": False},
    ], "requirements")
    found["row"] = _pursuit("ws-row", "Workspace row")   # PRO-925: decided from its row in the step list
    _saved(found["row"], "discovery")
    found["mode"] = _pursuit("ws-mode", "Workspace mode")   # PRO-969: switched while its Discovery waits
    _saved(found["mode"], "discovery")
    found["mode-stop"] = _pursuit("ws-mode-stop", "Workspace mode stop")   # waits where Semi-Auto stops too
    _through(found["mode-stop"], "alignment")
    _saved(found["mode-stop"], "alignment")
    found["notes"] = _pursuit("ws-notes", "Workspace notes")   # PRO-971: two notes, one a step has read
    lq.add_event(found["notes"], "David Wood", "material", "NOTE 1 OF 2\r\n\r\n1. The benchmark is due Fri 18 Dec, not 8 Jan.")
    note = next(e["id"] for e in lq.pursuit_events(found["notes"]) if e["kind"] == "material")
    _saved(found["notes"], "discovery", content={"material_read": [note]})
    lq.add_event(found["notes"], "Shaun Jones", "material", "The parent BAA: https://example.invalid/baa.pdf.")
    found["files"] = _pursuit("ws-files", "Workspace files")   # PRO-959: the call's files, first read after Requirements ran
    _through(found["files"], "outline")
    lq.set_drive_folder(found["files"], "folder-ws-files", "02 Submissions/2026-12-01_sam-gov_workspace-files")
    _saved(found["files"], "outline", content={"call_files": CALL_FILES})
    found["folder"] = _pursuit("ws-folder", "Workspace folder")   # its files wait in the folder: no step has run since they came
    _through(found["folder"], "outline")
    _saved(found["folder"], "outline")
    home = "02 Submissions/2026-12-01_sam-gov_workspace-folder"
    lq.set_drive_folder(found["folder"], "folder-ws-folder", home)
    lq.save_call_files(home, [{"id": f"wait-{n}", "name": name, "path": f"{home}/00_solicitation/{name}", "web_link": f"https://example.invalid/drive/wait-{n}",
                               "modified_at": "2026-12-09T21:00:00.000Z", "indexed_at": "2026-12-10T15:00:00+00:00"}
                              for n, name in enumerate(("Amendments/Amendment 1.pdf", "NAVY instructions.pdf"))])
    found["row-gate"] = _pursuit("ws-row-gate", "Workspace row gate")
    _through(found["row-gate"], "go_no_go")
    _saved(found["row-gate"], "go_no_go")
    found["gates"] = _pursuit("ws-gates", "Workspace gates")   # PRO-926: past its Pink team gate, at the Outline
    _through(found["gates"], "outline")
    _saved(found["gates"], "outline")
    lq.set_review_stage(found["gates"], "pink", "worker")
    for key in ("back", "back-submit"):   # PRO-976: at its submission packet, to be sent back
        found[key] = _pursuit(f"ws-{key}", f"Workspace {key}")
        _through(found[key], "submit")
        _saved(found[key], "submit")
        lq.set_review_stage(found[key], "white_glove", "worker")
    found["report"] = _pursuit("ws-report", "Workspace report")   # PRO-975: its teams have all finished
    _through(found["report"], "reviews")
    looked = _saved(found["report"], "reviews", content={"gold_team": {"recommendation": "fix_first", "blockers": ["No schedule", "No total price"],
                                                                       "waiting": [{"finding": "No total price", "person": "David prices it"}]}})
    lq.approve_step(looked["id"], "David Wood")
    lq.save_checklist(found["report"], [{"part": "inputs", "text": "Price Volume 3", "owner": "David Wood", "done": False}], "reviews")
    final = _saved(found["report"], "final", content={"color_team_review": {"text": REPORT, "done": 5, "of": 5}},
                   files=[{"name": "Color Team Review", "link": "https://drive.example.invalid/report"}])
    lq.approve_step(final["id"], "David Wood")
    _saved(found["report"], "submit")
    found["needs"] = _pursuit("ws-needs", "Workspace needs", mode="auto")   # PRO-974: stopped, with work left for people
    for step in lq.STEPS[:-1]:
        content = {"reviews": {"passes": [{"code": "evaluator_1", "status": "done", "ratings": [
                       {"criterion": "Key people", "rating": "Marginal", "deficiencies": ["No schedule", "No letter"],
                        "waiting": [{"finding": "No letter", "person": "Get it signed"}]}]}], "gold_team": {"recommendation": "fix_first", "blockers": []}},
                   "final": {"unsupported": ["The test ran"], "placeholders": [{"kind": "NEEDS INPUT"}, {"kind": "NEEDS FACT"}, {"kind": "NEEDS FACT"}]}}.get(step)
        lq.approve_step(_saved(found["needs"], step, content=content)["id"], "worker (Auto)", decision="go" if step == "go_no_go" else None)
    _saved(found["needs"], "submit")
    lq.save_checklist(found["needs"], [
        {"part": "inputs", "text": "Run the benchmark", "owner": "Shaun Jones", "due_date": "2099-01-18"},
        {"part": "inputs", "text": "Open the account", "owner": "David Wood", "due_date": "2025-12-11"},
        {"part": "inputs", "text": "Any time", "owner": "David Wood"}], "reviews")
    _call("ws-undrafted", "Workspace with no draft")
    for key in ("rev-view", "rev-decide", "rev-stale", "rev-check"):   # before seed_screens, which leaves a step queued
        found[key] = _reviews(key)
    found["rev-round"] = _round_of_fixes()
    seed_end(found)
    seed_library(found)
    seed_screens(found)
    found["live-run"] = _pursuit("ws-live-run", "Workspace live run")     # PRO-927: a step the worker is running
    found["live-run-step"] = _running(found["live-run"], "building outline", 2, 4, 0.21)
    found["live-wait"] = _pursuit("ws-live-wait", "Workspace live wait")  # its Discovery waits in line
    found["drive"] = _pursuit("ws-drive", "Workspace drive")              # layout v2: a folder in Drive (WV3), last in line
    assert lq.set_drive_folder(found["drive"], "folder-123", "02 Submissions/2026-11-10_sam_workspace-drive")
    found["list"] = _pursuit("ws-list", "Workspace checklist")             # layout v2: the step list's checklist (WV10)
    lq.save_checklist(found["list"], [
        {"part": "inputs", "text": "Done already", "owner": "David Wood", "done": True},
        {"part": "inputs", "text": "Letter of support", "owner": "Shaun Jones", "due_date": "2025-01-05", "done": False},
        {"part": "inputs", "text": "Cost volume worksheet", "owner": "David Wood", "due_date": "2099-02-01", "done": False},
        {"part": "inputs", "text": "Key personnel bios", "owner": "Shaun Jones", "done": False},
        {"part": "inputs", "text": "Company profile figures", "owner": "David Wood", "due_date": "2099-01-20", "done": False},
    ], "requirements")
    found["live-two"] = _pursuit("ws-live-two", "Workspace live two")      # WV14: Discovery done while the summary runs
    _done_first(found["live-two"])
    found["live-two-step"] = _running(found["live-two"], "drafting the summary", 1, 2, 0.04)
    return found


def _done_first(pursuit_id: int) -> None:
    """The pursuit's queued Discovery saved and approved straight away, without taking the worker's queue in turn."""
    from datetime import datetime, timezone

    from ledger.db import q, tx

    step = lq.pursuit_steps(pursuit_id)[-1]
    with tx() as conn:
        q(conn, "UPDATE pursuit_steps SET state = 'working', started_at = ? WHERE id = ?",
          (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), step["id"]))
    assert lq.finish_step(step["id"], summary="- Found the notice", cost_usd=0.05, files=[],
                          content={"document": "# discovery. The full text.", "question": "Is the discovery right?"})
    assert lq.approve_step(step["id"], "David Wood")


def _phases(step_id: int, phases: list[dict[str, Any]]) -> None:
    from ledger.db import q, tx

    with tx() as conn:
        q(conn, "UPDATE pursuit_steps SET phases = ? WHERE id = ?", (json.dumps(phases), step_id))


RULES = {"rules": "The call's instructions and its evaluation criteria",
         "checks": [{"name": "Every requirement has a home", "pass": True, "evidence": "12 of 12"},
                    {"name": "Every section fits its share", "pass": True, "evidence": "9.5 of 10 pages"}]}


def _running(pursuit_id: int, phase: str, index: int, count: int, spent: float) -> int:
    """The pursuit's queued step, taken by the worker two minutes ago and at a phase (PRO-927)."""
    from datetime import datetime, timedelta, timezone

    from ledger.db import q, tx

    started = (datetime.now(timezone.utc) - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    step = lq.pursuit_steps(pursuit_id)[-1]
    with tx() as conn:
        q(conn, "UPDATE pursuit_steps SET state = 'working', started_at = ? WHERE id = ?", (started, step["id"]))
    assert lq.step_phase(step["id"], phase, index, count)
    assert lq.step_spent(step["id"], spent, [{"label": "discovery", "seconds": 40.0, "cost": spent}])
    return step["id"]


TASKS = {"call_page": "for_owner", "attachments": "for_owner", "parent_instructions": "done", "key_facts": "done",
         "past_work": "done", "clashes": "done", "record": "done", "summary": "done"}
ANGLE = "Lead with Echo C2 at Cobra Gold, and name a teaming partner for Army past performance"
BRIEF = {"fit": "Moderate fit", "fit_reason": "C2 matches; no Army past performance yet.", "win_themes": ["Echo C2 offline"],
         "gaps": [{"gap": "No Army past performance", "mitigation": "Team with a partner who has it"}],
         "effort": "30 days to the deadline; the milestones fit.", "recommendation": "go_with_conditions",
         "recommendation_text": "Go once a partner signs.", "conditions": ["Sign a teaming partner", "Confirm the cost inputs"]}


def seed_screens(found: dict[str, int]) -> None:
    """A pursuit at each step with a screen of its own (PW6 to PW11)."""
    from ledger.db import q, tx

    found["discovery"] = _pursuit("ws-discovery", "Workspace discovery")
    lq.upsert_call({"id": "ws-discovery", "extra": {"samgov_attachments": [   # PRO-957: the links the scan kept
        "https://example.invalid/files/a/download", "https://example.invalid/files/b/download"]}}, lq.start_run("sam_gov"))
    _saved(found["discovery"], "discovery", tasks=TASKS, content={
        "tasks": TASKS, "owner_fetch": ["The call page on SAM.gov, for amendments"],
        "result_expected": {"date": "2027-04-15", "source": "default, 90 days after the deadline"}})
    found["summary"] = _pursuit("ws-summary", "Workspace summary")
    _through(found["summary"], "summary")
    _saved(found["summary"], "summary", content={"document": "# Opportunity summary\n\nThe Army wants edge AI decision aids.\n\nMore."})
    for key in ("align", "align-new"):
        found[key] = _pursuit(f"ws-{key}", f"Workspace {key}", direction="Lead with Echo C2")
        _through(found[key], "alignment")
        _saved(found[key], "alignment", content={
            "blue_team": {"verdict": "cuts", "themes": [{"theme": "Echo C2 offline", "factor": "Technical merit", "evidence": "Cobra Gold 2026"}],
                          "rules": "Technical merit and past performance", "checks": [
                              {"name": "Themes score", "pass": True, "before": [1, 2], "after": [1, 1], "evidence": "Speed scores nowhere"},
                              {"name": "Discriminators hold", "pass": False, "before": [1, 2], "after": [0, 1], "evidence": "A rival can claim it"}],
                          "cut": [{"theme": "Fast fielding", "why": "No stated factor scores speed"}]},
            "verdict": "Strong on C2, one gap", "angle": ANGLE, "comparison": "Both lead with Echo C2",
            "direction": "Lead with Echo C2",
            "points": [{"tag": "fits", "text": "Army C2 work matches Echo C2", "source": "Claude and Grok"},
                       {"tag": "risk", "text": "No Army past performance", "source": "Grok"}]})
    found["req"] = _pursuit("ws-req", "Workspace requirements")
    _through(found["req"], "requirements")
    _saved(found["req"], "requirements", content={
        "requirements": {"volumes": "One white paper", "page_limit": "10 pages, 12 point, PDF", "evaluation": "Technical merit",
                         "eligibility": "Small business", "keywords": "Listed in the file"}, "submit_by": "2027-01-14"})
    lq.save_checklist(found["req"], [
        {"part": "documents", "text": "White paper, 10 pages, PDF", "owner": "Claude", "done": True},
        {"part": "inputs", "text": "Company profile figures", "owner": "David Wood", "done": False}], "requirements")
    found["brief"] = _pursuit("ws-brief", "Workspace brief")
    _through(found["brief"], "go_no_go")
    _saved(found["brief"], "go_no_go", content=BRIEF)
    found["outline"] = _pursuit("ws-outline", "Workspace outline", direction="Lead with Echo C2",
                                builds_on=[{"id": "d1", "name": "C2 prototype white paper"}])
    _through(found["outline"], "outline")
    with tx() as conn:   # its Blue team cut a theme at Alignment (PRO-965)
        q(conn, "UPDATE pursuit_steps SET content = ? WHERE pursuit_id = ? AND step = 'alignment'",
          (json.dumps({"document": "# Alignment", "blue_team": {"verdict": "cuts", "themes": [], "cut": [{"theme": "Fast fielding", "why": "x"}]}}), found["outline"]))
    outline = _saved(found["outline"], "outline", files=[
        {"name": "Pink team review", "local": f"pursuit-{found['outline']}/pink_team_review.md",
         "link": "https://drive.example.invalid/pink-review"}], content={
        "pink_team": {"verdict": "pass", "gaps": [], **RULES},
        "page_limit": "10 pages", "unmapped_criteria": ["Cost realism"],
        "sections": [{"title": "1. Technical Approach", "criteria": ["Technical merit"], "share": "5 pages",
                      "evidence": ["Cobra Gold 2026"], "writer": "technical"},
                     {"title": "2. Past Performance", "criteria": ["Relevance"], "share": "3 pages",
                      "evidence": ["Vulcan exercise"], "writer": "past performance"}]})
    _phases(outline["id"], [{"label": "building outline", "seconds": 120, "cost": 0.4}, {"label": "pink team review", "seconds": 48, "cost": 0.06}])
    found["draft"] = _pursuit("ws-draft", "Workspace draft")
    _through(found["draft"], "draft")
    _saved(found["draft"], "draft", content={"words": 3240, "placeholders": {"PERSON WRITES": 1, "NEEDS INPUT": 60,
                                                                            "NEEDS EVIDENCE": 0, "other": 0},
                                             "slop": "Not ready: 1 PERSON WRITES, 60 NEEDS INPUT; band clean (provisional)"})
    found["people"] = _pursuit("ws-people", "Workspace people")


# A made-up scan in the scanner's JSON shape: the family names, fixes and matched words are examples, not the scanner's own.
SCAN_TEXT = "\n".join([
    "# White paper", "Sure thing, here it is.", "[PERSON WRITES: the opening]", "This is not just X; a, b and c.", "",
    "## 2. Technical approach", "We use wordtwo and wordthree.", "The partner is [NEEDS INPUT: the partner's name].",
    "It not only this but also that, with wordone.", "## 3. Work plan", "Then d, e and f.",
    "The objective of this topic is to develop it.", "Hours: [NEEDS INPUT: hours per task]"])


def _family(label: str, tier: str, hits: int, points: float, fix: str) -> dict[str, Any]:
    return {"label": label, "tier": tier, "hits": hits, "distinct": hits, "per_1k": hits * 0.5, "fired": points > 0,
            "points": points, "fix": fix}


def _finding(family: str, tier: str, line: int, column: int, match: str, exempt: str = "") -> dict[str, Any]:
    return {"rule": "example", "family": family, "tier": tier, "line": line, "column": column, "match": match, "text": match,
            "weight": 1, "term": False, "exempt": exempt, "paragraph": 1, "start": 0, "end": 1}


SCAN_REPORT = {
    "source": "draft_v2.md", "profile": "proposal", "channel": "document", "words": 2140, "sentences": 150, "band": "light",
    "confidence": "full", "points": 9, "discourse_fired": 2, "residue_label": "tool residue", "percentile": None,
    "thresholds": {"light": 2, "revise": 4, "heavy": 7, "calibrated": False, "n": 0},
    "families": {
        "contrast": _family("contrast frames", "discourse", 2, 3, "Say what the thing does."),
        "greet": _family("chatbot greetings (example)", "discourse", 1, 0, "Start with the answer."),
        "lex_a": _family("GPT era words (example)", "lexicon", 1, 1, "Use the plain word."),
        "lex_b": _family("Claude era words (example)", "lexicon", 1, 1, "Use the plain word."),
        "triads": _family("lists of three", "surface", 2, 0.5, "Keep the two that carry information."),
        "residue": _family("tool residue", "residue", 0, 0, "Delete it."),
        "sourcing": _family("chatbot link tags (example)", "sourcing", 0, 0, "Strip it."),
        "house": _family("house rules (example CLAUDE.md)", "house", 0, 0, "Rewrite it."),
        "prop_overlap": _family("sentence copied from the solicitation", "proposal", 1, 0, "Answer it in your own words."),
        "prop_open_item": _family("open placeholders", "proposal", 3, 0, "Fill it in."),
    },
    "findings": [
        _finding("greet", "discourse", 2, 1, "Sure thing"),
        _finding("prop_open_item", "proposal", 3, 1, "[PERSON WRITES: the opening]"),
        _finding("contrast", "discourse", 4, 1, "This is not just X"),
        _finding("triads", "surface", 4, 21, "a, b and c"),
        _finding("lex_b", "lexicon", 7, 8, "wordtwo"),
        _finding("lex_b", "lexicon", 7, 20, "wordthree", "the solicitation uses this term"),
        _finding("prop_open_item", "proposal", 8, 16, "[NEEDS INPUT: the partner's name]"),
        _finding("contrast", "discourse", 9, 4, "not only this but also that"),
        _finding("lex_a", "lexicon", 9, 40, "wordone"),
        _finding("triads", "surface", 11, 6, "d, e and f"),
        _finding("prop_overlap", "proposal", 12, 1, "The objective of this topic"),
        _finding("prop_open_item", "proposal", 13, 8, "[NEEDS INPUT: hours per task]"),
    ],
    "hot_paragraphs": [{"lines": [8, 11], "findings": 3, "families": ["contrast frames", "GPT era words (example)"]}],
    "rewrites": {
        "before": {"verdict": "Not ready: 1 PERSON WRITES, 2 NEEDS INPUT; band revise (provisional)", "band": "revise", "scan_id": 1},
        "passages": [
            {"section": "2. Technical approach", "kind": "paragraph", "before": "We use wordfour in a timely way.", "state": "rewritten",
             "after": "We run the C2 prototype within 10 days.", "why": "Named the system and the time the draft already gives.",
             "found": [{"label": "GPT era words (example)", "tier": "lexicon", "match": "wordfour"},
                       {"label": "untestable service words", "tier": "proposal", "match": "timely"}]},
            {"section": "3. Work plan", "kind": "table row", "before": "| M1 | Kickoff meeting |", "state": "kept", "after": None,
             "why": "The call names this milestone in these words.",
             "found": [{"label": "sentence copied from the solicitation", "tier": "proposal", "match": "| M1 | Kickoff meeting |"}]}]},
}
VERDICT = "Not ready: 1 PERSON WRITES, 2 NEEDS INPUT; band light (provisional)"
PASSES = [
    {"pass": 1, "code": "evaluator_1", "reviewer": "External evaluator", "status": "done", "changes": 2, "dropped": 0, "points": [],
     "ratings": [{"criterion": "Technical merit", "rating": "Good", "strengths": "A clear plan", "weaknesses": "No baseline"},
                 {"criterion": "Key people", "rating": "Marginal", "strengths": "", "weaknesses": "Two bios missing",
                  "deficiencies": ["No resume for the principal investigator (page 9)"], "risks": "Hiring lags the schedule (page 7)"}]},
    {"pass": 2, "code": "evaluator_2", "reviewer": "Second independent evaluator", "status": "done", "changes": 1, "dropped": 0,
     "points": [], "ratings": [{"criterion": "Technical merit", "rating": "Acceptable", "strengths": "", "weaknesses": ""}]},
    {"pass": 3, "code": "leadership", "reviewer": "Velocity leadership", "status": "done", "changes": 1, "dropped": 0, "points": [],
     "ratings": []},
]


def _reviews(key: str) -> int:
    """A pursuit at Reviews: the three reviewers' changes to decide, and the scan of Draft v2 (PW12, PW20)."""
    pursuit_id = _pursuit(f"ws-{key}", f"Workspace {key}")
    _through(pursuit_id, "reviews")
    row = lq.claim_next_step()
    assert row is not None and row["step"] == "reviews", row
    lq.add_step_changes(row["id"], "evaluator_1", [
        {"section": "1. Technical approach", "before": "We use wordtwo.", "after": "We use the C2 prototype.", "reason": "Name the system"},
        {"section": "2. Plan", "before": "The partner helps.", "after": "The partner leads tasks 3 and 4.", "reason": "Show the split"}])
    lq.add_step_changes(row["id"], "evaluator_2", [
        {"section": "3. Costs", "before": "Costs are low.", "after": "Costs are $150,000.", "reason": "Give the number"}])
    lq.add_step_changes(row["id"], "leadership", [
        {"section": "4. Transition", "before": "We will try.", "after": "We will deliver the Phase II plan.", "reason": "Commit"}])
    assert lq.finish_step(row["id"], summary="- External evaluator: 2 changes proposed", cost_usd=0.4,
                          files=[{"name": "Review 1, External evaluator", "local": f"pursuit-{pursuit_id}/review_1.md"},
                                 {"name": "Review 2, Second independent evaluator", "local": f"pursuit-{pursuit_id}/review_2.md"},
                                 {"name": "Gold team review", "local": f"pursuit-{pursuit_id}/gold_team_review.md",
                                  "link": "https://drive.example.invalid/gold-review"}],
                          content={"document": "# Review 1", "passes": PASSES, "changes": 4,
                                   "gold_team": {"recommendation": "fix_first", "reasons": ["Key people is Marginal (review 1)"],
                                                 "blockers": ["No resume letter for the PI (review 1, page 9)"]},
                                   "question": "Here is what the reviews found, as changes to decide. Accept, reject or edit "
                                               "each, then approve the draft."})
    _phases(row["id"], [{"label": "review 1 of 3: External evaluator", "seconds": 120, "cost": 0.3},
                        {"label": "review 2 of 3: Second independent evaluator", "seconds": 100, "cost": 0.25},
                        {"label": "review 3 of 3: Velocity leadership", "seconds": 90, "cost": 0.2},
                        {"label": "gold team review", "seconds": 30, "cost": 0.05}])
    lq.save_slop_scan(pursuit_id, None, "draft_v2.md", SCAN_REPORT, verdict=VERDICT, ready=False, fixed_count=7, text=SCAN_TEXT)
    return pursuit_id


def _round_of_fixes() -> int:
    """Reviews after a round of fixes (PRO-973): the draft it made, what became of each finding, and a second look."""
    pursuit_id = _reviews("rev-round")
    first = lq.pursuit_steps(pursuit_id)[-1]
    lq.accept_open_changes(first["id"], "worker (Auto)")
    lq.ask_changes(first["id"], "worker (Auto)", "Fix the 3 problems the reviews found (round 1 of 3).")
    row = lq.claim_next_step()
    assert row is not None and (row["step"], row["attempt"]) == ("reviews", 2), row
    ratings = [{"criterion": "Key people", "rating": "Acceptable", "strengths": "", "weaknesses": "", "risks": "",
                "deficiencies": ["No letter of commitment (page 9)", "No schedule (page 4)"],
                "waiting": [{"finding": "No letter of commitment (page 9)", "person": "Ask the partner to sign the letter"}]}]
    assert lq.finish_step(row["id"], summary="- Round 1: 2 of 3 findings fixed in Draft v2.1, 1 left for a person", cost_usd=0.4, files=[], content={
        "document": "# Review 1", "changes": 0, "round": 1, "draft": "draft_v2.1.md", "unsupported": ["The team has run the test"],
        "fixes": [{"finding": "No resume for the PI (page 9)", "fixed": True, "how": "Added the resume from the past bids"},
                  {"finding": "The plan repeats itself", "fixed": True, "how": "Merged the two paragraphs"},
                  {"finding": "No letter of commitment", "fixed": False, "how": "Ask the partner to sign the letter"}],
        "passes": [{"pass": 1, "code": "evaluator_1", "reviewer": "External evaluator", "status": "done", "changes": 0, "dropped": 0, "points": [],
                    "ratings": ratings},
                   {"pass": 2, "code": "evaluator_2", "reviewer": "Second independent evaluator", "status": "done", "changes": 0, "dropped": 0,
                    "points": [], "ratings": []}],
        "gold_team": {"recommendation": "fix_first", "reasons": [], "blockers": ["No signed letter"],
                      "waiting": [{"finding": "No signed letter", "person": "Ask the partner to sign the letter"}]},
        "question": "Accept, reject or edit each change, then approve the draft."})
    return pursuit_id


FINAL_TEXT = "\n".join(["# White paper", "", "Hours: [NEEDS INPUT: hours per task]", "", "Body."])
FINAL_CHECKS = [
    {"check": "Formatting check", "ok": True, "result": "done", "detail": "the formatting pass ran on the final version"},
    {"check": "Page fit", "ok": True, "result": "fits", "detail": "about 3 pages of proposal text (900 words at 350 a page) for a limit "
     "of 5 pages, with about 850 words of room for the 1 placeholder still to fill"},
    {"check": "Final compliance re-check", "ok": True, "result": "passed", "detail": "2 to check; the report is final_compliance.md"},
    {"check": "Placeholder sweep", "ok": False, "result": "1 left", "detail": "1 NEEDS INPUT, for David Wood"},
    {"check": "AI slop check, final pass", "ok": False, "result": "not ready",
     "detail": "Not ready: 1 NEEDS INPUT; band clean (provisional). Dash check passed: no en or em dashes"},
    {"check": "Submission package check", "ok": None, "result": "not run", "detail": "Runs once Drive is set up"},
    {"check": "Checklist updated", "ok": True, "result": "updated", "detail": "1 of 2 done; every open item has an owner and a date"},
    {"check": "Final version saved", "ok": True, "result": "saved", "detail": "draft_final.md and its Word file"},
]
SUBMIT_CONTENT = {
    "checks": [{"check": "Checklist", "ok": False, "detail": "1 item is still open"},
               {"check": "AI slop check", "ok": True, "detail": "Ready: band light (provisional)"}],
    "files": [{"file": "White paper (PDF)", "slot": "email attachment"}], "portal_steps": ["Email the PDF to the contracting officer"],
    "deadline": "2027-01-15, time not given", "call_page": "https://example.invalid/ws-sub-gate",
    "question": "Nothing has been sent. Once you have submitted on the portal yourself, enter the confirmation number and the result expected by date, and choose Mark submitted."}


def _scan_final(pursuit_id: int, ready: bool) -> None:
    report = {"words": 900, "band": "clean", "confidence": "full", "points": 0, "thresholds": {"calibrated": False},
              "families": {}, "hot_paragraphs": [],
              "findings": [] if ready else [{"family": "prop_open_item", "tier": "proposal", "line": 3, "column": 8,
                                             "match": "[NEEDS INPUT: hours per task]", "exempt": ""}]}
    if ready:   # what the owner filled in ran long; Check again measured it (drafting/worker.py)
        report["page_fit"] = {"check": "Page fit", "ok": False, "result": "over", "detail": "about 6 pages of proposal text "
                              "(2,100 words at 350 a page) for a limit of 5 pages: cut about 350 words"}
    lq.save_slop_scan(pursuit_id, None, "draft_final.md", report, ready=ready, fixed_count=0,
                      verdict="Ready: band clean (provisional)" if ready else "Not ready: 1 NEEDS INPUT; band clean (provisional)",
                      text=FINAL_TEXT.replace("[NEEDS INPUT: hours per task]", "40 hours") if ready else FINAL_TEXT)


def _submitted(call_id: str, title: str, expected: str | None, **pursuit: Any) -> int:
    """A pursuit marked submitted, waiting on its result."""
    from ledger.db import q, tx

    pursuit_id = _pursuit(call_id, title)
    lq.claim_next_step()
    with tx() as conn:
        q(conn, "UPDATE pursuits SET state = 'submitted', current_step = 'submit', submitted_at = '2026-09-01T15:00:00Z', "
                "submitted_by = 'David Wood', confirmation_number = 'CONF-1', result_expected_by = ? WHERE id = ?", (expected, pursuit_id))
    lq.set_human(call_id, "submitted", "David Wood")
    return pursuit_id


def _filled_in_word(found: dict[str, int]) -> None:
    """A final version someone filled in in its Word file on Drive, as the worker read it and checked it again (PRO-983)."""
    from ledger.db import q, tx

    found["fin-word"] = _pursuit("ws-fin-word", "Workspace final in Word")
    lq.set_drive_folder(found["fin-word"], "folder-word", "02 Submissions/2026-12-10_sam-gov_final-in-word")
    _through(found["fin-word"], "final")
    open_ = [{"kind": "NEEDS INPUT", "text": f"[NEEDS INPUT: {what}]", "line": n, "section": "2. Price"}
             for n, what in ((5, "hours per task"), (6, "the rates"), (7, "the total"))]
    _saved(found["fin-word"], "final", content={"checks": FINAL_CHECKS, "verdict": "Not ready: 3 NEEDS INPUT; band clean (provisional)",
                                                "placeholders": open_})
    change = {"section": "2. Price", "before": "Hours: [NEEDS INPUT: hours per task]", "after": "Hours: 40 for each task"}
    edits = {"draft": "draft_final.md", "who": "Shaun Jones", "at": "2026-12-10T21:05:00Z", "link": "https://drive.example.invalid/final",
             "changes": [change, {"section": "3. Team", "before": "", "after": "Our crews trained on it for a year."}], "missed": [], "comments": 1, "pictures": 0}
    with tx() as conn:   # Final checks finished a while before anyone opened the file
        q(conn, "UPDATE pursuit_steps SET finished_at = '2026-12-01T18:00:00Z' WHERE pursuit_id = ? AND step = 'final'", (found["fin-word"],))
    lq.save_slop_scan(found["fin-word"], None, "draft_final.md", {
        "words": 900, "band": "clean", "confidence": "full", "points": 0, "thresholds": {"calibrated": False}, "families": {}, "hot_paragraphs": [],
        "findings": [{"family": "prop_open_item", "tier": "proposal", "line": 7, "column": 1, "match": "[NEEDS INPUT: the total]", "exempt": ""}],
        "placeholders": open_[2:], "edits": edits}, ready=False, fixed_count=0, verdict="Not ready: 1 NEEDS INPUT; band clean (provisional)", text=FINAL_TEXT)


def _submitting_from_word(found: dict[str, int]) -> None:
    """A packet that waits at the Submit gate while people fill in the final version's Word file (PRO-983)."""
    from ledger.db import q, tx

    pursuit_id = found["sub-word"] = _pursuit("ws-sub-word", "Workspace submit from Word")
    lq.set_drive_folder(pursuit_id, "folder-sub-word", "02 Submissions/2026-12-10_sam-gov_submit-from-word")
    _through(pursuit_id, "final")
    left = {"kind": "NEEDS INPUT", "text": "[NEEDS INPUT: the total]", "line": 7, "section": "2. Price"}
    final = _saved(pursuit_id, "final", content={"checks": FINAL_CHECKS, "placeholders": [left, left, left]}, files=[
        {"name": "Final version", "local": f"pursuit-{pursuit_id}/draft_final.md", "word": f"pursuit-{pursuit_id}/draft_final.docx",
         "link": "https://drive.example.invalid/final"}])
    lq.approve_step(final["id"], "David Wood")
    _saved(pursuit_id, "submit", content={**SUBMIT_CONTENT, "checks": [
        {"check": "Placeholders", "ok": False, "detail": "3 placeholders to fill: 3 NEEDS INPUT"}, *SUBMIT_CONTENT["checks"]]})
    with tx() as conn:
        q(conn, "UPDATE pursuit_steps SET finished_at = '2026-12-01T18:00:00Z' WHERE pursuit_id = ? AND step IN ('final', 'submit')", (pursuit_id,))
    lq.save_slop_scan(pursuit_id, None, "draft_final.md", {
        "words": 900, "band": "clean", "confidence": "full", "points": 0, "thresholds": {"calibrated": False}, "families": {}, "hot_paragraphs": [],
        "findings": [{"family": "prop_open_item", "tier": "proposal", "line": 7, "column": 1, "match": left["text"], "exempt": ""}],
        "placeholders": [left]}, ready=False, fixed_count=0, verdict="Not ready: 1 NEEDS INPUT; band clean (provisional)", text=FINAL_TEXT)


def seed_end(found: dict[str, int]) -> None:
    """Pursuits at Final checks and the Submit gate, and calls waiting on a result (PW13, PW14, P4)."""
    found["fin-gate"] = _pursuit("ws-fin-gate", "Workspace final gate")
    _through(found["fin-gate"], "final")
    _saved(found["fin-gate"], "final", content={"checks": FINAL_CHECKS, "verdict": "Not ready: 1 NEEDS INPUT; band clean (provisional)",
                                                "white_glove": {"verdict": "fixes", "portal_steps": ["Email the PDF"], "findings": [
                                                    {"item": "No distribution statement on the cover", "fix": "Add the statement the call names"},
                                                    {"item": "The file name breaks the portal's rule", "fix": "Rename it to the topic number"}]},
                                                "placeholders": [{"kind": "NEEDS INPUT", "text": "[NEEDS INPUT: hours per task]",
                                                                  "line": 3, "section": "White paper"}]})
    _scan_final(found["fin-gate"], ready=False)
    _filled_in_word(found)
    _submitting_from_word(found)
    for key in ("sub-gate", "sub-stale"):
        found[key] = _pursuit(f"ws-{key}", f"Workspace {key}")
        _through(found[key], "submit")
        _saved(found[key], "submit", content=SUBMIT_CONTENT)
    found["sw-late"] = _submitted("ws-sw-late", "Waiting late", "2026-09-30")
    found["sw-result"] = _submitted("ws-sw-result", "Waiting for a result", "2027-06-01")
    _call("ws-sw-outside", "Submitted outside the workspace")
    lq.set_human("ws-sw-outside", "submitted", "Shaun Jones")


FOLDER = "application/vnd.google-apps.folder"


def seed_library(found: dict[str, int]) -> None:
    """The Proposal Library's index, a worker that has run, a call to start, and a pursuit at its Outline (phase 6b)."""
    lq.worker_started(lq.WORKER)
    lq.save_drive_items([
        {"id": "lib-ve27", "name": "2026-03-17_vulcan-sof_vigilant-eagle-27", "mime": FOLDER,
         "path": "02 Submissions/2026-03-17_vulcan-sof_vigilant-eagle-27", "indexed_at": "2026-10-29T15:00:00Z"},
        {"id": "lib-bio", "name": "David Wood bio.docx", "mime": "application/msword", "path": "01 Company Reference/Bios/David Wood bio.docx",
         "indexed_at": "2026-10-29T15:00:00Z"}])
    _call("ws-start", "Workspace start with past work")
    found["outline-lib"] = _pursuit("ws-outline-lib", "Workspace outline library")
    _through(found["outline-lib"], "outline")
    _saved(found["outline-lib"], "outline", content={"sections": [{"title": "1. Approach", "criteria": ["Merit"], "evidence": []}]})


def pursuit_of(pursuit_id: int) -> dict[str, Any]:
    with ledger():
        return lq.get_pursuit(pursuit_id)


def changes_of(pursuit_id: int) -> list[tuple[str, str, str | None, str | None]]:
    with ledger():
        step = next(s for s in lq.pursuit_steps(pursuit_id) if s["step"] == "reviews")
        return [(c["section"], c["state"], c["decided_by"], c["edited_text"]) for c in lq.step_changes(step["id"])]


@pytest.fixture(scope="module")
def site() -> Iterator[dict[str, int]]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-workspace-test-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1:{DB_PORT}:5432",
                    "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:17-alpine"], check=True, capture_output=True, timeout=180)
    try:
        _wait(_db_ready, "The throwaway Postgres")
        migrate.apply(DB_URL)
        with ledger():
            found = seed()
        # Sign-in off whatever dashboard/.env.local holds: these tests choose who is deciding with the picker.
        env = {**os.environ, "DATABASE_URL": DB_URL, "DASHBOARD_USERS": PEOPLE, "DASHBOARD_IAP_AUDIENCE": "",
               "DASHBOARD_USER_HEADER": "", "DASHBOARD_QUEUE": "", "AUTH_GOOGLE_ID": "", "AUTH_GOOGLE_SECRET": "", "AUTH_SECRET": "",
               "DASHBOARD_CACHE_SECONDS": "0"}   # these tests write, then read straight back
        server = subprocess.Popen(["node", str(Path("node_modules") / "next" / "dist" / "bin" / "next"), "start", "--port", str(WEB_PORT)],
                                  cwd=DASHBOARD, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            _wait(_web_ready, "The dashboard on port 8002")
            yield found
        finally:
            _kill(server)
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True, timeout=120)


@pytest.fixture()
def page(site: dict[str, int]) -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        browser.close()


def open_workspace(page: Any, call_id: str, step: str = "") -> None:
    page.goto(f"{WEB}/proposals/{call_id}" + (f"?step={step}" if step else ""), wait_until="load", timeout=120_000)
    page.wait_for_timeout(300)


def log_in(page: Any, name: str) -> None:
    page.goto(f"{WEB}/proposals", wait_until="load", timeout=120_000)
    menu = page.locator(".topbar details.account")
    menu.locator("summary").click()
    menu.locator("form.choose-viewer button[name=viewer]", has_text=name).click()
    page.wait_for_timeout(1500)


def step_row(step_id: int) -> dict[str, Any]:
    with ledger():
        return lq.get_step(step_id)


def steps_of(pursuit_id: int) -> list[tuple[str, int, str]]:
    with ledger():
        return [(s["step"], s["attempt"], s["state"]) for s in lq.pursuit_steps(pursuit_id)]


def notice(page: Any) -> str:
    """What the last action said: a success as the toast at the bottom right (WV4), an error as the notice."""
    return page.locator(".ws-toast, .notice").first.inner_text()


def act(page: Any, button: Any) -> None:
    """Press a workspace action and wait for its redirect, which carries a notice or an error."""
    button.click()
    page.wait_for_url(re.compile(r"[?&](notice|error)="), timeout=30_000)


# ------------------------------------------------------------------------------ the tests

def test_the_page_shows_the_header_the_track_the_steps_and_the_open_card(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-approve")
    assert page.locator("h1.ws-title").inner_text() == "Workspace approve"
    portal = page.locator(".ws-head a.ws-portal-link")   # PRO-955: the call's page on its portal, from the workspace
    assert portal.get_attribute("href", timeout=5_000).startswith("https://example.invalid/") and portal.get_attribute("target") == "_blank"
    facts = page.locator(".ws-facts").inner_text()
    for expected in ("SAM.gov / White paper", "Owner: David Wood", "Working with: Shaun Jones", "On the scan PC until Drive is set up"):
        assert expected in facts, expected
    for gone in ("User approval required", "Spent"):   # layout v2: the spend goes (WV2); the mode is in Progress (PRO-969)
        assert gone not in facts, gone
    assert page.locator(".ws-facts .person .avatar").count() == 2   # David, 9 Nov: the owner and Shaun, each with a face
    assert page.locator(".ws-mode-name").inner_text() == "Manual"   # read by everyone, switched by the owner
    page.get_by_role("button", name="People").click()
    assert "approval required" not in page.locator("#ws-people").inner_text()
    assert "Qualifying" in page.locator(".ws-crumb").inner_text()
    assert page.locator(".ws-strip").count() == 0   # layout v2: progress lives in the step list (WV6)
    names = [t.strip().lower() for t in page.locator(".ws-track > li .ws-track-name").all_inner_texts()]
    assert names == ["qualify", "plan", "draft", "review", "finalize", "submit"]
    assert page.locator(".ws-track > li[aria-current=step] .ws-track-name").inner_text().strip().lower() == "qualify"
    assert page.locator(".ws-progress-head").first.inner_text().split("\n")[-1].strip() == "Step 1 of 9"
    rows = page.locator(".ws-steps .ws-row")   # nine steps, Go or no-go, Mark submitted and the five built gates (WV8)
    assert rows.count() == 16
    assert word_of(rows.first) == "waiting on david wood"   # nobody logged in: whom it waits on (WV16)
    assert word_of(rows.nth(1)) == "not started"
    card = page.locator(".ws-card")
    head = card.locator(".ws-step-head")   # layout v2: the card opens with its header (WV11); no band, no eyebrow
    assert card.locator(".ws-band").count() == 0
    assert (head.locator("h2").text_content() or "").startswith("Discovery")
    assert (head.locator(".ws-tag").text_content() or "").strip() == "Waiting on David Wood"
    assert "Found the notice" in card.locator(".ws-points").inner_text()
    assert "discovery document" in card.locator(".ws-files").inner_text()
    # Nobody is logged in, so the header says whom the step waits on and offers no decision (WV19).
    assert head.locator(".ws-head-line").inner_text().strip() == "Waiting on David Wood to decide."
    assert card.get_by_role("button", name="Approve and continue").count() == 0


def test_the_owner_approves_and_the_next_step_waits_for_the_worker(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-approve")
    head = page.locator(".ws-step-head")
    assert (head.locator(".ws-tag").text_content() or "").strip() == "Your turn"
    assert head.locator(".ws-head-line").inner_text().strip() == "Your call: Is the discovery right?"
    assert [t.strip() for t in head.locator(".ws-decide > form > button, .ws-decide > button, .ws-decide > details > summary").all_inner_texts()] == [
        "Approve and continue", "Ask for changes", "Add material or stop"]   # WV12, in decisionChoices' order
    act(page, page.locator(".ws-card").get_by_role("button", name="Approve and continue"))
    assert "Approved. Opportunity summary is queued for the worker." in notice(page)
    assert steps_of(site["approve"]) == [("discovery", 1, "approved"), ("summary", 1, "queued")]
    assert word_of(page.locator(".ws-steps .ws-row").first) == "done"


def step_list_row(page: Any, label: str) -> Any:
    return page.locator(".ws-steps .ws-row").filter(has=page.locator(".ws-row-name", has_text=re.compile(rf"^{re.escape(label)}$")))


def word_of(row: Any) -> str:
    """A step list row's state in words, as written (the label is uppercased on screen)."""
    return (row.locator(".ws-word").text_content() or "").strip().lower()


def test_no_row_of_the_step_list_decides_for_anyone(page: Any, site: dict[str, int]) -> None:
    """Layout v2 (WV8, B1, David, 8 Dec 2026): the step list moves between steps; only the card decides."""
    for who in (None, "Shaun Jones", "David Wood"):
        if who:
            log_in(page, who)
        open_workspace(page, "ws-row")
        steps = page.locator(".ws-steps")
        assert steps.locator("form, details.ws-more").count() == 0, who
        assert steps.get_by_role("button", name="Approve and continue").count() == 0, who
    assert word_of(step_list_row(page, "Discovery")) == "your turn"   # David, the owner (WV16)
    act(page, page.locator(".ws-card").get_by_role("button", name="Approve and continue"))
    assert "Approved. Opportunity summary is queued for the worker." in notice(page)
    assert steps_of(site["row"]) == [("discovery", 1, "approved"), ("summary", 1, "queued")]


def test_the_owner_sends_a_draft_back_from_the_card_of_a_step_it_has_passed(page: Any, site: dict[str, int]) -> None:
    """PRO-976 (David, 10 Dec 2026): the step runs again with the note, then the ones after it; until then they read as from
    before, and nobody but the owner is offered it."""
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-back", "reviews")
    assert page.get_by_role("button", name="Send back here").count() == 0
    log_in(page, "David Wood")
    open_workspace(page, "ws-back", "reviews")
    card = page.locator(".ws-card")
    card.get_by_role("button", name="Send back here").click()
    form = card.locator("#ws-form-back")
    assert "Runs again: Reviews, Final checks, Submission packet. They cost $0.15 last time." in form.inner_text()
    assert "every earlier version is kept" in form.inner_text()
    form.locator("textarea").fill("Use the benchmark results")
    act(page, form.get_by_role("button", name="Send it back"))
    assert "Sent back to Reviews. It is queued for the worker." in notice(page)
    assert steps_of(site["back"])[-2:] == [("submit", 1, "changes_asked"), ("reviews", 2, "queued")]
    with ledger():
        assert lq.get_pursuit(site["back"])["review_stage"] == "pink"
    words = {name: word_of(step_list_row(page, name)) for name in ("Compliance check", "Reviews", "Final checks", "Submission packet")}
    assert words == {"Compliance check": "done", "Reviews": "queued", "Final checks": "runs again", "Submission packet": "runs again"}
    assert "Redone after David Wood asked: Use the benchmark results" in page.locator(".ws-card").inner_text()
    open_workspace(page, "ws-back", "final")
    later = page.locator(".ws-card")
    assert "From before the draft went back to Reviews. This step runs again after it." in later.inner_text()
    assert later.get_by_role("button", name="Send back here").count() == 0
    open_workspace(page, "ws-back", "draft")                                    # the worker has Reviews: not now
    waits = page.locator(".ws-card").get_by_role("button", name="Send back here")
    assert waits.is_disabled() and "The worker has Reviews." in (waits.get_attribute("title") or "")


def test_the_submission_packets_card_sends_the_draft_back_to_the_step_chosen(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-back-submit", "submit")
    card = page.locator(".ws-card")
    card.get_by_role("button", name="Send back", exact=True).click()
    form = card.locator("#ws-form-back")
    assert form.locator("select option").all_inner_texts() == [
        "Discovery", "Opportunity summary", "Alignment", "Requirements and checklist", "Go or no-go", "Outline", "First draft",
        "Compliance check", "Reviews", "Final checks"]
    assert form.locator("select").input_value() == "reviews"
    form.locator("select").select_option(label="First draft")
    form.locator("textarea").fill("The module has a new name")
    act(page, form.get_by_role("button", name="Send it back"))
    assert "Sent back to First draft. It is queued for the worker." in notice(page)
    assert (page.locator(".ws-card .ws-step-head h2").text_content() or "").startswith("First draft")
    assert steps_of(site["back-submit"])[-1] == ("draft", 2, "queued")


def test_the_color_team_review_opens_from_any_step_and_from_the_submission_packet(page: Any, site: dict[str, int]) -> None:
    """PRO-975 (David, 10 Dec 2026): "identify where and how the user can easily find this full review doc"."""
    open_workspace(page, "ws-report", "discovery")
    block = page.locator(".ws-steps [aria-label='Color Team Review']")
    assert "5 of 5 teams" in block.inner_text() and "Brought up to date" in block.inner_text()
    block.get_by_role("link", name="Read the full report").click()
    report = page.locator(".ws-report")
    report.wait_for()
    assert (report.locator("h2").text_content() or "").startswith("Color Team Review")
    assert report.get_by_role("link", name="Open the Word file in Drive").get_attribute("href") == "https://drive.example.invalid/report"
    assert report.locator(".ws-report-parts a").all_inner_texts() == ["Where the proposal stands", "Pink team: the plan"]
    assert report.locator(".md-table td").all_inner_texts() == ["Pink team", "the plan", "2", "2 gaps"]
    assert report.locator(".md strong").first.inner_text() == "Workspace report" and "**" not in report.inner_text()
    assert page.locator(".ws-steps").count() == 1                             # the steps stay beside it
    report.get_by_role("link", name="Discovery").click()
    page.locator(".ws-card .ws-step-head h2", has_text="Discovery").wait_for()
    open_workspace(page, "ws-report", "submit")
    link = page.locator(".ws-card .ws-decide").get_by_role("link", name="Color Team Review")
    assert (link.get_attribute("href") or "").endswith("?step=submit&view=review")
    open_workspace(page, "ws-back-submit", "submit")                          # its teams ran before there was one
    assert page.get_by_role("link", name="Color Team Review").count() == 0
    page.goto(f"{WEB}/proposals/ws-back-submit?step=submit&view=review", wait_until="load", timeout=120_000)
    assert page.locator(".ws-card .ws-step-head h2").count() == 1 and page.locator(".ws-report").count() == 0


def test_the_color_team_review_is_at_the_top_under_the_stage_track(page: Any, site: dict[str, int]) -> None:
    """PRO-975 (David, 10 Dec 2026): "somewhere closer to the top of the page ... kind of like up in the status area"."""
    open_workspace(page, "ws-report", "discovery")
    bar = page.locator(".ws-progress .ws-report-bar")
    assert bar.locator(".ws-report-bar-line").inner_text() == "5 of 5 teams. Gold team: fix first. 1 still open in the text, 1 task for people."
    box, track = bar.bounding_box(), page.locator(".ws-track").bounding_box()
    assert box and track and track["y"] + track["height"] <= box["y"] and box["y"] + box["height"] < 560   # in the first view
    assert bar.get_attribute("aria-current") is None
    bar.click()
    page.locator(".ws-report").wait_for()
    assert page.locator(".ws-report-bar").get_attribute("aria-current") == "page"
    open_workspace(page, "ws-approve")
    assert page.locator(".ws-report-bar").count() == 0   # no team has looked yet


def test_a_draft_that_has_stopped_says_what_it_needs_from_its_owner(page: Any, site: dict[str, int]) -> None:
    """PRO-974 (David, 10 Dec 2026): "tell them where everything is at and what needs their attention, approval, feedback"."""
    log_in(page, "David Wood")
    open_workspace(page, "ws-needs", "submit")
    needs = page.locator(".ws-card .ws-needs")
    text = " ".join(needs.inner_text().split())
    for expected in ("Needs you It has reached its submission packet. Nothing has been sent: only its owner can submit it.",
                     "Decide Submit it on the portal, or send it back to a step to use what has been added since.",
                     "Supply 1 input, 2 company facts, each marked in the draft. See where",
                     "Do next Open the account David Wood, late, was due 11 Dec Run the benchmark Shaun Jones, by 18 Jan 1 more on the checklist",
                     "Still wrong No fact behind it: The test ran Key people: No schedule", "Dates Due 15 Jan"):
        assert expected in text, (expected, text)
    assert "No letter" not in text                                            # it waits for a person: its task says so
    assert needs.get_by_role("link", name="See where").get_attribute("href") == "?step=final"
    needs.get_by_role("button", name="1 more on the checklist").click()
    page.locator("#ws-checklist").wait_for()
    open_workspace(page, "ws-needs", "final")                                 # a step it has passed
    assert page.locator(".ws-needs").count() == 0
    open_workspace(page, "ws-working")                                        # the worker has it
    assert page.locator(".ws-needs").count() == 0
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-needs", "submit")
    assert page.locator(".ws-needs h3").inner_text() == "Needs David Wood"


def test_the_gate_is_decided_from_the_card_with_go(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-row-gate")
    act(page, page.locator(".ws-card").get_by_role("button", name="Go", exact=True))
    assert "Go recorded. Outline is queued for the worker." in notice(page)


def test_reviews_approve_waits_until_every_change_is_decided(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-rev-view", "reviews")
    approve = page.locator(".ws-card").get_by_role("button", name="Approve and continue")
    assert approve.is_disabled()
    assert (approve.get_attribute("title") or "").startswith("Decide every change first:")


def test_the_track_and_the_step_list_show_where_each_color_team_gate_sits(page: Any, site: dict[str, int]) -> None:
    """Layout v2 (WV6, WV7, WV8): diamonds under each stage, filled once passed; a row after the step that runs each
    built gate; Black hat and Green team not drawn until built."""
    open_workspace(page, "ws-gates")
    track = {}
    for stage in page.locator(".ws-track > li").all():
        gates = [(g.inner_text().split(":")[0].strip(), "o" not in (g.locator(".dia").get_attribute("class") or "").split())
                 for g in stage.locator(".ws-track-gate:has(.dia)").all()]
        track[stage.locator(".ws-track-name").inner_text().strip()] = gates
    assert track == {"Qualify": [("Blue", True), ("Go", True)], "Plan": [("Pink", True)], "Draft": [],
                     "Review": [("Red", False), ("Gold", False)], "Finalize": [("White glove", False)], "Submit": []}
    assert page.locator(".ws-track > li").last.locator(".ws-track-gate").inner_text().strip() == "15 Jan"   # the deadline
    assert "Black hat and Green team are not built yet." in (page.locator(".ws-track").get_attribute("aria-label") or "")
    groups = {(g.locator("summary .ws-group-name").text_content() or "").strip(): [(n or "").strip() for n in g.locator(".ws-row-name").all_text_contents()]
              for g in page.locator("details.ws-group").all()}
    assert groups == {
        "Qualify": ["Discovery", "Opportunity summary", "Alignment", "Blue team review", "Requirements and checklist", "Go or no-go"],
        "Plan": ["Outline", "Pink team review"], "Draft": ["First draft", "Compliance check"],
        "Review": ["Reviews", "Red team scoring", "Gold team decision"], "Finalize": ["Final checks", "White glove review"],
        "Submit": ["Submission packet"],   # the step prepares it; the owner submits, then marks it (PRO-977)
    }
    opened = [(g.locator("summary .ws-group-name").text_content() or "").strip() for g in page.locator("details.ws-group[open]").all()]
    assert opened == ["Plan"]   # the current step's stage (WV7)
    assert (page.locator("details.ws-group").first.locator(".ws-group-date").text_content() or "").startswith("done ")
    assert (page.locator("details.ws-group").last.locator(".ws-group-date").text_content() or "").strip() == "due 15 Jan"
    pink = step_list_row(page, "Pink team review")
    assert (pink.get_attribute("href") or "").endswith("?step=outline#review-pink") and word_of(pink) == "passed"
    assert word_of(step_list_row(page, "Go or no-go")) == "passed"
    red = step_list_row(page, "Red team scoring")
    assert red.get_attribute("href") is None and word_of(red) == "next"   # read out only: the hollow diamond shows it
    assert step_list_row(page, "Outline").get_attribute("aria-current") == "page"


def test_the_step_list_ends_with_the_checklist_late_items_first(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-list")
    block = page.locator(".ws-steps .ws-check-block")
    assert block.locator(".ws-progress-head").inner_text().split("\n")[-1].strip() == "1 of 5"
    items = [[c.strip() for c in li.locator(":scope > span").all_inner_texts()] for li in block.locator("li").all()]
    assert items == [["Letter of support", "due 5 Jan, late"], ["Company profile figures", "due 20 Jan"],
                     ["Cost volume worksheet", "due 1 Feb"]], items   # WV10: late first, then by date, three at most
    assert block.locator("li span.late").count() == 1
    assert page.locator(".ws-tools").get_by_role("button", name=re.compile("Checklist")).count() == 0
    block.get_by_role("button", name="All 5 items").click()
    assert page.locator("#ws-checklist").is_visible()


def test_a_page_left_open_while_the_step_changed_saves_nothing(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-stale")
    with ledger():
        first = lq.pursuit_steps(site["stale"])[0]
        assert lq.ask_changes(first["id"], "David Wood", "Changed in another tab")
    act(page, page.locator(".ws-card").get_by_role("button", name="Approve and continue"))
    assert "This step changed since the page loaded" in page.locator(".ws-step-head .notice").inner_text()   # beside it (WV4)
    assert steps_of(site["stale"]) == [("discovery", 1, "changes_asked"), ("discovery", 2, "queued")]


def test_ask_for_changes_queues_the_step_again_with_the_note(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-changes")
    card = page.locator(".ws-card")
    ask = card.get_by_role("button", name="Ask for changes")
    assert ask.get_attribute("aria-expanded") == "false"
    ask.click()   # its form opens under the header (WV12)
    assert ask.get_attribute("aria-expanded") == "true"
    form = card.locator(".ws-head-form")
    assert "What to change. The Writer redoes the step with your note." in form.inner_text()
    form.locator("textarea[name=note]").fill("Check the DSIP topic page too")
    act(page, form.get_by_role("button", name="Send the note"))
    assert "Asked for changes" in notice(page)
    assert steps_of(site["changes"]) == [("discovery", 1, "changes_asked"), ("discovery", 2, "queued")]
    with ledger():
        redo = lq.pursuit_steps(site["changes"])[-1]
    assert redo["request_note"] == "Check the DSIP topic page too"


def test_a_failed_step_says_why_and_retries(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-failed")
    card = page.locator(".ws-card")
    assert "This step failed: discovery: the model refused this request" in card.inner_text()
    act(page, card.get_by_role("button", name="Retry"))
    assert steps_of(site["failed"]) == [("discovery", 1, "failed"), ("discovery", 2, "queued")]


def test_budget_reached_offers_raise_the_cap_and_requeues_the_step(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-blocked")
    card = page.locator(".ws-card")
    assert (card.locator(".ws-tag").text_content() or "").strip() == "Budget reached"
    assert "This step would pass the $200.00 cap. Spent so far: $200.00." in card.locator(".ws-step-head").inner_text()
    assert card.get_by_role("button", name="Retry").count() == 0
    card.locator("input[name=budget]").fill("300")
    act(page, card.get_by_role("button", name="Raise the cap"))
    assert "The cap is $300.00. The step is queued again for the worker." in notice(page)
    with ledger():
        assert lq.get_pursuit(site["blocked"])["budget_usd"] == 300
    assert steps_of(site["blocked"]) == [("discovery", 1, "blocked"), ("discovery", 2, "queued")]


def test_a_queued_step_shows_its_place_and_a_running_one_its_phase_in_place(page: Any, site: dict[str, int]) -> None:
    """PRO-927's live view, in place since layout v2 (WV9, WV13, WV20): the row, the track and the card's header read the
    one poll, every 10 seconds, and the page shows the result without a reload."""
    from playwright.sync_api import expect

    queued = re.compile(r"Queued, \d+(st|nd|rd|th) in line, after the step the worker is on now\. Likely starts about .+ \(in .+\)\.")
    open_workspace(page, "ws-live-wait")
    assert page.locator(".ws-live").count() == 0   # no band
    row = step_list_row(page, "Discovery")
    assert word_of(row) == "queued"
    expect(row.locator(".ws-row-meta")).to_have_text(queued)
    expect(page.locator(".ws-head-line")).to_have_text(queued)
    assert page.locator(".ws-row-bar").count() == 0   # no bar while it waits
    open_workspace(page, "ws-live-run")
    row = step_list_row(page, "Discovery")
    assert word_of(row) == "working"
    expect(row.locator(".ws-row-meta")).to_have_text(re.compile(r"Phase 2 of 4, \d+%\. Building outline, .+ so far"))
    assert page.locator(".ws-row-bar .ws-working-fill").count() == 1
    assert page.locator(".ws-track > li").first.locator(".fill-working").count() == 1   # the stage's bar moves with it
    head = page.locator(".ws-step-head")
    text = head.locator(".ws-head-line").inner_text()
    assert "Working: building outline, phase 2 of 4." in text and "$0.21 spent so far." in text, text
    bar = head.locator("[role=progressbar]")
    share = bar.get_attribute("aria-valuenow") or "0"
    assert 1 <= int(share) <= 95 and head.locator(".ws-head-percent").inner_text().strip() == f"{share}%"
    phases = [" ".join(t.split()) for t in page.locator(".ws-phases li").all_inner_texts()]
    assert "Discovery" in phases[0] and "40 s" in phases[0], phases   # finished, with its time (WV13)
    assert "Building outline" in phases[1] and "2 more phases" in phases[2], phases
    assert "the step list keeps showing progress" in page.locator(".ws-phases").inner_text()
    assert page.locator(".ws-call-files").count() == 0
    with ledger():   # PRO-959: the files show as soon as the step has read them, not when it ends
        assert lq.step_spent(site["live-run-step"], 0.21, [{"label": "reading the call's files", "seconds": 4.0, "cost": 0.0, "call_files": CALL_FILES},
                                                           {"label": "discovery", "seconds": 40.0, "cost": 0.21}])
    expect(page.locator(".ws-call-files .ws-progress-head")).to_contain_text("2 of 3 read", timeout=30_000)
    assert word_of(step_list_row(page, "Discovery")) == "working"
    with ledger():
        assert lq.finish_step(site["live-run-step"], summary="- Found the notice", cost_usd=0.21)
    page.locator(".ws-card .ws-tag", has_text="Waiting on David Wood").wait_for(timeout=40_000)   # reloaded on its own
    assert page.locator(".ws-row-bar").count() == 0


def test_a_done_step_open_while_a_later_one_runs_shows_it_in_one_line(page: Any, site: dict[str, int]) -> None:
    """WV14: the done step's header says so and read only, with the running step's phase, its share and Open."""
    from playwright.sync_api import expect

    open_workspace(page, "ws-live-two", "discovery")
    head = page.locator(".ws-step-head")
    assert (head.locator(".ws-tag").text_content() or "").strip() == "Done"
    assert head.locator(".ws-head-line p").first.inner_text().strip().endswith("Read only.")
    compact = head.locator(".ws-head-compact")
    expect(compact).to_contain_text(re.compile(r"Opportunity summary: drafting the summary, phase 1 of 2, \d+%"))
    assert word_of(step_list_row(page, "Opportunity summary")) == "working" and page.locator(".ws-row-bar").count() == 1
    compact.get_by_role("link", name="Open").click()
    page.wait_for_url(re.compile(r"\?step=summary$"))
    assert (page.locator(".ws-step-head .ws-tag").text_content() or "").strip() == "Working"


def test_a_working_step_says_so_and_asks_nothing(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-working")
    card = page.locator(".ws-card")
    assert (card.locator(".ws-tag").text_content() or "").strip() == "Working"
    from playwright.sync_api import expect

    expect(card.locator(".ws-head-line p").first).to_have_text(re.compile(r"Working\. .+ so far"))   # live (WV13)
    assert "Nothing to decide until it is saved." in card.locator(".ws-phases").inner_text()
    assert card.get_by_role("button", name="Approve and continue").count() == 0   # no decisions while it works (WV13)
    menu = card.locator(".ws-act-menu")
    assert menu.locator(":scope > summary").inner_text().strip() == "Add material or stop"   # the owner's draft moves (B2)
    items = [t.strip() for t in menu.locator(".menu-body > details > summary").all_text_contents()]
    assert items[0] == "Add material" and items[-1] == "Stop the draft" and items[1].startswith("Move to")


def test_people_working_with_the_owner_add_material_and_tick_items_but_do_not_decide(page: Any, site: dict[str, int]) -> None:
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-material")
    card = page.locator(".ws-card")
    assert card.get_by_role("button", name="Approve and continue").count() == 0
    assert (card.locator(".ws-tag").text_content() or "").strip() == "Waiting on David Wood"   # WV19
    assert card.locator(".ws-head-line").inner_text().strip() == "Waiting on David Wood to decide."
    menu = card.locator(".ws-act-menu")
    assert menu.locator(":scope > summary").inner_text().strip() == "Add material"   # nothing else for Shaun to choose
    menu.locator(":scope > summary").click()
    menu.locator("textarea[name=material]").fill("The parent BAA: https://example.invalid/baa.pdf")
    act(page, menu.locator("form button[type=submit]"))
    assert "Material added." in notice(page)
    assert page.locator(".ws-material-first").inner_text() == "The parent BAA: https://example.invalid/baa.pdf"   # PRO-971
    with ledger():
        events = lq.pursuit_events(site["material"])
    assert (events[-1]["kind"], events[-1]["who"], events[-1]["text"]) == ("material", "Shaun Jones",
                                                                           "The parent BAA: https://example.invalid/baa.pdf")
    open_workspace(page, "ws-gate")
    assert word_of(step_list_row(page, "Go or no-go")) == "waiting on david wood"   # WV16, for Shaun
    page.locator(".ws-steps").get_by_role("button", name="All 2 items").click()
    act(page, page.locator("#ws-checklist").get_by_role("button", name="Tick: Key personnel bios"))
    with ledger():
        items = lq.checklist(site["gate"])
    assert [(i["text"], i["done"], i["done_by"]) for i in items] == [
        ("SAM.gov registration active", 1, "worker"), ("Key personnel bios", 1, "Shaun Jones")]


def test_the_gate_takes_go_with_conditions_and_each_joins_the_checklist(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-gate")
    card = page.locator(".ws-card")
    head = card.locator(".ws-step-head")
    assert (head.locator("h2").text_content() or "").startswith("Go or no-go")
    assert card.get_by_role("button", name="Approve and continue").count() == 0
    assert [t.strip() for t in head.locator(".ws-decide > form > button, .ws-decide > button, .ws-decide > details > summary").all_inner_texts()] == [
        "Go", "Go with conditions", "Ask for changes", "Add material or stop"]   # the No-go is in the menu (WV12)
    head.get_by_role("button", name="Go with conditions").click()
    head.locator(".ws-head-form textarea[name=conditions]").fill("Sign a teaming partner\nGet the cost inputs")
    act(page, head.locator(".ws-head-form").get_by_role("button", name="Go with conditions"))
    assert "Go with conditions recorded. Outline is queued for the worker." in notice(page)
    with ledger():
        gate = [s for s in lq.pursuit_steps(site["gate"]) if s["step"] == "go_no_go"][0]
        items = lq.checklist(site["gate"])
    assert (gate["state"], gate["decision"]) == ("approved", "go_with_conditions")
    assert [(i["text"], i["origin"], i["owner"]) for i in items if i["origin"] == "condition"] == [
        ("Sign a teaming partner", "condition", "David Wood"), ("Get the cost inputs", "condition", "David Wood")]
    assert steps_of(site["gate"])[-1] == ("outline", 1, "queued")


def test_stop_here_no_go_stops_the_draft_and_marks_the_call_not_relevant(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-nogo")
    card = page.locator(".ws-card")
    menu = card.locator(".ws-act-menu")
    assert menu.locator(":scope > summary").get_attribute("aria-haspopup") == "menu"
    menu.locator(":scope > summary", has_text="Add material or stop").click()
    menu.locator("details.ws-stop > summary", has_text="Stop here, no-go").click()
    menu.locator(".ws-stop textarea[name=note]").fill("Hardware-heavy; a software topic would change the answer")
    act(page, menu.locator(".ws-stop").get_by_role("button", name="Stop here, no-go"))
    assert "No-go recorded, and the call is marked Not relevant" in notice(page)
    with ledger():
        assert lq.get_pursuit(site["nogo"])["state"] == "no_go"
        assert lq.get_call("ws-nogo")["human_status"] == "not_relevant"
    assert "No-go" in page.locator(".ws-crumb").inner_text()


def test_the_owner_switches_the_mode_and_is_asked_before_it_approves_the_waiting_step(page: Any, site: dict[str, int]) -> None:
    """PRO-969 (David, 10 Dec 2026): Manual, Semi-Auto or Auto, at any step. A mode that would not stop at the step waiting
    now approves it, so the switch says so first; then the worker goes on by itself and the page follows."""
    from drafting import worker

    log_in(page, "David Wood")
    open_workspace(page, "ws-mode")
    mode = page.locator(".ws-mode")
    assert [t.strip() for t in mode.locator(".ws-mode-switch button").all_inner_texts()] == ["Manual", "Semi-Auto", "Auto"]
    assert mode.locator("button[aria-pressed=true]").inner_text() == "Manual"
    assert mode.locator(".ws-mode-line").inner_text() == "Stops after every step for the owner to review."
    ask = mode.locator(".ws-mode-ask")
    mode.get_by_role("button", name="Semi-Auto").click()
    assert ask.locator("p").inner_text() == "Semi-Auto approves Discovery, which waits for you now, and goes on."
    ask.get_by_role("button", name="Cancel").click()
    assert ask.count() == 0
    with ledger():
        assert lq.get_pursuit(site["mode"])["mode"] == "manual"          # asked, not switched
    mode.get_by_role("button", name="Semi-Auto").click()
    act(page, ask.get_by_role("button", name="Switch to Semi-Auto"))
    assert "Semi-Auto. The worker approves Discovery and goes on, within about 20 seconds." in notice(page)
    assert page.locator(".ws-mode button[aria-pressed=true]").inner_text() == "Semi-Auto"
    assert steps_of(site["mode"]) == [("discovery", 1, "ready")]         # the worker does it, at its next look
    with ledger():
        assert worker.go_on() == 1
    page.wait_for_function("() => [...document.querySelectorAll('.ws-row')].some((r) => /Opportunity summary/.test(r.textContent) "
                           "&& /queued/i.test(r.querySelector('.ws-word')?.textContent ?? ''))", timeout=30_000)
    page.get_by_role("button", name="History", exact=True).click()
    said = page.locator("#ws-history").inner_text()
    assert "Mode: Semi-Auto, was Manual" in said and "Discovery approved automatically (Semi-Auto)" in said


def test_a_mode_that_also_stops_at_the_waiting_step_switches_in_one_click(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-mode-stop")                                  # Alignment, with the Blue team's review
    act(page, page.locator(".ws-mode").get_by_role("button", name="Semi-Auto"))
    assert "Semi-Auto. Stops after each color team review, at Go or no-go and once the submission packet is ready." in notice(page)
    assert steps_of(site["mode-stop"])[-1] == ("alignment", 1, "ready")
    open_workspace(page, "ws-mode-stop")                                  # the last notice leaves the address: act waits for the next
    page.locator(".ws-mode").get_by_role("button", name="Auto", exact=True).click()
    assert "Auto approves Alignment" in page.locator(".ws-mode-ask p").inner_text()
    act(page, page.locator(".ws-mode").get_by_role("button", name="Manual"))
    with ledger():
        assert lq.get_pursuit(site["mode-stop"])["mode"] == "manual"


def test_people_working_with_the_owner_read_the_mode_and_cannot_switch_it(page: Any, site: dict[str, int]) -> None:
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-mode-stop")
    assert page.locator(".ws-mode-name").inner_text() == "Manual" and page.locator(".ws-mode button").count() == 0


def test_the_added_material_is_listed_with_the_steps_that_read_it(page: Any, site: dict[str, int]) -> None:
    """PRO-971 (David, 10 Dec 2026): "nowhere on this page does it show what we've added"."""
    open_workspace(page, "ws-notes")
    block = page.locator(".ws-material")
    assert block.locator(".ws-progress-head").inner_text().split("\n")[-1].strip() == "2 notes"
    rows = block.locator("li")
    assert rows.locator(".ws-material-first").all_inner_texts() == ["NOTE 1 OF 2", "The parent BAA: https://example.invalid/baa.pdf."]
    said = rows.locator(".ws-material-meta").all_inner_texts()
    assert said[0].startswith("David Wood, ") and said[0].endswith(". Read by Discovery.")
    assert said[1].startswith("Shaun Jones, ") and said[1].endswith(". The next step reads it.")
    assert not rows.first.locator(".ws-material-text").is_visible()
    rows.first.locator("summary").click()
    assert "The benchmark is due Fri 18 Dec, not 8 Jan." in rows.first.locator(".ws-material-text").inner_text()
    rows.nth(1).locator("summary").click()
    link = rows.nth(1).locator(".ws-material-text a")
    assert link.get_attribute("href") == "https://example.invalid/baa.pdf" and link.get_attribute("rel") == "noreferrer"
    assert block.get_by_role("button", name="Remove").count() == 0        # nobody is logged in
    open_workspace(page, "ws-approve")
    assert page.locator(".ws-material").count() == 0                      # nothing added, nothing shown


def test_the_calls_files_are_listed_with_how_the_writer_read_each(page: Any, site: dict[str, int]) -> None:
    """PRO-959 (David, 9 Dec 2026): "all attachments are downloaded and reviewed"."""
    open_workspace(page, "ws-files")
    block = page.locator(".ws-call-files")
    assert block.locator(".ws-progress-head").inner_text().split("\n")[-1].strip() == "2 of 3 read, 2 to fetch"
    rows = block.locator("li")
    assert rows.locator(".ws-call-file").all_inner_texts() == ["BAA preface.pdf", "Pricing.xlsx", "Topic details.pdf", "Attachment 4", "The topic DON27BZ02-NV099"]
    assert rows.first.locator(".ws-call-file").get_attribute("href") == "https://example.invalid/drive/BAA-preface.pdf"
    said = rows.locator(".ws-call-file-meta").all_inner_texts()
    assert said[0] == "PDF, 50 pages, 805 KB, from SAM.gov."   # PRO-958: where the worker fetched it
    assert said[1] == "Not read: a spreadsheet. Save it as a PDF in the folder and the next step reads it."
    assert said[2] == "Scanned PDF, read from its transcript, 539 KB. Check the transcript"
    assert rows.nth(2).locator(".ws-call-file-meta a").get_attribute("href") == "https://example.invalid/drive/transcript"
    assert said[3:] == ["Yours to fetch: SAM.gov does not give it without a login.", "Yours to fetch: search DSIP's topics for DON27BZ02-NV099."]
    assert [rows.nth(n).locator("a").get_attribute("href") for n in (3, 4)] == ["https://example.invalid/files/d/download", "https://example.invalid/topics"]
    assert "One that is yours to fetch leaves this list once a file with its name is there." in block.inner_text()   # PRO-960
    assert "Requirements and checklist was written without these files. To bring them in, send the draft back to that step." in block.inner_text()
    folder = block.locator(".hint a")
    assert (folder.inner_text(), folder.get_attribute("href")) == ("00_solicitation on Drive", "https://example.invalid/drive/00_solicitation")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    open_workspace(page, "ws-approve")
    assert page.locator(".ws-call-files").count() == 0   # no Drive folder yet, and nothing read


def test_files_no_step_has_read_yet_are_listed_for_the_next_one(page: Any, site: dict[str, int]) -> None:
    """David, 10 Dec 2026: "why does this section say none of the files have been read yet? I looked in the drive folders and
    all of the files are in the folder"."""
    open_workspace(page, "ws-folder")
    block = page.locator(".ws-call-files")
    assert block.locator(".ws-progress-head").inner_text().split("\n")[-1].strip() == "2 files, none read yet"
    assert block.locator(".ws-call-file").all_inner_texts() == ["Amendments/Amendment 1.pdf", "NAVY instructions.pdf"]
    assert set(block.locator(".ws-call-file-meta").all_inner_texts()) == {"In the folder. The next step reads it."}
    assert block.locator(".ws-call-file").first.get_attribute("href") == "https://example.invalid/drive/wait-0"
    assert "Requirements and checklist was written without these files." in block.inner_text()


def test_a_note_is_removed_by_the_person_who_added_it_or_the_owner(page: Any, site: dict[str, int]) -> None:
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-notes")
    rows = page.locator(".ws-material li")
    rows.first.locator("summary").click()
    assert rows.first.get_by_role("button", name="Remove").count() == 0   # David's
    rows.nth(1).locator("summary").click()
    act(page, rows.nth(1).get_by_role("button", name="Remove"))
    assert "Removed. The Writer no longer reads it, and the history keeps it." in notice(page)
    assert page.locator(".ws-material li").count() == 1
    with ledger():
        events = lq.pursuit_events(site["notes"])
    assert [e["text"] for e in events if e["kind"] == "material_off"] == ["The parent BAA: https://example.invalid/baa.pdf."]
    assert events[-1]["who"] == "Shaun Jones" and events[-1]["text"].startswith("Removed added material: The parent BAA")


def test_show_history_lists_what_happened(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-approve")
    assert page.locator("#ws-history").is_hidden()
    page.get_by_role("button", name="History", exact=True).click()   # named History in layout v2 (WV2)
    history = page.locator("#ws-history")
    assert history.is_visible()
    assert "Started the draft: White paper, Manual" in history.inner_text()


# --------------------------------------------------------------------- layout v2 (docs/design/workspace-v2, PRO-930)

LAYOUT = """() => {
  const box = (s) => { const r = document.querySelector(s).getBoundingClientRect();
                       return {left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width}; };
  return {page: box('.ws-page'), steps: box('.ws-steps'), card: box('.ws-card'), title: box('.ws-head-text'),
          width: document.documentElement.clientWidth, position: getComputedStyle(document.querySelector('.ws-steps')).position};
}"""


def test_the_workspace_uses_the_screen_and_stacks_below_1100_px(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-approve")
    for width in (1280, 1440, 1920, 2560):   # the app's page rule, as on Home: the whole window, 24 px each side (David,
        page.set_viewport_size({"width": width, "height": 900})   # 8 Dec 2026, overruling WV1's 2,200 px); a 480 px list
        m = page.evaluate(LAYOUT)
        assert abs(m["page"]["left"] - 24) < 1 and abs(m["page"]["right"] - (m["width"] - 24)) < 1, (width, m)
        assert abs(m["steps"]["width"] - 480) < 1 and abs(m["steps"]["left"] - m["page"]["left"]) < 1, (width, m)
        assert abs(m["card"]["left"] - (m["steps"]["right"] + 20)) < 1 and abs(m["card"]["right"] - m["page"]["right"]) < 1, (width, m)
        assert m["title"]["width"] <= 1400.5 and m["position"] == "sticky", (width, m)
    page.set_viewport_size({"width": 1000, "height": 900})   # B9: stacked, the list first and full width, not sticky
    m = page.evaluate(LAYOUT)
    assert m["steps"]["bottom"] <= m["card"]["top"] and abs(m["steps"]["width"] - m["card"]["width"]) < 1, m
    assert m["position"] == "static", m


def test_the_step_list_stays_in_view_and_scrolls_itself_when_taller_than_the_window(page: Any, site: dict[str, int]) -> None:
    page.set_viewport_size({"width": 1440, "height": 600})
    open_workspace(page, "ws-rev-view")
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(300)
    m = page.evaluate("""() => { const e = document.querySelector('.ws-steps'); const s = getComputedStyle(e);
                                 return {top: e.getBoundingClientRect().top, max: s.maxHeight, overflow: s.overflowY, y: window.scrollY}; }""")
    assert m["y"] > 0 and abs(m["top"] - 16) < 1, m   # the card scrolled; the list stayed 16 px from the top (WV5)
    assert m["max"] == "552px" and m["overflow"] == "auto", m   # 600 less 16 above and the page's 32 below


def test_the_header_reads_portal_and_format_due_owner_and_the_drive_path(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-drive")
    facts = page.locator(".ws-facts")
    parts = [t.strip() for t in facts.locator(":scope > *").all_inner_texts()]
    assert parts[0] == "SAM.gov / White paper", parts   # WV2, in this order
    assert parts[1].startswith("Due ") and "days left" in parts[1], parts
    assert "Owner: David Wood" in parts[2] and "Working with: Shaun Jones" in parts[3], parts
    link = facts.locator("a.ws-drive")                  # WV3: the icon, then the path as one link
    assert link.get_attribute("href") == "https://drive.google.com/drive/folders/folder-123"
    assert link.get_attribute("target") == "_blank"
    assert link.get_attribute("title") == "Open the proposal's folder in Google Drive"
    assert link.locator("img").get_attribute("src") == "/logos/google-drive.png"
    assert [t.strip() for t in link.locator(".ws-drive-part").all_inner_texts()] == [
        "Google Drive", "02 Submissions", "2026-11-10_sam_workspace-drive"]
    assert link.locator(".ws-drive-folder").evaluate("e => getComputedStyle(e).textOverflow") == "ellipsis"
    tools = [t.strip() for t in page.locator(".ws-tools button").all_inner_texts()]
    assert tools == ["People", "History"], tools          # no checklist yet on this draft


def test_a_success_notice_shows_as_a_toast_until_dismissed(page: Any, site: dict[str, int]) -> None:
    page.goto(f"{WEB}/proposals/ws-approve?notice=Go%20recorded.%20The%20outline%20is%20queued.", wait_until="load", timeout=120_000)
    toast = page.locator(".ws-toast")
    assert toast.get_attribute("role") == "status"
    assert toast.locator(".ws-toast-word").inner_text().strip().lower() == "done"
    assert "Go recorded. The outline is queued." in toast.inner_text()
    assert page.locator(".notice").count() == 0             # no banner above the page (WV4)
    where = toast.evaluate("""e => { const r = e.getBoundingClientRect(); return {position: getComputedStyle(e).position,
                                     right: document.documentElement.clientWidth - r.right, bottom: window.innerHeight - r.bottom}; }""")
    assert where["position"] == "fixed" and abs(where["right"] - 24) < 1 and abs(where["bottom"] - 24) < 1, where
    page.wait_for_timeout(3000)
    assert toast.is_visible()                                # no timer (B8)
    toast.get_by_role("button", name="Dismiss").click()
    assert page.locator(".ws-toast").count() == 0
    assert "notice=" not in page.url                         # a reload does not bring it back


def test_the_cards_header_keeps_the_decision_in_view_while_a_long_card_scrolls(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    page.set_viewport_size({"width": 1440, "height": 600})
    open_workspace(page, "ws-rev-view", "reviews")
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(300)
    head = page.locator(".ws-step-head").bounding_box()
    approve = page.locator(".ws-step-head").get_by_role("button", name="Approve and continue").bounding_box()
    assert head is not None and approve is not None
    assert page.evaluate("window.scrollY") > 0 and abs(head["y"]) < 1, head   # stuck to the top of the window (WV11)
    assert 0 <= approve["y"] and approve["y"] + approve["height"] <= 600, approve


def before(page: Any, first: str, second: str) -> bool:
    """Whether the first element comes before the second on the page."""
    return bool(page.evaluate("([a, b]) => Boolean(document.querySelector(a).compareDocumentPosition(document.querySelector(b)) & 4)",
                              [first, second]))


def test_each_gate_review_opens_in_place_with_what_it_found_and_its_file(page: Any, site: dict[str, int]) -> None:
    """Layout v2 (WV15, B7, A7): one row for each gate near the top of its step's card; a pass stays closed, problems open."""
    open_workspace(page, "ws-outline")
    pink = page.locator("#review-pink")
    assert pink.evaluate("e => e.tagName") == "DETAILS" and pink.get_attribute("open") is None   # a pass stays closed
    summary = pink.locator("summary").inner_text()
    for expected in ("Pink team: passed", "Passed: every requirement has a home in the outline", "Show review"):
        assert expected in summary, expected
    assert before(page, "#review-pink", ".ws-sections")   # before the Sections table
    pink.locator("summary").click()
    body = pink.inner_text()
    for expected in ("Rules applied", "The call's instructions and its evaluation criteria", "Checks", "Every requirement has a home",
                     "12 of 12", "Gaps", "None.", "by the Pink team agent. 48 s, $0.06.", "Hide review"):
        assert expected in body, expected
    assert pink.get_by_role("link", name="Read the full review in Drive").get_attribute("href") == "https://drive.example.invalid/pink-review"

    open_workspace(page, "ws-align")
    blue = page.locator("#review-blue")
    assert blue.get_attribute("open") is not None   # a theme cut is a problem, so it opens (B7)
    text = blue.inner_text()
    for expected in ("Blue team: 1 theme cut", "Kept 1 win theme, cut 1", "Kept", "Echo C2 offline", "Technical merit", "Cut",
                     "Fast fielding", "No stated factor scores speed", "Verdict 1 theme cut. Kept 1 win theme, cut 1.",
                     "1 of 2 before the cuts; the 1 kept passes.", "1 of 2 before the cuts; the 1 kept fails."):
        assert expected in text, expected
    assert text.index("Verdict 1 theme cut") < text.index("Rules applied") < text.index("Themes score")   # the verdict comes first (PRO-965)
    words = blue.locator(".gate-checks .ws-word")
    assert [w.lower() for w in words.all_inner_texts()] == ["pass", "fail"] and "tone-conflict" not in (words.first.get_attribute("class") or "")

    open_workspace(page, "ws-rev-view", "reviews")
    red, gold = page.locator("#review-red"), page.locator("#review-gold")
    assert red.get_attribute("open") is not None and "Red team: 1 deficiency" in red.locator("summary").inner_text()
    assert "No resume for the principal investigator (page 9)" in red.inner_text() and "External evaluator" in red.inner_text()
    assert "by the Red team agents. 3 min 40 s, $0.55." in red.inner_text()
    assert before(page, "#review-red", "#review-gold")   # the Gold team follows the Red team
    assert gold.get_attribute("open") is not None and "Gold team: fix first" in gold.locator("summary").inner_text()
    assert "No resume letter for the PI (review 1, page 9)" in gold.inner_text()
    assert gold.get_by_role("link", name="Read the full review in Drive").get_attribute("href") == "https://drive.example.invalid/gold-review"

    open_workspace(page, "ws-fin-gate", "final")
    glove = page.locator("#review-white-glove")
    assert glove.get_attribute("open") is not None and "White glove: 2 to fix" in glove.locator("summary").inner_text()
    assert "No distribution statement on the cover" in glove.inner_text() and "Rename it to the topic number" in glove.inner_text()


def test_a_gate_row_in_the_step_list_opens_its_review_on_the_card(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-outline")
    page.locator(".ws-steps a[href$='#review-pink']").click()
    page.wait_for_url(re.compile(r"#review-pink$"))
    page.locator("#review-pink[open]").wait_for(timeout=5_000)   # opened on arrival, though a pass starts closed


GREEN, BLUE = "rgb(128, 219, 162)", "rgb(126, 204, 255)"   # --approve, and --info (also the Blue team's own color)
COLORED = """([green, blue]) => [...document.querySelectorAll('.ws-page *')].filter((e) => !e.closest('.dia')).flatMap((e) => {
  const c = getComputedStyle(e);
  return [c.color, c.backgroundColor].flatMap((v) => v === green ? [['green', e.textContent.trim().slice(0, 40)]]
    : v === blue ? [['blue', e.textContent.trim().slice(0, 40)]] : []);
})"""


def test_green_only_moves_a_proposal_forward_and_working_is_never_blue(page: Any, site: dict[str, int]) -> None:
    """Layout v2 (WV17): grey by default; green only on Approve, Go and Mark submitted (and the toast's Done); no blue
    for a state, a check, a rating or a button. The gates' diamonds keep their own colors."""
    log_in(page, "David Wood")
    for call, step in (("ws-discovery", ""), ("ws-summary", ""), ("ws-align", ""), ("ws-brief", ""), ("ws-outline", ""),
                       ("ws-rev-view", "reviews"), ("ws-fin-gate", "final"), ("ws-live-run", "")):
        open_workspace(page, call, step)
        classes = page.locator(".ws-page .tone-good, .ws-page .tone-info, .ws-page .fn-approve, .ws-page .fn-change")
        assert classes.count() == 0, (call, classes.first.evaluate("e => e.outerHTML.slice(0, 160)"))
        found = page.evaluate(COLORED, [GREEN, BLUE])
        assert all(kind == "green" and text in ("Approve and continue", "Continue to Alignment", "Go", "Mark submitted")
                   for kind, text in found), (call, found)


def test_the_workspace_reads_for_screen_readers_and_keeps_still_when_asked(page: Any, site: dict[str, int]) -> None:
    """Layout v2 (WV21): every control named, the open row and the current stage marked, a value on each bar that shows
    one, the toast a status and an error an alert, and no motion under prefers-reduced-motion."""
    page.emulate_media(reduced_motion="reduce")
    open_workspace(page, "ws-live-two", "summary")   # its summary is still running
    unnamed = page.evaluate("""() => [...document.querySelectorAll('.ws-page button, .ws-page a[href], .ws-page summary')]
      .filter((e) => !(e.getAttribute('aria-label') || e.textContent.trim() || e.getAttribute('title')))
      .map((e) => e.outerHTML.slice(0, 120))""")
    assert unnamed == [], unnamed
    assert page.locator(".ws-steps [aria-current=page]").count() == 1 and page.locator(".ws-track [aria-current=step]").count() == 1
    bars = page.locator(".ws-page [role=progressbar]").all()
    assert bars and all(bar.get_attribute("aria-valuenow") for bar in bars)
    assert page.locator(".ws-row-bar").get_attribute("aria-hidden") == "true" and page.locator(".ws-track").count() == 1
    still = page.evaluate("""() => [...document.querySelectorAll('.ws-working-fill, .fill-working')]
      .map((e) => getComputedStyle(e).animationName)""")
    assert still and all(name == "none" for name in still), still
    page.goto(f"{WEB}/proposals/ws-approve?notice=Saved%20for%20the%20test.&error=Refused%20for%20the%20test.",
              wait_until="load", timeout=120_000)
    assert page.locator(".ws-toast").get_attribute("role") == "status"
    assert page.locator(".ws-step-head .notice").get_attribute("role") == "alert"


def test_a_call_without_a_draft_says_so_and_an_unknown_call_is_not_found(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-undrafted")
    assert "This call has no draft yet." in page.locator("main").inner_text()
    response = page.goto(f"{WEB}/proposals/no-such-call", wait_until="load", timeout=120_000)
    assert response is not None and response.status == 404


# --------------------------------------------------------------------- each step's own screen (PRO-581)

def test_discovery_lists_its_eight_tasks_and_what_is_left_to_fetch(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-discovery")
    card = page.locator(".ws-card")
    assert card.locator(".ws-tasks li").count() == 8
    assert card.locator(".ws-progress").inner_text() == "6 of 8 done, 2 for you"
    assert "for you" in card.locator(".ws-tasks li").first.inner_text()
    assert "The call page on SAM.gov, for amendments" in card.inner_text()
    assert "Result expected by 2027-04-15" in card.inner_text()
    assert "Put each file in 00_solicitation, in the draft's Drive folder. The next step reads it." in card.inner_text()   # PRO-959
    files = card.locator(".ws-attachments")   # PRO-957: the call's attachments as the scan kept them
    assert "The Writer does not download these." in files.inner_text()
    assert [a.get_attribute("href") for a in files.locator("a").all()] == [
        "https://example.invalid/files/a/download", "https://example.invalid/files/b/download"]
    assert "It cannot open the portal; the worker fetches the files SAM.gov, NSTXL, DOE SBIR and Space Florida post." in page.locator("main").inner_text()


def test_the_summary_shows_the_key_facts_and_continues_to_alignment(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-summary")
    card = page.locator(".ws-card")
    assert "The Army wants edge AI decision aids." in card.locator(".ws-lead").inner_text()
    rows = card.locator(".ws-rows").inner_text()
    assert "DEPT OF THE ARMY" in rows and "Sources Sought" in rows
    act(page, card.get_by_role("button", name="Continue to Alignment"))
    assert steps_of(site["summary"])[-2:] == [("summary", 1, "approved"), ("alignment", 1, "queued")]


def test_alignment_carries_claudes_angle_forward(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-align")
    card = page.locator(".ws-card")
    assert "Strong on C2, one gap" in card.locator(".ws-verdict").inner_text()
    assert [t.split("\n")[0] for t in card.locator(".ws-tagged li").all_inner_texts()] == ["fits", "risk"]
    marked = f"{ANGLE}. Leave out what the Blue team cut: Fast fielding."   # the angle offered names what was cut (PRO-965)
    pair = card.locator(".ws-pair").inner_text()
    assert "Lead with Echo C2" in pair and ANGLE in pair and marked not in pair   # shown as the step saved it, before the worker named them
    card.locator(".ws-step-head").get_by_role("button", name="Approve and continue").click()   # its direction opens (WV12)
    form = card.locator(".ws-head-form")
    assert form.locator("input[value=keep]").is_checked()
    assert "The Blue team cut this theme, and the next steps are told to leave it out whichever direction you choose: Fast fielding." in form.inner_text()
    form.locator("input[value=claude]").check()
    act(page, form.get_by_role("button", name="Approve and continue"))
    with ledger():
        assert lq.get_pursuit(site["align"])["direction"] == marked
        assert lq.pursuit_events(site["align"])[-2]["kind"] == "direction"


def test_alignment_takes_a_new_direction(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-align-new")
    card = page.locator(".ws-card")
    card.locator(".ws-step-head").get_by_role("button", name="Approve and continue").click()
    form = card.locator(".ws-head-form")
    form.locator("input[value=new]").check()
    form.locator("textarea[name=direction]").fill("Lead with the offline demo and the Cobra Gold numbers")
    act(page, form.get_by_role("button", name="Approve and continue"))
    with ledger():
        assert lq.get_pursuit(site["align-new"])["direction"] == "Lead with the offline demo and the Cobra Gold numbers"


def test_requirements_show_their_rows_and_a_checklist_ticked_from_the_card(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-req")
    card = page.locator(".ws-card")
    rows = card.locator(".ws-rows").first.inner_text().lower()   # the labels are capitalised by the stylesheet
    for expected in ("volumes", "one white paper", "page limit and format", "10 pages, 12 point, pdf", "eligibility"):
        assert expected in rows, expected
    assert "submission checklist, 1 of 2 done" in card.inner_text().lower()
    act(page, card.get_by_role("button", name="Tick: Company profile figures"))
    with ledger():
        assert [i["done"] for i in lq.checklist(site["req"])] == [1, 1]


def test_the_gate_shows_the_brief_and_fills_in_claudes_conditions(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-brief")
    card = page.locator(".ws-card")
    brief = card.locator(".ws-subsection").inner_text()
    for expected in ("Moderate fit", "C2 matches; no Army past performance yet.", "Echo C2 offline", "No Army past performance.",
                     "Team with a partner who has it", "30 days to the deadline", "Go with conditions", "Go once a partner signs."):
        assert expected in brief, expected
    card.locator(".ws-step-head").get_by_role("button", name="Go with conditions").click()
    assert card.locator(".ws-head-form textarea[name=conditions]").input_value() == "Sign a teaming partner\nConfirm the cost inputs"


def test_the_outline_lists_its_sections_and_locks_the_direction_and_past_work_when_approved(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-outline")
    card = page.locator(".ws-card")
    assert "direction, last chance to change" in card.inner_text().lower()
    assert "Cut by the Blue team: Fast fielding." in card.locator(".ws-box").first.inner_text()   # PRO-965
    assert [c.inner_text() for c in card.locator(".ws-sections tbody tr td").all()] == [
        "1. Technical Approach", "Technical merit", "5 pages", "Cobra Gold 2026", "Technical",
        "2. Past Performance", "Relevance", "3 pages", "Vulcan exercise", "Past performance"]
    assert "No section answers: Cost realism" in card.inner_text()
    act(page, card.get_by_role("button", name="Remove C2 prototype white paper"))
    open_workspace(page, "ws-outline")          # a fresh page between actions, after the redirect's re-render
    card = page.locator(".ws-card")
    card.locator("input[name=add]").fill("Cobra Gold 2026 after-action report")
    act(page, card.locator("form", has=page.locator("input[name=add]")).get_by_role("button", name="Add", exact=True))
    open_workspace(page, "ws-outline")
    card = page.locator(".ws-card")
    card.locator("summary", has_text="Edit").click()
    card.locator("textarea[name=direction]").fill("Lead with the Cobra Gold results")
    act(page, card.get_by_role("button", name="Save the direction"))
    with ledger():
        pursuit = lq.get_pursuit(site["outline"])
    assert json.loads(pursuit["builds_on"]) == [{"id": None, "name": "Cobra Gold 2026 after-action report"}]
    assert pursuit["direction"] == "Lead with the Cobra Gold results"
    open_workspace(page, "ws-outline")
    act(page, page.locator(".ws-card").get_by_role("button", name="Approve and continue"))
    open_workspace(page, "ws-outline", "outline")
    card = page.locator(".ws-card")
    assert "last chance" not in card.inner_text().lower()
    assert card.locator("input[name=add]").count() == 0 and card.locator("summary", has_text="Edit").count() == 0


def test_the_outline_names_each_sections_writer_when_more_than_one_writes(page: Any, site: dict[str, int]) -> None:
    """PRO-906: who drafts each section shows before the outline is approved, when the First draft will split it among the
    volume writers (PRO-905); an outline with one writer, or from before the writers, has no Writer column."""
    open_workspace(page, "ws-outline", "outline")
    heads = page.locator(".ws-card .ws-sections thead th").all_inner_texts()
    assert [h.strip().lower() for h in heads] == ["section", "criterion", "share", "draws on", "writer"]
    open_workspace(page, "ws-outline-lib", "outline")
    heads = page.locator(".ws-card .ws-sections thead th").all_inner_texts()
    assert "writer" not in [h.strip().lower() for h in heads] and len(heads) == 4


def test_the_first_draft_shows_its_size_and_what_is_left_to_fill(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-draft")
    rows = page.locator(".ws-card .ws-rows").inner_text()
    assert "3,240" in rows and "1 PERSON WRITES, 60 NEEDS INPUT" in rows
    assert "Not ready: 1 PERSON WRITES, 60 NEEDS INPUT; band clean (provisional)" in rows
    assert page.locator(".ws-card .ws-rows a", has_text="See the latest result").get_attribute("href") == "?step=draft&view=slop"


def test_the_owner_changes_who_works_with_them(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-people")
    page.get_by_role("button", name="People").click()
    panel = page.locator("#ws-people")
    assert panel.locator(".chip-check .person .avatar").count() == panel.locator(".chip-check").count() > 0
    panel.get_by_label("Lisa Hall").check()
    act(page, panel.get_by_role("button", name="Save who works on it"))
    with ledger():
        assert json.loads(lq.get_pursuit(site["people"])["collaborators"]) == ["Shaun Jones", "Lisa Hall"]


# ------------------------------------------------------------------------------ Reviews and the AI slop check (phase 8b)

def test_reviews_lists_the_check_the_reviewers_their_ratings_and_each_change(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-rev-view", "reviews")
    card = page.locator(".ws-card")
    assert (card.locator(".ws-step-head h2").text_content() or "").startswith("Reviews")
    rows = card.locator(".ws-reviewers > li")
    assert rows.count() == 4
    first = rows.nth(0).inner_text()
    assert "AI slop check" in first and VERDICT in first and "automatic" in first
    external = rows.nth(1).inner_text()
    for expected in ("External evaluator", "Technical merit", "Good", "Key people", "Marginal", "2 changes, 2 to decide", "to decide"):
        assert expected in external, expected
    assert "Second evaluator" in rows.nth(2).inner_text() and "Acceptable" in rows.nth(2).inner_text()
    assert "does not rate the criteria" in rows.nth(3).inner_text()
    rows.nth(1).locator("summary", has_text="Findings").click()
    findings = rows.nth(1).inner_text()
    assert "Two bios missing" in findings   # with the Red team's deficiencies and risks (PRO-911)
    assert "No resume for the principal investigator (page 9)" in findings and "Hiring lags the schedule (page 7)" in findings
    change = card.locator("#changes-evaluator_1 .ws-change").first
    text = change.inner_text()
    for expected in ("1. Technical approach", "We use wordtwo.", "We use the C2 prototype.", "Name the system"):
        assert expected in text, expected
    for name in ("Accept", "Reject"):
        assert change.get_by_role("button", name=name, exact=True).count() == 1
    assert change.locator("summary", has_text="Edit").count() == 1
    # Approval waits until every change is decided (PW12).
    assert card.get_by_role("button", name="Approve and continue").is_disabled()
    assert "Decide every change first: 4 still to decide." in card.locator(".ws-step-head").inner_text()   # in words too


def test_a_round_of_fixes_shows_what_became_of_each_finding(page: Any, site: dict[str, int]) -> None:
    """PRO-973: what the Writer fixed, what waits for a person and what that person must do, and who read the new draft."""
    log_in(page, "David Wood")
    open_workspace(page, "ws-rev-round", "reviews")
    card = page.locator(".ws-card")
    assert "Redone by the worker: Fix the 3 problems the reviews found (round 1 of 3)." in card.inner_text()
    done = card.locator("#round")
    assert "ROUND 1 OF FIXES, DRAFT V2.1: 2 OF 3 FINDINGS FIXED, 1 FOR A PERSON" in done.locator("h3").inner_text().upper()
    rows = [row.split("\n") for row in done.locator("li").all_inner_texts()]
    assert [(r[0].lower(), r[1], r[2]) for r in rows] == [
        ("fixed", "No resume for the PI (page 9)", "Added the resume from the past bids"),
        ("fixed", "The plan repeats itself", "Merged the two paragraphs"),
        ("for a person", "No letter of commitment", "Ask the partner to sign the letter")]
    red = card.locator("#review-red").inner_text()
    assert "2 deficiencies, 1 of them for a person, disqualifying until fixed" in red
    assert "for a person ask the partner to sign the letter" in " ".join(red.split()).lower()
    assert "for a person ask the partner to sign the letter" in " ".join(card.locator("#review-gold").inner_text().split()).lower()
    assert "Claims with no fact behind them, 1" in card.inner_text() and "The team has run the test" in card.inner_text()
    leadership = card.locator(".ws-reviewers > li").nth(3).inner_text()
    assert "Read the draft before the fixes" in leadership and "first look" in leadership.lower()


def test_people_working_with_the_owner_see_the_changes_but_do_not_decide_them(page: Any, site: dict[str, int]) -> None:
    log_in(page, "Shaun Jones")
    open_workspace(page, "ws-rev-view", "reviews")
    card = page.locator(".ws-card")
    assert card.locator(".ws-change").count() == 4
    assert card.get_by_role("button", name="Accept", exact=True).count() == 0
    assert card.get_by_role("button", name="Accept all").count() == 0
    assert card.locator(".ws-head-line").inner_text().strip() == "Waiting on David Wood to decide."


def test_the_owner_accepts_rejects_and_edits_each_change_then_approves(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-rev-decide", "reviews")
    changes = page.locator(".ws-card .ws-change")
    act(page, changes.nth(0).get_by_role("button", name="Accept", exact=True))
    assert "Accepted the change to 1. Technical approach." in notice(page)
    assert re.search(r"#change-\d+$", page.url)
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    act(page, page.locator(".ws-card .ws-change").nth(1).get_by_role("button", name="Reject", exact=True))
    assert "Rejected the change to 2. Plan." in notice(page)
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    act(page, page.locator(".ws-card .ws-change").nth(1).get_by_role("button", name="Undo"))
    assert "The change to 2. Plan is back to decide." in notice(page)
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    act(page, page.locator(".ws-card .ws-change").nth(1).get_by_role("button", name="Reject", exact=True))
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    third = page.locator(".ws-card .ws-change").nth(2)
    third.locator("summary", has_text="Edit").click()
    third.locator("textarea[name=edited_text]").fill("Costs are $150,000 over nine months.")
    act(page, third.get_by_role("button", name="Save your version"))
    assert "Edited the change to 3. Costs." in notice(page)
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    act(page, page.locator("#changes-leadership").get_by_role("button", name="Accept all"))
    assert "Velocity leadership: accepted 1 change." in notice(page)
    assert changes_of(site["rev-decide"]) == [
        ("1. Technical approach", "accepted", "David Wood", None), ("2. Plan", "rejected", "David Wood", None),
        ("3. Costs", "edited", "David Wood", "Costs are $150,000 over nine months."), ("4. Transition", "accepted", "David Wood", None)]
    open_workspace(page, "ws-rev-decide", "reviews")   # a clean address, so act() waits for the next notice
    card = page.locator(".ws-card")
    assert "your version" in card.locator(".ws-change").nth(2).inner_text().lower()
    assert "Accepted by David Wood" in card.locator(".ws-change").nth(0).inner_text()
    act(page, card.get_by_role("button", name="Approve and continue"))
    assert "Approved with 2 accepted, 1 edited, 1 rejected. Final checks is queued for the worker." in notice(page)
    assert steps_of(site["rev-decide"])[-2:] == [("reviews", 1, "approved"), ("final", 1, "queued")]
    page.get_by_role("button", name="History", exact=True).click()
    assert "Reviews approved: 2 accepted, 1 edited, 1 rejected" in page.locator("#ws-history").inner_text()


def test_a_decision_from_a_page_left_open_saves_nothing(page: Any, site: dict[str, int]) -> None:
    from ledger.db import q, tx

    log_in(page, "David Wood")
    open_workspace(page, "ws-rev-stale", "reviews")
    with ledger():
        step = next(s for s in lq.pursuit_steps(site["rev-stale"]) if s["step"] == "reviews")
        first, *others = lq.step_changes(step["id"])
        assert lq.decide_change(first["id"], "David Wood", "rejected")
    act(page, page.locator(".ws-card .ws-change").first.get_by_role("button", name="Accept", exact=True))
    assert "That change was decided already" in page.locator(".notice").first.inner_text()
    assert changes_of(site["rev-stale"])[0][1] == "rejected"
    # The page saw every change decided, then one came back to decide elsewhere: Approve refuses (PW12).
    with ledger():
        for change in others:
            assert lq.decide_change(change["id"], "David Wood", "accepted")
    open_workspace(page, "ws-rev-stale", "reviews")
    with ledger(), tx() as conn:
        q(conn, "UPDATE step_changes SET state = 'proposed', decided_by = NULL, decided_at = NULL WHERE id = ?", (others[0]["id"],))
    act(page, page.locator(".ws-card").get_by_role("button", name="Approve and continue"))
    assert "Decide every change first: 1 still to decide." in page.locator(".notice").first.inner_text()
    assert steps_of(site["rev-stale"])[-1] == ("reviews", 1, "ready")


def test_the_slop_check_result_shows_the_verdict_what_is_open_and_what_to_fix(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-rev-view", "reviews")
    page.locator(".ws-reviewers a", has_text="See the result").click()
    page.wait_for_url(re.compile(r"view=slop"))
    card = page.locator(".ws-card")
    assert "STEP 8 OF 9 · REVIEWS · AI SLOP CHECK" in card.locator(".ws-band").inner_text().upper()
    assert "not ready" in card.locator(".ws-band .badge").inner_text().lower()
    box = card.locator(".ws-verdict-box").inner_text()
    for expected in (VERDICT, "light", "9 points", "Confidence: normal, 2,140 words", "on Draft v2", "provisional until they are calibrated"):
        assert expected in box, expected
    assert "Fixed on its own before this scan: 7" in card.locator(".ws-fixed").inner_text()
    placeholders = card.locator("[aria-label='Open placeholders']").inner_text()
    assert "Open placeholders, 3".lower() in placeholders.lower()
    assert "White paper. [PERSON WRITES: the opening]" in placeholders and "2. Technical approach. [NEEDS INPUT" in placeholders
    hot = card.locator("[aria-label='Paragraphs to revise first']").inner_text()
    assert "2. Technical approach" in hot and "3 findings: contrast frames, overused words" in hot and "Lines 8 to 11" in hot
    families = card.locator("[aria-label='Findings by family'] .ws-family-head strong").all_inner_texts()
    assert families == ["Contrast frames", "Overused words", "Lists of three", "Greetings"]
    found = card.locator("[aria-label='Findings by family']").inner_text()
    assert "Say what the thing does." in found and "Tool residue: none · Tracking parameters: none · House rules: none" in found
    faults = card.locator("[aria-label='Proposal faults']").inner_text()
    assert "Sentence copied from the solicitation" in faults and "These do not count toward the band." in faults
    assert "1 finding was left out for that reason" in faults
    # Patterns and fixes only (PW23): no model or chatbot named, and nothing about who wrote the text.
    text = card.inner_text()
    for banned in ("GPT era", "Claude era", "chatbot", "written by AI", "AI-generated", "probability", "likely AI"):
        assert banned.lower() not in text.lower(), banned


def test_the_result_shows_what_was_rewritten_with_the_verdict_before_and_why_the_rest_stayed(page: Any, site: dict[str, int]) -> None:
    page.goto(f"{WEB}/proposals/ws-rev-view?step=reviews&view=slop", wait_until="load", timeout=120_000)
    part = page.locator("[aria-label='Rewritten passages']")
    assert [h.lower() for h in part.locator("h3").all_inner_texts()] == ["rewritten after the first scan, 1", "marked and left as it is, 1"]
    was, now = part.locator(".ws-was-now > div").all_inner_texts()
    assert "revise" in was and "band revise (provisional)" in was and "light" in now and VERDICT in now
    done, left = part.locator(".ws-passages > li").all()
    assert "2. Technical approach" in done.inner_text() and "Overused words: wordfour · Untestable service words: timely" in done.inner_text()
    assert done.locator("dd").all_inner_texts() == ["We use wordfour in a timely way.", "We run the C2 prototype within 10 days.",
                                                    "Named the system and the time the draft already gives."]
    assert left.locator("dd").all_inner_texts() == ["| M1 | Kickoff meeting |", "The call names this milestone in these words."]
    page.goto(f"{WEB}/proposals/ws-fin-gate?step=final&view=slop", wait_until="load", timeout=120_000)   # nothing was marked in this one
    assert page.locator(".ws-verdict-box").count() == 1 and page.locator("[aria-label='Rewritten passages']").count() == 0


def test_a_line_link_opens_the_scanned_text_beside_the_list(page: Any, site: dict[str, int]) -> None:
    page.goto(f"{WEB}/proposals/ws-rev-view?step=reviews&view=slop", wait_until="load", timeout=120_000)
    card = page.locator(".ws-card")
    card.locator("[aria-label='Open placeholders'] a", has_text="Line 8").click()
    page.wait_for_url(re.compile(r"lines=8#p-8$"))
    aside = page.locator(".ws-slop-text")
    assert "draft v2, line 8" in aside.locator("h3").inner_text().lower()
    hit = aside.locator("li.hit")
    assert hit.count() == 1 and "The partner is [NEEDS INPUT: the partner's name]." in hit.inner_text()
    assert "NEEDS INPUT, open" in hit.inner_text()
    card.locator("[aria-label='Paragraphs to revise first'] a", has_text="Lines 8 to 11").click()
    page.wait_for_url(re.compile(r"lines=8-11#h-1$"))
    assert page.locator(".ws-slop-text li.hit").count() == 4
    page.locator(".ws-slop-text a", has_text="Close").click()
    page.wait_for_url(re.compile(r"view=slop$"))
    assert page.locator(".ws-slop-text").count() == 0


SLOP_CHECK = f"{WEB}/proposals/ws-rev-check?step=reviews&view=slop"


def test_what_people_changed_in_word_is_listed_and_what_they_filled_in_counts(page: Any, site: dict[str, int]) -> None:
    """PRO-983: the worker reads a draft's Word file, and the page shows whose changes it read, each with its old and new words."""
    log_in(page, "David Wood")
    open_workspace(page, "ws-fin-word", "final")
    block = page.locator("[aria-label='Changes made in Word']")
    assert block.locator(".ws-progress-head").inner_text().split("\n") == ["CHANGES MADE IN WORD", "2 changes"]
    assert "Final version, 2 changes" in block.locator("summary").inner_text() and "Shaun Jones saved it" in block.locator("summary").inner_text()
    block.locator("summary").click()
    first, second = block.locator(".ws-word-changes > li").all()
    assert first.locator("dd").all_inner_texts() == ["Hours: [NEEDS INPUT: hours per task]", "Hours: 40 for each task"]
    assert "3. Team" in second.inner_text() and second.locator("dd").all_inner_texts() == ["Nothing: this is new.", "Our crews trained on it for a year."]
    assert "1 comment stays in the Word file alone. Put what the Writer should know in Add material." in block.inner_text()
    assert block.locator("a", has_text="Open the Word file in Drive").get_attribute("href") == "https://drive.example.invalid/final"
    card = page.locator(".ws-card")
    assert "still open in the final version, 1" in card.inner_text().lower() and "[NEEDS INPUT: the total]" in card.inner_text()
    assert "[NEEDS INPUT: the rates]" not in card.locator(".ws-screen").inner_text()          # filled in since Final checks
    assert "1 input" in card.locator(".ws-needs").inner_text() and "3 inputs" not in card.inner_text()
    assert "Fill in what is open in the final version's Word file on Drive." in card.inner_text()
    open_workspace(page, "ws-fin-gate", "final")
    assert page.locator("[aria-label='Changes made in Word']").count() == 0
    assert "Until Drive is set up, the final version is on the scan PC." in page.locator(".ws-card").inner_text()


def test_check_again_queues_a_scan_and_shows_its_state(page: Any, site: dict[str, int]) -> None:
    log_in(page, "Shaun Jones")   # working with the owner: Check again decides nothing
    page.goto(SLOP_CHECK, wait_until="load", timeout=120_000)
    with ledger():
        queued = lq.queue_job("slop_scan", site["rev-check"], None, "David Wood")
    act(page, page.locator(".ws-card").get_by_role("button", name="Check again"))
    assert "Check again is already waiting for the worker." in page.locator(".notice").first.inner_text()
    assert "queued" in page.locator(".ws-card .ws-notice").inner_text()   # grey, no longer blue (WV17)
    assert page.locator(".ws-card").get_by_role("button", name="Check again").is_disabled()
    with ledger():
        job = lq.claim_next_job()
        assert job is not None and job["id"] == queued
    page.goto(SLOP_CHECK, wait_until="load", timeout=120_000)
    assert "Checking the newest draft." in page.locator(".ws-card .ws-notice").inner_text()
    assert VERDICT in page.locator(".ws-verdict-box").inner_text()   # the last result stays shown (PW22)
    with ledger():
        assert lq.finish_job(queued, "failed", "There is no draft to check yet.")
    page.goto(SLOP_CHECK, wait_until="load", timeout=120_000)
    assert "The last Check again did not run: There is no draft to check yet." in page.locator(".ws-card").inner_text()
    act(page, page.locator(".ws-card").get_by_role("button", name="Check again"))
    assert "Check again is queued. The worker scans the newest draft when no step is waiting." in notice(page)
    with ledger():
        job = lq.claim_next_job()
    assert job is not None and job["kind"] == "slop_scan" and job["pursuit_id"] == site["rev-check"]
    assert job["requested_by"] == "Shaun Jones"


# ------------------------------------------------------------------------------ Final checks, Submit and results (phase 9b)

def test_final_checks_show_eight_checks_and_wait_for_a_ready_final_version(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-fin-gate", "final")
    card = page.locator(".ws-card")
    assert "final checks, 5 of 8 passed" in card.inner_text().lower()
    checks = card.locator(".ws-checks li").all_inner_texts()
    assert len(checks) == 8 and "Page fit" in checks[1] and "850 words of room" in checks[1]
    assert "Placeholder sweep" in checks[3] and "1 left" in checks[3] and "not ready" in checks[4]
    still = card.locator("[aria-label='Final checks'] .ws-spots li").first
    assert "White paper. [NEEDS INPUT: hours per task]" in still.inner_text() and "for David Wood" in still.inner_text()
    assert still.locator("a").get_attribute("href") == "?step=final&view=slop&lines=3"
    approve = card.get_by_role("button", name="Approve and continue")
    assert approve.is_disabled()
    assert "The AI slop check says Not ready: 1 NEEDS INPUT" in card.locator(".ws-step-head").inner_text()
    assert card.get_by_role("button", name="Check again").count() == 1
    # The owner fills it in and Check again saves a Ready scan of the final version: the checks update and Approve opens.
    with ledger():
        _scan_final(site["fin-gate"], ready=True)
    open_workspace(page, "ws-fin-gate", "final")
    card = page.locator(".ws-card")
    checks = card.locator(".ws-checks li").all_inner_texts()
    assert "cut about 350 words, checked again" in checks[1]
    assert "none left, checked again" in checks[3] and "Ready: band clean (provisional), checked again" in checks[4]
    act(page, card.get_by_role("button", name="Approve and continue"))
    assert "Approved. Submission packet is queued for the worker." in notice(page)
    assert steps_of(site["fin-gate"])[-2:] == [("final", 1, "approved"), ("submit", 1, "queued")]


def test_the_submit_gate_lists_the_files_the_portal_and_what_was_checked(page: Any, site: dict[str, int]) -> None:
    open_workspace(page, "ws-sub-gate", "submit")
    card = page.locator(".ws-card")
    assert (card.locator(".ws-step-head h2").text_content() or "").startswith("Submission packet")
    assert "Not submitted yet" in page.locator(".ws-crumb").inner_text() and "Submitting" not in page.content()   # PRO-977
    assert "Nothing is sent: David Wood submits on the portal" in step_list_row(page, "Submission packet").inner_text()
    assert "It sends nothing. The owner submits on the portal" in card.locator(".ws-purpose").inner_text()
    rows = card.locator(".ws-rows").first.inner_text()
    assert "White paper (PDF): email attachment" in rows and "SAM.gov, before 2027-01-15, time not given" in rows
    assert card.get_by_role("link", name="Open the call page").get_attribute("href") == "https://example.invalid/ws-sub-gate"
    assert "1 item is still open" in card.inner_text() and "Email the PDF to the contracting officer" in card.inner_text()
    assert card.get_by_role("button", name="Mark submitted").count() == 0   # nobody is logged in


def test_the_submit_gate_leads_to_the_word_file_and_counts_what_is_left_in_it(page: Any, site: dict[str, int]) -> None:
    """PRO-983: people fill in the final version while its packet waits, and the gate says what is left as the worker last read it."""
    log_in(page, "David Wood")
    open_workspace(page, "ws-sub-word", "submit")
    card = page.locator(".ws-card")
    needs = card.locator(".ws-needs")
    assert "1 input, each marked in the draft. See where. Type them into its Word file on Drive: the worker reads what you save there." in needs.inner_text()
    assert needs.get_by_role("link", name="its Word file on Drive").get_attribute("href") == "https://drive.example.invalid/final"
    rows = card.locator(".ws-rows").first
    assert rows.get_by_role("link", name="Its Word file on Drive").get_attribute("href") == "https://drive.example.invalid/final"
    assert "what is kept in 01_submitted" in rows.inner_text()
    head = page.locator(".ws-facts a.ws-draft-link")          # PRO-991: the same file from the top of the page
    assert head.inner_text().strip() == "First draft, final version"
    assert (head.get_attribute("href"), head.get_attribute("target")) == ("https://drive.example.invalid/final", "_blank")
    checks = card.locator(".ws-checks li").all_inner_texts()
    assert "1 still open, checked again" in checks[0] and "Not ready: 1 NEEDS INPUT; band clean (provisional), checked again" in checks[2]


def test_mark_submitted_records_the_submission_and_the_calls_decision(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-sub-gate", "submit")
    card = page.locator(".ws-card")
    card.locator(".ws-step-head").get_by_role("button", name="Mark submitted").click()   # its fields open under the header
    form = card.locator(".ws-head-form")
    assert form.locator("input[name=result_by]").input_value() == "2027-04-15"
    form.locator("input[name=confirmation]").fill("DSIP-123")
    form.locator("input[name=submitted_at]").fill("2026-10-27T15:40")
    act(page, form.get_by_role("button", name="Mark submitted"))
    assert "Marked submitted." in notice(page)
    pursuit = pursuit_of(site["sub-gate"])
    assert (pursuit["state"], pursuit["confirmation_number"], pursuit["result_expected_by"], pursuit["submitted_by"]) == (
        "submitted", "DSIP-123", "2027-04-15", "David Wood")
    assert pursuit["submitted_at"] == "2026-10-27T21:40:00Z"   # 15:40 in Denver, still on summer time
    assert pursuit["result_expected_source"].startswith("About 90 days after the deadline")
    assert steps_of(site["sub-gate"])[-1] == ("submit", 1, "approved")
    with ledger():
        assert lq.get_call("ws-sub-gate")["human_status"] == "submitted"
    assert "Submitted" in page.locator(".ws-crumb").inner_text()


def test_mark_submitted_on_a_page_left_open_while_the_call_changed_saves_nothing(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-sub-stale", "submit")
    with ledger():
        lq.set_human("ws-sub-stale", "not_relevant", "Shaun Jones")
    page.locator(".ws-step-head").get_by_role("button", name="Mark submitted").click()
    act(page, page.locator(".ws-head-form").get_by_role("button", name="Mark submitted"))
    assert ("The call's decision changed since the page loaded: it is not relevant, by Shaun Jones now. Nothing saved"
            in page.locator(".notice").first.inner_text())
    assert pursuit_of(site["sub-stale"])["state"] == "working"
    assert steps_of(site["sub-stale"])[-1] == ("submit", 1, "ready")


def test_submitted_and_waiting_puts_overdue_first_and_no_news_yet_moves_the_date(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)
    first = page.locator("tbody tr").first
    assert "Waiting late" in first.inner_text() and "result overdue" in first.inner_text()
    first.locator("summary", has_text="No news yet").click()
    act(page, first.get_by_role("button", name="Push the date"))
    assert "No news yet: the result is now expected by 2026-10-30." in notice(page)
    pursuit = pursuit_of(site["sw-late"])
    assert pursuit["result_expected_by"] == "2026-10-30" and pursuit["result_expected_source"].startswith("No news yet on ")


def test_record_result_moves_the_call_to_results_with_its_notes(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)
    row = page.locator("tbody tr", has_text="Waiting for a result")
    row.locator("summary", has_text="Record result").click()
    row.get_by_label("Lost").check()
    row.locator("textarea[name=debrief]").fill("Weak teaming")
    row.locator("textarea[name=next_time]").fill("Name the research partner before the outline.")
    act(page, row.get_by_role("button", name="Record result"))
    assert "Recorded: lost. The call is in Results. Ask for a debrief" in notice(page)
    pursuit = pursuit_of(site["sw-result"])
    assert (pursuit["result"], pursuit["result_by"], pursuit["debrief"], pursuit["next_time"]) == (
        "lost", "David Wood", "Weak teaming", "Name the research partner before the outline.")
    page.goto(f"{WEB}/proposals/results?period=all", wait_until="load", timeout=120_000)   # seeded on a fixed day (OC1's periods)
    result = page.locator("tbody tr", has_text="Waiting for a result").inner_text()
    assert "lost" in result and "Debrief: Weak teaming" in result and "Next time: Name the research partner" in result


def test_a_call_submitted_outside_the_workspace_gets_its_result_kept_too(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)
    row = page.locator("tbody tr", has_text="Submitted outside the workspace")
    row.locator("summary", has_text="Record result").click()
    row.get_by_label("Cancelled by the agency").check()
    act(page, row.get_by_role("button", name="Record result"))
    assert "Recorded: cancelled by the agency." in notice(page)
    with ledger():
        pursuit = next(p for p in (lq.get_pursuit(i) for i in range(1, 200)) if p and p["call_id"] == "ws-sw-outside")
    assert (pursuit["state"], pursuit["owner"], pursuit["submitted_by"], pursuit["result"]) == (
        "submitted", "Shaun Jones", "Shaun Jones", "cancelled_by_agency")


# ------------------------------------------------------------------------------ Builds on from the Proposal Library (phase 6b)

def test_start_the_draft_builds_on_past_work_from_the_library(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    page.goto(f"{WEB}/proposals", wait_until="load", timeout=120_000)
    page.locator('[data-start-draft="ws-start"]').first.click()
    dialog = page.locator("dialog[open]")
    assert "past submissions" in dialog.inner_text().lower() and "company reference" in dialog.inner_text().lower()
    dialog.get_by_label("Vigilant eagle 27, Vulcan SOF, 2026-03-17").check()
    act(page, dialog.get_by_role("button", name="Start the draft"))
    assert "Started the draft" in notice(page)
    with ledger():
        started = next(p for p in (lq.get_pursuit(i) for i in range(1, 300)) if p and p["call_id"] == "ws-start")
    assert json.loads(started["builds_on"]) == [{"id": "lib-ve27", "name": "2026-03-17_vulcan-sof_vigilant-eagle-27"}]


def test_the_outline_adds_past_work_from_the_library_and_refreshes_the_list(page: Any, site: dict[str, int]) -> None:
    log_in(page, "David Wood")
    open_workspace(page, "ws-outline-lib", "outline")
    card = page.locator(".ws-card")
    card.locator("select[name=add_id]").select_option("lib-bio")
    act(page, card.locator("form", has=page.locator("select[name=add_id]")).get_by_role("button", name="Add"))
    assert "Added past work: David Wood bio.docx" in notice(page)
    with ledger():
        assert json.loads(lq.get_pursuit(site["outline-lib"])["builds_on"]) == [{"id": "lib-bio", "name": "David Wood bio.docx"}]
    open_workspace(page, "ws-outline-lib", "outline")
    options = page.locator(".ws-card select[name=add_id] option").all_inner_texts()
    assert not any("David Wood bio" in o for o in options)   # chosen already, so no longer offered
    assert "2026-10-29" in page.locator(".ws-card").inner_text()   # when the worker last indexed the library
    act(page, page.locator(".ws-card").get_by_role("button", name="Refresh the list"))
    assert "The worker refreshes the Proposal Library's list when no step is waiting." in notice(page)
    open_workspace(page, "ws-outline-lib", "outline")
    act(page, page.locator(".ws-card").get_by_role("button", name="Refresh the list"))
    assert "already waiting for the worker" in page.locator(".notice").first.inner_text()
