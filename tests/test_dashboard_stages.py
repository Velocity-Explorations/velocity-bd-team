"""Proposals, Drafting with a review stage and a next blocker (Shaun's round, spec RS1 and RS2, PRO-895), in a browser
against a throwaway Postgres, never the live ledger.

A draft's owner moves its review stage one gate at a time through the seven gates of Shaun's color team white paper,
edits its next blocker and can stop it, which counts as started, not finished. Everyone else sees the stage and the
blocker. The live columns stay: where the workspace stands, the owner, Open workspace and the Drive folder.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8017 against it, and remove both at the end.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from ledger import migrate
from ledger import queries as lq

pytestmark = pytest.mark.skipif(not os.environ.get("WORKSPACE_TESTS"),
                                reason="set WORKSPACE_TESTS=1 (needs Docker and a built dashboard)")

REPO = Path(__file__).resolve().parent.parent
DASHBOARD = REPO / "dashboard"
DB_PORT, WEB_PORT = 55342, 8017
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"
DRAFTING = f"{WEB}/proposals?view=drafting"

# id: (owner, review stage, blocker)
DRAFTS = {
    "st-mine": ("David Wood", None, None),
    "st-stale": ("David Wood", "black_hat", None),
    "st-theirs": ("Shaun Jones", "red", "Pricing input"),
    "st-stop": ("David Wood", None, None),
    "st-last": ("David Wood", "white_glove", None),
}


@contextmanager
def ledger() -> Iterator[None]:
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


def _sql(statement: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    import psycopg

    with psycopg.connect(DB_URL) as conn:
        cur = conn.execute(statement, params)
        return cur.fetchall() if cur.description else []


def _web_ready() -> bool:
    with urllib.request.urlopen(f"{WEB}/healthz", timeout=3) as response:
        return response.status == 200


def _kill(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=60)
    else:
        process.terminate()
    process.wait(timeout=30)


def seed() -> None:
    run_id = lq.start_run("SAM.gov", component="sam_gov")
    lq.finish_run(run_id, "completed", {"fetched": len(DRAFTS)})
    for n, (call_id, (owner, stage, blocker)) in enumerate(DRAFTS.items()):
        lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": "Solicitation",
                        "due_date": (date.today() + timedelta(days=20 + n)).isoformat(), "url": f"https://example.invalid/{call_id}",
                        "description": "Seeded for the review stage tests."}, run_id)
        _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', human_status = 'pursue', human_by = %s, human_at = %s "
             "WHERE id = %s", (owner, lq.now_iso(), call_id))
        pursuit_id = lq.start_pursuit(call_id, owner)
        _sql("UPDATE pursuits SET review_stage = %s, blocker = %s WHERE id = %s", (stage, blocker, pursuit_id))


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-stages-test-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1:{DB_PORT}:5432",
                    "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:17-alpine"], check=True, capture_output=True, timeout=180)
    try:
        _wait(lambda: _sql("SELECT 1") == [(1,)], "The throwaway Postgres")
        migrate.apply(DB_URL)
        with ledger():
            seed()
        env = {**os.environ, "DATABASE_URL": DB_URL, "DASHBOARD_USERS": PEOPLE, "DASHBOARD_IAP_AUDIENCE": "",
               "DASHBOARD_USER_HEADER": "", "DASHBOARD_QUEUE": "", "AUTH_GOOGLE_ID": "", "AUTH_GOOGLE_SECRET": "", "AUTH_SECRET": "",
               "DASHBOARD_CACHE_SECONDS": "0", "DASHBOARD_DB_MAX": "3"}
        server = subprocess.Popen(["node", str(Path("node_modules") / "next" / "dist" / "bin" / "next"), "start", "--port", str(WEB_PORT)],
                                  cwd=DASHBOARD, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            _wait(_web_ready, f"The dashboard on port {WEB_PORT}")
            yield
        finally:
            _kill(server)
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True, timeout=120)


@pytest.fixture()
def page(site: None) -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        page.goto(f"{WEB}/calls", wait_until="load", timeout=120_000)
        menu = page.locator(".topbar details.account")
        menu.locator("summary").click()
        menu.locator("form.choose-viewer button[name=viewer]", has_text="David Wood").click()
        page.wait_for_timeout(1500)
        yield page
        browser.close()


def row(page: Any, call_id: str) -> Any:
    return page.locator(f"table.proposals-table tbody tr[data-call-id='{call_id}']")


def stage_of(call_id: str) -> Any:
    return _sql("SELECT review_stage FROM pursuits WHERE call_id = %s", (call_id,))[0][0]


def test_drafting_shows_where_each_draft_stands_and_its_gates(page: Any) -> None:
    page.goto(DRAFTING, wait_until="load", timeout=120_000)   # PV4
    heads = [t.strip() for t in page.locator("table.proposals-table thead th").all_inner_texts()]
    assert heads == ["Call", "Due", "Where it stands", "Color team", "Blocker", "Owner"]
    mine = row(page, "st-mine")
    title = mine.locator("a.call-title").first   # PRO-955: the title opens the portal page, as on every table
    assert (title.get_attribute("href"), title.get_attribute("target")) == ("https://example.invalid/st-mine", "_blank")
    assert title.locator("svg").count() == 1
    assert mine.locator("td.stands a.btn", has_text="Open workspace").get_attribute("href") == "/proposals/st-mine"
    assert mine.locator(".ws-tag").count() == 1
    assert mine.locator("td.gates .dia").count() == 5 and "0 of 5 passed" in mine.locator("td.gates").inner_text()
    assert "3 of 5 passed" in row(page, "st-theirs").locator("td.gates").inner_text()   # at the Red team
    assert page.locator("table.proposals-table a", has_text="Open Drive folder").count() == 0   # the Drive folder tag does it
    assert page.locator("table.proposals-table button", has_text="Move to").count() == 0
    assert page.locator("table.proposals-table summary", has_text="Stop").count() == 0


def open_move(page: Any, call_id: str, label: str) -> Any:
    """The workspace's Add material or stop menu, opened at one of its items (B2)."""
    page.goto(f"{WEB}/proposals/{call_id}", wait_until="load", timeout=120_000)
    menu = page.locator("details.ws-act-menu").first
    menu.locator(":scope > summary").click()
    item = menu.locator("details.reason-menu", has=page.locator("summary", has_text=label))
    item.locator(":scope > summary").click()
    return item


def test_the_owner_moves_the_stage_one_gate_at_a_time_from_the_workspace(page: Any) -> None:
    from playwright.sync_api import expect

    open_move(page, "st-mine", "Move to blue team").locator("button", has_text="Move to blue team").click()
    expect(page.locator("[role=status]").first).to_contain_text("Blue team: Call st-mine.", timeout=30_000)
    assert stage_of("st-mine") == "blue"
    open_move(page, "st-mine", "Move to black hat").locator("button", has_text="Move to black hat").click()
    expect(page.locator("[role=status]").first).to_contain_text("Black hat: Call st-mine.", timeout=30_000)
    assert stage_of("st-mine") == "black_hat"
    events = _sql("SELECT who, kind, text FROM pursuit_events WHERE kind = 'stage' AND pursuit_id = "
                  "(SELECT id FROM pursuits WHERE call_id = 'st-mine') ORDER BY id")
    assert events == [("David Wood", "stage", "Review stage: Blue team"), ("David Wood", "stage", "Review stage: Black hat")]


def test_a_stale_page_moves_nothing(page: Any) -> None:
    from playwright.sync_api import expect

    button = open_move(page, "st-stale", "Move to pink team").locator("button", has_text="Move to pink team")
    _sql("UPDATE pursuits SET review_stage = 'pink' WHERE call_id = 'st-stale'")   # someone moved it after the page loaded
    button.click()
    expect(page.locator(".notice[role=alert]").first).to_contain_text("changed meanwhile", timeout=30_000)
    assert stage_of("st-stale") == "pink"


def test_the_owner_sets_and_clears_the_blocker_behind_its_pencil(page: Any) -> None:
    from playwright.sync_api import expect

    page.goto(DRAFTING, wait_until="load", timeout=120_000)
    mine = row(page, "st-mine")
    assert mine.locator("td.blocker").inner_text().strip().startswith("none")
    mine.locator("details.blocker-edit > summary").click()
    field = mine.locator("input[name=blocker]")
    field.fill("Signed cover letter")
    field.press("Enter")
    expect(page.locator("[role=status]").first).to_contain_text("Next blocker saved", timeout=30_000)
    assert _sql("SELECT blocker FROM pursuits WHERE call_id = 'st-mine'") == [("Signed cover letter",)]
    page.goto(DRAFTING, wait_until="load", timeout=120_000)
    assert "Signed cover letter" in row(page, "st-mine").locator("td.blocker").inner_text()
    row(page, "st-mine").locator("details.blocker-edit > summary").click()
    row(page, "st-mine").locator("input[name=blocker]").fill("")
    row(page, "st-mine").locator("input[name=blocker]").press("Enter")
    expect(page.locator("[role=status]").first).to_contain_text("Next blocker cleared", timeout=30_000)
    assert _sql("SELECT blocker FROM pursuits WHERE call_id = 'st-mine'") == [(None,)]


def test_someone_elses_draft_shows_its_blocker_but_no_pencil(page: Any) -> None:
    page.goto(DRAFTING, wait_until="load", timeout=120_000)
    theirs = row(page, "st-theirs")
    assert "Pricing input" in theirs.locator("td.blocker").inner_text()
    assert theirs.locator("details.blocker-edit").count() == 0


def test_the_last_gate_offers_mark_submitted_through_the_submit_gate(page: Any) -> None:
    page.goto(DRAFTING, wait_until="load", timeout=120_000)
    link = row(page, "st-last").locator("a", has_text="Mark submitted")
    assert link.get_attribute("href") == "/proposals/st-last?step=submit"


def test_stop_asks_first_in_the_workspace_then_closes_the_draft(page: Any) -> None:
    from playwright.sync_api import expect

    item = open_move(page, "st-stop", "Stop the draft")
    assert "started, not finished" in item.inner_text()
    assert _sql("SELECT state FROM pursuits WHERE call_id = 'st-stop'") == [("working",)]   # opening it asks; it does not stop
    item.locator("button", has_text="Stop the draft").click()
    expect(page.locator("[role=status]").first).to_contain_text("Stopped: Call st-stop. It counts as started, not finished.", timeout=30_000)
    page.goto(DRAFTING, wait_until="load", timeout=120_000)
    assert row(page, "st-stop").count() == 0


def test_drafting_has_no_blue(page: Any) -> None:
    from tests.dashboard_colors import BLUE

    page.goto(DRAFTING, wait_until="load", timeout=120_000)   # SV1: no state or type is blue
    assert page.evaluate(BLUE) == []


def test_drafting_offers_closing_in_14_days_and_your_turn(page: Any) -> None:
    page.goto(DRAFTING, wait_until="load", timeout=120_000)   # PV2
    pills = page.locator(".quick-filters a.quick")
    assert [p.locator(".quick-name").inner_text().strip() for p in pills.all()] == ["Closing in 14 days", "Your turn"]
    assert all(p.locator(".quick-count").inner_text().strip().isdigit() for p in pills.all())
