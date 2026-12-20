"""A page limit that covers part of a draft (PRO-972, 10 Dec 2026): a three-page technical volume whose draft also holds the
abstract, the cost volume and the resumes. The budget had one number for the whole document, so the Compliance check dropped
the sections outside the limit to fit it, and Final checks would have cut the resumes."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from drafting import steps, write
from drafting.prompts import Prompt
from tests.test_drafting_pages import outline_step
from tests.test_drafting_write import EARLIER, Model, _context

OUTLINE = {"pages": 3, "page_limit": "3 pages for the technical volume",
           "sections": [{"title": "Part 1 Feasibility", "share": "1 page, about 350 words", "writer": "technical"},
                        {"title": "Part 2 Objectives", "share": "2 pages, about 700 words", "writer": "technical"},
                        {"title": "Abstract and video pitch", "share": "1,500-character abstract, outside the page limit", "writer": "technical"},
                        {"title": "Vol 3 Cost Volume", "share": "outside the page limit", "writer": "management"},
                        {"title": "Vol 5 Resumes (two pages each)", "share": "2 pages per resume, outside the page limit", "writer": "management"}]}


def part(title: str, words: int, word: str) -> str:
    return f"## {title}\n\n" + " ".join([word] * words)


INSIDE = ["# White paper\n\nThe title page.", part("Part 1 Feasibility", 300, "proof"), part("Part 2 Objectives", 600, "goal")]
OUTSIDE = [part("Abstract and video pitch", 500, "teaser"), part("Vol 3 Cost Volume", 120, "cost"), part("Vol 5 Resumes (two pages each)", 400, "resume")]
DRAFT = "\n\n".join(INSIDE + OUTSIDE)


class Answers(Model):
    """A model that answers some calls with what a test sets."""

    def __init__(self, **replies: Any) -> None:
        super().__init__()
        self.replies = {label.replace("_", " "): reply for label, reply in replies.items()}

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        if label in self.replies:
            self.asked.append((label, prompt, max_tokens))
            reply = self.replies[label]
            return reply(prompt) if callable(reply) else reply
        return super().__call__(prompt, label, max_tokens)


def checked(draft: str) -> str:
    return "## 1. Keyword Verification\n- ok\n---CORRECTED DRAFT---\n" + draft


def ready(ledger_db: str, tmp_path: Path, model: Model, step: str, files: dict[str, str]) -> steps.StepContext:
    ctx = _context(tmp_path, model, step, {**EARLIER, "outline.md": "# Outline", **files})
    outline_step(ctx.pursuit["id"], OUTLINE)
    return ctx


def test_the_budget_counts_only_the_sections_the_limit_covers(ledger_db: str, tmp_path: Path) -> None:
    budget = write.page_budget(ready(ledger_db, tmp_path, Model(), "compliance", {}))
    assert budget.sections == (("Part 1 Feasibility", 1.0), ("Part 2 Objectives", 2.0))   # not two more pages for a resume
    assert budget.outside == ("Abstract and video pitch", "Vol 3 Cost Volume", "Vol 5 Resumes (two pages each)")
    assert budget.count(DRAFT) == steps.text_words("\n\n".join(INSIDE)) < budget.words < steps.text_words(DRAFT)
    fit = write.page_fit(budget, DRAFT)
    assert (fit["ok"], fit["result"]) == (True, "fits")
    assert fit["detail"].endswith("; 3 sections are outside the limit")


def test_the_compliance_check_is_told_what_the_limit_covers(ledger_db: str, tmp_path: Path) -> None:
    model = Answers(compliance_check=checked(DRAFT))
    write.compliance(ready(ledger_db, tmp_path, model, "compliance", {"draft_v1.md": DRAFT}))
    user = model.prompt("compliance check").user
    assert "the sections the limit covers get about 1,050 words together" in user
    assert ("Outside the page limit: Abstract and video pitch; Vol 3 Cost Volume; Vol 5 Resumes (two pages each). Keep each of these "
            "in the document, whole; do not count it or cut it to fit.") in user
    counted = steps.text_words("\n\n".join(INSIDE))
    assert f"The sections under the limit now run {counted:,} words, not counting placeholders" in user


def test_a_section_the_compliance_check_leaves_out_goes_back_where_it_was(ledger_db: str, tmp_path: Path) -> None:
    short = "\n\n".join([*INSIDE, OUTSIDE[2]])                     # as on 10 Dec: the abstract and the cost volume gone
    ctx = ready(ledger_db, tmp_path, Answers(compliance_check=checked(short)), "compliance", {"draft_v1.md": DRAFT})
    result = write.compliance(ctx)
    assert (ctx.work_dir / "draft_v2.md").read_text(encoding="utf-8").strip() == DRAFT
    assert "- Put back as they were, since the check left them out: Abstract and video pitch; Vol 3 Cost Volume" in result.summary.splitlines()


def test_a_redo_of_the_compliance_check_starts_from_the_first_draft(ledger_db: str, tmp_path: Path) -> None:
    """Draft v2 is the check's own last version: what it dropped is only in Draft v1."""
    model = Answers(compliance_check=checked(DRAFT))
    ctx = ready(ledger_db, tmp_path, model, "compliance", {"draft_v1.md": DRAFT, "draft_v2.md": "\n\n".join(INSIDE)})
    write.compliance(ctx)
    assert "teaser teaser" in model.prompt("compliance check").user.split("DRAFT TO CHECK:", 1)[1]


@pytest.mark.parametrize(("after", "note", "back"), [
    ("\n\n".join(INSIDE + OUTSIDE), "", []),
    ("\n\n".join([*INSIDE, OUTSIDE[0], part("Volume 3: Cost Volume", 90, "cost"), OUTSIDE[2]]), "", []),      # renamed, not dropped
    ("\n\n".join([*INSIDE, OUTSIDE[0], OUTSIDE[2]]), "", ["Vol 3 Cost Volume"]),
    ("\n\n".join([*INSIDE, OUTSIDE[0], OUTSIDE[2]]), "Please remove the Vol 3 Cost Volume for now.", []),     # the owner asked
    ("\n\n".join([*INSIDE, OUTSIDE[0], OUTSIDE[2]]), "Keep the Vol 3 Cost Volume.", ["Vol 3 Cost Volume"]),
    (DRAFT.replace("## ", "### "), "", []),                                                                    # a level deeper
], ids=["all kept", "renamed", "dropped", "asked to drop", "asked to keep", "level changed"])
def test_only_a_dropped_section_goes_back(after: str, note: str, back: list[str]) -> None:
    text, found = write._put_back(DRAFT, after, note)
    assert found == back
    assert (text == after) is (not back)


def test_final_checks_cut_only_the_sections_the_limit_covers(ledger_db: str, tmp_path: Path) -> None:
    """The resumes and the abstract are set aside while the editor cuts, and come back whole."""
    long = "\n\n".join([INSIDE[0], part("Part 1 Feasibility", 700, "proof"), part("Part 2 Objectives", 900, "goal"), *OUTSIDE])

    def cut(prompt: Prompt) -> str:
        draft = prompt.user.split("THE DRAFT\n", 1)[1]
        assert "teaser teaser" not in draft and "resume resume" not in draft and "cost cost" not in draft
        return draft.replace(" ".join(["proof"] * 700), " ".join(["proof"] * 300)).replace(" ".join(["goal"] * 900), " ".join(["goal"] * 600))

    model = Answers(tightening_to_the_page_budget=cut, formatting_document=lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1])
    ctx = ready(ledger_db, tmp_path, model, "final", {"draft_v3.md": long})
    result = write.final(ctx)
    cut_draft = model.prompt("formatting document").user.split("DOCUMENT TO FORMAT:\n", 1)[1]   # before the opening is held back
    for word, n in (("teaser", 500), ("cost", 120), ("resume", 400), ("proof", 300), ("goal", 600)):
        assert cut_draft.split().count(word) == n, word
    assert "SET ASIDE" not in cut_draft
    assert next(c for c in result.content["checks"] if c["check"] == "Page fit")["result"] == "fits"


def test_a_cut_that_loses_a_section_set_aside_is_thrown_away(ledger_db: str, tmp_path: Path) -> None:
    long = "\n\n".join([INSIDE[0], part("Part 1 Feasibility", 700, "proof"), part("Part 2 Objectives", 900, "goal"), *OUTSIDE])
    model = Answers(tightening_to_the_page_budget="\n\n".join(INSIDE), formatting_document=lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1])
    ctx = ready(ledger_db, tmp_path, model, "final", {"draft_v3.md": long})
    result = write.final(ctx)
    assert "- Tightening kept Draft v3: it dropped" in result.summary
    assert (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8").split().count("resume") == 400


def test_a_section_the_formatting_pass_drops_goes_back(ledger_db: str, tmp_path: Path) -> None:
    model = Answers(formatting_document="\n\n".join(INSIDE + OUTSIDE[:2]))
    ctx = ready(ledger_db, tmp_path, model, "final", {"draft_v3.md": DRAFT})
    result = write.final(ctx)
    assert (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8").split().count("resume") == 400
    assert "Put back as it was, since the formatting pass left it out: Vol 5 Resumes (two pages each)" in result.summary


def test_a_rewrite_without_the_title_page_gets_it_back() -> None:
    """16 Dec 2026 (PRO-1014): the sections a rewrite left out went back, and the title page above them did not."""
    text, found = write._put_back(DRAFT, "\n\n".join(INSIDE[1:] + OUTSIDE))
    assert found == ["the title page"] and text.startswith(f"{INSIDE[0]}\n\n## Part 1 Feasibility")
    renamed = "\n\n".join(["# White paper (final)\n\nThe title page.", *INSIDE[1:], *OUTSIDE])
    assert write._put_back(DRAFT, renamed) == (renamed, [])                         # renamed, not dropped
    one = "# White paper\n\n## Part 1 Feasibility\n\nproof"                         # no main sections, so no title page
    assert write._put_back(one, "## Part 1 Feasibility\n\nproof, formatted") == ("## Part 1 Feasibility\n\nproof, formatted", [])


DECLINED = ("I can't return the full reformatted document in this reply because it would be cut off partway through.\n\n"
            "## Changes needed\n\n- Put the labels in bold.\n\nLet me know if you'd like it one section at a time.")
RATES = DRAFT.replace("cost cost", "cost [NEEDS INPUT: the hourly rates] cost", 1)


@pytest.mark.parametrize(("draft", "reply", "reason"), [
    (DRAFT, DECLINED, f"it returned {steps.text_words(DECLINED)} of the draft's {steps.text_words(DRAFT):,} words"),
    (RATES, DRAFT, "it dropped 1 NEEDS INPUT placeholder"),
], ids=["a note, not the document", "a placeholder dropped"])
def test_a_formatting_reply_that_would_lose_the_draft_is_not_used(ledger_db: str, tmp_path: Path, draft: str, reply: str,
                                                                    reason: str) -> None:
    """16 Dec 2026 (PRO-1014): the formatting pass declined to format the draft, and its note, with the sections put back
    after it, became the final version, without the title page."""
    ctx = ready(ledger_db, tmp_path, Answers(formatting_document=reply), "final", {"draft_v3.md": draft})
    result = write.final(ctx)
    final = (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8")
    assert final.startswith("# White paper") and "can't return" not in final and final.split().count("resume") == 400
    assert ("[NEEDS INPUT: the hourly rates]" in final) is (draft == RATES)
    check = next(c for c in result.content["checks"] if c["check"] == "Formatting check")
    assert (check["ok"], check["result"]) == (False, "not used")
    assert check["detail"] == f"the formatting pass's reply was not used, since {reason}; the final version is the draft as it went in"
    assert f"- Formatting pass not used: {reason}" in result.summary.splitlines()


def test_reviewers_changes_outside_the_limit_do_not_count_against_it(ledger_db: str, tmp_path: Path) -> None:
    draft = DRAFT.replace("teaser teaser", "Claim 1. teaser", 1)                  # the stand-in's change lands in the abstract
    model = Model()
    ctx = ready(ledger_db, tmp_path, model, "reviews", {"draft_v2.md": draft})
    write.reviews(ctx)
    assert "would make it" not in model.prompt("review 2 of 3: Second independent evaluator").user


def test_a_volume_writer_is_told_which_of_its_sections_the_limit_leaves_out() -> None:
    shares = [(s, s["writer"]) for s in OUTLINE["sections"]]
    management = write._your_part("management", shares, first=False)
    assert "share of the page limit" not in management
    assert "Outside the page limit, so write each as long as its own rules allow: Vol 3 Cost Volume; Vol 5 Resumes (two pages each)." in management
    technical = write._your_part("technical", shares, first=True)
    assert "Your sections' share of the page limit: 3 pages, about 1,050 words." in technical
    assert "Outside the page limit, so write each as long as its own rules allow: Abstract and video pitch." in technical


def test_a_tables_bars_and_a_headings_marks_are_not_words() -> None:
    """On 10 Dec they made 916 words of a three-page volume count as 1,138, which would have had it cut for nothing."""
    assert steps.text_words("## 2. Milestones\n\n| Milestone | Month |\n|---|---|\n| M1 | 1 |\n\n- First & last") == 8


def test_final_checks_bring_back_a_section_lost_between_draft_v1_and_draft_v2(ledger_db: str, tmp_path: Path) -> None:
    """The first draft run on 10 Dec had passed its Compliance check, two sections short, before the fix."""
    model = Answers(formatting_document=lambda p: p.user.split("DOCUMENT TO FORMAT:\n", 1)[1])
    short = "\n\n".join([*INSIDE, OUTSIDE[2]]).replace("The title page.", "The title page, corrected.")
    ctx = ready(ledger_db, tmp_path, model, "final", {"draft_v1.md": DRAFT, "draft_v2.md": short})
    write.final(ctx)
    v3 = (ctx.work_dir / "draft_v3.md").read_text(encoding="utf-8")
    assert "The title page, corrected." in v3 and v3.split().count("teaser") == 500 and v3.split().count("cost") == 120
