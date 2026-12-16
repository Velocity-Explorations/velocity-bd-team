"""Edits people make in a draft's Word file on Drive reach the draft (PRO-983). The Word files are real ones, made by the
worker's own writer and changed the way a person changes them; Drive is the stand-in of tests/test_drafting_drive.py."""
from __future__ import annotations

import copy
import io
import json
import random
import struct
import zlib
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from drafting import drive, people, word, word_edits, worker
from ledger import queries as lq
from tests.test_drafting_drive import FakeDrive, fake, local   # noqa: F401 (fixtures)
from tests.test_drafting_pages import OUTLINE, outline_step
from tests.test_drafting_worker import FENCE, REPLIES, Model, _pursuit, _scans

EM = chr(0x2014)
DRAFT = """# Edge AI white paper

**Company:** Velocity Explorations
**Topic:** Edge AI

---

## 1. Technical approach

**Offline use.** Echo C2 runs on [NEEDS INPUT: how many] laptops; see [the notice](https://example.invalid/opp/1).
It explains each *recommendation* it makes.

- Fuses sensor reports
- Recommends courses of action

1. Outline approved
2. Draft complete

| Task | Owner | Due |
|---|---|---|
| Kickoff | [NEEDS INPUT: who] | Month 1 |
| Field trial | David Wood | Month 6 |

## 2. Cost

The price is [NEEDS INPUT: total price].
"""


def made(text: str, tmp_path: Path) -> bytes:
    """The Word file the worker made of a draft."""
    return word.to_docx(text, tmp_path / "made.docx", page_breaks=True).read_bytes()


def edited(data: bytes, change: Callable[[Any], None]) -> bytes:
    """A Word file as someone saved it after a change."""
    doc, out = Document(io.BytesIO(data)), io.BytesIO()
    change(doc)
    doc.save(out)
    return out.getvalue()


def paragraph(doc: Any, words: str) -> Any:
    return next(p for p in doc.paragraphs if words in p.text)


def typed(paragraph_: Any, old: str, new: str) -> None:
    """Type over some words of a paragraph, inside the run that holds them."""
    run = next(r for r in paragraph_.runs if old in r.text)
    run.text = run.text.replace(old, new)


def after(anchor: Any, words: str) -> Any:
    """A new piece under another, a copy of it with other words, as pressing Enter and typing makes one."""
    new = copy.deepcopy(anchor._element)
    anchor._element.addnext(new)
    made_ = type(anchor)(new, anchor._parent)
    if hasattr(made_, "cells"):
        for cell, text in zip(made_.cells, words.split("|")):
            cell.paragraphs[0].runs[0].text = text
            for run in cell.paragraphs[0].runs[1:]:
                run.text = ""
        return made_
    for run in made_.runs[1:]:
        run._element.getparent().remove(run._element)
    made_.runs[0].text = words
    return made_


def merge(tmp_path: Path, change: Callable[[Any], None], text: str = DRAFT) -> tuple[str, list[dict[str, str]]]:
    data = made(text, tmp_path)
    merged, changes, missed = word_edits.merge(text, data, edited(data, change))
    assert missed == []
    return merged, changes


# ------------------------------------------------------------------------------ what changed, put where it stood

def test_a_file_saved_with_nothing_changed_leaves_the_draft_as_it_is(tmp_path: Path) -> None:
    assert merge(tmp_path, lambda doc: None) == (DRAFT, [])


def test_filling_a_placeholder_changes_those_words_and_nothing_else(tmp_path: Path) -> None:
    """The bold, the link, the italics and the line breaks around the words stay as the draft had them."""
    merged, changes = merge(tmp_path, lambda doc: typed(paragraph(doc, "Echo C2"), "[NEEDS INPUT: how many]", "12"))
    assert merged == DRAFT.replace("[NEEDS INPUT: how many]", "12")
    assert changes == [{"section": "1. Technical approach",
                        "before": "Offline use. Echo C2 runs on [NEEDS INPUT: how many] laptops; see the notice (https://example.invalid/opp/1). "
                                  "It explains each recommendation it makes.",
                        "after": "Offline use. Echo C2 runs on 12 laptops; see the notice (https://example.invalid/opp/1). "
                                 "It explains each recommendation it makes."}]


@pytest.mark.parametrize(("find", "old", "new"), [
    ("Echo C2", "Offline use.", "Offline use in the field."),          # inside the bold words
    ("Echo C2", "recommendation", "warning"),                          # the words in italics
    ("Echo C2", " it makes.", " it makes, with its source."),
    ("Fuses", "Fuses sensor reports", "Fuses radar and sensor reports"),
    ("Draft complete", "Draft complete", "Draft complete and reviewed"),
    ("1. Technical approach", "1. Technical approach", "1. Our technical approach"),
    ("Company", "Velocity Explorations", "Velocity Explorations, Inc."),
])
def test_a_changed_piece_keeps_its_mark_and_its_markup(tmp_path: Path, find: str, old: str, new: str) -> None:
    merged, changes = merge(tmp_path, lambda doc: typed(paragraph(doc, find), old, new))
    assert merged == DRAFT.replace(old, new) and len(changes) == 1


def test_a_table_cell_is_changed_in_its_own_row(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        typed(doc.tables[0].cell(1, 1).paragraphs[0], "[NEEDS INPUT: who]", "Shaun Jones")
        typed(doc.tables[0].cell(0, 2).paragraphs[0], "Due", "Due by")

    merged, changes = merge(tmp_path, change)
    assert merged == DRAFT.replace("[NEEDS INPUT: who]", "Shaun Jones").replace("| Due |", "| Due by |")
    assert [c["after"] for c in changes] == ["Task | Owner | Due by", "Kickoff | Shaun Jones | Month 1"]


def test_new_pieces_go_in_where_they_were_typed(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        after(paragraph(doc, "Fuses"), "Shows the result")
        after(doc.tables[0].rows[0], "Planning|Shaun Jones|Month 0")
        after(paragraph(doc, "The price is"), "It holds for 90 days.")
        after(paragraph(doc, "2. Cost"), "3. Schedule")

    merged, changes = merge(tmp_path, change)
    assert merged == (DRAFT.replace("- Fuses sensor reports\n", "- Fuses sensor reports\n- Shows the result\n")
                      .replace("|---|---|---|\n", "|---|---|---|\n| Planning | Shaun Jones | Month 0 |\n")
                      .replace("## 2. Cost\n", "## 2. Cost\n\n## 3. Schedule\n") + "\nIt holds for 90 days.\n")
    assert [(c["section"], c["before"], c["after"]) for c in changes] == [
        ("1. Technical approach", "", "Shows the result"), ("1. Technical approach", "", "Planning | Shaun Jones | Month 0"),
        ("3. Schedule", "", "3. Schedule"), ("3. Schedule", "", "It holds for 90 days.")]


def test_a_paragraph_cut_in_two_and_one_added_at_the_top(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        price = paragraph(doc, "The price is")
        after(price, "It is firm.")
        typed(price, "[NEEDS INPUT: total price]", "$250,000")
        first = doc.paragraphs[0]
        first.insert_paragraph_before("Draft for the buyer.")

    merged, changes = merge(tmp_path, change)
    assert merged.startswith("Draft for the buyer.\n\n# Edge AI white paper\n")
    assert merged.endswith("## 2. Cost\n\nThe price is $250,000.\n\nIt is firm.\n") and len(changes) == 3


def test_a_new_table_gets_its_divider(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        table = doc.add_table(rows=2, cols=2)
        for cell, text in zip((c for row in table.rows for c in row.cells), ("Item", "Price", "Labor", "$1|2")):
            cell.paragraphs[0].add_run(text)

    merged, _ = merge(tmp_path, change)
    assert merged.endswith("The price is [NEEDS INPUT: total price].\n\n| Item | Price |\n|---|---|\n| Labor | $1/2 |\n")


def test_what_was_taken_out_goes(tmp_path: Path) -> None:
    def gone(item: Any) -> None:
        item._element.getparent().remove(item._element)

    merged, changes = merge(tmp_path, lambda doc: gone(paragraph(doc, "Echo C2")))
    assert "Echo C2" not in merged and "## 1. Technical approach\n\n- Fuses sensor reports\n" in merged
    assert changes[0]["after"] == ""
    merged, _ = merge(tmp_path, lambda doc: gone(doc.tables[0].rows[0]))                       # the next row heads the table
    assert "| Kickoff | [NEEDS INPUT: who] | Month 1 |\n|---|---|---|\n| Field trial | David Wood | Month 6 |\n" in merged
    merged, _ = merge(tmp_path, lambda doc: gone(doc.tables[0]))
    assert "|" not in merged and "2. Draft complete\n\n## 2. Cost\n" in merged


def test_a_paragraph_that_became_a_list_or_a_table_is_written_as_one(tmp_path: Path) -> None:
    def listed(doc: Any) -> None:
        price, item = paragraph(doc, "The price is"), paragraph(doc, "Fuses")
        for words in ("It is firm.", "It holds for 90 days."):
            new = copy.deepcopy(item._element)
            price._element.addprevious(new)
            type(item)(new, item._parent).runs[0].text = words
        price._element.getparent().remove(price._element)

    merged, changes = merge(tmp_path, listed)
    assert merged.endswith("## 2. Cost\n\n- It is firm.\n- It holds for 90 days.\n") and len(changes) == 2
    assert changes[0] == {"section": "2. Cost", "before": "The price is [NEEDS INPUT: total price].", "after": "It is firm."}

    def tabled(doc: Any) -> None:
        price = paragraph(doc, "The price is")
        table = doc.add_table(rows=1, cols=2)
        for cell, text in zip(table.rows[0].cells, ("Price", "$250,000")):
            cell.paragraphs[0].add_run(text)
        price._element.getparent().remove(price._element)

    merged, changes = merge(tmp_path, tabled)
    assert merged.endswith("## 2. Cost\n\n| Price | $250,000 |\n|---|---|\n") and len(changes) == 1


def test_a_paragraph_that_starts_with_a_number_stays_a_paragraph(tmp_path: Path) -> None:
    merged, _ = merge(tmp_path, lambda doc: after(paragraph(doc, "The price is"), "4. Display. It shows the result."))
    assert merged.endswith("\n\n**4.** Display. It shows the result.\n")
    assert "4. Display. It shows the result." in [p.text for p in word_edits.pieces(made(merged, tmp_path))]


def test_a_list_another_editor_made_is_read_by_its_numbering(tmp_path: Path) -> None:
    """Google Docs gives a list item its numbering and no list style."""
    def change(doc: Any) -> None:
        for words, level in (("Top", "0"), ("Under it", "1")):
            new = doc.add_paragraph(words)
            settings, numbering = new._p.get_or_add_pPr(), OxmlElement("w:numPr")
            depth = OxmlElement("w:ilvl")
            depth.set(qn("w:val"), level)
            numbering.append(depth)
            settings.append(numbering)

    merged, _ = merge(tmp_path, change)
    assert merged.endswith("The price is [NEEDS INPUT: total price].\n\n- Top\n  - Under it\n")


def test_a_column_added_to_a_table_fits_its_divider(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        table = doc.tables[0]
        for cell, text in zip(table.add_column(914400).cells, ("Cost", "$5,000", "$9,000")):
            cell.paragraphs[0].add_run(text)

    merged, _ = merge(tmp_path, change)
    assert ("| Task | Owner | Due | Cost |\n|---|---|---|---|\n| Kickoff | [NEEDS INPUT: who] | Month 1 | $5,000 |\n"
            "| Field trial | David Wood | Month 6 | $9,000 |\n") in merged


def test_tracked_changes_count_as_made(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        price = paragraph(doc, "The price is")
        run = next(r for r in price.runs if "total price" in r.text)._element
        added, removed = OxmlElement("w:ins"), OxmlElement("w:del")
        for mark in (added, removed):
            mark.set(qn("w:id"), "1")
            mark.set(qn("w:author"), "Shaun Jones")
        new = copy.deepcopy(run)
        new.find(qn("w:t")).text = "$250,000"
        run.addprevious(added)
        added.append(new)
        run.addprevious(removed)
        removed.append(run)
        run.find(qn("w:t")).tag = qn("w:delText")

    merged, _ = merge(tmp_path, change)
    assert merged == DRAFT.replace("[NEEDS INPUT: total price]", "$250,000")


def test_words_in_a_content_control_or_a_link_are_read(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        run = next(r for r in paragraph(doc, "The price is").runs if "total price" in r.text)._element
        link = OxmlElement("w:hyperlink")
        run.addprevious(link)
        run.find(qn("w:t")).text = "$250,000"
        link.append(run)
        fuses = paragraph(doc, "Fuses")._element
        control, held = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
        fuses.addprevious(control)
        control.append(held)
        held.append(fuses)

    merged, changes = merge(tmp_path, change)
    assert merged == DRAFT.replace("[NEEDS INPUT: total price]", "$250,000") and len(changes) == 1


def test_what_an_editor_changes_by_itself_is_not_an_edit(tmp_path: Path) -> None:
    """Word and Google Docs curl quotes, cut a run in pieces, use hard spaces and add empty paragraphs."""
    text = DRAFT + '\nThe buyer\'s "edge" is 3 km.\n'

    def change(doc: Any) -> None:
        edge = paragraph(doc, "buyer's")
        edge.runs[0].text = "The buyer" + chr(0x2019) + "s " + chr(0x201C) + "edge" + chr(0x201D) + " is"
        edge.add_run(chr(0xA0) + "3 km.")
        doc.add_paragraph("")

    assert merge(tmp_path, change, text) == (text, [])


def test_the_same_words_twice_are_told_apart_by_where_they_stand(tmp_path: Path) -> None:
    text = "# A\n\n## 1. One\n\nTo be decided.\n\n## 2. Two\n\nTo be decided.\n"
    merged, changes = merge(tmp_path, lambda doc: typed(doc.paragraphs[-1], "To be decided", "Decided on 3 May"), text)
    assert merged == "# A\n\n## 1. One\n\nTo be decided.\n\n## 2. Two\n\nDecided on 3 May.\n" and changes[0]["section"] == "2. Two"


def test_what_the_worker_changed_after_it_made_the_word_file_stands(tmp_path: Path) -> None:
    """Check again takes the dashes out of the Markdown and leaves the Word file alone."""
    before = DRAFT.replace("The price is", f"The price {EM} firm {EM} is")
    data = made(before, tmp_path)
    now = before.replace(f" {EM} ", ", ")
    saved = edited(data, lambda doc: typed(paragraph(doc, "Fuses"), "sensor", "radar"))
    merged, changes, missed = word_edits.merge(now, data, saved)
    assert merged == now.replace("Fuses sensor", "Fuses radar") and (len(changes), missed) == (1, [])


def test_a_change_to_words_the_draft_no_longer_has_is_told_and_not_forced(tmp_path: Path) -> None:
    data = made(DRAFT, tmp_path)
    now = DRAFT.replace("\n## 2. Cost\n\nThe price is [NEEDS INPUT: total price].\n", "")
    saved = edited(data, lambda doc: typed(paragraph(doc, "The price is"), "[NEEDS INPUT: total price]", "$250,000"))
    merged, changes, missed = word_edits.merge(now, data, saved)
    assert merged == now and changes == []
    assert missed == [{"section": "2. Cost", "before": "The price is [NEEDS INPUT: total price].", "after": "The price is $250,000."}]


def test_many_changes_at_once(tmp_path: Path) -> None:
    def change(doc: Any) -> None:
        typed(paragraph(doc, "Echo C2"), "[NEEDS INPUT: how many]", "12")
        for old in ("Fuses", "Recommends", "Outline approved"):
            found = paragraph(doc, old)._element
            found.getparent().remove(found)
        after(paragraph(doc, "Draft complete"), "Submitted")
        typed(doc.tables[0].cell(1, 1).paragraphs[0], "[NEEDS INPUT: who]", "Shaun Jones")
        typed(paragraph(doc, "The price is"), "[NEEDS INPUT: total price]", "$250,000")

    merged, changes = merge(tmp_path, change)
    want = (DRAFT.replace("[NEEDS INPUT: how many]", "12").replace("- Fuses sensor reports\n- Recommends courses of action\n\n", "")
            .replace("1. Outline approved\n2. Draft complete\n", "2. Draft complete\n1. Submitted\n")
            .replace("[NEEDS INPUT: who]", "Shaun Jones").replace("[NEEDS INPUT: total price]", "$250,000"))
    assert merged == want and len(changes) == 7


@pytest.mark.parametrize("seed", range(40))
def test_whatever_people_change_the_draft_says_what_their_file_says(tmp_path: Path, seed: int) -> None:
    """Any mix of changes: made into a Word file again, the draft has the words of the file they saved, piece by piece."""
    chance = random.Random(seed)

    def change(doc: Any) -> None:
        for _ in range(chance.randint(1, 6)):
            left = [p for p in doc.paragraphs if p.text.strip()]
            one, other, table = chance.choice(left), chance.choice(left), doc.tables[0]
            match chance.randrange(6):
                case 0 | 1:
                    run = chance.choice([r for r in one.runs if r.text.strip()])
                    words = run.text.split(" ")
                    words[chance.randrange(len(words))] = chance.choice(("twelve", "$250,000", "[NEEDS FACT: when]", ""))
                    run.text = " ".join(words)
                case 2:
                    after(one, f"A new line, number {chance.randrange(99)}.")
                case 3 if len(left) > 4:
                    one._element.getparent().remove(one._element)
                case 4 if one._element is not other._element:
                    other._element.addnext(one._element)                           # moved
                case _:
                    row = chance.choice(table.rows)
                    if chance.random() < 0.5 and len(table.rows) > 1:
                        row._tr.getparent().remove(row._tr)
                    else:
                        row._tr.addnext(copy.deepcopy(row._tr))

    data = made(DRAFT, tmp_path)
    saved = edited(data, change)
    merged, _, missed = word_edits.merge(DRAFT, data, saved)
    assert missed == []
    assert [p.key for p in word_edits.pieces(made(merged, tmp_path))] == [p.key for p in word_edits.pieces(saved)]


# ------------------------------------------------------------------------------ the file on Drive

SAVED = "2026-12-10T21:05:00Z"


def in_drive(found: FakeDrive, pursuit_id: int, name: str) -> dict[str, Any]:
    """A file in the draft's 02_working, as it stands on Drive, by its name on this PC: draft_v1.docx is 01_First_Draft_v1.docx
    there (PRO-991), which the read-back knows it by."""
    folder = lq.get_pursuit(pursuit_id)["drive_folder_id"]
    item = found.find(found.find(folder, "02_working", folder=True)["id"], drive.drive_name(name), folder=False)
    assert item is not None, name
    return item


def filled(found: FakeDrive, pursuit_id: int, name: str, change: Callable[[Any], None], who: str = "Shaun Jones", at: str = SAVED) -> bytes:
    """Someone opens a draft's Word file on Drive, changes it and saves it there."""
    item = in_drive(found, pursuit_id, name)
    found.saves(item, edited(item["content"], change), who, at)
    return item["content"]


def rates(doc: Any) -> None:
    typed(next(p for p in doc.paragraphs if "NEEDS INPUT" in p.text), "[NEEDS INPUT: rates]", "The rates are in Table 2.")


def drafted(found: FakeDrive, **options: Any) -> int:
    """A pursuit whose First draft is saved and waits, with its Word file on Drive."""
    pursuit_id = _pursuit(**options)
    model = Model()
    while (lq.latest_steps(pursuit_id).get("draft") or {}).get("state") != "ready":
        assert worker.work_once(generate=model) is True
        step = max(lq.latest_steps(pursuit_id).values(), key=lambda s: s["id"])
        assert step["state"] == "ready", step
        if step["step"] != "draft":
            lq.approve_step(step["id"], "David Wood", decision="go" if step["step"] == "go_no_go" else None)
    return pursuit_id


def work(local: Path, pursuit_id: int) -> Path:
    return local / "drafting" / "pursuits" / f"pursuit-{pursuit_id}"


def history(pursuit_id: int) -> list[str]:
    return [e["text"] for e in lq.pursuit_events(pursuit_id) if e["kind"] == "drive"]


def test_only_a_file_someone_saved_counts_as_changed(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    folder, here = lq.get_pursuit(pursuit_id)["drive_folder_id"], work(local, pursuit_id)
    assert word_edits.changed(fake, folder, here / "draft_v1.md") is None                          # the worker's own upload
    theirs = filled(fake, pursuit_id, "draft_v1.docx", rates)
    item = word_edits.changed(fake, folder, here / "draft_v1.md")
    assert item is not None and drive.saver(item) == "Shaun Jones"
    edits = word_edits.read(fake, item, here / "draft_v1.md")
    assert (edits.draft, edits.who, edits.at, edits.link, edits.missed, edits.comments, edits.pictures) == (
        "draft_v1.md", "Shaun Jones", SAVED, item["webViewLink"], [], 0, 0)
    assert "The rates are in Table 2." in (here / "draft_v1.md").read_text(encoding="utf-8")
    assert (here / "draft_v1.docx").read_bytes() == theirs == in_drive(fake, pursuit_id, "draft_v1.docx")["content"]   # theirs, as they left it
    assert word_edits.changed(fake, folder, here / "draft_v1.md") is None                          # read once
    other = fake.add("draft_v1.docx", drive.MIME_TYPES[".docx"], in_drive(fake, pursuit_id, "draft_v1.docx")["parents"][0])
    fake.saves(other, edited(theirs, lambda doc: after(doc.paragraphs[-1], "A copy put there by hand.")), "David Wood", "2026-12-10T22:00:00Z")
    assert word_edits.changed(fake, folder, here / "draft_v1.md") == other                         # the newest of two with the name


def test_a_file_changed_again_and_renamed_is_read_again(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    item = in_drive(fake, pursuit_id, "draft_v1.docx")
    item["name"] = "White paper with our rates.docx"                               # its link is the same, and so is its id

    def check() -> list[dict[str, str]]:
        lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
        worker.work_once(generate=Model())
        return json.loads(_scans(pursuit_id)[-1]["result_json"]).get("edits", {}).get("changes", [])

    assert [c["after"] for c in check()] == ["Echo C2 runs offline, on laptops. The rates are in Table 2."]
    fake.saves(item, edited(item["content"], lambda doc: typed(paragraph(doc, "Echo C2"), "Table 2", "Table 3")), "David Wood", "2026-12-11T15:00:00Z")
    assert [(c["before"][-13:], c["after"][-13:]) for c in check()] == [("e in Table 2.", "e in Table 3.")]   # the new change alone
    assert check() == [] and "Table 3" in _scans(pursuit_id)[-1]["text_lines"]


def test_comments_and_pictures_stay_in_the_word_file_and_are_counted(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    here = work(local, pursuit_id)
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))   # noqa: E731
    dot = (bytes([0x89]) + b"PNG\r\n" + bytes([0x1A]) + b"\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(2))) + chunk(b"IEND", b""))

    def change(doc: Any) -> None:
        rates(doc)
        doc.add_picture(io.BytesIO(dot))
        doc.add_comment(doc.paragraphs[-2].runs[0], text="Is this still right?", author="Shaun Jones")

    filled(fake, pursuit_id, "draft_v1.docx", change)
    edits = word_edits.read(fake, in_drive(fake, pursuit_id, "draft_v1.docx"), here / "draft_v1.md")
    assert (len(edits.changes), edits.comments, edits.pictures) == (1, 1, 1)
    assert edits.line() == ("Read 1 change to Draft v1 from its Word file, saved by Shaun Jones; 1 comment is in the file alone; "
                            "1 picture is in the file alone")


def test_a_dash_someone_typed_is_told_since_it_stays_in_the_word_file(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    """The check takes it out of the draft; the Word file is theirs, and it is the one that goes in."""
    pursuit_id = drafted(fake)
    filled(fake, pursuit_id, "draft_v1.docx", lambda doc: typed(next(p for p in doc.paragraphs if "NEEDS INPUT" in p.text), "[NEEDS INPUT: rates]",
                                                               f"Rates {EM} in Table 2 {EM} are firm."))
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    worker.work_once(generate=Model())
    scan = _scans(pursuit_id)[-1]
    assert "Rates, in Table 2, are firm." in scan["text_lines"] and json.loads(scan["result_json"])["edits"]["dashes"] == 2
    assert history(pursuit_id)[-1].endswith("saved by Shaun Jones; its new words have 2 dashes to take out")


def test_check_again_reads_what_people_filled_in(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    assert "[NEEDS INPUT: rates]" in _scans(pursuit_id)[-1]["text_lines"]
    theirs = filled(fake, pursuit_id, "draft_v1.docx", rates)
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    assert worker.work_once(generate=Model()) is True
    scan = _scans(pursuit_id)[-1]
    assert (scan["step_id"], scan["ready"], scan["verdict"]) == (None, 1, "Ready: band clean (provisional)")
    edits = json.loads(scan["result_json"])["edits"]
    assert (edits["who"], edits["at"], edits["draft"]) == ("Shaun Jones", SAVED, "draft_v1.md")
    assert [c["after"] for c in edits["changes"]] == ["Echo C2 runs offline, on laptops. The rates are in Table 2."]
    assert history(pursuit_id)[-1] == "Read 1 change to Draft v1 from its Word file, saved by Shaun Jones"
    assert in_drive(fake, pursuit_id, "draft_v1.docx")["content"] == theirs        # their file is left as it is
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")                      # and read once
    worker.work_once(generate=Model())
    assert "edits" not in json.loads(_scans(pursuit_id)[-1]["result_json"]) and len(history(pursuit_id)) == len(set(history(pursuit_id)))


def test_what_is_left_in_the_final_version_is_counted_again(ledger_db: str, local: Path, fake: FakeDrive, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(REPLIES, "formatting document", "# White paper, final\n\n## 1. Price\n\n[NEEDS INPUT: rates] [NEEDS INPUT: hours]\n\n[NEEDS FACT: the UEI]")
    pursuit_id = drafted(fake)
    for step in ("draft", "compliance", "reviews"):
        lq.approve_step(lq.latest_steps(pursuit_id)[step]["id"], "David Wood")
        assert worker.work_once(generate=Model()) is True

    def tasks() -> list[str]:
        return [i["text"] for i in lq.checklist(pursuit_id) if i["origin"] == "final" and not i["done"]]

    assert "Fill the 2 NEEDS INPUT placeholders in the final version" in tasks()
    filled(fake, pursuit_id, "draft_final.docx", rates)
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    worker.work_once(generate=Model())
    report = json.loads(_scans(pursuit_id)[-1]["result_json"])
    assert [(p["kind"], p["text"], p["section"]) for p in report["placeholders"]] == [
        ("NEEDS INPUT", "[NEEDS INPUT: hours]", "1. Price"), ("NEEDS FACT", "[NEEDS FACT: the UEI]", "1. Price")]
    assert "Fill the NEEDS INPUT placeholder in the final version" in tasks() and len(tasks()) == 2


def test_the_idle_worker_checks_a_changed_file_once_it_has_been_left_alone(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    saved = datetime.fromisoformat(SAVED.replace("Z", "+00:00"))
    assert worker.look_for_edits(fake, saved + timedelta(hours=1)) == 0            # nobody has touched it
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    assert worker.look_for_edits(fake, saved + timedelta(minutes=4)) == 0          # someone may still be typing
    assert worker.look_for_edits(fake, saved + timedelta(minutes=5)) == 1
    assert worker.work_once(generate=Model()) is True
    assert _scans(pursuit_id)[-1]["ready"] == 1
    assert worker.look_for_edits(fake, datetime.now(timezone.utc) + timedelta(hours=1)) == 0


def test_the_next_step_works_from_what_people_changed_and_is_told_to_keep_it(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    lq.approve_step(lq.latest_steps(pursuit_id)["draft"]["id"], "David Wood")
    model = Model()
    assert worker.work_once(generate=model) is True                                # the Compliance check, which reads Draft v1
    prompt = next(c["prompt"] for c in model.calls if c["label"] == "compliance check")
    assert "The rates are in Table 2." in prompt.split("DRAFT TO CHECK:", 1)[1]
    assert "WORDS PEOPLE SET IN THE DRAFT BY HAND" in prompt and "\n- The rates are in Table 2." in prompt
    step = lq.latest_steps(pursuit_id)["compliance"]
    assert '1 sentence people set is no longer in it word for word: "The rates are in Table 2."' in step["summary"]   # this model drops it
    read = next(s for s in _scans(pursuit_id) if s["step_id"] is None)             # a scan of its own, as people left it
    assert json.loads(read["result_json"])["edits"]["who"] == "Shaun Jones"


def test_asked_for_changes_a_step_goes_on_from_the_version_people_edited(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    """Asked for changes, the Compliance check reads Draft v1 again and makes Draft v2 again, which would lose what people put in
    Draft v2. With changes in it, it reads Draft v2 and makes the next one."""
    pursuit_id = drafted(fake)
    lq.approve_step(lq.latest_steps(pursuit_id)["draft"]["id"], "David Wood")
    worker.work_once(generate=Model())
    filled(fake, pursuit_id, "draft_v2.docx", lambda doc: after(doc.paragraphs[0], "A line typed by hand."))
    lq.ask_changes(lq.latest_steps(pursuit_id)["compliance"]["id"], "David Wood", "Check the keywords")
    model = Model()
    assert worker.work_once(generate=model) is True
    prompt = next(c["prompt"] for c in model.calls if c["label"] == "compliance check")
    assert "A line typed by hand." in prompt.split("DRAFT TO CHECK:", 1)[1]
    content = lq.step_content(lq.latest_steps(pursuit_id)["compliance"])
    assert (content["read"], content["draft"]) == ("draft_v2.md", "draft_v3.md")


def test_the_final_version_people_worked_in_is_kept_whole_when_the_draft_goes_back(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    for step in ("draft", "compliance", "reviews"):
        lq.approve_step(lq.latest_steps(pursuit_id)[step]["id"], "David Wood")
        assert worker.work_once(generate=Model()) is True
    assert lq.latest_steps(pursuit_id)["final"]["state"] == "ready", lq.latest_steps(pursuit_id)["final"]

    def change(doc: Any) -> None:
        after(doc.paragraphs[-1], "Signed off by hand.")
        doc.add_paragraph("").add_run("").bold = True

    theirs = filled(fake, pursuit_id, "draft_final.docx", change)
    lq.ask_changes(lq.latest_steps(pursuit_id)["final"]["id"], "David Wood", "Shorten it")
    model = Model()
    assert worker.work_once(generate=model) is True
    content = lq.step_content(lq.latest_steps(pursuit_id)["final"])
    kept = content["kept"]
    assert "Signed off by hand." in (work(local, pursuit_id) / kept).read_text(encoding="utf-8")
    assert in_drive(fake, pursuit_id, kept.replace(".md", ".docx"))["content"] == theirs                   # with their formatting
    assert "Signed off by hand." in next(c["prompt"] for c in model.calls if c["label"] == "formatting document")
    names = [i["name"] for i in fake.children(in_drive(fake, pursuit_id, "draft_final.docx")["parents"][0])]
    assert any(n.startswith("00_First_Draft_FINAL (Shaun Jones, 2026-12-10") for n in names)                       # and never written over


def test_a_file_that_cannot_be_read_is_told_once_and_never_written_over(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    item = in_drive(fake, pursuit_id, "draft_v1.docx")
    fake.saves(item, b"not a Word file", "Shaun Jones", SAVED)
    for _ in range(2):
        lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
        assert worker.work_once(generate=Model()) is True
    told = [text for text in history(pursuit_id) if text.startswith("Did not read")]
    assert told == ["Did not read Shaun Jones's changes to Draft v1 in its Word file: the file could not be opened. The file is kept. "
                    "Put the changes in Add material."]
    assert worker.look_for_edits(fake, datetime.now(timezone.utc) + timedelta(hours=1)) == 0
    lq.ask_changes(lq.latest_steps(pursuit_id)["draft"]["id"], "David Wood", "Shorter")
    assert worker.work_once(generate=Model()) is True
    assert item["content"] == b"not a Word file" and item["name"].startswith("01_First_Draft_v1 (Shaun Jones, 2026-12-10")


def test_changes_made_in_a_draft_the_worker_has_made_again_are_not_mixed_in(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    """A step cut off after it wrote the draft here leaves Drive with the version before it; comparing the two would undo the step."""
    pursuit_id = drafted(fake)
    here = work(local, pursuit_id)
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    (here / "draft_v1.md").write_text("# White paper\n\nA new draft. [NEEDS INPUT: rates]\n", encoding="utf-8")
    word.to_docx((here / "draft_v1.md").read_text(encoding="utf-8"), here / "draft_v1.docx")
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    worker.work_once(generate=Model())
    assert (here / "draft_v1.md").read_text(encoding="utf-8") == "# White paper\n\nA new draft. [NEEDS INPUT: rates]\n"
    assert "the draft was made again here after that file was uploaded" in history(pursuit_id)[-1]


def test_changes_saved_while_a_step_runs_are_told_and_stay_in_their_file(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    lq.approve_step(lq.latest_steps(pursuit_id)["draft"]["id"], "David Wood")
    theirs: list[bytes] = []

    def meanwhile(label: str) -> None:
        if label == "compliance check":
            theirs.append(filled(fake, pursuit_id, "draft_v1.docx", rates))

    assert worker.work_once(generate=Model(on_call=meanwhile)) is True
    told = ("Shaun Jones saved changes to Draft v1's Word file while Compliance check ran, so the new draft does not have them. "
            "Make them in its Word file, or put them in Add material.")
    assert history(pursuit_id).count(told) == 1 and in_drive(fake, pursuit_id, "draft_v1.docx")["content"] == theirs[0]
    assert worker.look_for_edits(fake, datetime.now(timezone.utc) + timedelta(hours=1)) == 0   # the newest draft is Draft v2


def test_a_draft_from_a_step_that_was_cut_off_is_not_the_one_people_have(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    here = work(local, pursuit_id)
    (here / "draft_v2.md").write_text("# White paper\n\nHalf done.\n", encoding="utf-8")
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    worker.work_once(generate=Model())
    scan = _scans(pursuit_id)[-1]
    assert scan["draft_name"] == "draft_v1.md" and "The rates are in Table 2." in scan["text_lines"]


def test_drive_not_answering_leaves_the_draft_and_the_step_alone(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    filled(fake, pursuit_id, "draft_v1.docx", rates)
    fake.fail = True
    lq.queue_job("slop_scan", pursuit_id, None, "David Wood")
    assert worker.work_once(generate=Model()) is True
    assert "[NEEDS INPUT: rates]" in _scans(pursuit_id)[-1]["text_lines"]
    assert worker.look_for_edits(fake, datetime.now(timezone.utc)) == 0


# ------------------------------------------------------------------------------ the words people set

def test_a_draft_counts_as_edited_once_its_words_change(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = drafted(fake)
    draft = work(local, pursuit_id) / "draft_v1.md"
    assert not people.edited(pursuit_id, draft) and not people.edited(pursuit_id, None)
    draft.write_text(draft.read_text(encoding="utf-8").replace("offline, on", "offline on"), encoding="utf-8")
    assert not people.edited(pursuit_id, draft)                                    # a mark is not a word
    draft.write_text(draft.read_text(encoding="utf-8") + "\nTyped on this PC.\n", encoding="utf-8")
    assert people.edited(pursuit_id, draft)


def test_a_sentence_is_known_by_its_words() -> None:
    found = people.sentences("# A title here\n\nThe **radio** works. It is so.\n\n- One item of three words\n\n| Task | Owner | Due |\n|---|---|---|\n| Kickoff | us | May |\n")
    assert found == {"the radio works": "The radio works.", "it is so": "It is so.", "one item of three words": "One item of three words",
                     "task owner due": "Task | Owner | Due", "kickoff us may": "Kickoff | us | May"}
