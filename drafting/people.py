"""The words people set in a draft by hand, which the steps after them keep (PRO-954, PRO-983).

    kept = set_by(ctx)                  # each sentence, by its words alone
    if edited(pursuit_id, draft): ...   # people changed a draft since the step that made it

People set words in three ways: the owner's own version of a reviewer's change, what someone types into a draft's Word file
on Drive or into its Markdown on this PC, which a check with no step behind it scans (Check again, or the one a step makes
as it starts), and what stood in a final version when the draft went back (PRO-976). The Writer is told to keep them, the
line editor never rewrites them, and a step's card says when one is gone.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from drafting import word
from ledger import queries as lq

if TYPE_CHECKING:
    from drafting.steps import StepContext


def plain(text: str) -> str:
    """A text's words alone, in lower case, so a mark or a dash the worker changed hides nothing."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def has(text: str, sentence: str) -> bool:
    """Whether a text, as plain gives it, holds a sentence, as plain gives it."""
    return f" {sentence} " in f" {text} "


def sentences(text: str) -> dict[str, str]:
    """A draft's sentences of three words or more, each by its words alone; a table's row counts as one. Headings are left out."""
    lines, found = word.split(text), {}
    for block in word.blocks(lines):
        if block.kind == "table":
            said = [" | ".join(word.cells(line)) for line in lines[block.first:block.last] if not word.TABLE_DIVIDER.match(line)]
        elif block.kind in ("heading", "rule"):
            continue
        else:
            said = re.split(r"(?<=[.!?])\s+", block.text)
        for one in said:
            shown = "".join(words for words, _, _ in word.parts(one)).strip()
            if len((key := plain(shown)).split()) > 2:
                found.setdefault(key, shown)
    return found


def set_by(ctx: StepContext) -> dict[str, str]:
    """The sentences people set in this pursuit's drafts, by their words alone."""
    steps, scans = lq.pursuit_steps(ctx.pursuit["id"]), lq.scanned_texts(ctx.pursuit["id"])
    saved = [(row["id"], row["step_id"], sentences(row["text_lines"] or "")) for row in scans if row["step_id"] is not None]
    found: dict[str, str] = {}

    def add(text: str, *before: dict[str, str]) -> None:
        for key, sentence in sentences(text).items():
            if not any(key in earlier for earlier in before):
                found.setdefault(key, sentence)

    for row in scans:
        if row["step_id"] is None:
            add(row["text_lines"] or "", *(text for scan_id, _, text in saved if scan_id < row["id"]))
    kept = {s["id"]: str(name) for s in steps if (name := lq.step_content(s).get("kept"))}
    if ctx.kept:
        kept[ctx.step["id"]] = ctx.kept.name
    for step_id, name in kept.items():
        if (ctx.work_dir / name).is_file():
            add((ctx.work_dir / name).read_text(encoding="utf-8"), *(text for _, by, text in saved if by < step_id))
    for look in steps:
        if look["step"] == "reviews":
            for change in lq.step_changes(look["id"]):
                if change["state"] == "edited":
                    add(change["edited_text"] or "")
    return found


def edited(pursuit_id: int, draft: Path | None) -> bool:
    """Whether people have changed a draft since the step that made it."""
    if draft is None or not draft.is_file():
        return False
    made = [row["text_lines"] or "" for row in lq.scanned_texts(pursuit_id) if row["step_id"] is not None and row["draft_name"] == draft.name]
    return bool(made) and plain(made[-1]) != plain(draft.read_text(encoding="utf-8"))
