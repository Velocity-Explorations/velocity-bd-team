"""What every scanner keeps of a call's page (PRO-961). Pure: no network, no ledger."""
from __future__ import annotations

from portals.shared.text import TEXT_CHARS, documents, whole


def test_a_calls_text_is_kept_whole() -> None:
    long = "\n".join(f"Line {n} of the statement of work." for n in range(1_200))   # past every cut there was
    assert 40_000 < len(long) <= TEXT_CHARS and whole(long) == long and whole("") == ""


def test_a_text_past_the_safety_cap_ends_at_a_line_and_says_so() -> None:
    line = "x" * 99
    cut = whole("\n".join([line] * 1_000))
    *kept, last = cut.split("\n")
    assert set(kept) == {line} and len(cut) <= TEXT_CHARS + 100
    assert last == "[The page's text goes on past 50,000 characters.]"
    assert whole("y" * 60_000).startswith("y" * TEXT_CHARS + "\n[")   # no line to end at


def test_only_the_files_on_the_portals_own_site_are_listed() -> None:
    page = ('<a href="https://hub.example.org/up/Topics%20List.pdf">Topics</a> <a href="https://example.org/a.docx?v=1&amp;b=2">here</a>'
            '<a href="https://example.org.evil.net/b.pdf">no</a> <a href="https://other.net/c.pdf">no</a> <a href="http://example.org/d.pdf">no</a>'
            '<a href="https://example.org/apply/">no</a> <a href="https://hub.example.org/up/Topics%20List.pdf">again</a>')
    assert documents(page, "example.org") == [{"name": "Topics List.pdf", "url": "https://hub.example.org/up/Topics%20List.pdf"},
                                              {"name": "a.docx", "url": "https://example.org/a.docx?v=1&b=2"}]
