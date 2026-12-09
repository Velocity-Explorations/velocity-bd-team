"""Proposals, Results with the outcome measures (Shaun's round, spec OC1 and OC2, PRO-896), in a browser against a
throwaway Postgres, never the live ledger.

Results counts every submission once, recorded here or in the Proposal Register, by the day it went in: win rate (won
over won plus lost), submission rate (drafts submitted over drafts started), started not finished (closed with Stop),
waiting on a result and won, for the chosen period. A result filter, a chart of submitted and won by calendar quarter
and the rules in words sit beside the live win rate by portal. Results are words, and no dollar figure appears.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8018 against it, and remove both at the end.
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
DB_PORT, WEB_PORT = 55343, 8018
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"
RESULTS = f"{WEB}/proposals/results"
TODAY = date.today()

# id: (pursuit state, started days ago, submitted days ago, result recorded here, result expected in days, Register row)
PURSUITS: dict[str, tuple[str, int, int | None, str | None, int | None, str | None]] = {
    "oc-won": ("submitted", 100, 80, "won", None, None),
    "oc-lost": ("submitted", 200, 150, "lost", None, None),
    "oc-wait": ("submitted", 30, 10, None, 60, None),           # expected in 60 days: waiting
    "oc-late": ("submitted", 150, 120, None, -5, None),         # expected 5 days ago: no answer
    "oc-filed": ("submitted", 60, 45, None, 30, "OC-FILED"),    # filed in the Register, which says lost
    "oc-old": ("submitted", 500, 480, "won", None, None),       # before the last 12 months
    "oc-stop": ("closed", 20, None, None, None, None),          # stopped: started, not finished
    "oc-nogo": ("no_go", 40, None, None, None, None),           # a no-go is not counted as stopped
    "oc-work": ("working", 5, None, None, None, None),
}

# submission_id: (submitted days ago or None, outcome, strength)
REGISTER: dict[str, tuple[int | None, str | None, int | None]] = {
    "OC-R-WON": (200, "won", None),
    "OC-R-OLD": (400, "won", None),
    "OC-R-QUIET": (100, None, None),     # no outcome 100 days on: no answer
    "OC-R-FRESH": (30, None, None),      # no outcome 30 days on: waiting
    "OC-R-UNDATED": (None, None, None),  # no day: All time only, and no answer
    "OC-FILED": (45, "lost", 4),         # oc-filed's own row
}

# submission_id: (submitted days ago, outcome, the Register's portal code, its type code); before this calendar year
REGISTER_CODED: dict[str, tuple[int, str | None, str, str]] = {
    "OC-R-DSIP": (400, None, "dsip", "sbir_1"),                  # no answer, shown as DSIP and SBIR Phase I
    "OC-R-NOT-SUB": (420, "not_submitted", "dsip", "sbir_2"),    # never submitted: not on Results
}


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def stamp(days: int) -> str:
    return f"{ago(days)}T15:00:00Z"   # mid-day in UTC: the same day in every US zone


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
    lq.finish_run(run_id, "completed", {"fetched": len(PURSUITS)})
    for call_id, (state, started, submitted, result, expected, filed) in PURSUITS.items():
        due = ago(submitted - 1) if submitted is not None else (TODAY + timedelta(days=30)).isoformat()
        lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": "Solicitation", "due_date": due,
                        "url": f"https://example.invalid/{call_id}", "description": "Seeded for the outcome tests."}, run_id)
        _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', human_status = 'pursue', human_by = 'David Wood', "
             "human_at = %s WHERE id = %s", (stamp(started), call_id))
        pursuit_id = lq.start_pursuit(call_id, "David Wood")
        _sql("UPDATE pursuits SET state = %s, created_at = %s, submitted_at = %s, submitted_by = %s, result = %s, result_at = %s, "
             "result_expected_by = %s, submission_id = %s WHERE id = %s",
             (state, stamp(started), stamp(submitted) if submitted is not None else None, "David Wood" if submitted is not None else None,
              result, lq.now_iso() if result else None, (TODAY + timedelta(days=expected)).isoformat() if expected is not None else None,
              filed, pursuit_id))
    for submission_id, (submitted, outcome, strength) in REGISTER.items():
        lq.upsert_proposal({"submission_id": submission_id, "title": f"Register {submission_id}", "portal": "SAM.gov",
                            "type": "Proposal", "submitted_date": ago(submitted) if submitted is not None else None,
                            "outcome": outcome, "strength_rating": strength})
    for submission_id, (submitted, outcome, portal, kind) in REGISTER_CODED.items():
        lq.upsert_proposal({"submission_id": submission_id, "title": f"Register {submission_id}", "portal": portal, "type": kind,
                            "submitted_date": ago(submitted), "outcome": outcome})


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-outcomes-test-{os.getpid()}"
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


def tiles(page: Any) -> dict[str, tuple[str, str]]:
    """Each of This period's cards (PV6): its label, (its number, the line under it)."""
    out = {}
    for card in page.locator(".result-cards .vt-card").all():
        out[card.locator(".vt-card__label").inner_text().strip().lower()] = (card.locator(".vt-card__number").inner_text().strip(),
                                                                            card.locator(".vt-card__description").inner_text().strip())
    return out


def filter_counts(page: Any) -> dict[str, str]:
    return {a.locator(".name").inner_text().strip(): a.locator(".count").inner_text().strip()
            for a in page.locator("nav.result-filter a").all()}


def listed(page: Any) -> list[str]:
    return [r.get_attribute("data-call-id") or r.get_attribute("data-submission-id") or ""
            for r in page.locator("table.results-table tbody tr").all()]


def result_of(page: Any, key: str) -> str:
    row = page.locator(f"table.results-table tbody tr[data-call-id='{key}'], table.results-table tbody tr[data-submission-id='{key}']")
    return row.locator("td.result .state-word").inner_text().strip()


def test_the_measures_for_the_last_12_months_by_default(page: Any) -> None:
    page.goto(RESULTS, wait_until="load", timeout=120_000)
    assert page.locator("select[name=period]").input_value() == "12m"
    assert tiles(page) == {   # PV6: the waiting and won tiles went; Submitted and waiting and the table show both
        "win rate": ("50%", "2 won of 4 decided"),
        "submission rate": ("63%", "5 submitted of 8 started"),   # whole percents (SV6)
        "not finished": ("1", "drafts closed with Stop"),
    }
    tip = page.locator("button.info-tip[aria-label='How these are counted']")
    assert "won over won plus lost" in (tip.get_attribute("title") or "")


def test_all_time_counts_every_submission_and_draft(page: Any) -> None:
    from playwright.sync_api import expect

    page.goto(RESULTS, wait_until="load", timeout=120_000)
    page.locator("select[name=period]").select_option("all")
    expect(page).to_have_url(re.compile(r"period=all"), timeout=30_000)
    page.wait_for_load_state("load")
    found = tiles(page)
    assert found["win rate"] == ("67%", "4 won of 6 decided")
    assert found["submission rate"] == ("67%", "6 submitted of 9 started")
    assert "OC-R-UNDATED" in listed(page) and "oc-old" in listed(page)


def test_the_period_menu_names_the_fiscal_year(page: Any) -> None:
    page.goto(RESULTS, wait_until="load", timeout=120_000)
    options = [o.strip() for o in page.locator("select[name=period] option").all_inner_texts()]
    ends = TODAY.year + 1 if TODAY.month >= 10 else TODAY.year
    assert options == ["Last 12 months", "Last 90 days", f"FY{str(ends)[2:]}", "All time"]


def test_results_are_words_and_a_filed_draft_is_listed_once(page: Any) -> None:
    page.goto(f"{RESULTS}?period=all", wait_until="load", timeout=120_000)
    assert result_of(page, "oc-won") == "won"
    assert result_of(page, "oc-late") == "no answer"
    assert result_of(page, "OC-R-QUIET") == "no answer"
    assert result_of(page, "OC-R-UNDATED") == "no answer"
    assert "oc-wait" not in listed(page) and "OC-R-FRESH" not in listed(page)   # waiting has its own view (PV6)
    assert result_of(page, "oc-filed") == "lost"                       # the Register's outcome for the filed draft
    assert "OC-FILED" not in listed(page)                               # its Register row is the same submission
    assert "4/5" in page.locator("tr[data-call-id='oc-filed'] td.strength").inner_text()
    assert len(listed(page)) == 10                                      # OC-R-DSIP; never OC-R-NOT-SUB (PRO-952)
    heads = [t.strip() for t in page.locator("table.results-table thead th").all_inner_texts()]
    assert heads == ["Submission", "Type", "Submitted", "Result", "Strength", "Exemplar"]   # the portal sits in Submission


def test_the_result_filter_lists_one_result_and_counts_each(page: Any) -> None:
    from playwright.sync_api import expect

    page.goto(RESULTS, wait_until="load", timeout=120_000)
    assert filter_counts(page) == {"All": "6", "No answer": "2", "Lost": "2", "Won": "2"}   # Waiting left Results (PV6)
    page.locator("nav.result-filter a", has_text="No answer").click()
    expect(page).to_have_url(re.compile(r"result=no-answer"), timeout=30_000)
    page.wait_for_load_state("load")
    assert sorted(listed(page)) == ["OC-R-QUIET", "oc-late"]
    assert page.locator("nav.result-filter a[aria-current=page] .name").inner_text().strip() == "No answer"
    assert tiles(page)["win rate"] == ("50%", "2 won of 4 decided")   # the filter narrows the list, not the measures


def test_the_quarter_chart_counts_submitted_and_won_this_calendar_year(page: Any) -> None:
    page.goto(RESULTS, wait_until="load", timeout=120_000)
    chart = page.locator("figure.quarter-chart")
    assert str(TODAY.year) in chart.locator("figcaption").inner_text()
    days: list[tuple[str, bool]] = []
    for state, _started, submitted, result, _expected, filed in PURSUITS.values():
        if submitted is not None:
            won = result == "won" or (filed is not None and REGISTER[filed][1] == "won")
            days.append((ago(submitted), won))
    days += [(ago(sub), outcome == "won") for sid, (sub, outcome, _s) in REGISTER.items()
             if sub is not None and sid not in {f for *_x, f in PURSUITS.values() if f}]
    wanted = []
    for quarter in range(1, 5):
        held = [won for day, won in days if day.startswith(str(TODAY.year)) and (int(day[5:7]) - 1) // 3 + 1 == quarter]
        wanted.append([f"Q{quarter}", str(len(held)), str(sum(held))])
    rows = [[c.strip() for c in r.locator("th, td").all_inner_texts()] for r in chart.locator("table tbody tr").all()]
    assert rows == wanted
    assert chart.locator(".legend").inner_text().split() == ["Submitted", "Won"]


def test_win_rate_by_portal_stays_with_the_rules_in_words_and_no_dollars(page: Any) -> None:
    page.goto(RESULTS, wait_until="load", timeout=120_000)
    rates = {r.locator("th").inner_text().strip().lower(): [c.strip() for c in r.locator("td").all_inner_texts()]
             for r in page.locator("table.win-rates tbody tr").all()}   # PV6: a small table in the side column
    first = page.locator("table.win-rates tbody tr th").first.inner_text().strip().lower()
    assert first == "all portals" and rates["all portals"][-2:] == ["67%", "4 of 6"]   # all time, each submission once
    assert rates["sam.gov"][-2:] == ["67%", "2 of 3"]                                 # the Register's own, by portal
    rules = page.locator("button.info-tip[aria-label='How these are counted']").get_attribute("title") or ""
    for rule in ("won over won plus lost", "No answer is not counted as lost", "drafts submitted over drafts started", "no-go"):
        assert rule in rules, rule
    assert "$" not in page.locator("main").inner_text()


def test_the_results_card_counts_every_submission_once(page: Any) -> None:
    page.goto(RESULTS, wait_until="load", timeout=120_000)
    card = page.locator(".vt-card", has=page.locator(".vt-card__label", has_text="Results"))
    assert card.locator(".vt-card__number").inner_text().strip() == "10"   # waiting and never submitted left Results (PV6, PRO-952)
    assert card.locator(".vt-card__description").inner_text().strip() == "4 won, 2 lost, 4 no answer"   # PV1: adds up


def test_results_read_as_words_and_record_result_is_green(page: Any) -> None:
    from tests.dashboard_colors import APPROVE, BLUE, INK, INK_2, INK_3, LOOK

    page.goto(RESULTS + "?period=all", wait_until="load", timeout=120_000)   # SV1: won green, lost and no answer grey
    wanted = {"won": APPROVE, "lost": INK_2, "no answer": INK_3, "waiting": INK}
    seen = set()
    for word in page.locator("table.results-table td.result .state-word").all():
        text = word.inner_text().strip()
        if text in wanted:
            look = word.evaluate(LOOK)
            assert look["color"] == wanted[text], (text, look)
            if text == "won":
                assert int(look["weight"]) >= 600, look
            if text == "waiting":
                assert int(look["weight"]) < 600, look   # white, not bold: only won and the decisions that move a call are
            seen.add(text)
    assert {"won", "lost"} <= seen, seen
    assert page.evaluate(BLUE) == []
    chart = page.locator("figure.quarter-chart")   # submitted in mid grey, won in green (SV1)
    assert chart.locator(".swatch.submitted").evaluate(LOOK)["fill"] == "rgb(117, 117, 117)"
    assert chart.locator(".swatch.won").evaluate(LOOK)["fill"] == APPROVE
    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)
    record = page.locator("summary.fn-approve", has_text="Record result").first
    assert record.evaluate(LOOK)["fill"] == APPROVE   # a forward action: green before any hover (A2)
    assert page.evaluate(BLUE) == []


def test_proposals_has_four_cards_and_result_overdue_is_a_quick_filter(page: Any) -> None:
    import http.client

    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)   # PV1, PV2
    labels = [c.inner_text().strip().lower() for c in page.locator("nav.view-cards .vt-card__label").all()]
    assert labels == ["to draft", "drafting", "submitted and waiting", "results"]
    pill = page.locator(".quick-filters a.quick", has_text="Result overdue")
    late = int(pill.locator(".quick-count").inner_text())
    assert late >= 1
    pill.click()
    page.wait_for_url("**quick=overdue**", timeout=30_000)
    assert len(page.locator("table tbody tr[data-call-id]").all()) == late
    conn = http.client.HTTPConnection("localhost", WEB_PORT, timeout=60)
    conn.request("GET", "/proposals?view=closing")
    response = conn.getresponse()
    assert response.status == 308 and (response.getheader("Location") or "").endswith("/proposals?view=drafting&quick=closing")


def test_submitted_and_waiting_shows_when_it_went_in_and_when_a_result_is_due(page: Any) -> None:
    from tests.dashboard_colors import CAUTION, LOOK

    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)   # PV5
    heads = [t.strip() for t in page.locator("table.proposals-table thead th").all_inner_texts()]
    assert heads == ["Call", "Submitted", "Result expected", "Result"]
    late = page.locator("tr[data-call-id='oc-late']")
    assert "by David Wood" in late.locator("td.submitted").inner_text()
    expected = late.locator("td.expected")
    assert "days waiting" in expected.inner_text()
    assert expected.locator(".tag", has_text="result overdue").evaluate(LOOK)["color"] == CAUTION
    assert late.locator("td.result summary.fn-approve", has_text="Record result").count() == 1
    assert late.locator("td.result summary", has_text="No news yet").count() == 1
    import http.client

    conn = http.client.HTTPConnection("localhost", WEB_PORT, timeout=60)
    conn.request("GET", "/proposals/results?result=waiting")
    response = conn.getresponse()
    assert response.status == 308 and (response.getheader("Location") or "").endswith("/proposals/submitted")


def test_results_list_decided_submissions_with_the_names_calls_uses(page: Any) -> None:
    page.goto(f"{RESULTS}?period=all", wait_until="load", timeout=120_000)
    assert "OC-R-NOT-SUB" not in listed(page)                 # never submitted (PRO-952)
    assert "not submitted" not in page.locator("table.results-table").inner_text()
    row = page.locator("tr[data-submission-id='OC-R-DSIP']")
    assert "DSIP" in row.locator("td").first.inner_text() and "dsip" not in row.locator("td").first.inner_text()
    assert row.locator("td.type").inner_text().strip() == "SBIR Phase I"


def test_submitted_and_waiting_lists_the_registers_waiting_submissions_as_home_counts_them(page: Any) -> None:
    page.goto(f"{WEB}/proposals/submitted", wait_until="load", timeout=120_000)
    fresh = page.locator("tr[data-submission-id='OC-R-FRESH']")
    assert "Proposal Register" in fresh.inner_text()
    assert ago(30) in fresh.locator("td.submitted").inner_text()
    assert (TODAY - timedelta(days=30) + timedelta(days=90)).isoformat() in fresh.locator("td.expected").inner_text()
    assert "30 days waiting" in fresh.locator("td.expected").inner_text()
    assert fresh.locator("td.result summary").count() == 0     # its result is recorded in the Register
    rows = page.locator("table.proposals-table tbody tr")
    on_time = sum(1 for r in rows.all() if r.locator(".tag.overdue").count() == 0)
    card = page.locator(".vt-card", has=page.locator(".vt-card__label", has_text="Submitted and waiting"))
    assert card.locator(".vt-card__number").inner_text().strip() == str(rows.count())
    page.goto(WEB, wait_until="load", timeout=120_000)
    waiting = page.locator("tr", has=page.locator("a", has_text="Waiting on a result")).locator("td.num").inner_text().strip()
    assert waiting == str(on_time)                              # every waiting submission Home counts is in the view
