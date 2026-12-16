"""Drafts held to the call's page limit (PRO-565): the outline's page counts become a word budget at Velocity's own rate,
the First draft, the Compliance check and the reviewers write to it, and Final checks cuts a draft that runs over in a
pass of its own and reports the fit. Placeholders are left out of every count, since filling one replaces its words."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from drafting import steps, write
from drafting.prompts import Prompt
from tests.test_drafting_write import EARLIER, Model, _context

OUTLINE = {"pages": 13, "page_limit": "13 designated pages plus a glossary",
           "sections": [{"title": "1. Small Business Concern", "pages": 1, "share": "1 page"},
                        {"title": "2. Technical Merit", "share": "3 pages, about 1,350 words"},
                        {"title": "10. Glossary", "share": "Beyond p. 13"}]}


def outline_step(pursuit_id: int, content: dict[str, Any]) -> None:
    """An approved Outline, made directly in the ledger, whose content holds the page counts."""
    from ledger.db import now_iso, q, tx

    now = now_iso()
    with tx() as conn:
        q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, content, queued_at, updated_at) "
                "VALUES (?, 'outline', 1, 'approved', 'David Wood', ?, ?, ?)", (pursuit_id, json.dumps(content), now, now))


def test_the_outlines_page_counts_become_a_word_budget_at_velocitys_rate(ledger_db: str, tmp_path: Path) -> None:
    """Velocity's submitted technical volumes run about 380 words a page, and the winner the 29 Oct trial was set
    against ran 315; the outline had guessed 450."""
    ctx = _context(tmp_path, Model(), "draft", EARLIER)
    assert write.page_budget(ctx) is None                      # no outline yet: no budget
    outline_step(ctx.pursuit["id"], OUTLINE)
    budget = write.page_budget(ctx)
    assert write.WORDS_PER_PAGE == 350 and (budget.pages, budget.words) == (13, 4_550)
    assert budget.sections == (("1. Small Business Concern", 1.0), ("2. Technical Merit", 3.0))   # the glossary has none


def test_a_page_limit_given_only_in_words_is_read_from_the_text(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(), "draft", EARLIER)
    outline_step(ctx.pursuit["id"], {"page_limit": "a white paper of no more than 5 pages", "sections": []})
    assert write.page_budget(ctx).pages == 5


def test_the_outline_counts_pages_at_velocitys_rate(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    write.outline(_context(tmp_path, model, "outline", EARLIER))
    assert "about 350 words a page" in model.prompt("building outline").user
    assert '"pages"' in write.OUTLINE_SPEC


def test_the_first_draft_and_the_compliance_check_write_to_the_budget(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Outline"})
    outline_step(ctx.pursuit["id"], OUTLINE)
    write.draft(ctx)
    write.compliance(ctx)
    for label in ("drafting response", "compliance check"):
        user = model.prompt(label).user
        assert "PAGE BUDGET: the call allows 13 pages" in user and "about 4,550 words" in user, label
        assert "- 2. Technical Merit: 3 pages, about 1,050 words" in user, label
    assert "The sections under the limit now run" in model.prompt("compliance check").user   # the check sees the draft's length too


def test_reviewers_see_the_drafts_length_and_what_earlier_changes_add(ledger_db: str, tmp_path: Path) -> None:
    """In the 1 Nov rerun the reviewers' 56 changes took the draft from 5,067 words to 6,357, and on 2 Nov each
    reviewer saw the same "under" while their 53 changes added 860."""
    model = Model()
    long = "# Draft\n\nClaim 1. Claim 2. Claim 3. " + "word " * 5_000
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v2.md": long})
    outline_step(ctx.pursuit["id"], OUTLINE)
    write.reviews(ctx)
    words = steps.text_words(long)   # each stand-in reviewer adds two words: "Claim n." becomes "Claim n, with evidence."
    assert f"The sections under the limit now run {words:,} words, not counting placeholders, {words - 4_550:,} over: cut before you add" in model.prompt(
        "review 1 of 3: External evaluator").user
    assert (f"The sections under the limit now run {words:,} words, not counting placeholders, and the changes proposed so far would make it "
            f"{words + 2:,}, {words + 2 - 4_550:,} over: cut before you add") in model.prompt(
        "review 2 of 3: Second independent evaluator").user
    assert f"would make it {words + 4:,}" in model.prompt("review 3 of 3: Velocity leadership").user


LONG = "# Edge AI white paper v3\n\nThe opening.\n\n## 1. Approach\n\n" + "\n\n".join(["The approach is sound. " * 10] * 130)
SHORT = "# Edge AI white paper v3\n\nThe opening.\n\n## 1. Approach\n\n" + "\n\n".join(["The approach is sound. " * 10] * 100)


class Tightening(Model):
    """A Final checks model whose tightening pass gives back what the test sets, and whose formatting pass keeps it."""

    def __init__(self, cut: str) -> None:
        super().__init__()
        self.cut = cut

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        if label == "tightening to the page budget":
            self.asked.append((label, prompt, max_tokens))
            return self.cut
        reply = super().__call__(prompt, label, max_tokens)
        return prompt.user.split("DOCUMENT TO FORMAT:\n", 1)[-1] if label == "formatting document" else reply


def test_final_checks_cut_an_overlong_draft_to_the_budget_before_formatting(ledger_db: str, tmp_path: Path) -> None:
    """The formatting pass may not change wording, so on 2 Nov it left a draft 770 words over; a pass of its own cuts."""
    model = Tightening(SHORT)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": LONG})
    outline_step(ctx.pursuit["id"], OUTLINE)
    result = write.final(ctx)
    cut = model.prompt("tightening to the page budget")   # aimed a twentieth under: a pass cuts about half of what it is asked
    assert "Cut, never add" in cut.system and f"Cut it to about {round(4_550 * 0.95):,} words" in cut.user
    assert cut.user.endswith(LONG) and model.labels().count("tightening to the page budget") == 1
    assert "Tighten" not in model.prompt("formatting document").user          # the formatter only formats
    fit = next(c for c in result.content["checks"] if c["check"] == "Page fit")
    assert (fit["ok"], fit["result"]) == (True, "fits")
    assert f"- Tightened from {steps.text_words(LONG):,} to " in result.summary and "for the 13-page limit" in result.summary


def test_a_second_pass_follows_when_the_first_cut_falls_short(ledger_db: str, tmp_path: Path) -> None:
    """On 2 Nov a pass asked to cut 5,243 words to 4,550 stopped at 4,912."""
    halfway = "# Edge AI white paper v3\n\nThe opening.\n\n## 1. Approach\n\n" + "\n\n".join(["The approach is sound. " * 10] * 122)

    class TwoPasses(Tightening):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            if label == "tightening to the page budget":
                self.cut = SHORT if self.labels().count(label) else halfway
            return super().__call__(prompt, label, max_tokens)

    model = TwoPasses(halfway)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": LONG})
    outline_step(ctx.pursuit["id"], OUTLINE)
    result = write.final(ctx)
    passes = [p for label, p, _ in model.asked if label == "tightening to the page budget"]
    assert len(passes) == 2 and passes[1].user.endswith(halfway.strip())   # the second pass cuts the first one's result
    assert f"- Tightened from {steps.text_words(LONG):,} to {steps.text_words(SHORT):,} words in two passes for the 13-page limit" \
        in result.summary


@pytest.mark.parametrize("draft, cut, why", [
    (LONG, SHORT.replace("## 1. Approach\n\n", ""), "it dropped a heading"),
    (LONG + "\n\n[NEEDS INPUT: rates]", SHORT, "it dropped 1 NEEDS INPUT placeholder"),
    (LONG, LONG + " More.", "it cut nothing"),
], ids=["heading", "placeholder", "nothing cut"])
def test_a_cut_that_drops_a_placeholder_or_a_heading_or_cuts_nothing_is_thrown_away(
        ledger_db: str, tmp_path: Path, draft: str, cut: str, why: str) -> None:
    ctx = _context(tmp_path, Tightening(cut), "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": draft})
    outline_step(ctx.pursuit["id"], OUTLINE)
    result = write.final(ctx)
    assert f"- Tightening kept Draft v3: {why}" in result.summary
    assert next(c for c in result.content["checks"] if c["check"] == "Page fit")["ok"] is False


VOLUMES = {"pages": 3, "sections": [
    {"title": "Part 1.1 Feasibility & Test Data", "pages": 1}, {"title": "Part 2.1 Objectives", "share": "under the limit"},
    {"title": "Marketplace abstract and video pitch", "share": "outside the page limit"},
    {"title": "Vol 3 Cost Volume", "share": "outside the page limit"}]}
INSIDE, OUTSIDE = "counted " * 100, "apart " * 300


def _as_formatted(*extra: str) -> str:
    """A final version as the formatting pass leaves it: every heading numbered, the parts grouped."""
    return "\n\n".join(["# The topic", "## 1. Part 1: Feasibility", "### 1.1 Feasibility & Test Data", INSIDE, "## 2. Part 2: Approach", "### 2.1 Objectives",
                        INSIDE, "## 3. Marketplace abstract and video pitch", OUTSIDE, *extra, "## 5. Vol 3 Cost Volume", OUTSIDE])


def test_the_limit_knows_its_sections_under_the_numbers_the_formatting_pass_gives_them(ledger_db: str, tmp_path: Path) -> None:
    """PRO-972: on 10 Dec 2026 a final version read 2,121 words against 1,050, since "5. Vol 3 Cost Volume" was not known for the
    section the outline had put outside the limit."""
    ctx = _context(tmp_path, Model(), "final")
    outline_step(ctx.pursuit["id"], VOLUMES)
    budget = write.page_budget(ctx)
    assert budget.count(_as_formatted()) == 200 + steps.text_words("The topic 1. Part 1: Feasibility 1.1 Feasibility & Test Data 2. Part 2: Approach 2.1 Objectives")
    fit = write.page_fit(budget, _as_formatted())
    assert fit["ok"] is True and "2 sections are outside the limit" in fit["detail"]


def test_a_volume_the_outline_never_listed_takes_no_room_in_the_one_the_limit_covers(ledger_db: str, tmp_path: Path) -> None:
    """A round of fixes added the cover sheet's abstract, 219 words that then counted against another volume's three pages."""
    ctx = _context(tmp_path, Model(), "final")
    outline_step(ctx.pursuit["id"], VOLUMES)
    budget = write.page_budget(ctx)
    added = ["## 4. Vol 1 Cover Sheet: Technical Abstract", OUTSIDE]
    assert budget.count(_as_formatted(*added)) == budget.count(_as_formatted())
    assert "apart" not in write._set_aside(budget, _as_formatted(*added))[0]          # and a trim leaves it whole
    whole = "\n\n".join(["# The topic", "## Vol 2 Technical Volume", "### 1.1 Feasibility & Test Data", INSIDE, "## Vol 3 Cost Volume", OUTSIDE])
    assert budget.count(whole) >= 100                                                  # a volume that holds the limited sections counts
    assert budget.covers("Appendix A")                                                 # what names no volume counts, as before
    plain = write.Budget(3, (("Technical Approach", 3.0),), ("Resumes",), ("Technical Approach",))
    assert plain.covers("Vol 1 Cover Sheet") and not plain.covers("7. Resumes")        # no volume is outside by name: nothing to go by
    named = write.Budget(3, (("Volume 2: Technical", 3.0),), ("Volume 3: Cost",), ("Volume 2: Technical",))
    assert named.covers("2. Vol 2: Technical approach") and not named.covers("1. Volume 1: Cover sheet") and not named.covers("Vol 3: Cost")


def test_every_kind_of_placeholder_is_left_out_of_the_count() -> None:
    assert steps.text_words("Due [NEEDS FACT: the CAGE code] on [CONFIRM the date with the TPOC] by [F-03: CAGE] noon.") == 4


def test_placeholders_do_not_count_against_the_budget(ledger_db: str, tmp_path: Path) -> None:
    """On 2 Nov a final version ran 5,320 words, 1,110 of them inside 92 placeholders: its own text fit 13 pages."""
    gap = " [NEEDS INPUT: the stakeholder unit, its end user and its TPOC, confirmed with the program office]"
    draft = SHORT + gap * 60   # 4,011 words of text and 960 inside placeholders
    assert len(draft.split()) > 4_550 * 1.05 and steps.text_words(draft) == steps.text_words(SHORT)
    model = Tightening(SHORT)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": draft})
    outline_step(ctx.pursuit["id"], OUTLINE)
    result = write.final(ctx)
    assert "tightening to the page budget" not in model.labels()
    document = result.content["document"]
    room, open_items = 4_550 - steps.text_words(document), sum(steps.placeholder_counts(document).values())
    fit = next(c for c in result.content["checks"] if c["check"] == "Page fit")
    assert (fit["ok"], fit["result"], open_items >= 60) == (True, "fits", True)
    assert f"with about {room:,} words of room for the {open_items} placeholders still to fill" in fit["detail"]


@pytest.mark.parametrize("final, outline, found", [
    (LONG, OUTLINE, (False, "over", f"cut about {steps.text_words(LONG) - 4_550:,} words")),
    (SHORT, OUTLINE, (True, "fits", f"with about {4_550 - steps.text_words(SHORT):,} words of room")),
    (LONG, None, (None, "not run", "the outline found no page limit to check against")),
], ids=["over", "fits", "no limit"])
def test_the_submit_gate_checks_the_filled_final_version_against_the_budget(
        ledger_db: str, tmp_path: Path, final: str, outline: dict[str, Any] | None, found: tuple[bool | None, str, str]) -> None:
    """Filling placeholders adds words: on 2 Nov the final version had about 340 words of room for its 92. The owner
    fills them in the pursuit's folder, so the gate measures the version they left."""
    ctx = _context(tmp_path, Model(), "submit", {**EARLIER, "draft_final.md": final})
    if outline:
        outline_step(ctx.pursuit["id"], outline)
    result = write.submit(ctx)
    checks = result.content["checks"]
    assert [c["check"] for c in checks] == ["Checklist", "Placeholders", "Page fit", "AI slop check", "Dashes",
                                            "Internal submit-by date"]
    ok, word, detail = found
    assert (checks[2]["ok"], checks[2]["result"]) == (ok, word) and detail in checks[2]["detail"]
    assert ("- Page fit: " in result.summary) is (ok is False)   # the card lists what fails


def test_a_draft_within_the_budget_is_not_cut_and_fits(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": "# Edge AI white paper v3"})
    outline_step(ctx.pursuit["id"], OUTLINE)
    result = write.final(ctx)
    assert "tightening to the page budget" not in model.labels()
    fit = next(c for c in result.content["checks"] if c["check"] == "Page fit")
    assert (fit["ok"], fit["result"]) == (True, "fits") and "for a limit of 13 pages" in fit["detail"]


PARTS = {"pages": 3, "part_limits": [{"part": "Part 1", "pages": 1}, {"part": "Part 2", "pages": 2}],
         "sections": [{"title": "Part 1.1 Empirical Feasibility & Test Data", "pages": 0.5},
                      {"title": "Part 1.2 Audit Readiness", "pages": 0.5}, {"title": "Part 2.1 Objectives", "pages": 2},
                      {"title": "Marketplace abstract and video pitch", "share": "outside the page limit"}]}
GAP = "[NEEDS INPUT: the audit date]"
PART_2 = "\n\n".join(["## 2. Part 2: Approach", "### 2.1 Objectives", "counted " * 300, "#### 2.1.1 Dual use", "counted " * 100,
                      "### 2.2 Personnel", "counted " * 50])


def _part_1(words: int) -> str:
    """Part 1 as the formatting pass leaves it: a numbered heading over its sections, with two placeholders to fill."""
    return "\n\n".join(["## 1. Part 1: Feasibility", "### 1.1 Empirical Feasibility & Test Data", "counted " * words,
                        "### 1.2 Audit Readiness", f"The audit {GAP} and {GAP}."])


def _parted(part_1: str) -> str:
    return "\n\n".join(["# The topic", part_1, PART_2, "## 3. Marketplace abstract and video pitch", OUTSIDE])


def test_each_part_the_call_limits_is_held_to_its_own_pages(ledger_db: str, tmp_path: Path) -> None:
    """PRO-990: on 16 Dec 2026 Page fit held a volume to its 3 pages as a whole, though the call gives Part 1
    one page and Part 2 two."""
    ctx = _context(tmp_path, Model(), "final")
    outline_step(ctx.pursuit["id"], PARTS)
    budget = write.page_budget(ctx)
    assert budget.parts == (("Part 1", 1.0), ("Part 2", 2.0))
    long, short, two = _part_1(450), _part_1(150), steps.text_words(PART_2)
    over, one = steps.text_words(long), steps.text_words(short)
    assert budget.count(_parted(long)) <= budget.words                       # the volume fits as a whole
    fit = write.page_fit(budget, _parted(long))
    assert (fit["ok"], fit["result"]) == (False, "over")
    assert fit["detail"].startswith(f"Part 1: {over:,} words for 1 page (about 350): cut about {over - 350:,}; about ")
    fit = write.page_fit(budget, _parted(short))
    assert (fit["ok"], fit["result"]) == (True, "fits")
    assert f"; Part 1: {one:,} of about 350 words, about {350 - one:,} words of room for its 2 placeholders; " in fit["detail"]
    assert fit["detail"].endswith(f"; Part 2: {two:,} of about 700 words; 1 section is outside the limit")
    assert ("Parts with a page limit of their own, inside the total: keep each within its own.\n"
            "- Part 1: 1 page, about 350 words\n- Part 2: 2 pages, about 700 words") in budget.lines()


def test_an_outline_that_gives_no_part_limits_has_them_read_from_its_text(ledger_db: str, tmp_path: Path) -> None:
    """An outline of 9 Dec 2026 states its part limits only in its text, as the call does."""
    ctx = _context(tmp_path, Model(), "final")
    document = ("- Vol 2: 3 pages maximum (Part 1: 1 page; Part 2 (2 pages)).\n### Part 1: Phase I Feasibility Documentation (1 page)\n"
                "- Part 3: 10 pages, the commercialization plan")
    outline_step(ctx.pursuit["id"], {**{k: v for k, v in PARTS.items() if k != "part_limits"}, "document": document})
    assert write.page_budget(ctx).parts == (("Part 1", 1.0), ("Part 2", 2.0))   # no outline section is in Part 3


def test_a_heading_belongs_to_the_part_it_names_or_whose_section_it_is() -> None:
    budget = write.Budget(3, (), (), ("Part 1.1 Empirical Feasibility & Test Data", "Part 2.1 Objectives"),
                          (("Part 1", 1.0), ("Part 2", 2.0)))
    assert budget.part_of("1. Part 1: Feasibility") == budget.part_of("Part 1.2 Audit Readiness") == "Part 1"
    assert budget.part_of("1.1 Empirical Feasibility & Test Data") == "Part 1"     # a flat heading, by its outline section
    assert budget.part_of("2.1 **Objectives**") == "Part 2"
    assert budget.part_of("10. Part 10: Annex") is budget.part_of("Part 12") is budget.part_of("3. Glossary") is None


def test_a_part_runs_to_the_next_heading_beside_or_above_it_that_is_in_no_part(ledger_db: str, tmp_path: Path) -> None:
    ctx = _context(tmp_path, Model(), "final")
    outline_step(ctx.pursuit["id"], PARTS)
    budget = write.page_budget(ctx)
    short = _part_1(150)
    assert budget.part_counts(_parted(short)) == {"Part 1": (steps.text_words(short), 2), "Part 2": (steps.text_words(PART_2), 0)}
    one = "\n\n".join(["## 1.1 Empirical Feasibility & Test Data", "counted " * 150, "## 1.2 Audit Readiness", GAP])
    two = "\n\n".join(["## Part 2.1 Objectives", "counted " * 300, "### Dual use", "counted " * 100])
    flat = "\n\n".join(["# The topic", one, two, "## 3. Glossary", "unclaimed " * 80, "## 4. Marketplace abstract and video pitch", OUTSIDE])
    assert budget.part_counts(flat) == {"Part 1": (steps.text_words(one), 1), "Part 2": (steps.text_words(two), 0)}


def test_the_outline_names_each_part_the_call_limits_on_its_own(ledger_db: str, tmp_path: Path) -> None:
    class Parted(Model):
        def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
            reply = super().__call__(prompt, label, max_tokens)
            given = ('"part_limits": [{"part": "Part 1: Feasibility", "pages": 1}, {"part": "Part 2", "pages": "2 pages"}, '
                     '{"part": "", "pages": 3}], ')
            return reply.replace('"page_limit"', given + '"page_limit"', 1) if label == "building outline" else reply

    result = write.outline(_context(tmp_path, Parted(), "outline", EARLIER))
    assert result.content["part_limits"] == [{"part": "Part 1", "pages": 1.0}, {"part": "Part 2", "pages": 2.0}]
    assert '"part_limits"' in write.OUTLINE_SPEC and "such as Part 1.2" in write.OUTLINE_SPEC


def test_the_submit_gate_names_the_part_that_runs_over(ledger_db: str, tmp_path: Path) -> None:
    long = _part_1(450)
    ctx = _context(tmp_path, Model(), "submit", {**EARLIER, "draft_final.md": _parted(long)})
    outline_step(ctx.pursuit["id"], PARTS)
    over = steps.text_words(long)
    assert f"- Page fit: Part 1: {over:,} words for 1 page (about 350): cut about {over - 350:,}; " in write.submit(ctx).summary


class PartCut(Model):
    """A Final checks model whose tightening pass shortens Part 1's long section in the draft it is given, the set-aside
    markers and all, to the words the test gives pass by pass, and whose formatting pass keeps the text."""

    def __init__(self, *keep: int) -> None:
        super().__init__()
        self.keep = list(keep)

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        if label == "tightening to the page budget":
            self.asked.append((label, prompt, max_tokens))
            draft = prompt.user.split("THE DRAFT\n", 1)[1]
            return re.sub(r"(?:counted ){301,}", "counted " * self.keep.pop(0), draft, count=1)   # Part 2's runs are shorter
        reply = super().__call__(prompt, label, max_tokens)
        return prompt.user.split("DOCUMENT TO FORMAT:\n", 1)[-1] if label == "formatting document" else reply


def _tightening(model: Model) -> list[Prompt]:
    return [p for label, p, _ in model.asked if label == "tightening to the page budget"]


OPENING = "The opening paragraph names the customer's problem, what the company offers and one proof point from its work."
PITCH = "The pitch opens here. It names the problem. It names the offer."


def _opened(part_1: str) -> str:
    """A draft whose opening paragraph and abstract's first three sentences Final checks holds for a person to write,
    leaving Part 1 and the rest of the abstract as they are."""
    return _parted(part_1).replace("# The topic", f"# The topic\n\n{OPENING}", 1).replace(OUTSIDE, f"{PITCH} {OUTSIDE}", 1)


def test_final_checks_cut_a_part_over_its_own_limit_though_the_volume_fits(ledger_db: str, tmp_path: Path) -> None:
    """PRO-992: on 16 Dec 2026 a draft's Part 1 ran about 50 words over its one page while the volume fit as a whole, and
    only Page fit said so."""
    long, short = _part_1(450), _part_1(300)
    model = PartCut(300)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": _opened(long)})
    outline_step(ctx.pursuit["id"], PARTS)
    result = write.final(ctx)
    [cut] = _tightening(model)
    over = steps.text_words(long)
    assert f"Cut Part 1 from {over:,} to about {round(350 * 0.95):,} words: it runs over its own 1-page limit." in cut.user
    assert "Leave the other parts as they are." in cut.user and "Cut it to about" not in cut.user   # the volume fits
    assert f"- Tightened Part 1 from {over:,} to {steps.text_words(short):,} words for its 1-page limit" in result.summary
    fit = next(c for c in result.content["checks"] if c["check"] == "Page fit")
    assert (fit["ok"], fit["result"]) == (True, "fits") and f"Part 1: {steps.text_words(short):,} of about 350 words" in fit["detail"]
    assert "apart" not in cut.user and OUTSIDE.strip() in result.content["document"]   # set aside while it cut, then whole


def test_a_volume_and_a_part_both_over_are_cut_until_each_fits(ledger_db: str, tmp_path: Path) -> None:
    long, halfway, short = _part_1(700), _part_1(500), _part_1(300)
    model = PartCut(500, 300)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": _opened(long)})
    outline_step(ctx.pursuit["id"], PARTS)
    budget = write.page_budget(ctx)
    whole, now = budget.count(_opened(long)), budget.count(_opened(short))
    assert whole > budget.words * 1.05 > budget.count(_opened(halfway))
    result = write.final(ctx)
    first, second = _tightening(model)
    assert f"Cut it to about {round(1_050 * 0.95):,} words." in first.user
    assert f"Cut Part 1 from {steps.text_words(long):,} to about 332 words" in first.user and "Leave the other parts" not in first.user
    assert "Cut it to about" not in second.user                                  # the first pass made the volume fit
    assert f"Cut Part 1 from {steps.text_words(halfway):,} to about 332 words" in second.user and "Leave the other parts" in second.user
    assert (f"- Tightened from {whole:,} to {now:,} words in two passes for the 3-page limit; Part 1 from "
            f"{steps.text_words(long):,} to {steps.text_words(short):,} words for its 1-page limit") in result.summary
    assert next(c for c in result.content["checks"] if c["check"] == "Page fit")["ok"] is True


def test_a_draft_whose_parts_each_fit_is_not_cut(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx = _context(tmp_path, model, "final", {**EARLIER, "outline.md": "# Outline", "draft_v3.md": _parted(_part_1(150))})
    outline_step(ctx.pursuit["id"], PARTS)
    write.final(ctx)
    assert "tightening to the page budget" not in model.labels()
