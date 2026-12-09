"""Automation's views and the past weekly briefs (PRO-573): three cards since sitewide v2 (AV1, PRO-950), Requests, Health and
Fit settings, Automation opening on Requests; the run history's sortable Started column and Portals filter on Health; and
the briefs page's way back to Home and its boards' links.

These only read, never write to the ledger. Name a serving dashboard in DASHBOARD_TEST_URL; without it
they are skipped.
"""
from __future__ import annotations

import os
import re
from typing import Any

import pytest

URL = os.environ.get("DASHBOARD_TEST_URL", "").rstrip("/")
pytestmark = pytest.mark.skipif(not URL, reason="set DASHBOARD_TEST_URL to a running dashboard")


@pytest.fixture()
def page() -> Any:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page(viewport={"width": 1440, "height": 900})
        browser.close()


def open_page(page: Any, path: str) -> None:
    page.goto(URL + path, wait_until="load", timeout=120_000)
    page.wait_for_function("!document.querySelector('.loading-page')", timeout=60_000)   # the page has streamed in
    page.wait_for_timeout(300)


def test_automation_has_three_cards_in_order(page: Any) -> None:
    open_page(page, "/requests")
    labels = [t.strip().lower() for t in page.locator(".view-cards .vt-card__label").all_inner_texts()]
    assert labels == ["requests", "health", "fit settings"]   # sitewide v2, AV1
    switch = page.locator("nav.segmented[aria-label='Requests']")
    assert [t.strip() for t in switch.locator(".seg-name").all_inner_texts()] == ["Waiting", "Decided"]


def test_the_automation_section_opens_on_requests(page: Any) -> None:
    """Sitewide v2, AV1: Requests is what shows when Automation opens."""
    open_page(page, "/")
    assert page.locator(".topbar nav a", has_text="Automation").get_attribute("href") == "/requests"


def test_fit_ratings_lists_each_section_with_its_evidence_and_one_rating_pressed(page: Any) -> None:
    open_page(page, "/fit")
    if page.locator(".fit-section").count() == 0:
        pytest.skip("this database has no fit ratings yet")
    tabs = page.locator(".fit-tabs [role=tab]")   # David, 9 Nov: one section at a time, as tabs
    assert [t.get_attribute("data-label") for t in tabs.all()] == ["Capability area", "Customer", "Type", "Access", "Keywords", "NAICS"]   # not "Work"
    assert page.locator("p.fit-scale b").count() == 5   # the scale as one line (AV4)
    row = page.locator(".fit-section#work tbody tr").filter(has_text="Software").first
    slider = row.locator("input[type=range].fit-slider")   # David, 9 Nov: a slider in place of five buttons
    assert slider.count() == 1 and (slider.get_attribute("min"), slider.get_attribute("max")) == ("0", "4")
    assert [t.strip() for t in row.locator(".fit-stops li").all_inner_texts()] == ["Never", "Poor", "Neutral", "Good", "Core"]
    assert slider.get_attribute("aria-valuetext") in ("Never", "Poor", "Neutral", "Good", "Core")
    assert row.locator("input[type=hidden][name=rating]").input_value() in ("never", "poor", "neutral", "good", "core")
    assert row.locator(".fit-mix").count() == 2
    # David, 9 Nov: one Calls column, with how many have this as their primary focus under the count on capability area rows
    heads = [t.strip() for t in page.locator(".fit-section#work thead th").all_inner_texts()]
    assert heads[:3] == ["Capability area", "Rating and note", "Calls"] and "Primary focus of call" not in heads   # David, 9 Nov
    assert re.fullmatch(r"\d+ as primary focus", row.locator("td .fit-focus .meta").inner_text().strip())
    assert page.locator(".fit-section#customer .fit-focus").count() == 0
    # and every column header explains itself on hover or keyboard focus
    for section in ("work", "keyword"):
        for th in page.locator(f".fit-section#{section} thead th").all():
            help_ = th.locator(".th-help")
            assert help_.count() == 1 and (help_.get_attribute("title") or "").strip(), th.inner_text()
            assert help_.get_attribute("tabindex") == "0"
    row.locator(".fit-examples summary").click()
    assert row.locator(".fit-examples li").count() >= 1


def test_fit_ratings_explains_how_the_score_is_worked_out(page: Any) -> None:
    """David, 18 Nov 2026: anyone can pull up the score's rules: the weights, the cutoffs, what rules a call out, the caps."""
    open_page(page, "/fit")
    if page.locator(".fit-section").count() == 0:
        pytest.skip("this database has no fit ratings yet")
    tip = page.locator("h1.fit-head button.info-tip").get_attribute("title") or ""   # the rules behind the heading's tip (AV4)
    for weight in ("Primary focus, 45%", "Customer, 15%", "Type, 15%", "NAICS, 10%", "Keywords, 10%", "Access, 5%"):
        assert weight in tip, weight
    text = " ".join(tip.split())
    for words in ("70 and up", "50 to 69", "below 50", "scores 50", "Direct to Phase II", "both judges say no"):
        assert words in text, words


def test_fit_ratings_shows_one_section_at_a_time_as_tabs(page: Any) -> None:
    """David, 9 Nov: the section links became tabs, keeping their not-rated counts; the heading above each table went,
    its rule is one line under the tabs, and the scores' status joined the lead paragraph."""
    open_page(page, "/fit")
    if page.locator(".fit-section").count() == 0:
        pytest.skip("this database has no fit ratings yet")
    assert page.locator(".fit-nav").count() == 0 and page.locator(".fit-section .section-head").count() == 0
    # David, 9 Nov: every row's name, on every tab, is a size up from the rest of the row
    sizes = page.locator(".fit-section .fit-name").evaluate_all("els => [...new Set(els.map((e) => getComputedStyle(e).fontSize))]")
    assert sizes == ["16px"], sizes
    assert page.locator("p.fit-status").count() == 0
    assert "within about a minute" in page.locator(".lead-line").inner_text()
    tabs = page.locator(".fit-tabs [role=tab]")
    assert tabs.count() == 6 and tabs.nth(0).get_attribute("aria-selected") == "true"
    assert page.locator(".fit-section#work").is_visible() and not page.locator(".fit-section#keyword").is_visible()
    for tab in tabs.all():   # each tab counts its rows, and says how many are not rated when any are
        assert re.search(r"\d+", tab.locator(".top-tab-count").inner_text())
        badge = tab.locator(".ws-tag")
        assert badge.count() == 0 or re.fullmatch(r"\d+ not rated", (badge.text_content() or "").strip())
    keywords = page.locator(".fit-tabs [role=tab][data-label=Keywords]")
    keywords.click()
    assert keywords.get_attribute("aria-selected") == "true"
    assert page.locator(".fit-section#keyword").is_visible() and not page.locator(".fit-section#work").is_visible()
    assert "section=keyword" in page.url
    assert "does not rule a call out" in page.locator("#section-panel-keyword .top-note").inner_text()   # the section's rule
    open_page(page, "/fit?section=naics")   # a link or a reload opens the same tab
    assert page.locator(".fit-tabs [role=tab][data-label=NAICS]").get_attribute("aria-selected") == "true"
    assert page.locator(".fit-section#naics").is_visible()


def test_a_fit_note_shows_whole_and_saving_it_keeps_the_rating(page: Any) -> None:
    open_page(page, "/fit")
    if page.locator(".fit-section").count() == 0:
        pytest.skip("this database has no fit ratings yet")
    for form in page.locator(".fit-form").all()[:12]:
        note = form.locator("textarea")
        assert note.evaluate("n => n.scrollHeight <= n.clientHeight + 2")   # nothing is cut off
        assert note.get_attribute("rows") == "3"   # David, 9 Nov: three lines to start, growing with a longer note
        assert note.evaluate("n => n.clientHeight >= 3 * parseFloat(getComputedStyle(n).lineHeight)")
        rating = form.locator("input[type=hidden][name=rating]").input_value()
        slider = form.locator("input[type=range].fit-slider")
        if rating:   # Save note sends the rating the slider holds; Clear is offered only on a rated row
            assert slider.get_attribute("aria-valuetext") == rating.capitalize()
            assert form.locator("button.fit-clear").count() == 1
        else:
            assert slider.get_attribute("aria-valuetext") == "not rated" and form.locator("button.fit-clear").count() == 0
        assert form.locator("button", has_text="Save note").count() == 0   # David, 9 Nov: a note saves as it is typed
        assert note.is_disabled() == (not rating)   # a note needs a rating


def test_a_ratings_changed_by_shows_the_person(page: Any) -> None:
    """David, 9 Nov 2026: the person who last changed a rating shows with their picture, or their initials."""
    open_page(page, "/fit")
    changed = page.locator(".fit-form .meta", has_text="Changed by")
    if changed.count() == 0:
        pytest.skip("nobody has changed a rating here yet")
    for line in changed.all()[:12]:
        assert line.locator(".person .avatar").count() == 1, line.inner_text()


def test_fit_ratings_does_not_scroll_sideways_at_a_laptop_width(page: Any) -> None:
    page.set_viewport_size({"width": 1280, "height": 800})
    open_page(page, "/fit")
    assert page.evaluate("document.scrollingElement.scrollWidth - window.innerWidth") <= 0


def test_the_run_history_sorts_by_started_newest_first_and_flips(page: Any) -> None:
    open_page(page, "/health?runs=all")
    history = page.locator("details#runs")
    if history.locator("table").count() == 0:
        pytest.skip("no runs recorded")
    started = history.locator("thead th", has_text="Started")
    assert started.get_attribute("aria-sort") == "descending"
    started.locator("a.th-sort").click()
    page.wait_for_url("**/health?runs=all&dir=asc#runs", timeout=30_000)
    assert page.locator("details#runs thead th", has_text="Started").get_attribute("aria-sort") == "ascending"


def test_the_run_history_has_a_portals_filter(page: Any) -> None:
    open_page(page, "/health?runs=problems")
    menu = page.locator("details#runs details.menu", has_text="Portals")
    assert menu.count() == 1
    menu.locator("summary").click()
    assert menu.locator("input[type=checkbox][name=portal]").count() > 0


def test_the_briefs_page_leads_back_home_and_its_boards_link_their_calls(page: Any) -> None:
    open_page(page, "/brief")
    assert page.locator("nav.breadcrumb a[href='/']").count() == 1
    for href in page.locator(".board-card a.content-card__label").evaluate_all("els => els.map(e => e.getAttribute('href'))"):
        assert href.startswith("/calls?portal="), href
