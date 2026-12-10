"""The AI slop check rewrites the passages it flags, then scans again (PRO-954). The scanner is a stand-in that flags a
few words, the Writer a stand-in that answers with what each test gives it, and the skill's rules a made-up file."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from drafting import inputs, llm, prompts, scan, slop_gate, slop_rewrite, steps, write
from drafting.prompts import Prompt
from drafting.slop_rewrite import LABEL, passages
from ledger import queries as lq
from tests.test_drafting_limit import part
from tests.test_drafting_pages import OUTLINE, outline_step
from tests.test_drafting_write import EARLIER, FENCE, REPLIES, Model, _context

EM = chr(0x2014)
DRAFT = """# White paper on best practices

**Agency:** DEPT OF THE ARMY, best practices office
**Topic:** Edge AI

## 1. Approach

Echo C2 runs offline on 12 laptops, following best practices. [NEEDS INPUT: the best practices the buyer names]

- Kickoff in 30 days, in a timely manner.
- A second item, unmarked.

| Task | Result |
|---|---|
| Field trial | A robust result at 45 C |

## 2. Team

Nothing here is marked.
"""
# the words the stand-in scanner flags: family, tier, rule
FLAGGED = {"best practices": ("prop_untestable", "proposal", "best_practices"), "timely": ("prop_untestable", "proposal", "timely"),
           "robust": ("prop_superlative", "proposal", "robust"), "delve": ("house", "house", "delve"),
           "oaicite": ("residue", "residue", "oaicite"), "matters because": ("editorial", "discourse", "matters_because"),
           "tapestry": ("lex_gpt4", "lexicon", "tapestry"), "a, b, and c": ("triads", "surface", "triad")}
LABELS = {"prop_untestable": ("untestable service words", "A number or a defined condition."),
          "prop_superlative": ("unproven superlatives", "The measured value and its source."),
          "house": ("house rules (global CLAUDE.md)", "Fix every one."), "residue": ("tool residue", "Delete it."),
          "editorial": ("importance claims", "Give the consequence, with a number."), "lex_gpt4": ("GPT-4 era words (2023 to mid-2024)", "Rewrite."),
          "triads": ("lists of three", "Keep what has evidence."), "prop_open_item": ("open placeholders", "Fill it."),
          "bold_colon": ("bold-label bullet runs", "Sentences, or a list without bold labels.")}


def report(text: str, fired: tuple[str, ...] = ()) -> dict[str, Any]:
    """What the stand-in scanner says of a text: each flagged word, and each open placeholder."""
    findings = []

    def add(family: str, tier: str, rule: str, match: re.Match[str]) -> None:
        line = text.count("\n", 0, match.start()) + 1
        findings.append({"family": family, "tier": tier, "rule": rule, "line": line, "match": match.group(0),
                         "column": match.start() - text.rfind("\n", 0, match.start()), "exempt": ""})

    for words, (family, tier, rule) in FLAGGED.items():
        for match in re.finditer(words, text):
            add(family, tier, rule, match)
    for match in re.finditer(r"\[(?:PERSON WRITES|NEEDS [A-Z]+)[^\]\n]*\]", text):
        add("prop_open_item", "proposal", "open_item", match)
    families = {name: {"label": label, "fix": fix, "fired": name in fired, "hits": 1,
                       "tier": next((t for f, t, _ in FLAGGED.values() if f == name), "proposal")} for name, (label, fix) in LABELS.items()}
    marked = sum(1 for f in findings if f["tier"] != "proposal")
    return {"band": "light" if marked else "clean", "confidence": "full", "words": len(text.split()), "thresholds": {"calibrated": False},
            "families": families, "hot_paragraphs": [], "findings": findings}


@pytest.fixture(autouse=True)
def scanner(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The stand-in scanner, and every text it read."""
    read: list[str] = []

    def run(draft: Path, solicitation: Path | None = None, scanner: Path | None = None) -> dict[str, Any]:
        read.append(Path(draft).read_text(encoding="utf-8"))
        return report(read[-1])

    monkeypatch.setattr(slop_gate, "run_scan", run)
    return read


@pytest.fixture(autouse=True)
def skill(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """The skill as it is installed: its scanner, and beside it the rules a rewrite follows."""
    folder = tmp_path / "skill"
    (folder / "references").mkdir(parents=True)
    (folder / "references" / "revision.md").write_text("# Revision playbook\n\nRewrite around the claim.\n", encoding="utf-8")
    (folder / "references" / "proposals.md").write_text("# Proposal checks\n\nSay how, with proof.\n\n## Agency rules on AI use\n\nNot for here.\n",
                                                        encoding="utf-8")
    monkeypatch.setattr(slop_gate, "scanner_path", lambda: folder / "scripts" / "slop_scan.py")
    return folder


class Editor(Model):
    """The Writer asked to rewrite: answers each passage, found by some of its words, with new text or a reason to leave it."""

    def __init__(self, answers: Mapping[str, Any] | None = None, reply: str | None = None, fail: set[str] | None = None) -> None:
        super().__init__(fail)
        self.answers, self.reply = answers or {}, reply

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        if label != LABEL:
            return super().__call__(prompt, label, max_tokens)
        self.asked.append((label, prompt, max_tokens))
        if label in self.fail:
            raise llm.PhaseError(f"{label}: the model refused this request")
        if self.reply is not None:
            return self.reply
        found = []
        for number, text in re.findall(r"^PASSAGE (\d+)\b.*?^TEXT\n(.*?)\n(?=^END\b)", prompt.user, re.M | re.S):
            said = next((answer for words, answer in self.answers.items() if words in text), None)
            if isinstance(said, dict):
                found.append({"number": int(number), **said})
            elif said is not None:
                found.append({"number": int(number), "text": said, "why": "Named the condition."})
        return f"{FENCE}json\n{json.dumps({'passages': found})}\n{FENCE}"


GOOD = {"Echo C2": "Echo C2 runs offline on 12 laptops. [NEEDS INPUT: the best practices the buyer names]",
        "Kickoff": "Kickoff in 30 days.", "Field trial": "| Field trial | A result at 45 C |"}


def checked(tmp_path: Path, model: Model, draft: str = DRAFT, name: str = "draft_v1.md") -> tuple[steps.StepContext, dict[str, Any]]:
    ctx = _context(tmp_path, model, "draft", {**EARLIER, name: draft})
    return ctx, slop_rewrite.check(ctx, name, "", None)


def scans(pursuit_id: int) -> list[dict[str, Any]]:
    from ledger.db import q, rows, tx

    with tx() as conn:
        return rows(q(conn, "SELECT * FROM slop_scans WHERE pursuit_id = ? ORDER BY id", (pursuit_id,)))


def pursuit_step(pursuit_id: int, step: str, content: dict[str, Any]) -> int:
    from ledger.db import now_iso, q, tx

    with tx() as conn:
        cur = q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, content, queued_at, updated_at) "
                      "VALUES (?, ?, 7, 'approved', 'David Wood', ?, ?, ?) RETURNING id", (pursuit_id, step, json.dumps(content), now_iso(), now_iso()))
        return int(cur.fetchone()[0])


def rewrites(pursuit_id: int) -> dict[str, Any]:
    return json.loads(scans(pursuit_id)[-1]["result_json"])["rewrites"]


# --------------------------------------------------------------------------- the passages

def test_a_passage_is_the_paragraph_list_item_or_table_row_a_finding_is_in() -> None:
    found = passages(DRAFT, report(DRAFT))
    assert [(p.kind, p.section, p.text) for p in found] == [
        ("paragraph", "1. Approach", "Echo C2 runs offline on 12 laptops, following best practices. [NEEDS INPUT: the best practices the buyer names]"),
        ("list item", "1. Approach", "Kickoff in 30 days, in a timely manner."),
        ("table row", "1. Approach", "| Field trial | A robust result at 45 C |")]
    assert all(DRAFT[p.start:p.end] == p.text for p in found)
    assert [len(p.found) for p in found] == [1, 1, 1]   # the words inside the placeholder are not a finding of the paragraph


def test_a_heading_a_title_block_and_code_are_left_alone() -> None:
    text = (f"# A robust plan\n\n**Agency:** best practices office  \n**Topic:** Edge AI\n\n**Buyer:** a robust office\n\n{FENCE}\nrobust = 1\n{FENCE}\n\n"
            "## 1. A\n\nPlain words.\n")
    assert passages(text, report(text)) == []
    text += "\n**Format:** a robust video.\n"                        # a label further on opens a paragraph like any other
    assert [p.text for p in passages(text, report(text))] == ["**Format:** a robust video."]


def test_only_what_a_rewrite_can_fix_counts() -> None:
    text = ("## 1. A\n\nThis matters because a, b, and c hold.\n\nA tapestry of parts.\n\n[NEEDS FACT: the number of staff]\n\n"
            "It is robust.\n\nWe delve into oaicite.\n")
    scanned = report(text)
    assert [p.text for p in passages(text, scanned)] == ["It is robust.", "We delve into oaicite."]
    assert [p.text for p in passages(text, report(text, fired=("editorial", "lex_gpt4")))] == [
        "This matters because a, b, and c hold.", "A tapestry of parts.", "It is robust.", "We delve into oaicite."]
    for finding in scanned["findings"]:   # the solicitation's own word is exempt
        finding["exempt"] = "the solicitation uses this term"
    assert passages(text, scanned) == []


def test_a_run_of_bold_labels_is_one_passage_and_a_rule_about_the_whole_draft_is_none() -> None:
    text = "## 1. A\n\n- **Power:** under 50 W, a robust figure.\n- **Size:** one rack.\n- **Cost:** in Volume 3.\n\nOne **bold** word.\n"
    scanned = report(text, fired=("bold_colon",))
    scanned["findings"] += [{"family": "bold_colon", "tier": "discourse", "rule": "bold_colon_run", "line": 3, "column": 1, "match": "- **Power:**"},
                            {"family": "house", "tier": "house", "rule": "bold_overuse", "line": 7, "column": 5, "match": "**bold**"}]
    [run] = passages(text, scanned)
    assert (run.kind, run.text) == ("list", "- **Power:** under 50 W, a robust figure.\n- **Size:** one rack.\n- **Cost:** in Volume 3.")
    assert len(run.found) == 2


# --------------------------------------------------------------------------- what a rewrite may not do

OLD = "Echo C2 ran for 12 hours at 45 C in Phase I, as two reports say [3]. [NEEDS INPUT: the log] See https://example.invalid/a?id=3."
REST = ("# White paper\n\nThe Army trial used Echo C2.\n\n{}\n\nKAIROS is elsewhere, and 9 of the crews had it. Objective 7 asks for 100% of "
        "conflicting edits flagged within 20 seconds, at month 24.\n\n| T4 | 5 to 8 |\n")


@pytest.mark.parametrize(("new", "why"), [
    ("", "it was empty"),
    (OLD.replace(" [NEEDS INPUT: the log]", ""), "it changed a placeholder"),
    (OLD.replace("the log]", "a log]"), "it changed a placeholder"),
    (OLD + " [NEEDS FACT: the date]", "it changed a placeholder"),
    (OLD.replace("?id=3", ""), "it changed a link"),
    (OLD.replace("12 hours", "many hours"), "it lost the figure 12"),
    (OLD.replace("12 hours", "14 hours"), "it lost the figure 12"),
    (OLD.replace("two reports", "reports"), "it lost the figure 2"),
    (OLD.replace(" [3]", ""), "it lost the figure 3"),
    (OLD.replace("ran for", "ran on 4 laptops for"), "it added the figure 4"),
    (OLD.replace("ran for", "ran on 9 laptops for"), "it added the figure 9"),       # the draft has a 9, of something else
    (OLD.replace("two reports", "two of 9 crews"), "it added the figure 9"),
    (OLD.replace("as two", "in 24 months, as two"), "it added the figure 24"),
    (OLD.replace("as two", "in T4 (months 5 to 7), as two"), "it added the figure 5"),   # the draft's range is 5 to 8
    (OLD.replace("as two", "on 12 laptops, as two"), "it added the figure 12"),      # the passage has a 12, of hours
    (OLD.replace("in Phase I", "in the first phase"), "it lost the name Phase I"),
    (OLD.replace("as two", "as Grace and two"), "it added the name Grace"),
    (OLD.replace("as two", "as NATO and two"), "it added the name NATO"),
    (OLD.replace(". [NEEDS", ".\n\n[NEEDS"), "it changed the passage's form"),
    ("## " + OLD, "it changed the passage's form"),
    ("- " + OLD + "\n- and more", "it changed the passage's form"),
    (OLD + " It also ran again and again and again and again and again and again and again and again.", "it ran longer than the passage"),
    (OLD, "it changed nothing"),
])
def test_a_rewrite_that_loses_or_adds_anything_is_not_used(new: str, why: str) -> None:
    text = REST.format(OLD)
    passage = slop_rewrite.Passage(text.index(OLD), text.index(OLD) + len(OLD), "paragraph", "White paper", OLD, ())
    assert slop_rewrite.unusable(passage, new, text) == why


@pytest.mark.parametrize("new", [
    OLD.replace("as two", "as 2"),                              # a figure in words and in digits is the same figure
    OLD.replace("Echo C2 ran", "It ran"),                       # a name the draft still has elsewhere is not lost
    OLD.replace("ran for", "ran for the Army and KAIROS for"),  # nor is one the draft already has added
    OLD.replace("Echo C2 ran for", "Then Echo C2 ran for"),     # a sentence's first word is not a name
    OLD.replace("as two", "for Objective 7, as two"),           # a figure the draft has elsewhere, for the same thing
    OLD.replace("as two", "with 100% of conflicting edits flagged, as two"),
    OLD.replace("as two", "with a 20-second delay, as two"),
    OLD.replace("as two", "at month 24, as two"),
    OLD.replace("as two", "in T4 (months 5 to 8), as two"),
])
def test_a_rewrite_that_keeps_it_all_is_used(new: str) -> None:
    text = REST.format(OLD)
    passage = slop_rewrite.Passage(text.index(OLD), text.index(OLD) + len(OLD), "paragraph", "White paper", OLD, ())
    assert slop_rewrite.unusable(passage, new, text) == ""


def test_a_table_row_keeps_its_cells_a_list_item_stays_one_and_line_breaks_stay() -> None:
    def why(kind: str, old: str, new: str) -> str:
        return slop_rewrite.unusable(slop_rewrite.Passage(0, len(old), kind, "", old, ()), new, old)

    row = "| Field trial | A robust result at 45 C |"
    assert why("table row", row, "| Field trial | A result at 45 C |") == ""
    assert why("table row", row, "| Field trial at 45 C |") == "it changed the passage's form"
    assert why("table row", row, "Field trial: a result at 45 C") == "it changed the passage's form"
    assert why("list item", "Kickoff in a timely manner.", "Kickoff.\n- And more") == "it changed the passage's form"
    assert why("paragraph", "Agency: the buyer  \nTopic: a robust one", "Agency: the buyer\nTopic: one") == "it changed the passage's form"
    assert why("list", "- **Power:** robust\n- **Size:** small", "The unit is small and draws little power.") == ""
    assert why("paragraph", "We ship 12 robust laptops and 12 kits.", "We ship 12 laptops and kits.") == "it lost the figure 12"


# --------------------------------------------------------------------------- the pass

def test_the_flagged_passages_are_rewritten_and_the_draft_scanned_again(ledger_db: str, tmp_path: Path, scanner: list[str]) -> None:
    model = Editor(GOOD)
    ctx, found = checked(tmp_path, model)
    text = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert text == (DRAFT.replace(", following best practices. [", ". [").replace(", in a timely manner.", ".").replace("A robust result", "A result"))
    assert model.labels() == [LABEL]                                     # one call for every passage
    before, after = scans(ctx.pursuit["id"])                             # both scans are kept
    assert before["text_lines"] == DRAFT and "rewrites" not in json.loads(before["result_json"])
    assert after["text_lines"] == text == scanner[-1] and found["scan_id"] == after["id"]
    kept = rewrites(ctx.pursuit["id"])
    assert kept["before"] == {"verdict": before["verdict"], "band": "clean", "scan_id": before["id"]}
    first = kept["passages"][0]
    assert (first["state"], first["section"], first["before"], first["after"], first["why"]) == (
        "rewritten", "1. Approach", "Echo C2 runs offline on 12 laptops, following best practices. [NEEDS INPUT: the best practices the buyer names]",
        GOOD["Echo C2"], "Named the condition.")
    assert first["found"] == [{"label": "untestable service words", "tier": "proposal", "match": "best practices"}]
    assert [p["state"] for p in kept["passages"]] == ["rewritten"] * 3
    assert slop_rewrite.said(found) == "; 3 passages rewritten"
    assert json.loads((ctx.work_dir / "slop_scan.json").read_text(encoding="utf-8"))["rewrites"] == kept
    assert sorted(p.name for p in ctx.work_dir.glob("*slop*")) == ["slop_report.md", "slop_scan.json"]   # nothing left over


def test_the_writer_is_given_each_finding_its_fix_and_the_skills_rules(ledger_db: str, tmp_path: Path) -> None:
    model = Editor(GOOD)
    checked(tmp_path, model)
    prompt = model.prompt(LABEL)
    assert "line editor" in prompt.system and "{company_name}" not in prompt.system
    assert ("PASSAGE 1, a paragraph in 1. Approach\nMARKED\n- best practices: untestable service words. Fix: A number or a defined condition.\n"
            "TEXT\nEcho C2 runs offline on 12 laptops, following best practices.") in prompt.user
    assert "PASSAGE 3, a table row in 1. Approach" in prompt.user
    assert "Rewrite around the claim." in prompt.user and "Say how, with proof." in prompt.user
    assert "Not for here." not in prompt.user                            # the skill's notes on agencies are not rules for a rewrite
    assert "KEYWORDS: edge AI" in prompt.user and "Nothing here is marked." in prompt.user   # the requirements, and the whole draft
    assert "PAGE BUDGET" not in prompt.user


def test_the_rules_are_read_where_the_skill_is_installed_and_the_pass_runs_without_them(ledger_db: str, tmp_path: Path, skill: Path) -> None:
    for path in (skill / "references").iterdir():
        path.unlink()
    model = Editor(GOOD)
    _, found = checked(tmp_path, model)
    assert "REVISION RULES" not in model.prompt(LABEL).user and slop_rewrite.said(found) == "; 3 passages rewritten"


def test_a_passage_may_stay_with_a_reason_and_is_not_asked_about_again(ledger_db: str, tmp_path: Path) -> None:
    model = Editor({**GOOD, "Field trial": {"keep": True, "why": f"The call names this row {EM} word for word."}})
    ctx, found = checked(tmp_path, model)
    assert slop_rewrite.said(found) == "; 2 passages rewritten, 1 left as it is"
    last = rewrites(ctx.pursuit["id"])["passages"][2]
    assert (last["state"], last["after"], last["why"]) == ("kept", None, "The call names this row, word for word.")

    again = slop_rewrite.check(ctx, "draft_v1.md", "", None)              # the next draft, with the same row
    assert len(model.asked) == 1 and len(scans(ctx.pursuit["id"])) == 3   # no call, and one scan of it
    assert [(p["state"], p["why"]) for p in rewrites(ctx.pursuit["id"])["passages"]] == [("kept", "The call names this row, word for word.")]
    assert slop_rewrite.said(again) == "; 1 passage left as it is"

    lq.add_event(ctx.pursuit["id"], "David Wood", "material", "The trial ran for 6 hours.")   # it may hold what a passage lacked
    ctx.record = inputs.gather(ctx.pursuit["id"])
    slop_rewrite.check(ctx, "draft_v1.md", "", None)
    assert len(model.asked) == 2


SET = "The team set these words, so they stay until the team changes them."


def test_the_owners_own_version_of_a_change_is_never_rewritten(ledger_db: str, tmp_path: Path) -> None:
    model = Editor(GOOD)
    ctx = _context(tmp_path, model, "final", {**EARLIER, "draft_final.md": DRAFT})
    look = pursuit_step(ctx.pursuit["id"], "reviews", {})
    changes = lq.add_step_changes(look, "evaluator_1", [{"section": "1", "before": "x", "after": "y", "reason": "r"}] * 2)
    lq.decide_change(changes[0], "David Wood", "edited", edited_text="Kickoff in 30 days, in a timely manner.")
    lq.decide_change(changes[1], "David Wood", "accepted")
    slop_rewrite.check(ctx, "draft_final.md", "", None)
    kept = rewrites(ctx.pursuit["id"])["passages"]
    assert [(p["state"], p["why"]) for p in kept if "Kickoff" in p["before"]] == [("kept", SET)]
    assert "- Kickoff in 30 days, in a timely manner.\n" in (ctx.work_dir / "draft_final.md").read_text(encoding="utf-8")
    assert "Kickoff" not in model.prompt(LABEL).user.split("THE MARKED PASSAGES")[1]


@pytest.mark.parametrize("how", ["checked again", "sent back"])
def test_what_people_typed_into_a_draft_is_never_rewritten(ledger_db: str, tmp_path: Path, how: str) -> None:
    """The opening is a person's to write in their own words (PRO-494): filled in and sent back, it stays theirs in every draft after."""
    worker_text = DRAFT.replace("## 1. Approach", "[PERSON WRITES: the opening]\n\n## 1. Approach")
    typed = worker_text.replace("[PERSON WRITES: the opening]", f"Our crews told us what robust means to them {EM} the radio works.")
    model = Editor({**GOOD, "Our crews": "The radio works."})
    ctx = _context(tmp_path, model, "reviews", {**EARLIER, "draft_v4.md": typed, "draft_v4.1.md": typed.replace(f" {EM} ", ", ")})
    final = pursuit_step(ctx.pursuit["id"], "final", {"kept": "draft_v9.md"})                    # one it can no longer find
    lq.save_slop_scan(ctx.pursuit["id"], final, "draft_final.md", report(worker_text), verdict="v", ready=False, fixed_count=0, text=worker_text)
    if how == "checked again":
        lq.save_slop_scan(ctx.pursuit["id"], None, "draft_final.md", report(typed), verdict="v", ready=False, fixed_count=0, text=typed)
    else:
        pursuit_step(ctx.pursuit["id"], "compliance", {"kept": "draft_v4.md"})                  # an earlier step of the same return
    ctx.step = {**ctx.step, "id": pursuit_step(ctx.pursuit["id"], "reviews", {})}
    slop_rewrite.check(ctx, "draft_v4.1.md", "", None)
    found = {p["before"][:9]: (p["state"], p["why"]) for p in rewrites(ctx.pursuit["id"])["passages"]}
    assert found["Our crews"] == ("kept", SET) and found["Echo C2 r"][0] == found["Kickoff i"][0] == "rewritten"
    assert "Our crews told us what robust means to them, the radio works." in (ctx.work_dir / "draft_v4.1.md").read_text(encoding="utf-8")


def test_a_rewrite_that_cannot_be_used_is_dropped_and_the_old_text_stays(ledger_db: str, tmp_path: Path) -> None:
    model = Editor({"Echo C2": "Echo C2 runs offline on 14 laptops. [NEEDS INPUT: the best practices the buyer names]", "Kickoff": "Kickoff in 30 days."})
    ctx, found = checked(tmp_path, model)
    text = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert text == DRAFT.replace(", in a timely manner.", ".")
    states = [(p["state"], p["why"], p["after"]) for p in rewrites(ctx.pursuit["id"])["passages"]]
    assert states == [("dropped", "The new text was not used: it lost the figure 12.", None), ("rewritten", "Named the condition.", "Kickoff in 30 days."),
                      ("dropped", "The Writer gave no new text for it.", None)]
    assert slop_rewrite.said(found) == "; 1 passage rewritten, 2 left as they are"


def test_a_rewrite_that_scans_no_better_is_put_back(ledger_db: str, tmp_path: Path, scanner: list[str]) -> None:
    model = Editor({**GOOD, "Kickoff": "A robust kickoff in 30 days."})
    ctx, _ = checked(tmp_path, model)
    text = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert "- Kickoff in 30 days, in a timely manner." in text and "A result at 45 C" in text
    assert [(p["state"], p["why"]) for p in rewrites(ctx.pursuit["id"])["passages"]][1] == (
        "dropped", "The new text was not used: the check found as much to fix in it.")
    assert scanner[-1] == text                                            # the scan kept is of the draft as it stands


def test_a_list_item_the_writer_gives_back_with_its_mark_keeps_one_mark(ledger_db: str, tmp_path: Path) -> None:
    ctx, _ = checked(tmp_path, Editor({"Kickoff": f"- Kickoff {EM} in 30 days."}))
    assert "\n- Kickoff, in 30 days.\n- A second item, unmarked.\n" in (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")


def test_when_the_call_fails_the_draft_stays_and_the_card_says_so(ledger_db: str, tmp_path: Path) -> None:
    model = Editor(fail={LABEL})
    ctx, found = checked(tmp_path, model)
    assert (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8") == DRAFT
    assert slop_rewrite.said(found) == "; nothing was rewritten (rewriting what the AI slop check flagged: the model refused this request)"
    kept = rewrites(ctx.pursuit["id"])
    assert kept["failed"].endswith("the model refused this request") and kept["passages"] == []
    model.fail, model.reply = set(), "I cannot do this."
    assert slop_rewrite.said(slop_rewrite.check(ctx, "draft_v1.md", "", None)) == "; nothing was rewritten (its answer could not be read)"


def test_nothing_to_rewrite_makes_no_call_and_one_scan(ledger_db: str, tmp_path: Path) -> None:
    model = Editor()
    ctx, found = checked(tmp_path, model, "# White paper\n\nEcho C2 runs offline. [NEEDS INPUT: rates]\n")
    assert model.asked == [] and len(scans(ctx.pursuit["id"])) == 1
    assert slop_rewrite.said(found) == "" and "rewrites" not in json.loads(scans(ctx.pursuit["id"])[0]["result_json"])


def test_without_the_scanner_nothing_is_rewritten(ledger_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(*_: object, **__: object) -> dict[str, Any]:
        raise slop_gate.ScanError("slop scanner not found")

    monkeypatch.setattr(slop_gate, "run_scan", missing)
    model = Editor(GOOD)
    ctx, found = checked(tmp_path, model, DRAFT.replace("offline on", f"offline {EM} on"))
    assert model.asked == [] and scans(ctx.pursuit["id"]) == []
    assert (found["verdict"], found["fixed"], slop_rewrite.said(found)) == ("Not checked: slop scanner not found", 1, "")


def test_when_the_second_scan_does_not_run_the_old_text_stays(ledger_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[int] = []

    def once(draft: Path, *_: object, **__: object) -> dict[str, Any]:
        runs.append(1)
        if len(runs) > 1:
            raise slop_gate.ScanError("slop scanner took longer than 120 seconds")
        return report(Path(draft).read_text(encoding="utf-8"))

    monkeypatch.setattr(slop_gate, "run_scan", once)
    ctx, found = checked(tmp_path, Editor(GOOD))
    assert (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8") == DRAFT
    assert "the second scan did not run" in slop_rewrite.said(found)


def test_a_rewrite_never_takes_the_draft_past_its_page_budget(ledger_db: str, tmp_path: Path) -> None:
    longer = "Kickoff within 30 days of the start."
    budget = write.Budget(pages=0.1, sections=())                          # 35 words, which the draft is already over
    model = Editor({**GOOD, "Echo C2": {"keep": True, "why": "x"}, "Field trial": {"keep": True, "why": "x"}, "Kickoff": longer})
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "draft_v1.md": DRAFT.replace("Kickoff in 30 days, in a timely manner.", "Kickoff in 30 timely days.")})
    slop_rewrite.check(ctx, "draft_v1.md", "", budget)
    assert "PAGE BUDGET" in model.prompt(LABEL).user
    assert "Kickoff in 30 timely days." in (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    assert [p["why"] for p in rewrites(ctx.pursuit["id"])["passages"] if p["state"] == "dropped"] == [
        "The new text was not used: the page limit has no room for it."]


# --------------------------------------------------------------------------- the steps

def test_the_first_draft_goes_on_with_the_rewritten_text(ledger_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    model = Editor(GOOD)
    monkeypatch.setitem(REPLIES, "drafting response", DRAFT)
    ctx = _context(tmp_path, model, "draft", {**EARLIER, "outline.md": "# Outline"})
    result = write.draft(ctx)
    assert "A robust result" not in result.content["document"] and "A result at 45 C" in result.content["document"]
    assert "- AI slop check: Not ready: 1 NEEDS INPUT; band clean (provisional); 3 passages rewritten" in result.summary
    assert result.content["slop"] == "Not ready: 1 NEEDS INPUT; band clean (provisional)"


def test_every_step_that_makes_a_draft_says_what_was_rewritten(ledger_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    said = {"verdict": "Not ready: band light", "ready": False, "band": "light", "placeholders": {}, "fixed": 0, "scan_id": 1,
            "rewrites": {"passages": [{"state": "rewritten"}, {"state": "kept"}]}}
    monkeypatch.setattr(slop_rewrite, "check", lambda *_: said)
    model = Model()
    ctx = _context(tmp_path, model, "compliance", {**EARLIER, "draft_v1.md": "# Edge AI white paper\n\nClaim 1."})
    words = "Not ready: band light; 1 passage rewritten, 1 left as it is"
    assert f"AI slop check: {words}" in write.compliance(ctx).summary
    for name in ("draft_v2.md", "draft_v3.md"):
        (ctx.work_dir / name).write_text("# Edge AI white paper\n\nClaim 1.", encoding="utf-8")
    ctx.step = {**ctx.step, "step": "final"}
    final = write.final(ctx)
    assert f"AI slop check: {words}" in final.summary
    assert next(c["detail"] for c in final.content["checks"] if c["check"] == "AI slop check, final pass").startswith(f"{words}. Dash check")


def test_a_step_passes_its_page_budget_to_the_rewrite(ledger_db: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    given: list[Any] = []
    monkeypatch.setattr(slop_rewrite, "check", lambda ctx, name, solicitation, budget: given.append((name, "Army" in solicitation, budget)) or {
        "verdict": "Ready: band clean", "ready": True, "band": "clean", "placeholders": {}, "fixed": 0, "scan_id": 1})
    ctx = _context(tmp_path, Model(), "compliance", {**EARLIER, "draft_v1.md": "# Edge AI white paper\n\n" + part("1. Approach", 50, "word")})
    outline_step(ctx.pursuit["id"], OUTLINE)
    write.compliance(ctx)
    [(name, solicitation, budget)] = given
    assert (name, solicitation, budget.pages) == ("draft_v2.md", True, 13)


# --------------------------------------------------------------------------- Check again, and what it says

def test_check_again_keeps_what_was_rewritten_in_the_same_draft(ledger_db: str, tmp_path: Path) -> None:
    ctx, _ = checked(tmp_path, Editor(GOOD))
    before = rewrites(ctx.pursuit["id"])
    assert slop_rewrite.carried(ctx.pursuit["id"], "draft_v1.md") == {"rewrites": before}
    assert slop_rewrite.carried(ctx.pursuit["id"], "draft_v2.md") == {}
    scan.check(ctx.pursuit["id"], None, ctx.work_dir / "draft_v1.md", "", extra=slop_rewrite.carried(ctx.pursuit["id"], "draft_v1.md"))
    assert rewrites(ctx.pursuit["id"]) == before


def test_nothing_the_rewrite_says_speaks_of_ai_authorship() -> None:
    banned = ("written by ai", "ai-generated", "ai generated", "probability", "likely ai", "human-written", "detector", "sound human", "chatbot")
    for text in (Path(slop_rewrite.__file__).read_text(encoding="utf-8"), prompts.role("line-editor")):
        assert not [word for word in banned if word in text.lower()]
