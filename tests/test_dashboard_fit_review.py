"""Automation, Fit review (Shaun's round, spec FR1 to FR3, PRO-898), in a browser against a throwaway Postgres, never the
live ledger.

The week's new calls (first seen in the last 7 days, kept by the filter, with a fit score; David, 2 Dec 2026) show one at
a time with the fit badge and the reasons behind the score. Anyone on the team rates each Good fit, Not a fit or Unsure
with a reason, kept in call_feedback (kind fit, one per call and person), then saves and moves on, or skips. The page
counts the week's ratings and lists the ratings the fit score contradicts. Fit review is Automation's first card, and
Automation still opens on Fit ratings.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8019 against it, and remove both at the end.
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
REVIEW = f"{WEB}/fit-review"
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


def shown(page: Any) -> str:
    return page.locator(".fit-call").get_attribute("data-call-id") or ""


def open_review(page: Any, query: str = "") -> None:
    page.goto(f"{REVIEW}{query}", wait_until="load", timeout=120_000)
    page.wait_for_selector(".fit-review", timeout=60_000)


def test_fit_review_is_the_first_automation_card_and_automation_still_opens_on_fit_ratings(page: Any) -> None:
    open_review(page)
    first = page.locator(".view-cards .vt-card").first
    assert first.locator(".vt-card__label").inner_text().strip().lower() == "fit review"
    assert first.locator(".vt-card__number").inner_text().strip() == str(len(mine()))
    assert first.locator(".vt-card__description").inner_text().strip() == f"rated of {len(QUEUE)} new this week"
    assert page.locator(".topbar a", has_text="Automation").first.get_attribute("href") == "/fit"


def test_one_call_at_a_time_with_its_fit_badge_and_the_reasons_behind_it(page: Any) -> None:
    open_review(page, "?call=fr-strong")
    card = page.locator(".fit-call")
    assert card.locator(".content-card__label").inner_text().strip().lower() == f"call 1 of {len(QUEUE)} new this week"
    assert "Call fr-strong" in card.locator(".call-title").inner_text()
    meta = card.locator(".fit-call-meta").inner_text()
    assert "SAM.gov" in meta and "Seeded agency" in meta and "closes" in meta
    assert "Solicitation" in card.locator(".fit-call-badges").inner_text()
    assert card.locator(".fit-facts .fit-text").inner_text().strip() == "82 strong"
    reasons = card.locator(".fit-facts .why-parts").inner_text()
    assert "Seeded reason one for fr-strong" in reasons and "Seeded reason two for fr-strong" in reasons


def test_an_umbrella_says_so(page: Any) -> None:
    open_review(page, "?call=fr-umbrella")
    assert "umbrella" in page.locator(".fit-call .fit-call-badges").inner_text().lower()


def test_last_weeks_and_unkept_and_unscored_calls_are_not_in_the_queue(page: Any) -> None:
    for outside in ("fr-old", "fr-dropped", "fr-unscored"):
        open_review(page, f"?call={outside}")
        assert shown(page) in QUEUE, outside


def test_skip_moves_on_without_saving(page: Any) -> None:
    from playwright.sync_api import expect

    open_review(page, "?call=fr-strong")
    page.locator(".fit-call a", has_text="Skip").click()
    expect(page.locator(".fit-call")).to_have_attribute("data-call-id", "fr-possible", timeout=30_000)
    assert "fr-strong" not in mine()


def test_a_rating_needs_a_reason(page: Any) -> None:
    open_review(page, "?call=fr-possible")
    page.locator(".fit-call label", has_text="Good fit").click()
    page.locator(".fit-call button", has_text="Save and next").click()
    page.wait_for_timeout(1000)
    assert shown(page) == "fr-possible"                     # the browser asks for the reason; nothing is sent
    assert "fr-possible" not in mine()


def test_save_and_next_keeps_the_rating_and_shows_the_next_call(page: Any) -> None:
    from playwright.sync_api import expect

    open_review(page, "?call=fr-weak")
    page.locator(".fit-call label", has_text="Not a fit").click()
    page.locator(".fit-call textarea[name=note]").fill("Seeded test: outside our work")
    page.locator(".fit-call button", has_text="Save and next").click()
    expect(page.locator(".notice[role=status]")).to_contain_text("Saved: Call fr-weak, not a fit.", timeout=30_000)
    assert mine()["fr-weak"] == ("not_a_fit", "Seeded test: outside our work", monday())
    assert shown(page) == "fr-ruled"                        # the next one David has not rated
    assert _sql("SELECT rating FROM call_feedback WHERE call_id = 'fr-weak' AND given_by = 'Shaun Jones'") == [("good_fit",)]


def test_a_rated_call_opens_with_its_rating_to_change(page: Any) -> None:
    from playwright.sync_api import expect

    open_review(page, "?call=fr-ruled")
    page.locator(".fit-call label", has_text="Good fit").click()
    page.locator(".fit-call textarea[name=note]").fill("Seeded test: a fit despite the score")
    page.locator(".fit-call button", has_text="Save and next").click()
    expect(page.locator(".notice[role=status]")).to_contain_text("Saved: Call fr-ruled, good fit.", timeout=30_000)
    open_review(page, "?call=fr-ruled")
    assert page.locator(".fit-call input[name=rating][value=good_fit]").is_checked()
    assert page.locator(".fit-call textarea[name=note]").input_value() == "Seeded test: a fit despite the score"


def test_the_weeks_counts_and_the_disagreements(page: Any) -> None:
    with ledger():   # each rating this test reads, so it stands on its own
        lq.save_call_feedback("fr-strong", "David Wood", "fit", rating="not_a_fit", note="Seeded test: strong but not ours", week_of=monday())
        lq.save_call_feedback("fr-ruled", "David Wood", "fit", rating="good_fit", note="Seeded test: a fit despite the score", week_of=monday())
        lq.save_call_feedback("fr-possible", "Shaun Jones", "fit", rating="unsure", note="Seeded test: cannot tell", week_of=monday())
    open_review(page)
    rows = _sql("SELECT call_id, given_by, rating FROM call_feedback WHERE kind = 'fit'")
    held = [r for r in rows if r[0] in QUEUE]
    counts = {c: str(sum(1 for r in held if r[2] == c)) for c in ("good_fit", "not_a_fit", "unsure")}
    cells = {s.locator("span").inner_text().strip(): s.locator("b").inner_text().strip() for s in page.locator(".fit-week .stat-cells > div").all()}
    assert cells == {"good fit": counts["good_fit"], "not a fit": counts["not_a_fit"], "unsure": counts["unsure"]}
    bands = {k: v[3] for k, v in CALLS.items()}
    wanted = sorted((r[0], r[1]) for r in held if (r[2] == "good_fit" and bands[r[0]] in ("weak", "ruled out"))
                    or (r[2] == "not_a_fit" and bands[r[0]] == "strong"))
    listed = sorted((li.get_attribute("data-call-id"), li.get_attribute("data-person")) for li in page.locator(".fit-disagreements li").all())
    assert listed == wanted
    assert ("fr-weak", "Shaun Jones") in listed and ("fr-ruled", "David Wood") in listed and ("fr-strong", "David Wood") in listed
    link = page.locator(".fit-disagreements li[data-call-id='fr-ruled'] a").first.get_attribute("href")
    assert link == "/fit-review?call=fr-ruled"
    assert page.locator(".fit-disagreements a", has_text="Open Fit ratings").get_attribute("href") == "/fit"


def test_top10_reviews_still_shows_past_weeks_and_takes_no_rating(page: Any) -> None:
    page.goto(f"{WEB}/top10-reviews", wait_until="load", timeout=120_000)
    page.wait_for_selector(".lead-line", timeout=60_000)
    assert page.locator("main input[name=rating]").count() == 0


def test_once_every_call_is_rated_the_page_says_so(page: Any) -> None:
    with ledger():
        for call_id in QUEUE:
            if call_id not in mine():
                lq.save_call_feedback(call_id, "David Wood", "fit", rating="unsure", note="Seeded test: rated to finish", week_of=monday())
    open_review(page)
    assert "You have rated every new call this week." in page.locator(".fit-review").inner_text()
    first = page.locator(".view-cards .vt-card").first
    assert first.locator(".vt-card__number").inner_text().strip() == str(len(QUEUE))
    assert re.search(rf"{len(QUEUE)} rated, 0 to go", page.locator(".fit-progress").inner_text())
