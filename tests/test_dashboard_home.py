"""Home as three cards (Shaun's round, option A, spec H1 to H5 and VC3, PRO-899), in a browser against a throwaway
Postgres, never the live ledger.

Qualified pipeline counts the ranking pool by type and the proposals by fit band, and lists the first five proposals by
rank. Drafting counts the drafts by review stage and shows each with its due date, stage and blocker, and names the
top-ranked proposals nobody has pursued. Submitted and results shows the period's measures and result counts, with no
dollar figure. Each card's band opens its view; the status line and the link to the briefs stay; Home records nothing.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8020 against it, and remove both at the end.
"""
from __future__ import annotations

import os
import re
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
DB_PORT, WEB_PORT = 55345, 8020
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"
TODAY = date.today()

# The ranking pool. id: (type, fit score, fit band, days to the deadline)
POOL: dict[str, tuple[str, int, str, int]] = {
    "hp-p1": ("Solicitation", 90, "strong", 40),
    "hp-p2": ("Solicitation", 84, "strong", 35),
    "hp-p3": ("Solicitation", 66, "possible", 30),
    "hp-p4": ("Solicitation", 58, "possible", 25),
    "hp-p5": ("Solicitation", 40, "weak", 45),
    "hp-p6": ("Solicitation", 33, "weak", 50),
    "hp-r1": ("Sources sought", 75, "strong", 20),
    "hp-r2": ("Sources sought", 30, "weak", 22),
    "hp-e1": ("Industry day", 60, "possible", 15),
}
# Outside the pool: ruled out, within 7 days of its deadline, and decided.
OUTSIDE: dict[str, tuple[str, int, str, int, str | None]] = {
    "hp-ruled": ("Solicitation", 0, "ruled out", 40, None),
    "hp-soon": ("Solicitation", 95, "strong", 3, None),
    "hp-decided": ("Solicitation", 97, "strong", 40, "not_relevant"),
}
# Drafts being worked. id: (review stage, blocker, days to the deadline)
DRAFTS: dict[str, tuple[str | None, str | None, int]] = {
    "hd-a": ("pink", "Seeded blocker: the cover letter", 5),
    "hd-b": ("blue", None, 12),
    "hd-c": (None, "Seeded blocker: pricing input", 18),
}
# Each draft's current step for David, the viewer (HV3). id: (step, state, owner)
STEPS: dict[str, tuple[str, str, str]] = {
    "hd-a": ("outline", "ready", "David Wood"),     # your turn
    "hd-b": ("draft", "working", "David Wood"),     # Claude working
    "hd-c": ("final", "ready", "Shaun Jones"),      # waiting on others
}
# Submitted drafts. id: (submitted days ago, result, result expected in days)
SUBMITTED: dict[str, tuple[int, str | None, int | None]] = {
    "hs-won": (30, "won", None),
    "hs-lost": (60, "lost", None),
    "hs-wait": (10, None, 40),
    "hs-quiet": (200, None, -10),   # no answer: past its result date
}
# The Register. id: (submitted days ago, outcome)
REGISTER: dict[str, tuple[int, str]] = {"HR-WON": (100, "won"), "HR-OLD": (400, "won")}


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def ahead(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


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


def _call(run_id: int, call_id: str, kind: str, due: str, score: int | None = None, band: str | None = None) -> None:
    lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": kind, "due_date": due,
                    "url": f"https://example.invalid/{call_id}", "description": "Seeded for the Home tests."}, run_id)
    _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', fit_score = %s, fit_band = %s, fit_why = '[]', listing = 'Call' "
         "WHERE id = %s", (score, band, call_id))


def _pursue(call_id: str) -> int:
    _sql("UPDATE calls SET human_status = 'pursue', human_by = 'David Wood', human_at = %s WHERE id = %s", (lq.now_iso(), call_id))
    return lq.start_pursuit(call_id, "David Wood")


def seed() -> None:
    run_id = lq.start_run("SAM.gov", component="sam_gov")
    lq.finish_run(run_id, "completed", {"fetched": 20})
    for call_id, (kind, score, band, days) in POOL.items():
        _call(run_id, call_id, kind, ahead(days), score, band)
    for call_id, (kind, score, band, days, status) in OUTSIDE.items():
        _call(run_id, call_id, kind, ahead(days), score, band)
        if status:
            _sql("UPDATE calls SET human_status = %s, human_by = 'David Wood', human_at = %s WHERE id = %s", (status, lq.now_iso(), call_id))
    for call_id, (stage, blocker, days) in DRAFTS.items():
        _call(run_id, call_id, "Solicitation", ahead(days), 70, "strong")
        pursuit_id = _pursue(call_id)
        _sql("UPDATE pursuits SET review_stage = %s, blocker = %s WHERE id = %s", (stage, blocker, pursuit_id))
        step, state, owner = STEPS[call_id]
        moment = lq.now_iso()
        _sql("UPDATE pursuits SET current_step = %s, owner = %s WHERE id = %s", (step, owner, pursuit_id))
        _sql("INSERT INTO pursuit_steps (pursuit_id, step, state, requested_by, queued_at, started_at, updated_at, phase, phase_index, "
             "phase_count, phase_at) VALUES (%s, %s, %s, 'David Wood', %s, %s, %s, %s, %s, %s, %s)",
             (pursuit_id, step, state, moment, moment, moment, "writing the sections" if state == "working" else None,
              2 if state == "working" else None, 5 if state == "working" else None, moment if state == "working" else None))
    for call_id, (days, result, expected) in SUBMITTED.items():
        _call(run_id, call_id, "Solicitation", ago(days - 1), 70, "strong")
        pursuit_id = _pursue(call_id)
        _sql("UPDATE pursuits SET state = 'submitted', created_at = %s, submitted_at = %s, submitted_by = 'David Wood', result = %s, "
             "result_at = %s, result_expected_by = %s WHERE id = %s",
             (f"{ago(days + 20)}T15:00:00Z", f"{ago(days)}T15:00:00Z", result, lq.now_iso() if result else None,
              ahead(expected) if expected is not None else None, pursuit_id))
    for submission_id, (days, outcome) in REGISTER.items():
        lq.upsert_proposal({"submission_id": submission_id, "title": f"Register {submission_id}", "portal": "SAM.gov", "type": "Proposal",
                            "submitted_date": ago(days), "outcome": outcome})


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-home-test-{os.getpid()}"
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


def home(page: Any, query: str = "") -> None:
    page.goto(f"{WEB}/{query}", wait_until="load", timeout=120_000)
    page.wait_for_selector(".home-cards", timeout=60_000)


def card(page: Any, key: str) -> Any:
    return page.locator(f".home-cards .home-card[data-card='{key}']")


def cells(locator: Any) -> dict[str, str]:
    """Each inset metric card's label and number (SV5)."""
    return {c.locator(".vt-card__label").inner_text().strip().lower(): c.locator(".vt-card__number").inner_text().strip()
            for c in locator.locator(".vt-card--inset").all()}


# An inset metric card's look (SV5): its fill, border, corner and shadow, its label band's rule, and its row's gap and
# three shared rows.
INSET = """(el) => {
  const s = getComputedStyle(el), band = getComputedStyle(el.querySelector('.vt-card__label'));
  const row = getComputedStyle(el.parentElement);
  return {fill: s.backgroundColor, border: s.borderTopColor, width: s.borderTopWidth, radius: s.borderTopLeftRadius,
          shadow: s.boxShadow, transform: s.transform, band: band.borderBottomStyle, gap: row.columnGap,
          rows: row.gridTemplateRows.split(' ').length};
}"""


def test_home_is_three_cards_with_plain_headings_and_one_way_into_each(page: Any) -> None:
    home(page)   # HV1, HV5, A4
    heads = page.locator(".home-cards .home-card > .content-card__label")
    assert [t.strip().lower() for t in heads.all_inner_texts()] == ["qualified pipeline", "drafting", "submitted and results"]
    assert page.locator(".home-cards .home-card > .content-card__label a, .home-cards .home-card > a.content-card__label").count() == 0
    assert [a.get_attribute("href") for a in page.locator(".home-card a.home-more").all()] == [
        "/review?view=top10", "/proposals?view=drafting", "/proposals/results"]
    brief = card(page, "pipeline").locator(".home-foot a.home-brief")
    assert brief.get_attribute("href") == "/brief" and brief.inner_text().strip() == "This week's brief"
    assert brief.locator("svg").count() == 1
    assert page.locator(".status-line, .brief-link").count() == 0


def test_qualified_pipeline_counts_the_pool_and_lists_the_first_five_proposals(page: Any) -> None:
    from tests.dashboard_colors import INK_2, INK_3, LOOK

    home(page)   # HV2
    pipeline = card(page, "pipeline")
    assert pipeline.locator(".home-headline b").inner_text().strip() == str(len(POOL))
    updated = pipeline.locator("a.home-updated")
    assert updated.get_attribute("href") == "/runs" and updated.inner_text().startswith("Updated ")
    assert updated.evaluate(LOOK)["color"] == INK_3   # the seeded scan finished just now
    assert pipeline.locator("button.info-tip").get_attribute("aria-label") == "How the rank is built"
    assert cells(pipeline) == {"proposals": "6", "rfis": "2", "events": "1"}
    numbers = {c.locator(".vt-card__label").inner_text().strip().lower(): c.locator(".vt-card__number").evaluate(LOOK)["color"]
               for c in pipeline.locator(".vt-card--inset").all()}
    assert numbers["rfis"] == INK_2 and numbers["events"] == INK_2   # counted, not ranked
    assert [k.strip() for k in pipeline.locator(".home-fit .fit-key").all_inner_texts()] == ["2 strong", "2 possible", "2 weak"]
    assert pipeline.locator(".home-fit .badge").count() == 0
    top = [li.get_attribute("data-call-id") for li in pipeline.locator("ol.home-top li").all()]
    assert top == ["hp-p1", "hp-p2", "hp-p3", "hp-p4", "hp-p5"]
    tagged = [li.get_attribute("data-call-id") for li in pipeline.locator("ol.home-top li").all() if li.locator(".tag", has_text="not started").count()]
    assert tagged == ["hp-p1", "hp-p2"]
    assert "drops off" not in pipeline.inner_text()
    page.goto(f"{WEB}/review?view=top10", wait_until="load", timeout=120_000)
    ranked = [r.get_attribute("data-call-id") for r in page.locator("table.ranking tbody tr[data-call-id]").all()][:5]
    assert ranked == top   # the same order as Calls, Top 10's Proposals switch


def test_drafting_shows_whose_turn_each_draft_is_with_its_step_and_gates(page: Any) -> None:
    from tests.dashboard_colors import ACCENT, LOOK

    home(page)   # HV3
    drafting = card(page, "drafting")
    assert drafting.locator(".home-headline b").inner_text().strip() == str(len(DRAFTS))
    assert "next due in 5 days" in drafting.locator(".home-headline").inner_text()
    assert cells(drafting) == {"your turn": "1", "claude working": "1", "waiting on others": "1"}
    yours = drafting.locator(".vt-card--inset", has_text="Your turn")
    assert yours.get_attribute("href") == "/proposals?view=drafting&quick=your-turn"
    assert yours.locator(".vt-card__number").evaluate(LOOK)["color"] == ACCENT
    a, b, c = (drafting.locator(f"li[data-call-id='{key}']") for key in ("hd-a", "hd-b", "hd-c"))
    assert a.locator(".ws-tag").text_content().strip() == "Your turn"
    assert a.locator(".home-step").inner_text().strip() == "Outline: approve or ask for changes"
    assert b.locator(".ws-tag").text_content().strip() == "Working"
    assert re.fullmatch(r"First draft, \d+%", b.locator(".home-step").inner_text().strip())
    assert b.locator(".ws-working-fill").count() == 1
    assert c.locator(".ws-tag").text_content().strip() == "Waiting on Shaun Jones"
    assert c.locator(".home-step").inner_text().strip() == "Final checks"
    assert [li.locator(".dia").count() for li in (a, b, c)] == [5, 5, 5]   # the five built gates
    assert a.locator(".dia:not(.o)").count() == 2   # its review stage is the Pink team: Blue and Pink passed
    assert "Seeded blocker: the cover letter" in a.locator(".home-blocker").inner_text()
    assert b.locator(".home-blocker").count() == 0
    assert drafting.locator(".stage-track, .stage-now, .home-note").count() == 0
    assert "Diamonds: color team gates, filled when passed." in drafting.locator(".home-foot").inner_text()


def test_submitted_and_results_for_the_period_with_no_dollar_figure(page: Any) -> None:
    from tests.dashboard_colors import CAUTION, LOOK

    home(page)   # HV4
    results = card(page, "results")
    assert page.locator("select[name=period]").input_value() == "12m"
    head = results.locator(".home-headline").inner_text()
    assert results.locator(".home-headline b").inner_text().strip() == "67%" and "2 won of 3 decided" in head
    assert cells(results) == {"submission rate": "57%", "started, not finished": "0"}
    rate = results.locator(".vt-card--inset", has_text="Submission rate")
    assert rate.locator(".vt-card__description").inner_text().strip() == "4 of 7 started"
    rows = {r.locator("th .state-word").inner_text().strip(): r.locator("td").inner_text().strip() for r in results.locator("table tbody tr").all()}
    assert rows == {"Waiting on a result": "1", "No answer": "1", "Lost": "1", "Won": "2"}
    links = [r.locator("th a").get_attribute("href") for r in results.locator("table tbody tr").all()]
    assert links == ["/proposals/submitted", "/proposals/results?result=no-answer", "/proposals/results?result=lost", "/proposals/results?result=won"]
    late = results.locator(".home-past-date")
    assert late.inner_text().strip() == "past the result date" and late.evaluate(LOOK)["color"] == CAUTION
    assert "5 submitted in the last 12 months." in results.locator(".home-foot").inner_text()
    assert "$" not in page.locator("main").inner_text()


def test_the_period_menu_changes_the_results_card(page: Any) -> None:
    from playwright.sync_api import expect

    home(page)
    page.locator("select[name=period]").select_option("all")
    expect(page).to_have_url(re.compile(r"period=all"), timeout=30_000)
    page.wait_for_selector(".home-cards", timeout=60_000)
    results = card(page, "results")
    assert results.locator(".home-headline b").inner_text().strip() == "75%"
    assert results.locator("a.home-more").get_attribute("href") == "/proposals/results?period=all"


def test_home_records_nothing(page: Any) -> None:
    home(page)
    assert page.locator("main section.top-ten").count() == 0
    assert page.locator("main .pick-form, main details.decide, main button[name=rating]").count() == 0
    assert page.locator("main form:not([method=get])").count() == 0   # the period menu is the only form, and it only reads


def test_homes_cells_are_inset_cards_and_open_their_detail(page: Any) -> None:
    home(page)   # SV5: flat cards inside the card, sharing three rows 12 px apart; each with a detail opens it
    links = card(page, "pipeline").locator("a.vt-card--inset")
    assert [a.get_attribute("href") for a in links.all()] == [
        "/review?view=top10", "/review?view=top10&group=rfis", "/review?view=top10&group=events"]
    look = links.first.evaluate(INSET)
    assert look == {"fill": "rgb(33, 33, 33)", "border": "rgb(51, 51, 51)", "width": "2px", "radius": "4px", "shadow": "none",
                    "transform": "none", "band": "none", "gap": "12px", "rows": 3}, look
    links.first.hover()
    page.wait_for_timeout(400)   # the hover's transition
    hovered = links.first.evaluate(INSET)
    assert hovered["fill"] == "rgb(38, 38, 38)" and hovered["border"] == "rgb(117, 117, 117)", hovered
    assert hovered["transform"] == "none" and hovered["shadow"] == "none", hovered   # no lift
    assert [a.get_attribute("href") for a in card(page, "results").locator("a.vt-card--inset").all()] == [
        "/proposals/results", "/proposals/results"]


def test_homes_colors_say_one_thing_each(page: Any) -> None:
    from tests.dashboard_colors import APPROVE, BLUE, INK, INK_2, INK_3, INK_4, LINE, LOOK

    home(page)   # SV1: the fit bar strong white, possible grey, weak a line; results as words
    parts = card(page, "pipeline").locator(".home-fit-bar span")
    assert [p.evaluate(LOOK)["fill"] for p in parts.all()] == [INK, INK_4, LINE]
    words = {w.inner_text().strip(): w.evaluate(LOOK)["color"] for w in card(page, "results").locator(".home-results .state-word").all()}
    assert words == {"Waiting on a result": INK, "No answer": INK_3, "Lost": INK_2, "Won": APPROVE}, words
    assert page.evaluate(BLUE) == []
