"""Edits people make in a draft's Word file on Drive, read back into the draft (PRO-983).

    item = changed(found, folder_id, draft, file_id)   # the draft's Word file, when someone has saved it since the worker
    edits = read(found, item, draft)                   # its changes, put in the draft's Markdown

The worker keeps each draft as Markdown, makes its Word file (drafting/word.py) and uploads it to 02_working/. When someone
saves that file, the two Word files, the one the worker made and the one on Drive, are compared piece by piece: a heading, a
paragraph, a list item, a table row. Each piece that changed goes into the Markdown where its old words stand, and every
other line stays to the letter. Only words are read. Formatting, pictures and comments stay in the Word file, which becomes
this PC's copy too, so it is the one that is filed when the proposal goes in. Tracked changes count as made.
"""
from __future__ import annotations

import io
import json
import re
import unicodedata
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import asdict, dataclass, field
from difflib import SequenceMatcher
from hashlib import md5
from pathlib import Path
from typing import Any

from docx import Document
from docx.oxml.ns import qn

from drafting import drive, word
from drafting.steps import count_dashes, draft_title

# What a paragraph's words leave out: what a tracked change took away, a text box and a drawing, and the settings.
LEFT_OUT = {qn(tag) for tag in ("w:del", "w:moveFrom", "w:pPr", "w:rPr", "w:sdtPr", "w:txbxContent", "w:drawing", "w:pict")} | {
    "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"}
SPACES = {qn("w:tab"), qn("w:br"), qn("w:cr")}
PLAINER = str.maketrans({0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0xAD: None, 0x200B: None, 0xFEFF: None})
TOKEN = re.compile(r"\w+|\s+|[^\w\s]")
FAMILY = {"bullet": "list", "numbered": "list", "heading": "heading", "row": "row"}   # the rest are text: a changed piece keeps its mark within one
ALIKE = 0.5          # how much two pieces share before one counts as the other, changed
RECORD = "word_edits.json"   # in the draft's folder: each Word file as the worker last uploaded or read it, and one it could not read


def _key(text: str) -> str:
    """A piece's words as two editors would both write them: straight quotes, plain spaces."""
    return " ".join(unicodedata.normalize("NFKC", text.translate(PLAINER)).split())


@dataclass(frozen=True)
class Piece:
    """A heading, paragraph, list item or table row, as a Word file shows it."""
    kind: str        # as word.Block names them, with a table's rows one by one: row
    text: str
    level: int = 0
    table: int = 0   # which table a row is in
    cells: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return _key(self.text)


@dataclass(frozen=True)
class _Unit:
    """A piece of the Markdown, with its lines: from the first to before the last."""
    piece: Piece
    first: int
    last: int
    text: str = ""   # its words with their markup, without the line's mark
    at: int = 0      # where they start in its first line


def _row(cells: Sequence[str], table: int) -> Piece:
    """A table's row; empty cells at its end are only there because another row is longer."""
    kept = [" ".join(cell.split()) for cell in cells]
    while kept and not kept[-1]:
        kept.pop()
    return Piece("row", " | ".join(kept), table=table, cells=tuple(kept))


# ------------------------------------------------------------------------------ a Word file's pieces

def _words(element: Any) -> str:
    """The words in part of a Word file, as they read with every tracked change made."""
    found = []
    for child in element:
        if child.tag == qn("w:t"):
            found.append(child.text or "")
        elif child.tag in SPACES:
            found.append(" ")
        elif child.tag == qn("w:noBreakHyphen"):
            found.append("-")
        elif isinstance(child.tag, str) and child.tag not in LEFT_OUT:
            found.append(_words(child))
    return "".join(found)


def pieces(data: bytes) -> list[Piece]:
    """A Word file's headings, paragraphs, list items and table rows that have words, in order."""
    document = Document(io.BytesIO(data))
    names = {style.style_id: str(style.name or "") for style in document.styles}
    tables = iter(range(1, 1_000_000))

    def piece(p: Any) -> Piece:
        settings = p.find(qn("w:pPr"))
        style = settings.find(qn("w:pStyle")) if settings is not None else None
        name = names.get(style.get(qn("w:val")), "") if style is not None else ""
        text = " ".join(_words(p).split())
        if heading := re.fullmatch(r"Heading ([1-6])|Title", name):
            return Piece("heading", text, int(heading.group(1) or 1))
        listed = settings.find(qn("w:numPr")) if settings is not None else None
        if name.startswith(("List Number", "List Bullet")) or listed is not None:
            depth = listed.find(qn("w:ilvl")) if listed is not None else None
            deeper = name[-1:].isdigit() or depth is not None and depth.get(qn("w:val")) != "0"
            return Piece("numbered" if name.startswith("List Number") else "bullet", text, int(deeper))
        return Piece("quote" if name == "Quote" else "paragraph", text)

    def walk(parent: Any) -> Iterator[Piece]:
        for child in parent:
            if child.tag == qn("w:p"):
                yield piece(child)
            elif child.tag == qn("w:tbl"):
                table = next(tables)
                for row in child.iterchildren(qn("w:tr")):
                    if row.find(f"{qn('w:trPr')}/{qn('w:del')}") is None:
                        yield _row([" ".join(held.text for held in walk(cell)).replace("|", "/") for cell in row.iter(qn("w:tc"))
                                    if cell.getparent().getparent() is row or cell.getparent() is row], table)
            elif isinstance(child.tag, str) and child.tag not in LEFT_OUT and child.tag != qn("w:sectPr"):
                yield from walk(child)   # a content control, or pieces a tracked change put in

    return [found for found in walk(document.element.body) if found.key]


def _units(lines: list[str]) -> list[_Unit]:
    """The Markdown's pieces that have words, as its Word file shows them."""
    found, table = [], 0
    for block in word.blocks(lines):
        if block.kind == "table":
            table += 1
            found += [_Unit(_row([_shown(cell) for cell in word.cells(lines[n])], table), n, n + 1)
                      for n in range(block.first, block.last) if not word.TABLE_DIVIDER.match(lines[n])]
        elif block.kind != "rule":
            shown = block.text if block.kind == "code" else _shown(block.text)
            found.append(_Unit(Piece(block.kind, shown, block.level), block.first, block.last, block.text, block.at))
    return [unit for unit in found if unit.piece.key]


def _shown(text: str) -> str:
    """A line of Markdown without its markup, as the Word file shows it."""
    return "".join(words for words, _, _ in word.parts(text))


# ------------------------------------------------------------------------------ what changed

def _matched(old: Sequence[Piece], new: Sequence[Piece]) -> list[tuple[int | None, int | None]]:
    """Which new piece each old one became, in order; None on either side for one that went or came. As many of each are
    matched by place. Otherwise the most alike are, and what stands between two matches by place again."""
    if len(old) == len(new):
        return [(n, n) for n in range(len(old))]
    like = [[SequenceMatcher(None, a.key, b.key).ratio() for b in new] for a in old]
    best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in reversed(range(len(old))):
        for j in reversed(range(len(new))):
            both = like[i][j] + best[i + 1][j + 1] if like[i][j] >= ALIKE else 0.0
            best[i][j] = max(both, best[i + 1][j], best[i][j + 1])
    matches, i, j = [], 0, 0
    while i < len(old) and j < len(new):
        if like[i][j] >= ALIKE and best[i][j] == like[i][j] + best[i + 1][j + 1]:
            matches.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    found: list[tuple[int | None, int | None]] = []
    i = j = 0
    for a, b in [*matches, (len(old), len(new))]:
        for n in range(max(a - i, b - j)):
            found.append((i + n if i + n < a else None, j + n if j + n < b else None))
        if a < len(old):
            found.append((a, b))
        i, j = a + 1, b + 1
    return found


def _became(before: Sequence[Piece], after: Sequence[Piece]) -> list[tuple[int | None, int | None]]:
    """The two files' pieces matched, in order: the same words, then what changed between them."""
    found: list[tuple[int | None, int | None]] = []
    matcher = SequenceMatcher(None, [p.key for p in before], [p.key for p in after], autojunk=False)
    for same, i1, i2, j1, j2 in matcher.get_opcodes():
        pairs = [(n, n) for n in range(i2 - i1)] if same == "equal" else _matched(before[i1:i2], after[j1:j2])
        found += [(None if i is None else i1 + i, None if j is None else j1 + j) for i, j in pairs]
    return found


def _places(before: Sequence[Piece], units: Sequence[_Unit]) -> dict[int, _Unit]:
    """Where each piece of the Word file the worker made stands in the Markdown now, which the worker may have touched since,
    taking a dash out say. One it can no longer find has no place."""
    found = {}
    matcher = SequenceMatcher(None, [p.key for p in before], [u.piece.key for u in units], autojunk=False)
    for same, i1, i2, j1, j2 in matcher.get_opcodes():
        if same == "equal" or i2 - i1 == j2 - j1:
            found.update(zip(range(i1, i2), units[j1:j2]))
    return found


# ------------------------------------------------------------------------------ new words in old Markdown

def _spots(unit: _Unit, lines: list[str]) -> list[int]:
    """Where each character of a piece's words stands in its lines. The space that joins two of them is the line break."""
    spots: list[int] = []
    start = 0
    for line in lines[unit.first:unit.last]:
        words = line.strip() if unit.piece.kind == "paragraph" else unit.text
        at = start + (line.find(words) if unit.piece.kind == "paragraph" else unit.at)
        spots += [*([start - 1] if start else []), *range(at, at + len(words))]
        start += len(line) + 1
    return spots


def _retyped(source: str, spots: Sequence[int], text: str, new: str) -> str:
    """Markdown with only its changed words replaced, so its markup, links and line breaks stay. `text` is the words with their
    markup, each character's place in `source` in `spots`."""
    shown = [(c, spots[start + k], kind not in ("plain", "placeholder"))   # what the Word file shows, and whether markup holds it
             for words, kind, start in word.parts(text) for k, c in enumerate(words)]
    old, typed = list(TOKEN.finditer("".join(c for c, _, _ in shown))), TOKEN.findall(new)
    out, done = [], 0
    for same, a1, a2, b1, b2 in SequenceMatcher(None, [_key(m.group(0)) for m in old], [_key(t) for t in typed], autojunk=False).get_opcodes():
        if same == "equal":
            continue
        if a1 < a2:
            first, last = shown[old[a1].start()][1], shown[old[a2 - 1].end() - 1][1] + 1
        else:   # typed between two words: after the one before, outside the markup that holds it
            _, spot, held = shown[old[a1 - 1].end() - 1] if a1 else ("", -1, False)
            following = shown[old[a1].start()][1] if a1 < len(old) else len(source.rstrip())
            first = last = following if held or not a1 else spot + 1
        out += [source[done:first], "".join(typed[b1:b2])]
        done = last
    return "".join([*out, source[done:]])


def _changed_line(unit: _Unit, lines: list[str], new: Piece) -> str:
    """A piece's lines with its new words, under the mark it had; without its markup where the change cuts through it."""
    source = "\n".join(lines[unit.first:unit.last])
    if unit.piece.kind == "row":
        held = word.cells(source)
        width = max(len(held), len(new.cells))
        pairs = zip([*held, *[""] * (width - len(held))], [*new.cells, *[""] * (width - len(new.cells))])
        return _table_row([cell if _key(_shown(cell)) == _key(now) else _cell(cell, now) for cell, now in pairs])
    if unit.piece.kind != "code":
        typed = _retyped(source, _spots(unit, lines), unit.text, new.text)
        again = list(word.blocks(typed.split("\n")))
        if len(again) == 1 and again[0].kind == unit.piece.kind and _key(_shown(again[0].text)) == new.key:
            return typed
    return _sentence(new.text) if unit.piece.kind == "paragraph" else lines[unit.first][:unit.at] + new.text


def _cell(old: str, new: str) -> str:
    """A table cell's Markdown with its new words."""
    typed = _retyped(old, range(len(old)), old, new) if old else new
    return typed if _key(_shown(typed)) == _key(new) else new


def _table_row(cells: Sequence[str]) -> str:
    return f"| {' | '.join(cells)} |"


def _sentence(text: str) -> str:
    """A paragraph's words as Markdown. One that starts with a number, 4. Display say, has it in bold, or it would read as a list."""
    number = re.match(r"\d+[.)](?=\s)", text)
    return f"**{number.group(0)}**{text[number.end():]}" if number else text


def _new_line(piece: Piece) -> str:
    """A new piece as Markdown."""
    marks = {"heading": "#" * piece.level + " ", "bullet": "  " * piece.level + "- ", "numbered": "  " * piece.level + "1. ", "quote": "> "}
    if piece.kind == "row":
        return _table_row(piece.cells)
    return marks[piece.kind] + piece.text if piece.kind in marks else _sentence(piece.text)


class _New(str):
    """A line the reading wrote or touched, so the table it is in has its divider put right."""


def _whole_tables(lines: list[str]) -> list[str]:
    """Each touched table with its divider under its first row, as wide as that row; gone when no row is left."""
    out: list[str] = []
    at = 0
    while at < len(lines):
        end = at
        while end < len(lines) and lines[end].lstrip().startswith("|"):
            end += 1
        table = lines[at:end]
        if any(isinstance(line, _New) for line in table):
            rows = [line for line in table if not word.TABLE_DIVIDER.match(line)]
            divider = next((line for line in table if word.TABLE_DIVIDER.match(line)), "")
            if rows:
                width = len(word.cells(rows[0]))
                out += [rows[0], divider if divider and len(word.cells(divider)) == width else "|" + "---|" * width, *rows[1:]]
            elif out and not out[-1].strip() and end < len(lines) and not lines[end].strip():
                end += 1   # the blank line after it goes with it
        else:
            end = max(end, at + 1)
            out += lines[at:end]
        at = end
    return out


def merge(markdown: str, made: bytes, saved: bytes) -> tuple[str, list[dict[str, str]], list[dict[str, str]]]:
    """A draft's Markdown with what people changed in its Word file, between the one the worker made and the one they saved.
    Returns it with each change, its section, its old words and its new ones, and the changes whose old words the draft no
    longer has, which are not forced."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    before, after = pieces(made), pieces(saved)
    units = _units(lines)
    places = _places(before, units)
    out: list[str | None] = list(lines)
    added: dict[int, list[str]] = {}                       # new lines, by the line they go before
    changes: list[dict[str, str]] = []
    missed: list[dict[str, str]] = []
    section, at, last = "", 0, None                        # the heading above, the line after the last piece, and that piece
    for i, j in _became(before, after):
        old, new = None if i is None else before[i], None if j is None else after[j]
        unit = None if i is None else places.get(i)
        if new and new.kind == "heading" or new is None and old and old.kind == "heading":
            section = (new or old).text
        if old and new and old.key == new.key:
            at, last = unit.last if unit else at, new
            continue
        change = {"section": section, "before": old.text if old else "", "after": new.text if new else ""}
        if old and unit is None:
            missed.append(change)
            continue
        changes.append(change)
        kept = bool(unit and new) and FAMILY.get(unit.piece.kind) == FAMILY.get(new.kind)
        if unit:
            out[unit.first:unit.last] = [None] * (unit.last - unit.first)
            if unit.piece.kind == "row":
                _touch(out, lines, unit.first)
            if kept:
                out[unit.first] = _New(_changed_line(unit, lines, new))
            at = unit.last
        if new and not kept:   # one that came, or became another kind of piece, a list say
            while at < len(lines) and last and last.kind == "row" and word.TABLE_DIVIDER.match(lines[at]):
                at += 1
            follows = last is not None and (new.kind == "row" and (last.kind, last.table) == ("row", new.table)
                                            or {new.kind, last.kind} <= {"bullet", "numbered"})
            block = added.setdefault(at, [])
            block += [*([] if follows or at == 0 and not block else [""]), _New(_new_line(new))]
            if new.kind == "row" and not follows:
                block.append(_New("|---|"))
        last = new or last
    result: list[str] = []
    for n in range(len(lines) + 1):
        if n in added:
            blank = not added[n][0] and (not result or not result[-1].strip())   # where a piece went, its blank line is still there
            result += added[n][1:] if blank else added[n]
            if n < len(lines) and lines[n].strip() and not _continues(added[n][-1], lines[n]):
                result.append("")
        if n == len(lines):
            break
        line = out[n]
        if line is None or not line.strip() and out[n - 1:n] == [None] and (not result or not result[-1].strip()) and not lines[n].strip():
            continue   # a piece taken out takes the blank line after it
        result += line.split("\n") if "\n" in line else [line]
    return "\n".join(_whole_tables(result)), changes, missed


def _touch(out: list[str | None], lines: list[str], row: int) -> None:
    """Mark the divider of the table a row is in."""
    n = row
    while n > 0 and lines[n - 1].lstrip().startswith("|"):
        n -= 1
    while n < len(lines) and lines[n].lstrip().startswith("|"):
        if word.TABLE_DIVIDER.match(lines[n]):
            out[n] = _New(lines[n])
            return
        n += 1


def _continues(above: str, below: str) -> bool:
    """Whether two lines are of one list or one table, with no blank line between them."""
    def kind(line: str) -> str:
        return "row" if line.lstrip().startswith("|") else "item" if word.BULLET.match(line) or word.NUMBERED.match(line) else ""

    return bool(kind(above)) and kind(above) == kind(below)


# ------------------------------------------------------------------------------ the file on Drive

@dataclass(frozen=True)
class Edits:
    """What people changed in a draft's Word file: whose save it was, when, and each change; then what the draft had no place
    for, how many comments and pictures stay in the Word file alone, and how many dashes the new words brought."""
    draft: str
    who: str
    at: str
    link: str
    changes: list[dict[str, str]]
    missed: list[dict[str, str]] = field(default_factory=list)
    comments: int = 0
    pictures: int = 0
    dashes: int = 0   # taken out of the draft, and still in the Word file, which is the one that goes in

    def saved(self) -> dict[str, Any]:
        """As the scan of the draft keeps them, for the workspace to list."""
        return asdict(self)

    def line(self) -> str:
        """One line for the draft's history."""
        title, n = draft_title(Path(self.draft)), len(self.changes)
        rest = [f"{len(self.missed)} had no place in it" if self.missed else "",
                f"{self.comments} {'comment is' if self.comments == 1 else 'comments are'} in the file alone" if self.comments else "",
                f"{self.pictures} {'picture is' if self.pictures == 1 else 'pictures are'} in the file alone" if self.pictures else "",
                f"its new words have {self.dashes} {'dash' if self.dashes == 1 else 'dashes'} to take out" if self.dashes else ""]
        return "; ".join([f"Read {n} {'change' if n == 1 else 'changes'} to {title} from its Word file, saved by {self.who}", *filter(None, rest)])


def _record(work_dir: Path) -> dict[str, dict[str, str]]:
    try:
        found = json.loads((work_dir / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def remember(path: Path, **versions: str) -> None:
    """Note a Word file's version: `known`, the one the worker uploaded or read, or `unread`, one it could not read."""
    found = _record(path.parent)
    found[path.name] = {**found.get(path.name, {}), **versions}
    (path.parent / RECORD).write_text(json.dumps(found, indent=1), encoding="utf-8")


def version(data: bytes) -> str:
    """A file's checksum, as Drive gives it."""
    return md5(data).hexdigest()


def changed(found: drive.Drive, folder_id: str, draft: Path, file_id: str = "") -> dict[str, Any] | None:
    """A draft's Word file on Drive, when someone has saved it since the worker uploaded or read it; else None. It is the file
    of its name, there or on this PC (PRO-991), or the one the worker uploaded (`file_id`), whatever people call it now."""
    made = draft.with_suffix(".docx")
    names = {made.name, drive.drive_name(made.name)}
    working = found.find(folder_id, drive.WORKING, folder=True)
    same = [i for i in found.children(working["id"]) if (i["name"] in names or i["id"] == file_id) and drive.saver(i)] if working else []
    item = max(same, key=lambda i: str(i.get("modifiedTime") or ""), default=None)
    seen = {*_record(draft.parent).get(made.name, {}).values(), version(made.read_bytes()) if made.is_file() else ""}
    return None if item is None or item.get("md5Checksum") in seen else item


def read(found: drive.Drive, item: dict[str, Any], draft: Path) -> Edits:
    """Put what people changed in a draft's Word file into the draft, and keep their file as this PC's copy. When the copy
    here is not the one they started from, a step having remade it since, nothing can be told apart, and nothing is read."""
    made = draft.with_suffix(".docx")
    ours = made.read_bytes() if made.is_file() else b""
    known = _record(draft.parent).get(made.name, {}).get("known")
    if not ours or known and known != version(ours):
        raise ValueError("the draft was made again here after that file was uploaded")
    theirs, text = found.download(item["id"]), draft.read_text(encoding="utf-8")
    merged, changes, missed = merge(text, ours, theirs)
    if merged != text:
        draft.write_text(merged, encoding="utf-8")
    made.write_bytes(theirs)
    remember(made, known=version(theirs), read=version(theirs))
    return Edits(draft.name, drive.saver(item), str(item.get("modifiedTime") or ""), str(item.get("webViewLink") or ""), changes, missed,
                 max(0, _count(theirs, "word/comments.xml", "w:comment") - _count(ours, "word/comments.xml", "w:comment")),
                 max(0, _count(theirs, "word/document.xml", "w:drawing", "w:pict") - _count(ours, "word/document.xml", "w:drawing", "w:pict")),
                 sum(max(0, count_dashes(c["after"]) - count_dashes(c["before"])) for c in changes))


def _count(data: bytes, part: str, *tags: str) -> int:
    """How many of some elements a part of a Word file holds."""
    with zipfile.ZipFile(io.BytesIO(data)) as held:
        text = held.read(part).decode("utf-8", "replace") if part in held.namelist() else ""
    return sum(len(re.findall(rf"<{tag}[ />]", text)) for tag in tags)


def theirs(made: Path) -> bool:
    """Whether this PC's copy of a Word file is the one people saved, which the worker read and did not make again."""
    return made.is_file() and _record(made.parent).get(made.name, {}).get("read") == version(made.read_bytes())
