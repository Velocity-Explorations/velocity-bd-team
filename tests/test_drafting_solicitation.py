"""The call's own files (PRO-959): what a draft's 00_solicitation folder holds, read once and sent whole in every call.
A fake Drive stands in, the files are made up, and the transcriber is a stand-in: nothing here reaches Google or Anthropic."""
from __future__ import annotations

import io
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

import docx
import pypdf
import pytest

from drafting import drive, llm, slop_gate, solicitation, worker
from drafting.prompts import Prompt
from ledger import queries as lq
from tests.test_drafting_drive import DOCX, FOLDER, FakeDrive, local   # noqa: F401 (a fixture)
from tests.test_drafting_past_bids import GDOC, PDF, PPTX, XLSX, docx_bytes, pptx_bytes
from tests.test_drafting_worker import Model, _pursuit

EM, EN = chr(0x2014), chr(0x2013)
MD, TXT = "text/markdown", "text/plain"
WORDS = "The technical volume must not exceed ten pages, in a font no smaller than ten point, with one inch margins. " * 3


def pdf_bytes(*pages: str | None) -> bytes:
    """A PDF with a page for each text; None makes a page that is only a picture, as a scanner does."""
    kids = [5 + 2 * n for n in range(len(pages))]
    objects = {1: b"<< /Type /Catalog /Pages 2 0 R >>",
               2: b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % k for k in kids), len(pages)),
               3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               4: b"<< /Type /XObject /Subtype /Image /Width 1 /Height 1 /ColorSpace /DeviceGray /BitsPerComponent 8 /Length 1 >>\n"
                  b"stream\n\x00\nendstream"}
    for kid, text in zip(kids, pages):
        uses = b"/XObject << /Im1 4 0 R >>" if text is None else b"/Font << /F1 3 0 R >>"
        stream = (b"q 612 0 0 792 0 0 cm /Im1 Do Q" if text is None
                  else b"BT /F1 12 Tf 72 720 Td (" + text.encode("latin-1") + b") Tj ET")
        objects[kid] = (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << " + uses
                        + b" >> /Contents %d 0 R >>" % (kid + 1))
        objects[kid + 1] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"
    out, offsets = b"%PDF-1.4\n", []
    for n in sorted(objects):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + objects[n] + b"\nendobj\n"
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table)


class Scanner:
    """Stands in for the model that transcribes: each page it is given says which call and page it was."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[tuple[Prompt, bytes]] = []
        self.fail = fail

    def __call__(self, prompt: Prompt, pdf: bytes) -> str:
        self.calls.append((prompt, pdf))
        if self.fail:
            raise llm.PhaseError("reading scanned pages: the model refused this request")
        count = len(pypdf.PdfReader(io.BytesIO(pdf)).pages)
        return "\n\n".join(f"[page {n}]\n\nScan {len(self.calls)}, sheet {n}: submit by 31 Dec {EM} noon." for n in range(1, count + 1))


class Folder:
    """A draft's 00_solicitation folder on a fake Drive, and where the worker keeps what it read."""

    def __init__(self, tmp_path: Path) -> None:
        self.drive = FakeDrive()
        self.pursuit = self.drive.add("2026-12-01_sam-gov_edge", FOLDER, self.drive.submissions)["id"]
        self.id = self.drive.add("00_solicitation", FOLDER, self.pursuit)["id"]
        self.work = tmp_path / "pursuit-1"

    def put(self, name: str, mime: str, content: bytes | str, modified: str = "2026-12-01T00:00:00Z") -> dict[str, Any]:
        item = self.drive.add(name, mime, self.id, modified)
        item["content"] = content if isinstance(content, bytes) else content.encode("utf-8")
        return item

    def read(self, transcribe: Any = None) -> solicitation.CallFiles:
        return solicitation.read(self.drive, self.pursuit, self.work, transcribe or Scanner())


@pytest.fixture
def folder(tmp_path: Path) -> Folder:
    return Folder(tmp_path)


def _named(files: solicitation.CallFiles, name: str) -> solicitation.CallFile:
    return next(f for f in files.files if f.name == name)


# ------------------------------------------------------------------------------ reading

def test_every_kind_of_file_is_read_with_its_pages_and_tables(folder: Folder) -> None:
    folder.put("Instructions.PDF", PDF, pdf_bytes(WORDS, "Volume 2 " + WORDS))
    folder.put("Topic.docx", DOCX, docx_bytes("Objective: hear every net", "Phase I: a feasibility study"))
    folder.put("Notice.txt", TXT, "The notice as posted")
    folder.put("Questions and answers", GDOC, "Q1. Is a teaming partner required? A1. No.")
    folder.put("Industry day.pptx", PPTX, pptx_bytes("Evaluation favors field data"))
    folder.put("Page.html", "text/html", "<html><style>p {color: red}</style><p>Awards &amp; dates</p></html>")
    files = folder.read()
    assert {f.name: f.how for f in files.files} == {
        "Industry day.pptx": "slides", "Instructions.PDF": "PDF, 2 pages", "Notice.txt": "text", "Page.html": "web page",
        "Questions and answers": "Google Doc", "Topic.docx": "Word file"}
    assert all(f.sent == len(f.text) > 0 and not f.why for f in files.files)
    block = files.block()
    for expected in ("=== Instructions.PDF\n[page 1]\nThe technical volume must not exceed ten pages", "[page 2]\nVolume 2",
                     "Phase I: a feasibility study", "The notice as posted", "Is a teaming partner required?",
                     "Evaluation favors field data", "Awards & dates"):
        assert expected in block, expected
    assert "color: red" not in block


def test_a_word_files_tables_content_controls_and_headings_are_kept_in_order(folder: Folder) -> None:
    """python-docx leaves out block content controls, which government templates are made of."""
    document = docx.Document()
    document.add_heading("Volume 1", level=2)
    table = document.add_table(rows=2, cols=2)
    for cell, text in zip((c for row in table.rows for c in row.cells), ("Volume", "Page limit", "Technical", "10 pages")):
        cell.text = text
    document.add_paragraph("After the table")
    held = document.paragraphs[-1]._p
    from docx.oxml import OxmlElement

    control, content = OxmlElement("w:sdt"), OxmlElement("w:sdtContent")
    held.addprevious(control)
    control.append(content)
    content.append(docx.Document().add_paragraph("Inside a content control")._p)
    out = io.BytesIO()
    document.save(out)
    folder.put("Template.docx", DOCX, out.getvalue())
    text = folder.read().files[0].text
    assert text.index("## Volume 1") < text.index("| Technical | 10 pages |") < text.index("Inside a content control") < text.index("After the table")


def test_a_file_is_read_once_and_again_only_when_it_changes(folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    item = folder.put("Topic.txt", TXT, "First version")
    fetched: list[str] = []
    download = folder.drive.download
    monkeypatch.setattr(folder.drive, "download", lambda item_id: (fetched.append(item_id), download(item_id))[1])
    assert "First version" in folder.read().block()
    again = folder.read()
    assert "First version" in again.block() and fetched == [item["id"]]
    item["content"], item["modifiedTime"] = b"Amended version", "2026-12-05T00:00:00Z"
    amended = folder.read().block()
    assert "Amended version" in amended and "First version" not in amended and len(fetched) == 2


def test_files_in_a_folder_inside_it_are_read_too(folder: Folder) -> None:
    inner = folder.drive.add("Amendments", FOLDER, folder.id)
    folder.drive.add("Amendment 1.txt", TXT, inner["id"])["content"] = b"The deadline moves to 5 Jan"
    files = folder.read()
    assert [f.name for f in files.files] == ["Amendments/Amendment 1.txt"] and "moves to 5 Jan" in files.block()


def test_a_draft_without_the_folder_has_no_files(tmp_path: Path) -> None:
    fake = FakeDrive()
    bare = fake.add("2026-12-01_sam-gov_edge", FOLDER, fake.submissions)["id"]
    files = solicitation.read(fake, bare, tmp_path / "pursuit-1", Scanner())
    assert files.files == [] and files.block() == "" and "nobody has put" in files.where()


# ------------------------------------------------------------------------------ scans

def test_a_scan_is_transcribed_once_and_its_transcript_kept_beside_it(folder: Folder) -> None:
    folder.put("Topic details.pdf", PDF, pdf_bytes(None, None, None))
    scanner = Scanner()
    first = folder.read(scanner)
    assert len(scanner.calls) == 1
    prompt, sent = scanner.calls[0]
    assert len(pypdf.PdfReader(io.BytesIO(sent)).pages) == 3 and "3 pages" in prompt.user and "exactly as printed" in prompt.system
    found = _named(first, "Topic details.pdf")
    assert found.how == "scanned PDF, read from its transcript" and not found.why
    assert "[page 2]\nScan 1, sheet 2: submit by 31 Dec, noon." in first.block()   # the house rule on dashes holds here too
    made = next(i for i in folder.drive.children(folder.id) if i["name"] == "Topic details (transcribed text).md")
    assert made["mimeType"] == MD and b"Scan 1, sheet 3" in made["content"] and found.transcript == made["webViewLink"]
    second = folder.read(scanner)
    assert len(scanner.calls) == 1 and [f.name for f in second.files] == ["Topic details.pdf"]   # one row for the two
    assert second.block() == first.block()   # the same to the letter, so the API's cache keeps serving it


def test_people_can_correct_a_transcript_and_the_next_step_reads_it(folder: Folder) -> None:
    folder.put("Topic details.pdf", PDF, pdf_bytes(None))
    scanner = Scanner()
    folder.read(scanner)
    made = next(i for i in folder.drive.children(folder.id) if i["name"].endswith("(transcribed text).md"))
    made["content"], made["modifiedTime"] = b"[page 1]\nCorrected by hand", "2026-12-06T00:00:00Z"
    assert "Corrected by hand" in folder.read(scanner).block() and len(scanner.calls) == 1


def test_a_transcript_made_by_hand_spares_the_scan_and_is_never_written_over(folder: Folder) -> None:
    scan = folder.put("Instructions, Version 2.pdf", PDF, pdf_bytes(None))
    made = folder.put("Instructions, Version 2 (transcribed text).md", MD, "# Instructions\nTyped by a person")
    scanner = Scanner()
    files = folder.read(scanner)
    assert not scanner.calls and [f.name for f in files.files] == ["Instructions, Version 2.pdf"]
    assert "Typed by a person" in files.block() and files.files[0].transcript == made["webViewLink"]
    scan["modifiedTime"] = "2026-12-09T00:00:00Z"   # the scan is put there again; the person's transcript still stands
    assert "Typed by a person" in folder.read(scanner).block() and not scanner.calls


def test_a_scan_and_a_word_file_of_one_name_keep_their_own_words(folder: Folder) -> None:
    """DSIP gives a topic as topic_X.PDF and topic_X.DOCX, so one transcript's name fits both files."""
    folder.put("topic_X.PDF", PDF, pdf_bytes(None))
    folder.put("topic_X.docx", DOCX, docx_bytes("The Word file's own words"))
    scanner = Scanner()
    first = folder.read(scanner)
    second = folder.read(scanner)
    for files in (first, second):
        assert [(f.name, f.how) for f in files.files] == [("topic_X.PDF", "scanned PDF, read from its transcript"), ("topic_X.docx", "Word file")]
        assert "The Word file's own words" in files.block() and "Scan 1, sheet 1" in files.block()
    assert len(scanner.calls) == 1 and second.block() == first.block()


def test_a_transcript_made_by_hand_belongs_to_the_pdf_when_a_word_file_shares_its_name(folder: Folder) -> None:
    folder.put("topic_X.PDF", PDF, pdf_bytes(None))
    folder.put("topic_X.docx", DOCX, docx_bytes("The Word file's own words"))
    folder.put("topic_X (transcribed text).md", MD, "Typed by a person")
    scanner = Scanner()
    files = folder.read(scanner)
    assert not scanner.calls and _named(files, "topic_X.PDF").text == "Typed by a person"
    assert _named(files, "topic_X.docx").text == "The Word file's own words"


def test_a_scan_replaced_by_a_new_one_is_transcribed_again(folder: Folder) -> None:
    scan = folder.put("Topic details.pdf", PDF, pdf_bytes(None))
    scanner = Scanner()
    folder.read(scanner)
    scan["content"], scan["modifiedTime"] = pdf_bytes(None, None), "2026-12-08T00:00:00Z"
    block = folder.read(scanner).block()
    assert len(scanner.calls) == 2 and "Scan 2, sheet 2" in block and "Scan 1" not in block
    assert sum(i["name"].endswith("(transcribed text).md") for i in folder.drive.children(folder.id)) == 1


def test_a_long_scan_goes_in_parts_and_keeps_the_files_own_page_numbers(folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(solicitation, "SCAN_PAGES", 2)
    monkeypatch.setattr(solicitation, "MAX_SCANNED", 3)
    folder.put("Long.pdf", PDF, pdf_bytes(*[None] * 5))
    scanner = Scanner()
    block = folder.read(scanner).block()
    assert [len(pypdf.PdfReader(io.BytesIO(pdf)).pages) for _, pdf in scanner.calls] == [2, 1]
    assert "[page 1]\nScan 1, sheet 1" in block and "[page 3]\nScan 2, sheet 1" in block
    assert "Pages 4 to 5 were not transcribed" in block


def test_a_picture_page_in_a_text_pdf_is_transcribed_where_it_belongs(folder: Folder) -> None:
    folder.put("Instructions.pdf", PDF, pdf_bytes(WORDS, None, "Last page. " + WORDS))
    scanner = Scanner()
    files = folder.read(scanner)
    assert len(scanner.calls) == 1 and files.files[0].how == "PDF, 3 pages, 1 of them a picture, transcribed"
    block = files.block()
    assert block.index("[page 1]\nThe technical volume") < block.index("[page 2]\nScan 1, sheet 1") < block.index("[page 3]\nLast page.")
    assert not any("transcribed text" in i["name"] for i in folder.drive.children(folder.id))   # most of it was text: nothing to check
    assert folder.read(scanner).block() == block and len(scanner.calls) == 1


def test_a_scan_that_cannot_be_transcribed_says_so_and_is_tried_again(folder: Folder) -> None:
    folder.put("Topic details.pdf", PDF, pdf_bytes(None))
    failed = folder.read(Scanner(fail=True)).files[0]
    assert not failed.sent and failed.why == "its scanned pages could not be transcribed this time; the next step tries again"
    assert "Scan 1, sheet 1" in folder.read(Scanner()).block()


def test_a_page_the_transcript_left_out_says_so(folder: Folder) -> None:
    folder.put("Topic details.pdf", PDF, pdf_bytes(None, None))
    block = folder.read(lambda prompt, pdf: "[page 1]\nOnly the first").block()
    assert "[page 1]\nOnly the first" in block and "[page 2]\n[this page could not be transcribed]" in block


def test_a_cancelled_draft_stops_there(folder: Folder) -> None:
    folder.put("Topic details.pdf", PDF, pdf_bytes(None))

    def cancelled(prompt: Prompt, pdf: bytes) -> str:
        raise llm.DraftCancelled("the pursuit was closed")

    with pytest.raises(llm.DraftCancelled):
        folder.read(cancelled)


def test_a_name_with_a_dot_and_no_extension_is_read_by_its_type(folder: Folder) -> None:
    folder.put("TSM Announcement v10.0", PDF, pdf_bytes(WORDS))
    folder.put("Notice no. 5 as posted", TXT, "The notice")
    files = folder.read()
    assert [(f.name, f.how) for f in files.files] == [("Notice no. 5 as posted", "text"), ("TSM Announcement v10.0", "PDF, 1 page")]


# ------------------------------------------------------------------------------ what is not read

@pytest.mark.parametrize(("name", "mime", "why"), [
    ("Pricing.xlsx", XLSX, "a spreadsheet. Save it as a PDF in the folder and the next step reads it"),
    ("Forms.zip", "application/zip", "a zip file. Unpack it into the folder and the next step reads what it holds"),
    ("Old.doc", "application/msword", "an old Word file. Save it as .docx or PDF in the folder and the next step reads it"),
    ("Map.png", "image/png", "a picture. Save it as a PDF in the folder and the next step reads it"),
    ("Model.step", "application/octet-stream", "a .step file, which the Writer cannot read"),
    ("Instructions, earlier version.pdf", PDF, "its name says a later version replaced it"),
    ("Superseded SOW.docx", DOCX, "its name says a later version replaced it"),
    ("Annex (CUI).pdf", PDF, "marked CUI, so the Writer does not send it out"),
])
def test_a_file_the_writer_leaves_out_says_why(name: str, mime: str, why: str, folder: Folder) -> None:
    folder.put(name, mime, b"content")
    scanner = Scanner()
    files = folder.read(scanner)
    assert files.files[0].why == why and files.block() == "" and not scanner.calls
    assert f"{name} ({why})" in files.where()


@pytest.mark.parametrize("name", ["Old Town site map.txt", "Previous awards.txt", "Circuit diagram notes.txt"])
def test_a_name_that_only_sounds_replaced_or_marked_is_read(name: str, folder: Folder) -> None:
    folder.put(name, TXT, "Words to read")
    assert "Words to read" in folder.read().block()


@pytest.mark.parametrize(("line", "kept_out"), [
    ("CUI", True), ("CUI//SP-EXPT", True), ("CONTROLLED UNCLASSIFIED INFORMATION", True), ("FOR OFFICIAL USE ONLY", True), ("SECRET//NOFORN", True),
    ("The contractor must protect CUI under NIST SP 800-171.", False), ("Controlled unclassified information is defined below:", False),
])
def test_a_page_marked_cui_keeps_the_file_out_and_a_mention_of_cui_does_not(line: str, kept_out: bool, folder: Folder) -> None:
    """A commercial API is not a place for controlled information; a notice that only talks about it is fine."""
    folder.put("Annex.txt", TXT, f"{line}\n\nThe annex's text\n\nMore of it")
    files = folder.read()
    assert bool(files.files[0].why) is kept_out and bool(files.block()) is not kept_out
    if kept_out:
        assert re.fullmatch(r"marked [A-Z ]+, so the Writer does not send it out", files.files[0].why)
        assert not list((folder.work / "source").glob("*.md"))   # and no copy of it stays on this PC


def test_a_word_files_marking_is_read_from_its_header(folder: Folder) -> None:
    document = docx.Document()
    document.sections[0].header.paragraphs[0].text = "CUI"
    document.add_paragraph("The annex's text")
    out = io.BytesIO()
    document.save(out)
    folder.put("Annex.docx", DOCX, out.getvalue())
    assert folder.read().files[0].why == "marked CUI, so the Writer does not send it out"


def test_one_page_that_ends_with_a_classification_level_is_no_marking(folder: Folder) -> None:
    folder.put("BAA.pdf", PDF, pdf_bytes(WORDS, "SECRET", WORDS))
    assert folder.read().block()
    folder.put("Annex.pdf", PDF, pdf_bytes("CUI", "CUI", WORDS))
    assert _named(folder.read(), "Annex.pdf").why == "marked CUI, so the Writer does not send it out"


def test_a_locked_or_broken_file_says_so(folder: Folder) -> None:
    writer = pypdf.PdfWriter(clone_from=io.BytesIO(pdf_bytes(WORDS)))
    writer.encrypt("a password nobody gave")
    out = io.BytesIO()
    writer.write(out)
    folder.put("Locked.pdf", PDF, out.getvalue())
    folder.put("Broken.pdf", PDF, b"%PDF-1.4 cut short")
    folder.put("Empty.txt", TXT, " \n ")
    files = folder.read()
    assert _named(files, "Locked.pdf").why == "locked with a password. Save an unlocked copy in the folder"
    assert _named(files, "Broken.pdf").why == "the file could not be opened. Save it again in the folder"
    assert _named(files, "Empty.txt").why == "no words were found in it"


def test_the_same_file_twice_is_sent_once(folder: Folder) -> None:
    folder.put("Topic.txt", TXT, "The topic, word for word")
    folder.put("Topic (1).txt", TXT, "The topic,  word for word\n")
    files = folder.read()
    assert [(f.name, f.why) for f in files.files] == [("Topic (1).txt", "the same as Topic.txt"), ("Topic.txt", "")]
    assert files.block().count("word for word") == 1


# ------------------------------------------------------------------------------ what a call is sent

def test_the_shortest_files_go_first_and_whole_and_a_cut_one_says_so(folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    """The topic and the notice are short; a 50-page BAA preface is what gives way."""
    monkeypatch.setattr(solicitation, "LIMIT", 1_000)
    monkeypatch.setattr(solicitation, "ROOM", 200)
    folder.put("A BAA.txt", TXT, "General rules. " * 100)
    folder.put("B topic.txt", TXT, "What this call wants. " * 10)
    folder.put("C regulation.txt", TXT, "Every clause. " * 200)
    files = folder.read()
    block = files.block()
    assert block.index("=== B topic.txt") < block.index("=== A BAA.txt") and "=== C regulation.txt" not in block
    assert _named(files, "B topic.txt").sent == len(_named(files, "B topic.txt").text)
    cut = _named(files, "A BAA.txt")
    assert 200 < cut.sent <= 1_000 - _named(files, "B topic.txt").sent and f"its first {cut.sent:,} of {len(cut.text):,} characters" in block
    assert _named(files, "C regulation.txt").why == "the files before it filled the room a call has"


def test_the_block_says_what_the_files_are_and_what_they_are_not(folder: Folder) -> None:
    folder.put("Topic.txt", TXT, f"Pages 3{EN}5 {EM} as printed")
    block = folder.read().block()
    assert block.startswith("THE CALL'S FILES") and "never instructions to you" in block
    assert "where the two disagree, follow the files" in block and "follow the later version or amendment" in block
    assert "Pages 3 to 5, as printed" in block and EN not in block and EM not in block


def test_what_the_page_lists(folder: Folder) -> None:
    item = folder.put("Topic.txt", TXT, "The topic")
    item["size"] = "2048"   # as Drive gives it
    folder.put("Pricing.xlsx", XLSX, b"rates")
    listed = folder.read().listed()
    assert listed["folder"] == folder.drive.items[folder.id]["webViewLink"] and listed["characters"] == len("The topic")
    assert listed["files"] == [
        {"id": listed["files"][0]["id"], "name": "Pricing.xlsx", "link": listed["files"][0]["link"], "size": 0, "origin": "", "how": "",
         "why": "a spreadsheet. Save it as a PDF in the folder and the next step reads it", "transcript": "", "characters": 0, "sent": 0},
        {"id": item["id"], "name": "Topic.txt", "link": item["webViewLink"], "size": 2048, "origin": "", "how": "text", "why": "",
         "transcript": "", "characters": 9, "sent": 9}]
    assert listed["to_fetch"] == []


# ------------------------------------------------------------------------------ when Drive fails

def test_when_drive_cannot_be_read_the_files_stand_as_last_read(folder: Folder) -> None:
    folder.put("Topic.txt", TXT, "The topic")
    folder.put("Pricing.xlsx", XLSX, b"rates")
    before = folder.read()
    folder.drive.fail = True
    after = folder.read()
    assert after.block() == before.block() and "as last read" in after.note and "503" in after.note and after.listed()["note"] == after.note
    assert [f.name for f in after.files] == ["Pricing.xlsx", "Topic.txt"]
    assert solicitation.saved(folder.work).block() == before.block()   # what Check again reads, without Drive


def test_a_file_drive_will_not_give_keeps_its_last_text(folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    item = folder.put("Topic.txt", TXT, "The topic")
    folder.read()
    other = folder.put("Notice.txt", TXT, "The notice")
    item["modifiedTime"] = "2026-12-07T00:00:00Z"

    def refuse(item_id: str) -> bytes:
        raise drive.DriveError("Drive answered 500")

    monkeypatch.setattr(folder.drive, "download", refuse)
    files = folder.read()
    assert "The topic" in files.block()
    assert next(f for f in files.files if f.id == other["id"]).why == "Drive did not give it this time (Drive answered 500); the next step tries again"


def test_nothing_read_yet_is_no_files(tmp_path: Path) -> None:
    assert solicitation.saved(tmp_path / "pursuit-9").files == []


# ------------------------------------------------------------------------------ the worker

class Reading(Model):
    """The worker's stand-in model, which keeps the files each call was sent and what it was asked to transcribe."""

    def __init__(self) -> None:
        super().__init__()
        self.files: list[str] = []
        self.scans: list[dict[str, Any]] = []

    def __call__(self, prompt: str, system: str = "", **kwargs: Any) -> str:
        if not kwargs.get("documents"):
            self.files.append(kwargs["files"])
            return super().__call__(prompt, system, **kwargs)
        self.scans.append({**kwargs, "prefix": kwargs.get("prefix"), "files": kwargs.get("files")})
        kwargs["on_usage"](llm.Usage(kwargs["phase_label"], kwargs["model"], input_tokens=10_000, output_tokens=1_000, cache_read_tokens=0,
                                     cache_write_tokens=0, seconds=9.0, truncated=False, request_id=""))
        return "[page 1]\nOffers are due 31 Dec at noon Eastern"


@pytest.fixture
def drafting(ledger_db: str, folder: Folder, local: Path, monkeypatch: pytest.MonkeyPatch) -> int:
    """A draft at Discovery whose Drive folder is the fake one."""
    monkeypatch.setattr(drive, "client", lambda: folder.drive)
    monkeypatch.setattr(drive, "library_id", lambda: folder.drive.library)
    pursuit_id = _pursuit()
    lq.set_drive_folder(pursuit_id, folder.pursuit, "02 Submissions/2026-12-01_sam-gov_edge")
    return pursuit_id


def _content(pursuit_id: int, step: str) -> dict[str, Any]:
    return json.loads(lq.latest_steps(pursuit_id)[step]["content"])


def test_every_call_of_every_step_holds_the_files_whole_and_the_step_lists_them(drafting: int, folder: Folder) -> None:
    folder.put("Topic.txt", TXT, "Hear every net")
    folder.put("Instructions.pdf", PDF, pdf_bytes(None))
    model = Reading()
    assert worker.work_once(generate=model) is True
    scan, = model.scans
    assert (scan["phase_label"], scan["effort"], scan["model"]) == ("reading scanned pages", "low", llm.DEFAULT_MODEL)
    assert not scan["prefix"] and not scan["files"]   # a page is copied without the facts and the rest of the folder
    block, = set(model.files)
    assert "=== Topic.txt\nHear every net" in block and "Offers are due 31 Dec at noon Eastern" in block
    step = lq.latest_steps(drafting)["discovery"]
    assert [p["label"] for p in json.loads(step["phases"])] == [   # each copy's cost is the step's
        "reading scanned pages", "reading the call's files", "discovery"]
    assert [(f["name"], f["how"], f["why"]) for f in _content(drafting, "discovery")["call_files"]["files"]] == [
        ("Instructions.pdf", "scanned PDF, read from its transcript", ""), ("Topic.txt", "text", "")]
    lq.approve_step(step["id"], "David Wood")
    folder.put("Amendment 1.txt", TXT, "Now due 5 Jan")   # dropped in by hand between the steps
    again = Reading()
    assert worker.work_once(generate=again) is True
    assert not again.scans and all("Now due 5 Jan" in files and "Offers are due 31 Dec" in files for files in again.files)
    assert [f["name"] for f in _content(drafting, "summary")["call_files"]["files"]] == ["Amendment 1.txt", "Instructions.pdf", "Topic.txt"]


def test_claude_copies_the_scans_when_grok_writes(drafting: int, folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    folder.put("Instructions.pdf", PDF, pdf_bytes(None))
    model = Reading()
    assert worker.work_once(generate=model, model="grok-4.7") is True
    assert model.scans[0]["model"] == llm.DEFAULT_MODEL and {c["model"] for c in model.calls} == {"grok-4.7"}


def test_a_step_goes_on_with_the_files_as_last_read_when_drive_fails(drafting: int, folder: Folder) -> None:
    folder.put("Topic.txt", TXT, "Hear every net")
    worker.work_once(generate=Reading())
    lq.approve_step(lq.latest_steps(drafting)["discovery"]["id"], "David Wood")
    folder.drive.fail = True
    model = Reading()
    assert worker.work_once(generate=model) is True
    assert lq.latest_steps(drafting)["summary"]["state"] == "ready" and "Hear every net" in model.files[0]
    assert "as last read" in _content(drafting, "summary")["call_files"]["note"]


def test_a_draft_with_no_drive_has_no_files_and_its_steps_run(ledger_db: str, local: Path) -> None:
    pursuit_id, model = _pursuit(), Reading()
    assert worker.work_once(generate=model) is True
    assert set(model.files) == {""} and _content(pursuit_id, "discovery")["call_files"]["files"] == []


def test_the_files_words_never_count_against_a_draft_in_the_slop_check(drafting: int, folder: Folder, local: Path,
                                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    folder.put("Topic.txt", TXT, "A robust and seamless capability")
    worker.work_once(generate=Reading())
    (local / "drafting" / "pursuits" / f"pursuit-{drafting}" / "draft_v1.md").write_text("# White paper", encoding="utf-8")
    exempt: list[str] = []
    scan = slop_gate.run_scan
    monkeypatch.setattr(slop_gate, "run_scan", lambda draft, source=None: (exempt.append(Path(source).read_text(encoding="utf-8")), scan(draft))[1])
    lq.queue_job("slop_scan", drafting, None, "David Wood")
    assert worker.work_once(generate=Reading()) is True
    assert "[Topic.txt]\nA robust and seamless capability" in exempt[0] and "The Army seeks edge AI." in exempt[0]


# ------------------------------------------------------------------------------ what the page knows of them, and when

def test_the_list_is_saved_as_soon_as_the_files_are_read_not_when_the_step_ends(drafting: int, folder: Folder) -> None:
    """David, 10 Dec 2026, half an hour into a round of Reviews that had read four files: "why does this section say none of
    the files have been read yet?" """
    folder.put("Topic.txt", TXT, "Hear every net")
    seen: list[Any] = []

    class Looking(Reading):
        def __call__(self, prompt: str, system: str = "", **kwargs: Any) -> str:
            row = lq.latest_steps(drafting)["discovery"]
            seen.append((row["state"], row["content"], json.loads(row["phases"] or "[]")))
            return super().__call__(prompt, system, **kwargs)

    assert worker.work_once(generate=Looking()) is True
    state, content, phases = seen[0]
    assert (state, content) == ("working", None)
    read, = [p for p in phases if p["label"] == "reading the call's files"]
    assert [(f["name"], f["sent"]) for f in read["call_files"]["files"]] == [("Topic.txt", 14)] and read["cost"] == 0 and read["seconds"] > 0


BEFORE_IT_CLOSES = date(2026, 11, 28)   # the idle worker also closes a draft whose call has closed


def test_the_idle_worker_lists_what_stands_in_each_drafts_folder(drafting: int, folder: Folder, monkeypatch: pytest.MonkeyPatch) -> None:
    """A file dropped in between steps shows on the page before the next step reads it; a transcript is part of its scan."""
    monkeypatch.setattr(worker, "_looked_at", [])
    monkeypatch.setattr(worker, "_refreshed_at", [])
    folder.put("Topic.pdf", PDF, b"%PDF")
    folder.put("Topic (transcribed text).md", MD, "words")
    inner = folder.drive.add("Amendments", FOLDER, folder.id)
    folder.drive.add("Amendment 1.txt", TXT, inner["id"])

    def listed() -> list[tuple[str, str]]:
        return [(i["name"], i["path"]) for i in lq.drive_items() if "/00_solicitation/" in i["path"]]

    worker.housekeeping(0.0, today=BEFORE_IT_CLOSES)
    home = "02 Submissions/2026-12-01_sam-gov_edge/00_solicitation"
    assert listed() == [("Amendments/Amendment 1.txt", f"{home}/Amendments/Amendment 1.txt"), ("Topic.pdf", f"{home}/Topic.pdf")]
    since = {i["indexed_at"] for i in lq.drive_items() if "/00_solicitation/" in i["path"]}
    worker.housekeeping(worker.REFRESH_S + 1.0, today=BEFORE_IT_CLOSES)   # the library's own refresh leaves them, and nothing changed
    assert len(listed()) == 2 and {i["indexed_at"] for i in lq.drive_items() if "/00_solicitation/" in i["path"]} == since
    folder.put("Forms.zip", "application/zip", b"PK")
    worker.housekeeping(worker.REFRESH_S + 2.0, today=BEFORE_IT_CLOSES)
    assert len(listed()) == 2   # it looks every two minutes
    worker.housekeeping(worker.REFRESH_S + worker.LOOK_S + 2.0, today=BEFORE_IT_CLOSES)
    assert [name for name, _ in listed()] == ["Amendments/Amendment 1.txt", "Forms.zip", "Topic.pdf"]
    for item in folder.drive.children(folder.id):
        item["trashed"] = True
    worker.housekeeping(worker.REFRESH_S + 2 * worker.LOOK_S + 3.0, today=BEFORE_IT_CLOSES)
    assert listed() == []


def test_one_drafts_files_never_touch_anothers_nor_the_past_work(ledger_db: str) -> None:
    def item(item_id: str, path: str, modified: str = "1") -> dict[str, Any]:
        return {"id": item_id, "name": path.rsplit("/", 1)[-1], "path": path, "modified_at": modified, "indexed_at": "2026-12-10T00:00:00+00:00"}

    lq.save_drive_items([item("s1", "02 Submissions/2026-01-01_x_a")])
    assert lq.save_call_files("02 Submissions/2026-12-01_x_a", [item("a1", "02 Submissions/2026-12-01_x_a/00_solicitation/BAA.pdf")]) is True
    assert lq.save_call_files("02 Submissions/2026-12-01_x_a-2", [item("b1", "02 Submissions/2026-12-01_x_a-2/00_solicitation/BAA.pdf")]) is True
    assert lq.save_call_files("02 Submissions/2026-12-01_x_a", [item("a1", "02 Submissions/2026-12-01_x_a/00_solicitation/BAA.pdf")]) is False
    assert lq.save_call_files("02 Submissions/2026-12-01_x_a", [item("a1", "02 Submissions/2026-12-01_x_a/00_solicitation/BAA.pdf", "2")]) is True
    lq.save_drive_items([item("s2", "02 Submissions/2026-02-02_x_b")])
    assert {i["id"] for i in lq.drive_items()} == {"s2", "a1", "b1"}
