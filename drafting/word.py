"""Word files for the proposal workspace (PRO-579): each Markdown document the worker saves gets a .docx
beside it, in the format the solicitation sets.

    to_docx(markdown, path, Format(font="Arial", size=11, margins=1.0, spacing=1.0), page_breaks=True)

Markdown stays the working format; the Word file is what people open and what goes to Drive. The
format comes from the Requirements and checklist step (its `format`), with plain defaults (Times New
Roman 12, one-inch margins, single spacing) where the solicitation says nothing. The converter knows
the Markdown the steps write: headings, paragraphs, bullet and numbered lists, tables, quotes, code
blocks, bold, italics, inline code and links. A rule on its own line is a page break in a draft, as
the reference's formatting pass leaves them, and nothing elsewhere, where it only divides sections.
Placeholders a person must fill ([PERSON WRITES: ...], [NEEDS INPUT: ...], [NEEDS EVIDENCE: ...]) are highlighted
yellow, as the proposal-drafting skill asks.
"""
from __future__ import annotations

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.text import WD_COLOR_INDEX
from docx.oxml.ns import qn
from docx.shared import Inches, Pt

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
NUMBERED = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
TABLE_DIVIDER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
INLINE = re.compile(r"(\*\*.+?\*\*|__.+?__|\*(?!\s).+?\*|`[^`]+`|\[(?:PERSON WRITES|NEEDS [A-Z]+)\b[^\]]*\]|\[[^\]]+\]\([^)\s]+\))")
PLACEHOLDER = re.compile(r"^\[(?:PERSON WRITES|NEEDS [A-Z]+)\b", re.I)
# What a Word file cannot hold: control characters but tab and line ends, lone surrogates and U+FFFE/U+FFFF.
UNWRITABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
LINK = re.compile(r"^\[([^\]]+)\]\(([^)\s]+)\)$")


def clean(text: str) -> str:
    """Text with a space for each character a Word file cannot hold, so words on either side stay apart."""
    return UNWRITABLE.sub(" ", text)


def split(markdown: str) -> list[str]:
    """A document's lines as its Word file is made from them."""
    return clean(markdown).replace("\r\n", "\n").split("\n")


@dataclass(frozen=True)
class Format:
    font: str = "Times New Roman"
    size: float = 12.0
    margins: float = 1.0     # inches, every side
    spacing: float = 1.0     # line spacing, a multiple


DEFAULT = Format()


def format_from(found: Mapping[str, Any] | None) -> Format:
    """The format a solicitation sets, from the Requirements step's `format`; anything missing or out of a
    sensible range keeps the default."""
    found = found if isinstance(found, Mapping) else {}

    def number(key: str, low: float, high: float, default: float) -> float:
        try:
            value = float(found.get(key))
        except (TypeError, ValueError):
            return default
        return value if low <= value <= high else default

    font = str(found.get("font") or "").strip()
    return Format(font=font if 0 < len(font) <= 40 else DEFAULT.font, size=number("size", 8, 16, DEFAULT.size),
                  margins=number("margins", 0.5, 2.0, DEFAULT.margins), spacing=number("spacing", 1.0, 3.0, DEFAULT.spacing))


def _font(style: Any, fmt: Format, size: float | None = None) -> None:
    style.font.name = fmt.font
    style.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), fmt.font)
    if size:
        style.font.size = Pt(size)


def parts(text: str) -> Iterator[tuple[str, str, int]]:
    """A line of Markdown as the Word file has it: each run of words, what it is (bold, italic, code, placeholder, link or
    plain), and where its first character stands in the line."""
    at = 0
    for part in INLINE.split(text):
        start, at = at, at + len(part)
        if not part:
            continue
        if part.startswith(("**", "__")) and part.endswith(part[:2]) and len(part) > 4:
            yield part[2:-2], "bold", start + 2
        elif PLACEHOLDER.match(part):
            yield part, "placeholder", start
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            yield part[1:-1], "code", start + 1
        elif link := LINK.match(part):
            label, url = link.groups()
            yield label if label == url else f"{label} ({url})", "link", start + 1
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            yield part[1:-1], "italic", start + 1
        else:
            yield part, "plain", start


def _runs(paragraph: Any, text: str) -> None:
    """Text with its bold, italics, inline code, links and highlighted placeholders, as runs."""
    for words, kind, _ in parts(text):
        run = paragraph.add_run(words)
        if kind == "bold":
            run.bold = True
        elif kind == "italic":
            run.italic = True
        elif kind == "code":
            run.font.name = "Consolas"
        elif kind == "placeholder":
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def cells(line: str) -> list[str]:
    """A table row's cells."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


@dataclass(frozen=True)
class Block:
    """A piece of a Markdown document as its Word file has it: what it is, its lines, from the first to before the last, and
    its words without the line's own mark. A table is one block, its text left out."""
    kind: str        # heading, paragraph, bullet, numbered, quote, code, table or rule
    first: int
    last: int
    text: str = ""
    level: int = 0   # a heading's, from 1; a list item's, 1 when it is indented
    at: int = 0      # where its words start in its first line, after the mark


def blocks(lines: list[str]) -> Iterator[Block]:
    """A document's pieces in order. The lines of a paragraph are one piece, joined by spaces."""
    i, prose = 0, 0   # prose: how many lines before this one are a paragraph's

    def paragraph() -> Iterator[Block]:
        if prose:
            yield Block("paragraph", i - prose, i, " ".join(line.strip() for line in lines[i - prose:i]))

    while i < len(lines):
        line, found, last = lines[i], None, i + 1
        if line.strip().startswith("```"):
            yield from paragraph()
            prose, i = 0, i + 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                yield Block("code", i, i + 1, lines[i])
                i += 1
            i += 1
            continue
        if heading := HEADING.match(line):
            found = Block("heading", i, last, heading.group(2), len(heading.group(1)), heading.start(2))
        elif RULE.match(line):
            found = Block("rule", i, last)
        elif line.lstrip().startswith("|"):
            while last < len(lines) and lines[last].lstrip().startswith("|"):
                last += 1
            found = Block("table", i, last)
        elif item := BULLET.match(line) or NUMBERED.match(line):
            deeper = len(item.group(1).replace("\t", "    ")) >= 2
            found = Block("bullet" if BULLET.match(line) else "numbered", i, last, item.group(2), int(deeper), item.start(2))
        elif line.lstrip().startswith(">"):
            words = line[line.index(">") + 1:].strip()
            found = Block("quote", i, last, words, at=line.index(words, line.index(">") + 1))
        if found or not line.strip():
            yield from paragraph()
            prose = 0
            if found:
                yield found
        else:
            prose += 1
        i = last
    yield from paragraph()


def _table(doc: Any, lines: list[str]) -> None:
    rows = [cells(line) for line in lines if not TABLE_DIVIDER.match(line)]
    if not rows:
        return
    width = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=width)
    table.style = "Table Grid"
    for r, row in enumerate(rows):
        for c in range(width):
            paragraph = table.cell(r, c).paragraphs[0]
            _runs(paragraph, row[c] if c < len(row) else "")
            if r == 0:
                for run in paragraph.runs:
                    run.bold = True


def to_docx(markdown: str, path: Path, fmt: Format = DEFAULT, page_breaks: bool = False) -> Path:
    """Write a Markdown document as a Word file in the given format; returns its path."""
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = section.top_margin = section.bottom_margin = Inches(fmt.margins)
    normal = doc.styles["Normal"]
    _font(normal, fmt, fmt.size)
    normal.paragraph_format.line_spacing = fmt.spacing
    for level in range(1, 7):
        _font(doc.styles[f"Heading {level}"], fmt)
    lines = split(markdown)
    styles = {"bullet": "List Bullet", "numbered": "List Number", "quote": "Quote"}
    for block in blocks(lines):
        if block.kind == "heading":
            _runs(doc.add_heading(level=block.level), block.text)
        elif block.kind == "rule":
            if page_breaks:
                doc.add_page_break()
        elif block.kind == "table":
            _table(doc, lines[block.first:block.last])
        elif block.kind == "code":
            doc.add_paragraph().add_run(block.text).font.name = "Consolas"
        else:
            style = styles.get(block.kind)
            _runs(doc.add_paragraph(style=style + " 2" * block.level if style else None), block.text)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    return path

