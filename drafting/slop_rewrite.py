"""The AI slop check rewrites what it flags, then scans again (PRO-954).

    slop = check(ctx, "draft_v1.md", solicitation, budget)

After a new draft's scan (drafting/scan.py), every passage with a finding a rewrite can fix goes to the Writer in one
call: what was marked in it, how each kind of mark is fixed, and the skill's own revision rules, read where the skill is
installed. A passage is a paragraph, a list item or a table row; a run of bold labels is the whole list. New text takes a
passage's place only when it keeps every figure, link, name and placeholder, adds none, fits the page budget and scans
better than the old text. Words people set themselves are left alone: the owner's version of a change, and what someone
typed into a draft. The scan of the result keeps, for the result page, both texts of each passage with the findings behind
it, and the verdict from before. A passage the Writer leaves with a reason is not asked about again while the facts, the
call's files and the team's material stay as they are. All of it is about the text alone (PW23).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from drafting import llm, prompts, scan, slop_gate
from drafting.company import profile
from drafting.inputs import facts_block, material_lines
from drafting.prompts import Prompt
from drafting.steps import FACT_POINTER, OTHER_NOTE, PLACEHOLDER, StepContext, fix_dashes, split_reply, text_words, user_prompt
from ledger import queries as lq

LABEL = "rewriting what the AI slop check flagged"
SYSTEM = prompts.role("line-editor")   # drafting/roles/line-editor.md
TOKENS = 16_000
ALWAYS, ONCE_FIRED = ("residue", "sourcing", "house", "proposal"), ("discourse", "lexicon")   # the tiers a rewrite can fix
WHOLE_DRAFT = ("bold_overuse", "bold_density", "headings_on_short_text")   # rules about the whole draft, which no one passage answers
BOLD_RUN = "bold_colon"
HEADING = re.compile(r"[ \t]*#{1,6}[ \t]+(.+?)[ \t#]*$")
ITEM = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]+")
TITLE_LINE = re.compile(r"[ \t]*\*\*[^*\n]+(?::\*\*|\*\*:)")   # a title block's line: a bold label, then its value
LINK = re.compile(r"https?://[^\s)\]>\"']*[^\s)\]>\"'.,;:]")   # without the sentence's own full stop
FIGURE = re.compile(r"(?<![A-Za-z0-9.,])\d+(?:[.,]\d+)*%?")
IN_WORDS = dict(zip("two three four five six seven eight nine ten eleven twelve".split(), map(str, range(2, 13))))
IN_WORDS_RE = re.compile(rf"\b({'|'.join(IN_WORDS)})\b", re.I)
WORD = re.compile(r"[A-Za-z][A-Za-z0-9]+")
NUMBERED_NAME = re.compile(r"\b[A-Z][a-z]+ (?:I|II|III|IV|V)\b")   # Phase I, Volume IV
COUNTED_PART = "day|week|month|year|page|section|table|figure|part|volume|phase|task|objective|milestone|option|step|level|TRL"
SMALL_WORDS = frozenset("a an and at by for from in of on or per the to with".split())
HARD_BREAK = re.compile(r"(?: {2,}|\\)\n")
BAR = re.compile(r"(?<!\\)\|")


SET_BY_PEOPLE = "The team set these words, so they stay until the team changes them."


class Limit(Protocol):
    """The page budget, as the writing steps hold it (drafting/write.py Budget)."""

    @property
    def words(self) -> int: ...

    def count(self, text: str) -> int: ...

    def lines(self, words_now: int | None = None, with_changes: int | None = None) -> str: ...


@dataclass(frozen=True)
class Passage:
    """Part of a draft the scan flagged: where it is, what it is, its section, its text (a list item's without the mark) and
    the findings a rewrite can fix."""
    start: int
    end: int
    kind: str
    section: str
    text: str
    found: tuple[Mapping[str, Any], ...] = field(compare=False)


@dataclass
class _Unit:
    start: int
    body: int   # where a list item's own words start, after its mark
    end: int
    kind: str
    block: int  # what stands between two blank lines


# ------------------------------------------------------------------------------ the passages

def _units(text: str) -> list[_Unit]:
    """A draft's headings, paragraphs, list items and table rows, as the scanner cuts them. Code is left out."""
    units: list[_Unit] = []
    pos, block, open_, code = 0, 0, False, False
    for line in text.splitlines(keepends=True):
        start, pos = pos, pos + len(line)
        if line.lstrip().startswith("```"):
            code, open_, block = not code, False, block + 1
        elif code:
            continue
        elif not line.strip():
            open_, block = False, block + 1
        else:
            item = ITEM.match(line)
            kind = "heading" if HEADING.match(line) else "list item" if item else "table row" if line.lstrip().startswith("|") else "paragraph"
            if kind == "paragraph" and open_:   # a line of the paragraph, the item or the row before it
                units[-1].end = pos
                continue
            if kind == "heading":
                block += 1
            units.append(_Unit(start, start + item.end() if item and kind == "list item" else start, pos, kind, block))
            open_ = kind != "heading"
            if kind == "heading":
                block += 1
    for unit in units:
        unit.end = unit.start + len(text[unit.start:unit.end].rstrip())
    return units


def _held(text: str) -> list[tuple[int, int]]:
    """Where a draft's open placeholders are, whole."""
    return [m.span() for pattern in (PLACEHOLDER, OTHER_NOTE, FACT_POINTER) for m in pattern.finditer(text)]


def _fixable(text: str, report: Mapping[str, Any]) -> list[tuple[int, Mapping[str, Any]]]:
    """Each finding a rewrite can fix, with its place in the text. A family that counts by how often it appears counts once it
    has fired. Open placeholders wait for a person, and so do marks on the words inside one."""
    families = report.get("families") or {}
    held, starts = _held(text), [0, *(m.end() for m in re.finditer("\n", text))]
    found = []
    for f in report.get("findings") or []:
        family, tier = f.get("family"), f.get("tier")
        counts = tier in ALWAYS or tier in ONCE_FIRED and bool((families.get(family) or {}).get("fired"))
        if not counts or f.get("exempt") or family == slop_gate.OPEN_FAMILY or f.get("rule") in WHOLE_DRAFT:
            continue
        place = starts[min(max(int(f.get("line") or 1), 1), len(starts)) - 1] + max(int(f.get("column") or 1), 1) - 1
        if not any(start <= place < end for start, end in held):
            found.append((place, {**f, "label": str((families.get(family) or {}).get("label") or family),
                                  "fix": str((families.get(family) or {}).get("fix") or "")}))
    return found


def _headings(text: str, place: int) -> list[str]:
    """The headings above a place in the draft."""
    return [m.group(1).replace("**", "").strip() for line in text[:place].splitlines() if (m := HEADING.match(line))]


def _title_block(text: str, unit: _Unit) -> bool:
    """Whether a paragraph is of the draft's title block: labels and their values, in one paragraph or under the title alone."""
    lines = text[unit.start:unit.end].splitlines()
    return all(TITLE_LINE.match(line) for line in lines) and (len(lines) > 1 or len(_headings(text, unit.start)) < 2)


def passages(text: str, report: Mapping[str, Any]) -> list[Passage]:
    """The passages of a draft with a finding a rewrite can fix, in order. Headings, title blocks and code are left alone."""
    units = _units(text)
    at = [(unit, f) for place, f in _fixable(text, report) if (unit := next((u for u in units if u.start <= place < u.end), None))]
    runs = {unit.block for unit, f in at if f.get("family") == BOLD_RUN}
    found: dict[tuple[int, int, str], list[Mapping[str, Any]]] = {}
    for unit, f in at:
        if unit.block in runs:
            whole = [u for u in units if u.block == unit.block]
            found.setdefault((whole[0].start, whole[-1].end, "list"), []).append(f)
        elif unit.kind != "heading" and not _title_block(text, unit):
            found.setdefault((unit.body, unit.end, unit.kind), []).append(f)
    return [Passage(start, end, kind, next(reversed(_headings(text, start)), ""), text[start:end], tuple(marks))
            for (start, end, kind), marks in sorted(found.items())]


# ------------------------------------------------------------------------------ what a rewrite must keep

def _bare(text: str) -> str:
    """The text without its placeholders and links, which are compared on their own."""
    for pattern in (PLACEHOLDER, OTHER_NOTE, FACT_POINTER, LINK):
        text = pattern.sub(" ", text)
    return text


def _figures(text: str) -> Counter[str]:
    """Each figure, as often as the text gives it: 12 laptops and 12 kits are two."""
    return Counter(FIGURE.findall(text)) + Counter(IN_WORDS[word.lower()] for word in IN_WORDS_RE.findall(text))


def _stated(figure: str, new: str, draft: str) -> bool:
    """Whether the draft has a figure for the same thing: counting the same part, such as Objective 3 or month 24, ending the
    same range, such as 3 to 5, or before the same word, such as 20 seconds. One the new text has in words alone is not
    looked up."""
    number = rf"(?<![A-Za-z0-9.,]){re.escape(figure)}(?![\d%])"
    found = list(re.finditer(rf"(?:\b({COUNTED_PART})s? |(\b\d+ to ))?{number}(?:[ -]([A-Za-z]+)(?: (\w+))?)?", new, re.I))
    for match in found:
        part, start, after, then = match.groups()
        if part and re.search(rf"\b{part}s? {number}", draft, re.I) or start and re.search(rf"\b{start}{number}", draft):
            continue
        after = f"{after} {then}" if after and then and after.lower() in SMALL_WORDS else after
        if not after or not re.search(rf"{number}[ -]{re.escape(after.removesuffix('s'))}s?\b", draft, re.I):
            return False
    return bool(found)


def _names(text: str) -> set[str]:
    """Acronyms, product names and the like, and capitalized words that do not open a sentence."""
    found = set(NUMBERED_NAME.findall(text))
    for match in WORD.finditer(text):
        word, before = match.group(0), text[:match.start()].rstrip(" \t*_\"'([")
        opens = not before or before[-1] in ".!?:;|\n>#-)"
        if any(c.isupper() or c.isdigit() for c in word[1:]) or word[0].isupper() and not opens:
            found.add(word)
    return found


def _has(text: str, name: str) -> bool:
    """Whether a text holds a name, in any case, except one with a number, such as Phase I."""
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text, 0 if " " in name else re.I))


def _same_form(passage: Passage, new: str) -> bool:
    units = _units(new)
    if passage.kind == "list":   # a run of bold labels may become sentences
        return bool(units) and "```" not in new and all(u.kind != "heading" for u in units)
    kind = "table row" if passage.kind == "table row" else "paragraph"
    return (len(units) == 1 and units[0].kind == kind and len(HARD_BREAK.findall(new)) == len(HARD_BREAK.findall(passage.text))
            and (kind == "paragraph" or len(BAR.findall(new)) == len(BAR.findall(passage.text))))


def unusable(passage: Passage, new: str, draft: str) -> str:
    """Why new text cannot take a passage's place, or empty when it can. Every figure stays in the passage; a name may go when
    the draft still has it elsewhere. A figure or a name comes in only when the draft already has it, a figure for the same
    thing."""
    old = passage.text
    if not new.strip():
        return "it was empty"
    if new == old:
        return "it changed nothing"
    if sorted(old[a:b] for a, b in _held(old)) != sorted(new[a:b] for a, b in _held(new)):
        return "it changed a placeholder"
    if sorted(LINK.findall(old)) != sorted(LINK.findall(new)):
        return "it changed a link"
    before, after = _bare(old), _bare(new)
    if lost := _figures(before) - _figures(after):
        return f"it lost the figure {min(lost)}"
    if added := {figure for figure in _figures(after) - _figures(before) if not _stated(figure, after, draft)}:
        return f"it added the figure {min(added)}"
    result = draft[:passage.start] + new + draft[passage.end:]
    if gone := [name for name in sorted(_names(before), key=len, reverse=True) if not _has(result, name)]:
        return f"it lost the name {gone[0]}"
    if came := [name for name in sorted(_names(after), key=len, reverse=True) if not _has(draft, name)]:
        return f"it added the name {came[0]}"
    if not _same_form(passage, new):
        return "it changed the passage's form"
    return "it ran longer than the passage" if text_words(new) > text_words(old) * 1.2 + 5 else ""


# ------------------------------------------------------------------------------ the Writer's pass

def _rules() -> str:
    """The skill's revision rules, read beside its scanner; empty where the skill has none. What follows its notes on agencies
    is not about rewriting."""
    folder = slop_gate.scanner_path().parent.parent / "references"
    found = [(folder / name).read_text(encoding="utf-8") for name in ("revision.md", "proposals.md") if (folder / name).is_file()]
    return "\n\n".join(text.split("\n## Agency rules", 1)[0].strip() for text in found)


def _mark(finding: Mapping[str, Any]) -> str:
    """A finding as the Writer reads it. The word lists go by one plain name, as on the page."""
    label = "overused words" if finding.get("tier") == "lexicon" else re.sub(r"\s*\([^)]*\)", "", str(finding["label"]))
    return f"- {finding.get('match')}: {label}." + (f" Fix: {finding['fix']}" if finding["fix"] else "")


def _ask(ctx: StepContext, text: str, asked: Sequence[Passage], budget: Limit | None) -> tuple[dict[int, Mapping[str, Any]], str]:
    """What the Writer answered for each passage, by its number, and why there is no answer, empty when there is one."""
    listed = "\n\n".join("\n".join([f"PASSAGE {n}, a {p.kind}" + (f" in {p.section}" if p.section else ""), "MARKED", *map(_mark, p.found),
                                    "TEXT", p.text, "END"]) for n, p in enumerate(asked, start=1))
    user = user_prompt(ctx, ("REQUIREMENTS ANALYSIS, FROM STEP 4", ctx.earlier("requirements.md")), ("THE DRAFT", text),
                       ("ITS LENGTH AGAINST THE PAGE LIMIT", budget.lines(budget.count(text)) if budget else ""),
                       ("THE REVISION RULES", _rules()), ("THE MARKED PASSAGES", listed), redo=False)
    system = SYSTEM.replace("{company_name}", profile().get("company_name", "Velocity Explorations"))
    try:
        reply = ctx.ask(Prompt(system, user), LABEL, TOKENS)
    except llm.PhaseError as exc:
        return {}, str(exc)[:200]
    _, data = split_reply(reply)
    if not isinstance(data.get("passages"), list):
        return {}, "its answer could not be read"
    return {int(p["number"]): p for p in data["passages"] if isinstance(p, dict) and str(p.get("number") or "").isdigit()}, ""


def _entry(passage: Passage, state: str, why: str, after: str | None = None) -> dict[str, Any]:
    """A passage as the result page reads it."""
    return {"section": passage.section, "kind": passage.kind, "before": passage.text, "after": after, "state": state, "why": why,
            "found": [{key: f.get(key) for key in ("label", "tier", "match")} for f in passage.found]}


def _apply(text: str, new: Mapping[Passage, str]) -> tuple[str, dict[Passage, tuple[int, int]]]:
    """The draft with each new text in its passage's place, and where each stands in it."""
    parts, spans, pos, length = [], {}, 0, 0
    for passage in sorted(new, key=lambda p: p.start):
        parts += [text[pos:passage.start], new[passage]]
        length += passage.start - pos
        spans[passage] = (length, length + len(new[passage]))
        pos, length = passage.end, length + len(new[passage])
    return "".join([*parts, text[pos:]]), spans


def _scan(draft: Path, text: str, solicitation: str) -> dict[str, Any]:
    """The scanner's report on a draft's new text, before it goes into the draft."""
    trial = draft.with_name("slop_trial.md")
    trial.write_text(text, encoding="utf-8")
    try:
        return scan.read(trial, solicitation)
    finally:
        trial.unlink(missing_ok=True)


def _sources(ctx: StepContext) -> str:
    """What a rewrite draws on besides the draft, as a short mark that changes when any of it does."""
    files = ctx.record.files.block() if ctx.record.files else ""
    return hashlib.sha256("\n".join([facts_block(ctx.record), files, *material_lines(ctx.record)]).encode("utf-8")).hexdigest()[:16]


def _kept(pursuit_id: int) -> tuple[str, dict[str, Any]]:
    """The newest scan's draft and what it says of the passages rewritten, empty without one."""
    last = lq.latest_slop_scan(pursuit_id)
    try:
        found = json.loads(last["result_json"]).get("rewrites") if last else None
    except (ValueError, AttributeError):
        found = None
    return str(last["draft_name"]) if last else "", found if isinstance(found, dict) else {}


def _plain(text: str) -> str:
    """A text's words alone, in lower case, so a mark or a dash the worker changed hides nothing."""
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _sentences(text: str) -> set[str]:
    """A text's sentences of three words or more, each as its words alone; a table row counts as one."""
    parts = [part for u in _units(text) if u.kind != "heading" for part in re.split(r"(?<=[.!?])\s+", text[u.body:u.end])]
    return {plain for part in parts if len((plain := _plain(part)).split()) > 2}


def _by_people(ctx: StepContext) -> set[str]:
    """The sentences people set in this pursuit's drafts: the owner's own version of a reviewer's change, and what someone
    typed into a draft after the worker saved it, as Check again scanned it or as it was kept when the draft went back."""
    steps, scans = lq.pursuit_steps(ctx.pursuit["id"]), lq.scanned_texts(ctx.pursuit["id"])
    saved = [(row["id"], row["step_id"], _sentences(row["text_lines"] or "")) for row in scans if row["step_id"] is not None]
    found: set[str] = set()
    for row in scans:
        if row["step_id"] is None:
            found |= _sentences(row["text_lines"] or "").difference(*(text for scan_id, _, text in saved if scan_id < row["id"]))
    kept = {s["id"]: str(name) for s in steps if (name := lq.step_content(s).get("kept"))}
    if ctx.kept:
        kept[ctx.step["id"]] = ctx.kept.name
    for step_id, name in kept.items():
        if (ctx.work_dir / name).is_file():
            text = (ctx.work_dir / name).read_text(encoding="utf-8")
            found |= _sentences(text).difference(*(before for _, by, before in saved if by < step_id))
    for look in steps:
        if look["step"] == "reviews":
            found |= {s for c in lq.step_changes(look["id"]) if c["state"] == "edited" for s in _sentences(c["edited_text"] or "")}
    return found


def carried(pursuit_id: int, draft_name: str) -> dict[str, Any]:
    """What was rewritten in a draft, for Check again to keep beside its new scan of it."""
    name, rewrites = _kept(pursuit_id)
    return {"rewrites": rewrites} if rewrites and name == draft_name else {}


def check(ctx: StepContext, name: str, solicitation: str, budget: Limit | None) -> dict[str, Any]:
    """The AI slop check on a new draft: the worker's own fixes, the scan, the flagged passages rewritten, and the scan again.
    Returns what scan.keep does, with the passages under `rewrites` when any was flagged."""
    draft, ids = ctx.work_dir / name, (ctx.pursuit["id"], ctx.step["id"])
    fixed = scan.fix(draft)
    try:
        report = scan.read(draft, solicitation)
    except slop_gate.ScanError as exc:
        return scan.not_checked(exc, fixed)
    text, sources = draft.read_text(encoding="utf-8"), _sources(ctx)
    flagged, (_, last) = passages(text, report), _kept(ctx.pursuit["id"])
    reasons = {p["before"]: p["why"] for p in last.get("passages") or [] if p["state"] == "kept"} if last.get("sources") == sources else {}
    theirs = _by_people(ctx) if flagged else set()
    reasons |= {p.text: SET_BY_PEOPLE for p in flagged if any(f" {sentence} " in f" {_plain(p.text)} " for sentence in theirs)}
    entries = {p: _entry(p, "kept", reasons[p.text]) for p in flagged if p.text in reasons}
    asked = [p for p in flagged if p not in entries]
    if not asked:
        return scan.keep(*ids, draft, report, fixed, {"rewrites": {"passages": list(entries.values()), "sources": sources}} if entries else None)
    first = scan.keep(*ids, draft, report, fixed)   # the page shows it while the Writer works
    answers, failed = _ask(ctx, text, asked, budget)
    new: dict[Passage, str] = {}
    for number, passage in enumerate(asked, start=1) if not failed else ():
        answer = answers.get(number)
        why = fix_dashes(str((answer or {}).get("why") or "").strip())
        if answer is None:
            entries[passage] = _entry(passage, "dropped", "The Writer gave no new text for it.")
        elif answer.get("keep") is True:
            entries[passage] = _entry(passage, "kept", why or "The Writer left it as it is.")
        else:
            words = scan.fix_text(str(answer.get("text") or "").strip())[0]
            words = ITEM.sub("", words, count=1) if passage.kind == "list item" and ITEM.match(words) else words
            wrong = unusable(passage, words, text)
            if not wrong:
                new[passage] = words
            entries[passage] = _entry(passage, "rewritten", why, words) if not wrong else _not_used(passage, wrong)
    while budget and new and budget.count(_apply(text, new)[0]) > max(budget.words, budget.count(text)):
        longest = max(new, key=lambda p: text_words(new[p]) - text_words(p.text))
        del new[longest]
        entries[longest] = _not_used(longest, "the page limit has no room for it")
    try:
        while new:
            result, spans = _apply(text, new)
            again = _scan(draft, result, solicitation)
            marks = [place for place, _ in _fixable(result, again)]
            worse = [p for p, (start, end) in spans.items() if sum(start <= place < end for place in marks) >= len(p.found)]
            if not worse:
                draft.write_text(result, encoding="utf-8")
                report = again
                break
            for passage in worse:
                del new[passage]
                entries[passage] = _not_used(passage, "the check found as much to fix in it")
    except slop_gate.ScanError as exc:
        failed, entries = f"the second scan did not run: {exc}", {p: e for p, e in entries.items() if e["state"] == "kept"}
    rewrites = {"before": {key: first[key] for key in ("verdict", "band", "scan_id")}, "sources": sources,
                "passages": [entries[p] for p in flagged if p in entries], **({"failed": failed} if failed else {})}
    return scan.keep(*ids, draft, report, fixed, {"rewrites": rewrites})


def _not_used(passage: Passage, why: str) -> dict[str, Any]:
    return _entry(passage, "dropped", f"The new text was not used: {why}.")


def said(slop: Mapping[str, Any]) -> str:
    """What the rewrite did, to go after the verdict on a step's card; empty when nothing was flagged for it."""
    rewrites = slop.get("rewrites") or {}
    if rewrites.get("failed"):
        return f"; nothing was rewritten ({rewrites['failed']})"
    states = [p["state"] for p in rewrites.get("passages") or []]
    new = states.count("rewritten")
    left = len(states) - new
    parts = [f"{new} {'passage' if new == 1 else 'passages'} rewritten"] if new else []
    if left:
        parts.append(f"{left}{'' if new else ' passage' if left == 1 else ' passages'} left as {'it is' if left == 1 else 'they are'}")
    return f"; {', '.join(parts)}" if parts else ""
