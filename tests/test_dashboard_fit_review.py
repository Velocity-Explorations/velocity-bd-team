"""The team's fit ratings of calls after the Fit review page (sitewide v2, AV4 and AV5, PRO-950), in a browser against a
throwaway Postgres, never the live ledger.

Ratings come from the Decide menu now (CV4), kept in call_feedback (kind fit, one per call and person). The Fit review
page and its card are gone: its address answers a permanent redirect to Calls, Needs review with New this week on.
Disagreements to review, the ratings the fit score contradicts, moved to Fit settings as a fold, with the week's counts.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8019 against it, and remove both at the end.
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
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from ledger import migrate
from ledger import queries as lq

pytestmark = pytest.mark.skipif(not os.environ.get("WORKSPACE_TESTS"),
                                reason="set WORKSPACE_TESTS=1 (needs Docker and a built dashboard)")

REPO = Path(__file__).resolve().parent.parent
DASHBOARD = REPO / "dashboard"
DB_PORT, WEB_PORT = 55344, 8019
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"
ZONE = "America/Denver"
FIT = f"{WEB}/fit"
NOW = datetime.now(timezone.utc)

# id: (first seen hours ago, filter result, fit score, fit band, listing). The first five are this week's queue, oldest first.
CALLS: dict[str, tuple[int, str, int | None, str | None, str | None]] = {
    "fr-strong": (120, "kept", 82, "strong", "Call"),
    "fr-possible": (96, "kept", 61, "possible", "Call"),
    "fr-weak": (72, "kept", 34, "weak", "Call"),
    "fr-ruled": (48, "kept", 0, "ruled out", "Call"),
    "fr-umbrella": (24, "kept", 45, "weak", "Umbrella"),
    "fr-old": (9 * 24, "kept", 77, "strong", "Call"),          # first seen 9 days ago: last week's
    "fr-dropped": (30, "rejected", 70, "strong", "Call"),     # the filter rejected it
    "fr-unscored": (30, "kept", None, None, "Call"),          # no fit score yet
}
QUEUE = ["fr-strong", "fr-possible", "fr-weak", "fr-ruled", "fr-umbrella"]


def stamp(hours_ago: int) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def monday() -> str:
    local = NOW.astimezone(ZoneInfo(ZONE)).date()
    return (local - timedelta(days=local.weekday())).isoformat()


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
    lq.finish_run(run_id, "completed", {"fetched": len(CALLS)})
    for n, (call_id, (hours, kept, score, band, listing)) in enumerate(CALLS.items()):
        lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": "Solicitation", "department": "Seeded agency",
                        "due_date": (NOW + timedelta(days=30 + n)).strftime("%Y-%m-%d"), "url": f"https://example.invalid/{call_id}",
                        "description": f"Seeded for the fit review tests: {call_id}."}, run_id)
        why = json.dumps([f"Seeded reason one for {call_id}", f"Seeded reason two for {call_id}"]) if score is not None else None
        _sql("UPDATE calls SET first_seen_at = %s, filter_result = %s, fit_score = %s, fit_band = %s, fit_why = %s, listing = %s WHERE id = %s",
             (stamp(hours), kept, score, band, why, listing, call_id))
    # Shaun already rated one call: Good fit on a weak call, a disagreement.
    lq.save_call_feedback("fr-weak", "Shaun Jones", "fit", rating="good_fit", note="Seeded: Shaun sees a fit", week_of=monday())


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-fit-review-test-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1:{DB_PORT}:5432",
                    "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:17-alpine"], check=True, capture_output=True, timeout=180)
    try:
        _wait(lambda: _sql("SELECT 1") == [(1,)], "The throwaway Postgres")
        migrate.apply(DB_URL)
        with ledger():
            seed()
        env = {**os.environ, "DATABASE_URL": DB_URL, "DASHBOARD_USERS": PEOPLE, "DASHBOARD_IAP_AUDIENCE": "",
               "DASHBOARD_USER_HEADER": "", "DASHBOARD_QUEUE": "", "AUTH_GOOGLE_ID": "", "AUTH_GOOGLE_SECRET": "", "AUTH_SECRET": "",
               "DASHBOARD_CACHE_SECONDS": "0", "DASHBOARD_DB_MAX": "3", "DASHBOARD_TIMEZONE": ZONE}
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


def mine() -> dict[str, tuple[str, str | None, str]]:
    return {r[0]: (r[1], r[2], r[3]) for r in _sql(
        "SELECT call_id, rating, note, week_of FROM call_feedback WHERE kind = 'fit' AND given_by = 'David Wood'")}


def moved(path: str) -> tuple[int, str]:
    """The status and Location of a request, without following it."""
    import http.client

    conn = http.client.HTTPConnection("localhost", WEB_PORT, timeout=60)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        return response.status, response.getheader("Location") or ""
    finally:
        conn.close()


def test_fit_review_moved_to_needs_review_with_new_this_week_on(page: Any) -> None:
    for query in ("", "?call=fr-strong"):
        status, location = moved(f"/fit-review{query}")
        assert status == 308 and location.endswith("/review?quick=new"), (query, status, location)
    page.goto(f"{WEB}/fit-review", wait_until="load", timeout=120_000)
    assert page.url == f"{WEB}/review?quick=new"
    assert page.locator(".quick-filters a.quick[aria-pressed=true]").inner_text().startswith("New this week")


def test_automation_has_no_fit_review_card(page: Any) -> None:
    page.goto(FIT, wait_until="load", timeout=120_000)
    labels = [t.strip().lower() for t in page.locator(".view-cards .vt-card__label").all_inner_texts()]
    assert labels == ["requests", "health", "fit settings"]


def test_disagreements_to_review_sit_on_fit_settings_with_the_weeks_counts(page: Any) -> None:
    with ledger():   # each rating this test reads, so it stands on its own
        lq.save_call_feedback("fr-strong", "David Wood", "fit", rating="not_a_fit", note="Seeded test: strong but not ours", week_of=monday())
        lq.save_call_feedback("fr-ruled", "David Wood", "fit", rating="good_fit", note="Seeded test: a fit despite the score", week_of=monday())
        lq.save_call_feedback("fr-possible", "Shaun Jones", "fit", rating="unsure", note="Seeded test: cannot tell", week_of=monday())
        # an older call rated this week counts too: ratings come from Decide on any call now
        lq.save_call_feedback("fr-old", "Shaun Jones", "fit", rating="not_a_fit", note="Seeded test: older and not ours", week_of=monday())
    page.goto(FIT, wait_until="load", timeout=120_000)
    rows = _sql("SELECT call_id, given_by, rating FROM call_feedback WHERE kind = 'fit'")   # all given within the week
    bands = {k: v[3] for k, v in CALLS.items()}
    wanted = sorted((r[0], r[1]) for r in rows if (r[2] == "good_fit" and bands[r[0]] in ("weak", "ruled out"))
                    or (r[2] == "not_a_fit" and bands[r[0]] == "strong"))
    fold = page.locator("details.fit-disagreements")
    assert fold.locator("summary .fold-name").inner_text().strip() == "Disagreements to review"
    assert fold.locator("summary .fold-hint").inner_text().strip() == str(len(wanted))
    if not fold.evaluate("d => d.open"):
        fold.locator(":scope > summary").click()
    listed = sorted((li.get_attribute("data-call-id"), li.get_attribute("data-person")) for li in fold.locator("li").all())
    assert listed == wanted
    assert ("fr-weak", "Shaun Jones") in listed and ("fr-ruled", "David Wood") in listed and ("fr-old", "Shaun Jones") in listed
    weak = fold.locator("li[data-call-id='fr-weak'][data-person='Shaun Jones']")
    assert weak.locator("a").first.get_attribute("href") == "https://example.invalid/fr-weak"
    assert "34 weak" in weak.locator(".fit-text").inner_text()
    assert "Shaun Jones: good fit" in weak.inner_text() and "Seeded: Shaun sees a fit" in weak.inner_text()
    counts = {c: sum(1 for r in rows if r[2] == c) for c in ("good_fit", "not_a_fit", "unsure")}
    assert fold.locator(".fit-week").inner_text().strip() == (
        f"This week: {counts['good_fit']} good fit, {counts['not_a_fit']} not a fit, {counts['unsure']} unsure.")
    assert page.locator("a[href^='/fit-review']").count() == 0
