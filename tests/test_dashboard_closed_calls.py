"""Closed calls stay in the ledger but leave the open lists (David, 18 Nov 2026), in a browser against a throwaway
Postgres, never the live ledger.

A call is closed when its portal flagged it closed or its deadline has passed. A closed call leaves Calls' Top 10,
Needs review and the Open filter. Calls and Needs review open on Open (PRO-923, David, 7 Dec 2026), so a closed call
leaves their lists unless All or Closed is chosen; it stays in the ledger, where All and Closed find it. A closed call
cannot be drafted, and To draft holds none.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8015 against it, and remove both at the end.
"""
from __future__ import annotations

import json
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
DB_PORT, WEB_PORT = 55340, 8015
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"

PAST = "closed-past-due"      # its deadline passed yesterday; no portal flag
OPEN = "closed-still-open"    # due in 10 days
FLAGGED = "closed-flagged"    # due in 30 days, but its portal flagged it closed
NO_DUE = "closed-no-deadline" # no deadline at all: open
BRIEF = [PAST, OPEN, FLAGGED, NO_DUE]   # the Monday brief's order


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
    lq.finish_run(run_id, "completed", {"fetched": 4})
    for call_id, days in ((PAST, -1), (OPEN, 10), (FLAGGED, 30), (NO_DUE, None)):
        due = (date.today() + timedelta(days=days)).isoformat() if days is not None else None
        lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": "Solicitation", "due_date": due,
                        "url": f"https://example.invalid/{call_id}", "description": "Seeded for the closed call tests."}, run_id)
        _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', ai_reasoning = 'Seeded.', fit_score = 60, fit_band = 'possible' "
             "WHERE id = %s", (call_id,))   # scored, so Calls, Top 10's live ranking can hold them
    _sql("UPDATE calls SET extra = %s WHERE id = %s", (json.dumps({"sam_closed": True}), FLAGGED))
    lq.set_human(FLAGGED, "pursue", "David Wood")   # pursued before its portal closed it: To draft leaves it out
    lq.worker_beat("worker", "idle")                # drafting is set up, so a closed call's reason shows
    lq.save_brief("2026-11-16", None, {"top": [{"id": c, "title": f"Call {c}", "portal": "SAM.gov"} for c in BRIEF], "watch": [],
                                       "ranked_by": "seeded"}, "tests")


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-closed-calls-test-{os.getpid()}"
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


def test_closed_picks_leave_the_live_top_10(page: Any) -> None:
    # Home's own Top 10 went with the three-card Home (PRO-899, 2 Dec 2026); the live ranking holds open calls only.
    assert listed(page, "/review?view=top10") == [OPEN, NO_DUE]


def test_closed_calls_leave_needs_review_and_the_open_filter(page: Any) -> None:
    assert sorted(listed(page, "/review")) == sorted([OPEN, NO_DUE])
    assert sorted(listed(page, "/calls?state=open")) == sorted([OPEN, NO_DUE])
    assert sorted(listed(page, "/calls?state=closed")) == sorted([PAST, FLAGGED])


def test_calls_opens_on_open_with_all_and_closed_a_click_away(page: Any) -> None:
    """PRO-923: a closed call leaves the list unless someone asks for it."""
    assert sorted(listed(page, "/calls")) == sorted([OPEN, NO_DUE])
    states = page.locator('nav[aria-label="Open or closed"] a')
    assert [t.strip() for t in states.all_inner_texts()] == ["All", "Open", "Closed"]
    assert page.locator('nav[aria-label="Open or closed"] a.active').inner_text().strip() == "Open"
    states.filter(has_text="All").click()
    page.wait_for_load_state("load")
    assert sorted(r.get_attribute("data-call-id") for r in page.locator("table.calls-table tbody tr[data-call-id]").all()) == sorted(BRIEF)


def test_closed_calls_stay_in_the_ledger_and_on_all_calls(page: Any) -> None:
    assert sorted(listed(page, "/calls?state=all")) == sorted(BRIEF)
    assert sorted(r[0] for r in _sql("SELECT id FROM calls")) == sorted(BRIEF)


def test_a_closed_call_cannot_be_drafted_and_leaves_to_draft(page: Any) -> None:
    """PRO-923: past its deadline, the Decide menu holds Start back and says why; To draft holds no closed call."""
    page.goto(f"{WEB}/calls?state=closed", wait_until="load", timeout=120_000)
    menu = page.locator(f'table.calls-table tbody tr[data-call-id="{PAST}"] details.decide-menu')
    menu.locator(":scope > summary").click()
    assert menu.locator(":scope > .menu-body > button", has_text="Pursue and start the draft").is_disabled()
    hint = menu.locator(":scope > .menu-body > .hint").inner_text().strip()
    assert hint.endswith("Cannot draft: closed."), hint
    page.keyboard.press("Escape")   # closes the menu without deciding
    assert FLAGGED not in listed(page, "/proposals", "tr[data-call-id]")


PROBE = """(cls) => {
  const host = document.createElement('div');
  host.innerHTML = cls;
  document.body.append(host);
  const el = host.querySelector('[data-probe]');
  const style = getComputedStyle(el), before = getComputedStyle(el, '::before');
  const out = {color: style.color, background: style.backgroundColor, before: before.content};
  host.remove();
  return out;
}"""


def test_grey_where_nothing_is_late_and_no_dot_inside_the_drive_tag(page: Any) -> None:
    from tests.dashboard_colors import CAUTION, INK_2, INK_3

    page.goto(f"{WEB}/calls?state=all", wait_until="load", timeout=120_000)   # SV1 (PRO-952)
    probe = lambda html: page.evaluate(PROBE, html)   # noqa: E731
    assert probe('<div class="due-line" data-probe>due in 10 days</div>')["color"] == INK_3
    assert probe('<div class="due-line soon" data-probe>due in 5 days</div>')["color"] == CAUTION
    assert probe('<span class="desc-label" data-probe>Members only</span>')["color"] == INK_3
    assert probe('<span class="fit-focus-bar"><span data-probe></span></span>')["background"] == INK_2
    assert probe('<div class="meta details"><span>SAM.gov</span><a class="tag drive-tag" data-probe>Drive folder</a></div>')["before"] in (
        "none", "normal")
    line = page.locator(f"tr[data-call-id='{OPEN}'] .due-line")
    if line.count():                                       # due in 10 days: grey
        assert line.evaluate("el => getComputedStyle(el).color") == INK_3


def test_all_calls_quick_counts_narrow_with_the_menus(page: Any) -> None:
    for menus in ("state=all", "state=all&verdict=yes", "state=all&status=none", "state=all&filter_result=kept"):
        page.goto(f"{WEB}/calls?{menus}", wait_until="load", timeout=120_000)
        pills = {a.locator(".quick-name").inner_text().strip(): int(a.locator(".quick-count").inner_text().strip())
                 for a in page.locator(".quick-filters a.quick").all()}
        for name, key in (("Due soon", "due-soon"), ("New this week", "new")):
            page.goto(f"{WEB}/calls?{menus}&quick={key}", wait_until="load", timeout=120_000)
            assert page.locator("table.calls-table tbody tr[data-call-id]").count() == pills[name], (menus, name)
