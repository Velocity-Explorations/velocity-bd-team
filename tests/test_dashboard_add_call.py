"""Add a call by hand (PRO-985), in a browser against a throwaway Postgres, never the live ledger: the form on the Calls
pages writes the call and asks for its judges, Ask Grok's assistant has scripted models rate it, and the page shows it.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8021 against it, and remove both at the end.
"""
from __future__ import annotations

import os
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
DB_PORT, WEB_PORT = 55346, 8021
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"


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


UUID = "11111111-2222-3333-4444-555555555555"
LINK = f"https://vulcan-sof.com/login/ng2/call/{UUID}"
TEXT = "The command wants an application that shows every radio net on one page.\n\nRespond with a white paper."
ANSWER = "VERDICT: yes\nREASON: Software for operators.\nTAGS: Software\nMAIN WORK: Software\nSUMMARY: The command wants radio net software."


def seed() -> None:
    run_id = lq.start_run("SAM.gov", component="sam_gov")
    lq.finish_run(run_id, "completed", {"fetched": 1})
    lq.upsert_call({"id": "samgov-listed", "portal": "SAM.gov", "title": "A listed call", "type": "Solicitation", "due_date": "2099-01-01",
                    "url": "https://example.invalid/listed", "description": "Seeded."}, run_id)
    _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', ai_reasoning = 'Seeded.' WHERE id = 'samgov-listed'")
    lq.worker_beat("assistant", "idle")


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-add-call-test-{os.getpid()}"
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


def listed(page: Any, path: str, rows: str = "table.calls-table tbody tr[data-call-id]") -> list[str]:
    page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
    return [r.get_attribute("data-call-id") for r in page.locator(rows).all()]


def opened(page: Any, path: str = "/calls") -> Any:
    page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
    page.wait_for_timeout(1200)
    page.get_by_role("button", name="Add a call").click()
    return page.locator("dialog.add-call")


def test_a_call_added_by_hand_is_listed_and_both_judges_rate_it(page: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from playwright.sync_api import expect

    import run
    from tests.test_reviewer import FakeModel

    form = opened(page)
    form.get_by_label("Title").fill("Radio net display")
    form.get_by_label("Link (optional)").fill(LINK)
    expect(form.get_by_label("Portal or source")).to_have_value("Vulcan SOF")   # read from the link
    form.get_by_label("Deadline (optional)").fill("2099-01-31")
    form.get_by_label("Type (optional)").fill("RFI")
    form.get_by_label("The call's text").fill(TEXT)
    form.get_by_role("button", name="Add the call").click()

    page.wait_for_url("**/calls?q=Radio+net+display**", timeout=30_000)
    expect(page.locator("main")).to_contain_text("Added Radio net display. Claude and Grok are rating it", timeout=15_000)
    row = page.locator(f"tr[data-call-id='vulcan-{UUID}']")
    expect(row).to_have_count(1)
    expect(row).to_contain_text("added by David Wood")
    assert _sql("SELECT portal, source_type, filter_result, due_date, description, url FROM calls WHERE id = %s", (f"vulcan-{UUID}",)) == [
        ("Vulcan SOF", "manual", "kept", "2099-01-31", TEXT, LINK)]
    assert _sql("SELECT component, portal, status, stage_counts FROM runs ORDER BY id DESC LIMIT 1") == [
        ("dashboard_manual", "Vulcan SOF", "completed", '{"added":1}')]

    claude, grok = FakeModel([ANSWER]), FakeModel([ANSWER.replace("VERDICT: yes", "VERDICT: maybe")])
    grok.model = "grok-4.7"
    monkeypatch.setattr(run, "review_model", lambda: claude)
    monkeypatch.setattr(run, "grok_model", lambda: grok)
    monkeypatch.setattr(run, "grok_enabled", lambda: True)
    with ledger():
        assert run.run_assistant(model=object(), max_questions=1, poll_s=0) == 0
        assert lq.get_job(1)["result"] == "Claude: yes; Grok: maybe."   # type: ignore[index]
        lq.worker_beat("assistant", "idle")
    assert sorted(listed(page, "/review")) == ["samgov-listed", f"vulcan-{UUID}"]   # a yes: in Needs review like any other
    page.locator(f"tr[data-call-id='vulcan-{UUID}'] [data-panel]").first.click()
    expect(page.locator(f"tr.panel-row[data-for='vulcan-{UUID}']")).to_contain_text("Software for operators.")


def test_a_call_already_listed_is_said_with_a_link_to_it_and_what_was_typed_stays(page: Any) -> None:
    from playwright.sync_api import expect

    form = opened(page, "/review")
    form.get_by_label("Title").fill("Another name for it")
    form.get_by_label("Link (optional)").fill("http://EXAMPLE.invalid/listed/#top")
    form.get_by_label("Portal or source").fill("GovTribe")
    form.get_by_label("The call's text").fill(TEXT)
    form.get_by_role("button", name="Add the call").click()
    said = form.get_by_role("alert")
    expect(said).to_have_text("Already listed: A listed call.", timeout=15_000)
    assert said.locator("a").get_attribute("href") == "/calls?q=A+listed+call&state=all"
    expect(form.get_by_label("Title")).to_have_value("Another name for it")
    assert _sql("SELECT COUNT(*) FROM calls WHERE title = 'Another name for it'") == [(0,)]


def test_what_is_missing_is_said_beside_its_field(page: Any) -> None:
    from playwright.sync_api import expect

    form = opened(page)
    form.get_by_label("Link (optional)").fill("example.mil/7")
    form.get_by_role("button", name="Add the call").click()
    expect(form.locator(".error-text")).to_have_count(4, timeout=15_000)
    assert form.locator(".error-text").all_inner_texts() == [
        "Give the call a title.", "Give a full link, starting with https://, or leave it empty.", "Say where it was posted.",
        "Paste the call's text: the judges rate what they can read."]
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(400)
    box = form.bounding_box()
    assert box and box["x"] >= 0 and box["x"] + box["width"] <= 390
    form.get_by_role("button", name="Cancel").click()
    expect(form).to_be_hidden()


def test_nobody_logged_in_cannot_add_one(page: Any) -> None:
    page.context.clear_cookies()
    form = opened(page)
    assert form.get_by_role("button", name="Add the call").is_disabled() and "Log in (top right) to add a call." in form.inner_text()
