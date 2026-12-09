"""Calls, Top 10 as the live ranking (Shaun's round, spec RK1 to RK6, PRO-894), in a browser against a throwaway Postgres,
never the live ledger.

The view ranks the pool (open, scored, not ruled out, undecided, no draft, a call, until its closing day) by
fit score under Proposals, RFIs, Events and All tabs, shows the first N (Show top, 10 by default), one fit badge and the
reasons behind the score, and no verdicts, votes or Decide menu. Each row's menu saves the viewer's feedback on the rank
or records Pursue. Under the table, how the rank is built and this week's pool.

Opt in with WORKSPACE_TESTS=1 after `npm run build` in dashboard/. The tests start a postgres:17-alpine container
(Docker) and the built dashboard on port 8016 against it, and remove both at the end.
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
DB_PORT, WEB_PORT = 55341, 8016
WEB = f"http://localhost:{WEB_PORT}"
DB_URL = f"postgresql://postgres@127.0.0.1:{DB_PORT}/postgres"
PEOPLE = "David Wood,Shaun Jones"
WHY = '["Primary focus Software: Core", "Customer USSF: Good"]'

# id: (type, fit score, band, days to the deadline or None, listing, team decision)
CALLS: dict[str, tuple[str, int | None, str | None, int | None, str | None, str | None]] = {
    "rk-a": ("Solicitation", 90, "strong", 30, "Call", None),              # first seen last month: carried over
    "rk-b": ("Solicitation", 60, "possible", 20, "Call", None),
    "rk-c": ("SBIR Phase I", 60, "possible", 10, None, None),              # ties rk-b on fit, closes sooner
    "rk-d": ("Solicitation", 55, "possible", None, "Call", None),           # no deadline: stays in
    **{f"rk-f{n}": ("Solicitation", 46 - n, "weak", 40, "Call", None) for n in range(1, 7)},
    "rk-rfi": ("Sources sought", 80, "strong", 30, "Call", None),
    "rk-event": ("Industry day", 70, "strong", 12, "Call", None),
    "rk-notice": ("Special notice", 95, "strong", 30, "Call", None),       # in no group: ranks under All only
    "rk-decided": ("Solicitation", 99, "strong", 30, "Call", "dismissed"),
    "rk-soon": ("Solicitation", 98, "strong", 0, "Call", None),            # closes today: out of the pool
    "rk-week": ("Solicitation", 97, "strong", 7, "Call", None),           # 7 days out: in the pool since A1 (8 Dec 2026)
    "rk-ruled": ("Solicitation", 0, "ruled out", 30, "Call", None),
    "rk-umbrella": ("Solicitation", 96, "strong", 30, "Umbrella", None),
    "rk-unscored": ("Solicitation", None, None, 30, "Call", None),
    "rk-closed": ("Solicitation", 94, "strong", 30, "Call", None),         # its portal flagged it closed
    "rk-pursued": ("Solicitation", 93, "strong", 30, "Call", "pursue"),    # pursued this week
}
PROPOSALS = ["rk-week", "rk-a", "rk-c", "rk-b", "rk-d", "rk-f1", "rk-f2", "rk-f3", "rk-f4", "rk-f5"]   # rk-f6 is 11th
ALL = ["rk-week", "rk-notice", "rk-a", "rk-rfi", "rk-event", "rk-c", "rk-b", "rk-d", "rk-f1", "rk-f2", "rk-f3", "rk-f4", "rk-f5", "rk-f6"]
OUT = ["rk-decided", "rk-soon", "rk-ruled", "rk-umbrella", "rk-unscored", "rk-closed", "rk-pursued"]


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
    for call_id, (kind, score, band, days, listing, status) in CALLS.items():
        due = (date.today() + timedelta(days=days)).isoformat() if days is not None else None
        lq.upsert_call({"id": call_id, "portal": "SAM.gov", "title": f"Call {call_id}", "type": kind, "due_date": due,
                        "department": "Space Force", "url": f"https://example.invalid/{call_id}",
                        "description": "Seeded for the ranking tests."}, run_id)
        _sql("UPDATE calls SET filter_result = 'kept', ai_verdict = 'yes', ai_reasoning = 'Seeded.', fit_score = %s, fit_band = %s, "
             "fit_why = %s, listing = %s WHERE id = %s", (score, band, WHY if score is not None else None, listing, call_id))
        if status:
            _sql("UPDATE calls SET human_status = %s, human_by = 'David Wood', human_at = %s WHERE id = %s",
                 (status, lq.now_iso(), call_id))
    _sql("UPDATE calls SET first_seen_at = '2026-10-01T12:00:00Z' WHERE id = 'rk-a'")
    lq.save_tag_list([("Software", "work", "building software"), ("Call", "listing", "a call to respond to now"),
                      ("Umbrella", "listing", "a standing call whose calls come under it"),
                      ("Announcement", "listing", "nothing to submit yet")])   # the Tag menu's choices (PRO-929)
    _sql("UPDATE calls SET extra = '{\"sam_closed\": true}' WHERE id = 'rk-closed'")
    lq.save_brief("2026-11-16", None, {"top": [{"id": "rk-a", "title": "Call rk-a", "portal": "SAM.gov"}], "watch": [],
                                       "ranked_by": "seeded"}, "tests")


@pytest.fixture(scope="module")
def site() -> Iterator[None]:
    if not (DASHBOARD / ".next" / "BUILD_ID").exists():
        pytest.skip("run `npm run build` in dashboard/ first")
    name = f"bd-ranking-test-{os.getpid()}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", f"127.0.0.1:{DB_PORT}:5432",
                    "-e", "POSTGRES_HOST_AUTH_METHOD=trust", "postgres:17-alpine"], check=True, capture_output=True, timeout=180)
    try:
        _wait(lambda: _sql("SELECT 1") == [(1,)], "The throwaway Postgres")
        migrate.apply(DB_URL)
        with ledger():
            seed()
        env = {**os.environ, "DATABASE_URL": DB_URL, "DASHBOARD_USERS": PEOPLE, "DASHBOARD_IAP_AUDIENCE": "",
               "DASHBOARD_USER_HEADER": "", "DASHBOARD_QUEUE": "", "AUTH_GOOGLE_ID": "", "AUTH_GOOGLE_SECRET": "", "AUTH_SECRET": "",
               "DASHBOARD_CACHE_SECONDS": "0", "DASHBOARD_DB_MAX": "3", "DASHBOARD_TIMEZONE": "America/Denver"}
        server = subprocess.Popen(["node", str(Path("node_modules") / "next" / "dist" / "bin" / "next"), "start", "--port", str(WEB_PORT)],
                                  cwd=DASHBOARD, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            _wait(_web_ready, f"The dashboard on port {WEB_PORT}")
            yield
        finally:
            _kill(server)
    finally:
        subprocess.run(["docker", "stop", name], capture_output=True, timeout=120)


def log_in(page: Any, name: str) -> None:
    page.goto(f"{WEB}/calls", wait_until="load", timeout=120_000)
    menu = page.locator(".topbar details.account")
    menu.locator("summary").click()
    menu.locator("form.choose-viewer button[name=viewer]", has_text=name).click()
    page.wait_for_timeout(1500)


@pytest.fixture()
def page(site: None) -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_context(viewport={"width": 1440, "height": 900}).new_page()
        log_in(page, "David Wood")
        yield page
        browser.close()


def ranked(page: Any, path: str) -> list[str]:
    page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
    return [r.get_attribute("data-call-id") for r in page.locator("table.ranking tbody tr[data-call-id]").all()]


def row(page: Any, call_id: str) -> Any:
    return page.locator(f"table.ranking tbody tr[data-call-id='{call_id}']")


def open_menu(page: Any, call_id: str) -> Any:
    menu = row(page, call_id).locator("details.row-menu")
    menu.locator("summary").click()
    return menu


def listed(page: Any, path: str) -> list[str]:
    page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
    return [r.get_attribute("data-call-id") for r in page.locator("table.calls-table tbody tr[data-call-id]").all()]


def test_the_tag_filter_finds_calls_by_their_listing(page: Any) -> None:
    """PRO-929 (David, 7 Dec 2026): Call, Umbrella and Announcement under their own heading, matched on the call's kind."""
    page.goto(f"{WEB}/calls?state=all", wait_until="load", timeout=120_000)
    group = page.locator(".filter-bar .menu-group", has=page.locator(".menu-title", has_text="Listing"))
    assert [t.strip() for t in group.locator("a").all_text_contents()] == ["Call", "Umbrella", "Announcement"]   # in the closed menu
    assert listed(page, "/calls?state=all&tag=Umbrella") == ["rk-umbrella"]
    calls = listed(page, "/calls?state=all&tag=Call")
    assert "rk-umbrella" not in calls and "rk-c" in calls   # a call with no kind yet counts as a call


def test_top_10_opens_on_proposals_ranked_by_fit(page: Any) -> None:
    assert ranked(page, "/review?view=top10") == PROPOSALS
    assert [t.strip() for t in page.locator("table.ranking tbody td.rank").all_inner_texts()] == [str(n) for n in range(1, 11)]
    kinds = page.locator(".filter-bar nav.segmented[aria-label='Call type'] a")   # the tabs became the row's switch (CV2)
    assert [(t.locator(".seg-name").inner_text().strip(), t.locator(".seg-count").inner_text().strip()) for t in kinds.all()] == [
        ("Proposals", "11"), ("RFIs", "1"), ("Events", "1"), ("All", "14")]
    assert kinds.first.get_attribute("aria-current") == "page"
    assert page.locator("nav.rank-tabs").count() == 0
    assert page.locator(".filter-bar .bar-count").inner_text().strip() == "Top 10 of 11 proposals, ranked by fit"


def test_each_tab_ranks_its_own_group(page: Any) -> None:
    assert ranked(page, "/review?view=top10&group=rfis") == ["rk-rfi"]
    assert ranked(page, "/review?view=top10&group=events") == ["rk-event"]
    assert ranked(page, "/review?view=top10&group=all") == ALL[:10]
    assert ranked(page, "/review?view=top10&group=all&top=20") == ALL
    page.locator(".filter-bar nav.segmented[aria-label='Call type'] a", has_text="RFIs").click()
    page.wait_for_url("**group=rfis**", timeout=30_000)
    assert [r.get_attribute("data-call-id") for r in page.locator("table.ranking tbody tr[data-call-id]").all()] == ["rk-rfi"]


def test_calls_outside_the_pool_never_show(page: Any) -> None:
    listed = ranked(page, "/review?view=top10&group=all&top=20")
    assert [call_id for call_id in OUT if call_id in listed] == []


def test_show_top_keeps_its_choice_in_the_address(page: Any) -> None:
    assert ranked(page, "/review?view=top10&top=5") == PROPOSALS[:5]
    assert page.locator(".filter-bar select[name=top]").input_value() == "5"
    assert ranked(page, "/review?view=top10&top=15") == [*PROPOSALS, "rk-f6"]   # a tab with eleven calls shows all eleven
    assert ranked(page, "/review?view=top10&top=7") == PROPOSALS   # not a choice: the default ten
    page.locator(".filter-bar select[name=top]").select_option("5")
    page.wait_for_url("**top=5**", timeout=30_000)
    assert len(page.locator("table.ranking tbody tr[data-call-id]").all()) == 5


def test_one_fit_score_and_its_reasons_with_no_votes_or_decide(page: Any) -> None:
    ranked(page, "/review?view=top10")
    heads = [" ".join(t.split()) for t in page.locator("table.ranking thead th").all_text_contents()]
    assert heads == ["#", "Call", "Due", "Fit", "Why it ranks here", "Options"]
    first = row(page, "rk-a")
    assert first.locator("td.fit").inner_text().strip() == "90 strong"
    assert "Primary focus Software: Core" in first.locator("td.reason").inner_text()
    assert page.locator("table.ranking .decide-menu").count() == 0
    assert open_menu(page, "rk-a").locator("a.menu-item", has_text="Open on the portal").get_attribute("href") == "https://example.invalid/rk-a"


def test_the_rank_is_explained_behind_an_info_button_and_the_pool_in_inset_cards(page: Any) -> None:
    ranked(page, "/review?view=top10")
    assert page.locator("section.content-card", has_text="How the rank is built").count() == 0   # SV7: the card goes
    tip = page.locator(".top-note button.info-tip")
    assert tip.get_attribute("aria-label") == "How the rank is built"
    words = tip.get_attribute("title") or ""
    assert "on its closing day" in words and "fit score" in words   # A1
    tip.focus()   # from the keyboard: the tooltip shows the same words
    shown = page.locator(".tooltip[role=tooltip]")
    shown.wait_for(timeout=5_000)
    assert "fit score" in shown.inner_text()
    page.keyboard.press("Escape")
    assert page.locator(".tooltip").count() == 0
    tip.click()   # and a click opens it
    shown.wait_for(timeout=5_000)
    assert "fit score" in shown.inner_text()
    pool = page.locator("section.content-card", has_text="This week's pool")
    cards = {c.locator(".vt-card__label").inner_text().strip().lower(): c.locator(".vt-card__number").inner_text().strip()
             for c in pool.locator(".vt-card--inset").all()}
    assert cards["carried over"] == "1" and cards["new this week"] == "13" and cards["pursued"] == "1"
    assert cards["closed"] == "1"   # rk-soon left on its closing day; rk-week, 7 days out, stays (A1)
    assert "left on their closing day" in pool.inner_text()
    assert pool.locator("a.vt-card--inset").count() == 0   # no view lists exactly these


# A control's spacing (SV2): its padding, height, native arrow, chevron and, for a menu button, the gap to its icon.
SPACING = """(el) => {
  const s = getComputedStyle(el), svg = el.querySelector('svg');
  return {left: s.paddingLeft, right: s.paddingRight, height: el.getBoundingClientRect().height, appearance: s.appearance,
          chevron: s.backgroundImage.includes('svg'), x: s.backgroundPositionX, size: s.backgroundSize, gap: s.columnGap,
          icon: svg ? svg.getBoundingClientRect().width : null};
}"""


def test_dropdowns_and_the_bars_menu_buttons_share_one_spacing(page: Any) -> None:
    ranked(page, "/review?view=top10")   # SV2: 12 px each side, one 12 px chevron, the same 34 px height
    select = page.locator("select[name=top]").evaluate(SPACING)
    assert select["left"] == "12px" and select["right"] == "36px" and select["appearance"] == "none", select
    assert select["chevron"] and select["x"] in ("right 12px", "calc(100% - 12px)") and select["size"] == "12px 12px", select
    assert abs(select["height"] - 34) < 0.5, select
    page.goto(f"{WEB}/calls", wait_until="load", timeout=120_000)   # All calls: the bar with its search box
    trigger = page.locator(".filter-bar details.menu > summary", has_text="Portals").evaluate(SPACING)
    assert trigger["left"] == "12px" and trigger["right"] == "12px" and trigger["gap"] == "8px", trigger
    assert abs(trigger["height"] - 34) < 0.5 and trigger["icon"] == 12, trigger
    search = page.locator(".filter-bar input[type=search]").evaluate("(el) => el.getBoundingClientRect().height")
    assert abs(search - 34) < 0.5, search   # the bar's controls stand the same height


def test_needs_review_keeps_votes_and_decide_and_names_the_brief(page: Any) -> None:
    page.goto(f"{WEB}/review", wait_until="load", timeout=120_000)
    heads = [t.strip() for t in page.locator("table.calls-table thead th").all_inner_texts()]
    assert "Votes" in heads and "Decide" in heads
    assert page.locator("table.calls-table .decide-menu").count() > 0
    assert page.locator("tr[data-call-id='rk-a'] .badge", has_text="Monday brief, #1").count() == 1   # Top 10 is the live ranking now


def test_homes_qualified_pipeline_lists_the_rankings_first_five_proposals(page: Any) -> None:
    """Home's first card (H2, PRO-899) reads the same ranking: its five proposals are Calls, Top 10's first five, in order."""
    first = ranked(page, "/review?view=top10")[:5]
    page.goto(f"{WEB}/", wait_until="load", timeout=120_000)
    page.wait_for_selector(".home-cards", timeout=60_000)
    assert [li.get_attribute("data-call-id") for li in page.locator(".home-card[data-card='pipeline'] ol.home-top li").all()] == first


def test_feedback_on_a_rank_is_kept_per_call_and_person(page: Any) -> None:
    ranked(page, "/review?view=top10")
    open_menu(page, "rk-b").locator(".menu-item", has_text="Give feedback on this rank").click()
    panel = row(page, "rk-b").locator(".inline-panel")
    panel.wait_for(timeout=30_000)
    panel.locator("button, a", has_text="Cancel").click()   # Cancel saves nothing
    page.wait_for_timeout(800)
    assert row(page, "rk-b").locator(".inline-panel").count() == 0

    open_menu(page, "rk-c").locator(".menu-item", has_text="Give feedback on this rank").click()
    panel = row(page, "rk-c").locator(".inline-panel")
    panel.wait_for(timeout=30_000)
    assert "What is wrong with this rank?" in panel.inner_text()
    panel.locator("textarea").fill("Ranks above a better fit")
    panel.locator("button", has_text="Send feedback").click()
    page.wait_for_selector("[role=status]", timeout=30_000)
    assert "Feedback saved" in page.locator("[role=status]").inner_text()
    assert row(page, "rk-c").locator(".badge", has_text="feedback sent").count() == 1
    assert _sql("SELECT call_id, given_by, kind, note FROM call_feedback ORDER BY id") == [
        ("rk-c", "David Wood", "rank", "Ranks above a better fit")]

    log_in(page, "Shaun Jones")
    ranked(page, "/review?view=top10")
    assert row(page, "rk-c").locator(".badge", has_text="feedback sent").count() == 0   # each person's own
    open_menu(page, "rk-c").locator(".menu-item", has_text="Give feedback on this rank").click()
    row(page, "rk-c").locator(".inline-panel textarea").fill("Hardware heavy")
    row(page, "rk-c").locator(".inline-panel button", has_text="Send feedback").click()
    page.wait_for_selector("[role=status]", timeout=30_000)
    assert _sql("SELECT given_by FROM call_feedback ORDER BY id") == [("David Wood",), ("Shaun Jones",)]


def test_pursue_from_the_menu_moves_the_call_to_proposals(page: Any) -> None:
    ranked(page, "/review?view=top10")
    open_menu(page, "rk-d").locator(".menu-item", has_text="Pursue: move to Proposals").click()
    page.wait_for_selector("[role=status]", timeout=30_000)
    assert "Pursue: Call rk-d. It moved to Proposals, To draft." in page.locator("[role=status]").inner_text()
    assert "rk-d" not in ranked(page, "/review?view=top10")
    assert _sql("SELECT human_status FROM calls WHERE id = 'rk-d'") == [("pursue",)]
    assert _sql("SELECT decided_by, status FROM decisions WHERE call_id = 'rk-d'") == [("David Wood", "pursue")]


def test_decisions_are_words_and_types_wear_a_grey_outline(page: Any) -> None:
    from tests.dashboard_colors import BLUE, INK, INK_2, INK_4, LOOK

    page.goto(f"{WEB}/calls?state=all", wait_until="load", timeout=120_000)   # SV1 on All calls
    pursued = page.locator("tr[data-call-id='rk-pursued'] td.decide .state-word").first
    assert pursued.inner_text().strip().lower() == "pursue"
    look = pursued.evaluate(LOOK)
    assert look["color"] == INK and int(look["weight"]) >= 600, look
    dismissed = page.locator("tr[data-call-id='rk-decided'] td.decide .state-word").first
    assert dismissed.evaluate(LOOK)["color"] == INK_2
    umbrella = page.locator("tr[data-call-id='rk-umbrella'] .type", has_text="umbrella")
    assert umbrella.count() == 1
    look = umbrella.evaluate(LOOK)
    assert look["color"] == INK and look["border"] == INK_4 and int(look["weight"]) >= 600, look
    ranked(page, "/review?view=top10")
    kind = row(page, "rk-a").locator(".tag.type")
    assert kind.inner_text().strip() == "Solicitation" and kind.evaluate(LOOK)["border"] == INK_4
    for path in ("/review?view=top10", "/calls?state=all", "/review"):
        page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
        assert page.evaluate(BLUE) == [], path


def _status(path: str) -> tuple[int, str]:
    """The status and Location an address answers with, not following a redirect."""
    import http.client

    conn = http.client.HTTPConnection("localhost", WEB_PORT, timeout=60)
    conn.request("GET", path)
    response = conn.getresponse()
    return response.status, response.getheader("Location") or ""


def test_calls_has_four_cards_and_old_views_redirect_to_their_quick_filter(page: Any) -> None:
    page.goto(f"{WEB}/review", wait_until="load", timeout=120_000)   # CV1, SV3
    cards = page.locator("nav.view-cards .vt-card")
    assert [c.locator(".vt-card__label").inner_text().strip().lower() for c in cards.all()] == ["needs review", "unsure", "top 10", "all calls"]
    assert [c.locator(".vt-card__label svg").count() for c in cards.all()] == [0, 0, 0, 1]   # only All calls opens another page
    for old, new in (("/review?view=due-soon&portal=SAM.gov", "/review?portal=SAM.gov&quick=due-soon"),
                     ("/review?view=judges-disagree", "/review?quick=judges-disagree"), ("/calls?judges=agree", "/calls?quick=judges-agree")):
        status, location = _status(old)
        assert status == 308 and location.endswith(new), (old, status, location)


def test_quick_filters_toggle_combine_and_show_as_removable_chips(page: Any) -> None:
    page.goto(f"{WEB}/review", wait_until="load", timeout=120_000)   # SV4, CV2
    pills = page.locator(".quick-filters a.quick")
    assert [p.locator(".quick-name").inner_text().strip() for p in pills.all()] == ["Due soon", "New this week", "Judges agree", "Judges disagree"]
    soon = int(pills.nth(0).locator(".quick-count").inner_text())
    pills.nth(0).click()
    page.wait_for_url("**quick=due-soon**", timeout=30_000)
    assert page.locator(".quick-filters a.quick").nth(0).get_attribute("aria-pressed") == "true"
    assert len(page.locator("table.calls-table tbody tr[data-call-id]").all()) == soon
    chips = page.locator(".filter-chips .chip")
    assert [c.inner_text().replace("\u00d7", "").strip() for c in chips.all()] == ["Quick filter: Due soon"]
    page.locator(".quick-filters a.quick", has_text="New this week").click()
    page.wait_for_url("**quick=new**", timeout=30_000)
    assert "quick=due-soon" in page.url and page.locator(".filter-chips .chip").count() == 2   # combined
    page.locator(".quick-filters a.quick", has_text="Judges agree").click()
    page.wait_for_url("**judges-agree**", timeout=30_000)
    page.locator(".quick-filters a.quick", has_text="Judges disagree").click()
    page.wait_for_url("**judges-disagree**", timeout=30_000)
    assert "judges-agree" not in page.url   # never both
    page.locator(".filter-chips a[aria-label='Remove Due soon']").click()
    page.wait_for_url(lambda url: "due-soon" not in url, timeout=30_000)
    page.locator(".filter-chips a", has_text="Clear all").click()
    page.wait_for_url(f"{WEB}/review", timeout=30_000)
    assert page.locator(".filter-chips").count() == 0


def test_the_verdict_menu_sits_in_the_row_and_header_menus_hold_only_sort_and_search(page: Any) -> None:
    page.goto(f"{WEB}/review", wait_until="load", timeout=120_000)   # SV4: the Votes header's groups moved to the bar
    verdict = page.locator(".filter-bar details.menu", has_text="Verdict")
    verdict.locator("summary").click()
    verdict.locator(".menu-body a").nth(1).click()   # Yes alone (the first is Yes and maybe)
    page.wait_for_url("**verdict=yes**", timeout=30_000)
    assert page.locator(".filter-chips .chip", has_text="Verdict").count() == 1
    for path in ("/review", "/calls?state=all"):
        page.goto(f"{WEB}{path}", wait_until="load", timeout=120_000)
        titles = page.locator("thead .menu-body .menu-title").evaluate_all("els => els.map((e) => e.textContent.trim())")
        assert set(titles) <= {"Sort", "Search"}, (path, titles)


def test_all_calls_carries_the_verdict_decision_and_filter_result_menus(page: Any) -> None:
    page.goto(f"{WEB}/calls?state=all", wait_until="load", timeout=120_000)   # CV2
    menus = [m.locator("summary").inner_text().split(":")[0].strip() for m in page.locator(".filter-bar details.menu").all()]
    assert menus[:5] == ["Portals", "Tag", "Verdict", "Decision", "Filter result"], menus
    decision = page.locator(".filter-bar details.menu", has_text="Decision")
    decision.locator("summary").click()
    assert [t.strip() for t in decision.locator(".menu-body a").all_inner_texts()] == [
        "Any", "undecided", "Pursue", "Not relevant", "Unsure", "Submitted", "Dismissed"]
    decision.locator(".menu-body a", has_text="Dismissed").click()
    page.wait_for_url("**status=dismissed**", timeout=30_000)
    assert listed(page, page.url.replace(WEB, "")) == ["rk-decided"]
    verdict = page.locator(".filter-bar details.menu", has_text="Verdict")
    verdict.locator("summary").click()
    assert [t.strip() for t in verdict.locator(".menu-body a").all_inner_texts()] == ["Any", "yes", "maybe", "no", "not reviewed"]
    assert len(page.locator(".quick-filters a.quick").all()) == 4


def test_top_10_has_its_quick_filters_and_no_table_settings(page: Any) -> None:
    page.goto(f"{WEB}/review?view=top10", wait_until="load", timeout=120_000)   # CV2
    pills = page.locator(".quick-filters a.quick")
    assert [p.locator(".quick-name").inner_text().strip() for p in pills.all()] == ["Due soon", "New this week"]
    assert page.locator(".filter-bar select[name=top]").count() == 1 and page.locator(".filter-bar .bar-settings").count() == 0
    soon = int(pills.nth(0).locator(".quick-count").inner_text())
    pills.nth(0).click()
    page.wait_for_url("**quick=due-soon**", timeout=30_000)
    assert len(page.locator("table.ranking tbody tr[data-call-id]").all()) == min(soon, 10)


def test_top_10_keeps_a_call_until_its_closing_day_and_says_so(page: Any) -> None:
    from tests.dashboard_colors import INK_2, LOOK

    listed = ranked(page, "/review?view=top10")   # CV6, A1
    assert "rk-week" in listed and "rk-soon" not in listed
    lead = page.locator(".top-note").inner_text()
    assert "Ranked by fit across every open call nobody has decided, carried over and new." in lead
    assert "A call leaves the ranking on its closing day." in lead and "7 days" not in lead
    assert row(page, "rk-a").locator("td.rank").evaluate(LOOK)["color"] == INK_2
    assert row(page, "rk-week").locator(".tag", has_text="new this week").count() == 1   # first seen this week
    assert row(page, "rk-a").locator(".tag", has_text="new this week").count() == 0      # first seen last month


def test_days_left_read_orange_within_7_days_and_all_calls_says_passed(page: Any) -> None:
    from tests.dashboard_colors import CAUTION, INK_2, LOOK

    ranked(page, "/review?view=top10")   # CV3, SV1
    assert row(page, "rk-week").locator(".days-left").evaluate(LOOK)["color"] == CAUTION
    assert row(page, "rk-a").locator(".days-left").evaluate(LOOK)["color"] != CAUTION
    page.goto(f"{WEB}/calls?state=all", wait_until="load", timeout=120_000)   # CV7
    passed = page.locator("tr[data-call-id='rk-a'] td .state-word", has_text="passed")
    assert passed.count() == 1 and passed.evaluate(LOOK)["color"] == INK_2
    decided = page.locator("tr[data-call-id='rk-pursued'] td.decide")
    assert decided.locator(".state-word").first.inner_text().strip().lower() == "pursue"
    assert not decided.locator(".decide-button").inner_text().strip().startswith("Decide")   # Change, or Add yours (decideLabel)
