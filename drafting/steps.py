"""What every workspace step's work has to hand (PRO-577, PRO-578): its context, its result, and the
helpers for prompts, the model's reply and the step's files.

A step is a function `run(ctx: StepContext) -> StepResult`. It asks the model through `ctx.ask`,
which the worker meters and can stop, saves its documents with `ctx.save`, and returns the key
points for the step's card (PW4), the files it saved, and what the page shows beyond them. Every
document is saved with its en and em dashes replaced (David's no-dash rule).
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from drafting import word
from drafting.company import profile
from drafting.inputs import CallRecord, call_facts
from drafting.prompts import Prompt
from ledger import queries as lq

JSON_BLOCK = re.compile(r"```json\s*(.*?)```", re.S | re.I)
EN_DASH, EM_DASH = chr(0x2013), chr(0x2014)
DASH = f"[{EN_DASH}{EM_DASH}]"
DRAFT_NAME = re.compile(r"draft_v(\d+)(?:\.(\d+))?\.md")   # draft_v2.md, and draft_v2.1.md for the first round of fixes to it (PRO-973)
PLACEHOLDER = re.compile(r"\[(PERSON WRITES|NEEDS INPUT|NEEDS FACT|NEEDS EVIDENCE)\b[^\]]*\]", re.I)
# Any other bracketed note that opens with a capitalized word, such as [CONFIRM ...], [UNVERIFIED] or [DATE]:
# a model sometimes leaves open items in its own words, and they must not pass a gate as nothing left.
OTHER_NOTE = re.compile(r"\[(?!(?:PERSON WRITES|NEEDS INPUT|NEEDS FACT|NEEDS EVIDENCE)\b)[A-Z]{2,}(?:[ -][A-Z]{2,})*\b[^\]]{0,1000}\](?!\()")
# A title-page field still pointing at its fact, such as [F-03: CAGE] (drafting/company.yaml): left unfilled, it is open.
FACT_POINTER = re.compile(r"\[F-\d+[a-z]?:[^\]]*\]")

HOW_IT_RUNS = """How this step runs here:
- You cannot open web pages, sign in to portals or download files. Everything known about the call is in this request: its own files, when the team has them, come first under THE CALL'S FILES, and the rest is in the message. Where a task needs a page, a login or a file that is not there, say so plainly and name what the owner should fetch and put in the draft's 00_solicitation folder on Drive. Never guess what such a page or file says.
- Write the document in Markdown, starting with its heading. The worker saves it in the pursuit's folder and makes the Word file, so leave file names to it.
- The dashboard asks the owner this step's question for you, so do not end with a question.
- Never use an em dash or an en dash.
"""
AFTER_DOCUMENT = "- After the document, add one fenced json block with these fields, and nothing after it:\n"
JSON_ONLY = "- Reply with one fenced json block with these fields and nothing else; the worker writes the document from it:\n"


@dataclass
class StepResult:
    summary: str
    files: list[dict[str, str]] = field(default_factory=list)
    content: dict[str, Any] = field(default_factory=dict)


@dataclass
class StepContext:
    pursuit: dict[str, Any]
    step: dict[str, Any]
    record: CallRecord
    work_dir: Path
    ask: Callable[[Prompt, str, int], str]                 # one metered model call: prompt, label, max tokens
    progress: Callable[[Mapping[str, str]], None]          # task states while the step works (PW6)
    previous: dict[str, Any] | None = None                 # the attempt before this one
    today: date = field(default_factory=date.today)
    word_format: word.Format = word.DEFAULT                # the solicitation's format, from Requirements and checklist
    phases: Callable[[int], None] = lambda calls: None     # how many model calls the step will make, once it knows (PRO-927)
    kept: Path | None = None                               # the final version, kept as a numbered draft when it was sent back (PRO-976)
    last_text: str = ""                                    # what a First draft sent back works from: the newest draft, not its own
    edited: bool = False                                   # whether people changed the draft this step made, asked to make it again (PRO-983)

    @property
    def note(self) -> str:
        """What the owner asked to change, on an attempt queued by Ask for changes."""
        return (self.step.get("request_note") or "").strip()

    @property
    def sent_back(self) -> bool:
        """Whether the step goes on from the newest draft: the owner sent the draft back to it after approving it (PRO-976), or
        asked for changes to a version people have edited since, whose edits would be lost with it (PRO-983). Otherwise it makes
        the version that waited again, from what it read the last time."""
        return bool(self.note) and ((self.previous or {}).get("state") == "approved" or self.edited)

    def earlier(self, name: str) -> str:
        """A document an earlier step saved in the pursuit's folder, whole, or empty. Cut at 25,000 or 30,000 characters, the
        requirements analysis lost its last section, the keywords the Compliance check checks against (PRO-978)."""
        path = self.work_dir / name
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def save(self, name: str, text: str, label: str) -> dict[str, str]:
        """Save a document to the pursuit's folder, dashes replaced; the file entry for pursuit_steps.files."""
        self.work_dir.mkdir(parents=True, exist_ok=True)
        (self.work_dir / name).write_text(fix_dashes(text).rstrip() + "\n", encoding="utf-8")
        return self.entry(name, label)

    def entry(self, name: str, label: str) -> dict[str, str]:
        """A saved file's entry for pursuit_steps.files, with its Word file written beside it in the
        solicitation's format; a rule is a page break in drafts only. Local until Drive (phase 6b), so the
        entry carries the paths under data/drafting/pursuits/."""
        path = self.work_dir / name
        found = {"name": label, "local": f"{self.work_dir.name}/{name}"}
        if path.suffix == ".md" and path.exists():
            saved = word.to_docx(path.read_text(encoding="utf-8"), path.with_suffix(".docx"), self.word_format,
                                 page_breaks=name.startswith("draft"))
            found["word"] = f"{self.work_dir.name}/{saved.name}"
        return found

    def redo_block(self) -> str:
        """For a step that came back, by Ask for changes or by the worker in Auto (PRO-970): the note, what its color team
        found in the last version, and that version, to go after a prompt."""
        if not self.note:
            return ""
        before = self.last_text or previous_document(self.previous)
        team, found, person = gate_findings(self.step["step"], previous_content(self.previous))
        parts = ["\n\n---\n\nYOUR LAST VERSION CAME BACK FOR CHANGES\n" + self.note]
        if self.step["step"] in REDONE_STEPS:
            if found:
                parts.append(f"WHAT THE {team.upper()} FOUND IN IT. Fix each one; where a fix needs a fact nobody has given, leave a "
                             "[NEEDS FACT: ...] placeholder.\n" + "\n".join(f"- {line}" for line in found))
            if person:
                parts.append("WHAT WAITS FOR A PERSON. Nobody can fix these in the text: leave a [NEEDS FACT: ...] or [NEEDS INPUT: ...] "
                             "placeholder for each.\n" + "\n".join(f"- {line}" for line in person))
        if before:
            parts.append("YOUR LAST VERSION\n" + before)
        return "\n\n".join(parts)


def previous_content(previous: Mapping[str, Any] | None) -> dict[str, Any]:
    if not previous or not previous.get("content"):
        return {}
    try:
        content = json.loads(previous["content"]) if isinstance(previous["content"], str) else previous["content"]
    except ValueError:
        return {}
    return content if isinstance(content, dict) else {}


def previous_document(previous: Mapping[str, Any] | None) -> str:
    return str(previous_content(previous).get("document") or "")


# The steps whose color team's findings go back to the Writer, up to three times in Auto (PRO-970, PRO-973). Alignment and
# the Outline are done again with what their team found; Reviews has a fixing pass of its own, since it reads the draft and
# does not write it. What the White glove finds is for whoever submits.
REDONE_STEPS = ("alignment", "outline")
ROUND_STEPS = (*REDONE_STEPS, "reviews")


NEEDS_PERSON = ". Needs a person: "


def person_item(finding: str, person: Any) -> str:
    """A finding no change to the text can fix, with what only a person can give, decide or do (PRO-973)."""
    return f"{finding.rstrip('. ')}{NEEDS_PERSON}{str(person).strip()}"


def needs_person(value: Any) -> str:
    """What a review says only a person can do about a finding, or empty when the text can fix it."""
    text = str(value or "").strip()
    return "" if text.lower() in ("", "null", "none", "n/a", "false", "no") else text


def waiting_for(found: Any) -> dict[str, str]:
    """The findings a review marked as waiting for a person, each with what that person must do."""
    return {str(w.get("finding") or "").strip(): str(w.get("person") or "").strip()
            for w in found if isinstance(w, Mapping)} if isinstance(found, list) else {}


def gate_findings(step: str, content: Mapping[str, Any]) -> tuple[str, list[str], list[str]]:
    """The color team at the end of a step, what it found that the step's text can fix, and what waits for a person, a
    line each: the themes the Blue team cut; the Pink team's gaps; the evaluators' deficiencies, the Gold team's blockers
    and the claims the facts check found no fact for; what the White glove would fix. Nothing for a step without a team, or
    a review nobody could read. A review from before PRO-973 marks nothing as waiting for a person."""
    def block(key: str) -> Mapping[str, Any]:
        return content[key] if isinstance(content.get(key), Mapping) else {}

    def each(found: Any) -> list[Mapping[str, Any]]:
        return [i for i in found if isinstance(i, Mapping)] if isinstance(found, list) else []

    def said(i: Mapping[str, Any], key: str) -> str:
        return str(i.get(key) or "").strip()

    text: list[str] = []
    person: list[str] = []

    def add(line: str, who: str) -> None:
        if line.strip(" :"):
            (person if who else text).append(person_item(line, who) if who else line)

    if step == "alignment":
        for i in each(block("blue_team").get("cut")):
            add(f"{said(i, 'theme')}: {said(i, 'why') or 'no reason given'}", "")
        return "Blue team", text, person
    if step == "outline":
        for i in each(block("pink_team").get("gaps")):
            add(f"{said(i, 'requirement')} ({said(i, 'section') or 'no section named'}): {said(i, 'why') or 'no reason given'}", said(i, "person"))
        return "Pink team", text, person
    if step == "reviews":
        for passed in each(content.get("passes")):
            for rating in each(passed.get("ratings")):
                waits = waiting_for(rating.get("waiting"))
                for finding in strings(rating.get("deficiencies")):
                    add(f"{said(rating, 'criterion')}: {finding}".lstrip(": "), waits.get(finding, ""))
        waits = waiting_for(block("gold_team").get("waiting"))
        for finding in strings(block("gold_team").get("blockers")):
            add(finding, waits.get(finding, ""))
        for claim in strings(content.get("unsupported")):
            add(f"No fact behind this claim: {claim}", "")
        return "Red and Gold teams", text, person
    if step == "final":
        return "White glove", text, [line for line, _ in glove_findings(content)]
    return "", text, person


def glove_findings(content: Mapping[str, Any]) -> list[tuple[str, str]]:
    """What the White glove would fix, each with what only a person can do about it, or empty when the text can fix it. All
    of it is for whoever submits, until the draft is sent back to its Reviews (PRO-976)."""
    glove = content.get("white_glove")
    found = glove.get("findings") if isinstance(glove, Mapping) else None
    lines = [(f"{str(f.get('item') or '').strip()}: {str(f.get('fix') or '').strip()}".strip(": "), str(f.get("person") or "").strip())
             for f in found if isinstance(f, Mapping)] if isinstance(found, list) else []
    return [(line, person) for line, person in lines if line]


# ------------------------------------------------------------------------------ prompts

def skill_part(skill: Path, heading: str) -> str:
    """A skill's section, from its heading up to the rule before the next one."""
    text = skill.read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.find("\n---\n", start)
    return text[start:end if end >= 0 else len(text)].strip()


def system_prompt(role: str, label: str, workflow: str, instructions: str, spec: str, json_only: bool = False) -> str:
    """A workspace step's system prompt: who the model is, the skill's part for the step, how the step runs
    here, and the json block the worker reads."""
    company = profile()
    return (f"You are {role} at {company.get('company_name', 'Velocity Explorations')}. You run one step of the proposal "
            f"workspace on the BD Team dashboard, for a call the team chose to pursue: {label}.\n\n"
            f"Your instructions for this step, from Velocity's {workflow} workflow:\n\n"
            f"{instructions}\n\n{HOW_IT_RUNS}{JSON_ONLY if json_only else AFTER_DOCUMENT}{spec}")


def user_prompt(ctx: StepContext, *sections: tuple[str, str], redo: bool = True) -> str:
    """The call and the dashboard's record, then each earlier document that has text, then a redo's note. A round of fixes
    at Reviews says what came back in sections of its own, so it leaves the note out (PRO-973)."""
    parts = [call_facts(ctx.record, ctx.today)]
    for title, text in sections:
        if text.strip():
            parts += ["", title, text.strip()]
    return "\n".join(parts) + (ctx.redo_block() if redo else "")


# ------------------------------------------------------------------------- the reply

def _counted(value: Any) -> list[int] | None:
    """How many passed and how many there are, when a review gives both and they can be."""
    if isinstance(value, list) and len(value) == 2 and all(isinstance(n, int) and not isinstance(n, bool) for n in value) and 0 <= value[0] <= value[1]:
        return value
    return None


def gate_checks(data: Mapping[str, Any]) -> dict[str, Any]:
    """What a color team gate checked against and each check it made (layout v2, assumption A1, David, 8 Dec 2026): the
    rules in one line, and up to 12 checks, each its name, whether it passed and its evidence, and how many passed it before
    the Blue team's cuts and after them (PRO-965). Anything malformed is dropped, and a reply that gives neither adds
    nothing, so reviews saved before read the same."""
    found: dict[str, Any] = {}
    rules = str(data.get("rules") or "").strip()
    if rules:
        found["rules"] = rules[:600]
    checks = []
    for item in data.get("checks") if isinstance(data.get("checks"), list) else []:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip()
        if not name or not isinstance(item.get("pass"), bool):
            continue
        counts = {when: n for when in ("before", "after") if (n := _counted(item.get(when)))}
        checks.append({"name": name[:160], "pass": item["pass"], "evidence": str(item.get("evidence") or "").strip()[:500],
                       **(counts if len(counts) == 2 else {})})
    if checks:
        found["checks"] = checks[:12]
    return found


def check_said(check: Mapping[str, Any], cut: int) -> tuple[bool, str]:
    """Whether what a gate kept passes a check, and the check before and after its cuts in words, empty where there is nothing
    to say of them (PRO-965). What the Blue team keeps passes by its own rules, so one from before it gave counts does too,
    whatever it said of the themes as they came. The dashboard's checkSaid reads the same (lib/workspace.ts)."""
    before, after = _counted(check.get("before")), _counted(check.get("after"))
    if before and after:
        (held, of), (still, kept) = before, after
        if not cut:
            return still == kept, f"{still} of {kept} pass"
        fails = kept - still
        ends = ("none was kept" if not kept else f"the {kept} kept {'passes' if kept == 1 else 'all pass'}" if not fails
                else "the 1 kept fails" if kept == 1 else f"{fails} of the {kept} kept {'fails' if fails == 1 else 'fail'}")
        return kept > 0 and not fails, f"{held} of {of} before the cuts; {ends}"
    if cut and check.get("pass") is not True:
        counted = re.match(r"\d+ of \d+\b", str(check.get("evidence") or ""))
        return True, f"{f'{counted.group(0)} before' if counted else 'judged before'} the cuts; what it kept passes"
    return check.get("pass") is True, ""


CUT = "Leave out what the Blue team cut:"
DIRECTION_CHARS = 2000   # what the workspace's direction box holds


def cut_themes(content: Mapping[str, Any]) -> list[str]:
    """The themes the Blue team cut, from what the Alignment step saved."""
    review = content.get("blue_team")
    cut = review.get("cut") if isinstance(review, Mapping) else None
    return [str(c["theme"]).strip() for c in cut if isinstance(c, Mapping) and str(c.get("theme") or "").strip()] if isinstance(cut, list) else []


def leave_out(direction: str, cut: Sequence[str], limit: int = DIRECTION_CHARS) -> str:
    """A direction that names the themes the Blue team cut, for the later steps to leave out, in `limit` characters. One that
    does already stays as it is."""
    stop = "" if direction.endswith((".", "!", "?")) else "."
    said = f"{stop} {CUT} {'; '.join(theme.rstrip('. ') for theme in cut)}." if direction and cut and CUT not in direction else ""
    return direction[:limit - len(said)] + said


def titled(document: str, title: str) -> str:
    """A review that opens with its heading, and what it put above one, its verdict, under it."""
    head = re.search(r"^# .+$", document, re.M)
    if head is None:
        return f"# {title}\n\n{document.strip()}"
    above = document[:head.start()].strip()
    return "\n\n".join([head.group(0).strip(), above, document[head.end():].strip()]) if above else document


def split_reply(text: str) -> tuple[str, dict[str, Any]]:
    """The document and the data the model put in its last fenced json block. A reply that is only JSON
    gives no document; a block that does not parse gives no data and leaves the text alone."""
    found = list(JSON_BLOCK.finditer(text))
    if not found:
        try:
            data = json.loads(text)
        except ValueError:
            return text.strip(), {}
        return "", data if isinstance(data, dict) else {}
    last = found[-1]
    try:
        data = json.loads(last.group(1))
    except ValueError:
        return text.strip(), {}
    document = (text[:last.start()] + text[last.end():]).strip()
    return document, data if isinstance(data, dict) else {}


def bullets(points: Any, limit: int = 6) -> str:
    """The step card's key points as a short list."""
    items = [str(p).strip() for p in points if str(p).strip()] if isinstance(points, list) else []
    return "\n".join(f"- {p}" for p in items[:limit])


def first_lines(document: str, limit: int = 3) -> str:
    """Key points when the model gave none: the document's first lines of prose."""
    lines = [line.strip() for line in document.splitlines() if line.strip() and not line.lstrip().startswith(("#", "|", "-"))]
    return "\n".join(f"- {line}" for line in lines[:limit])


def points(data: Mapping[str, Any], document: str) -> str:
    return bullets(data.get("key_points")) or first_lines(document)


def iso_date(value: Any) -> str | None:
    """A YYYY-MM-DD string, or None."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


def strings(value: Any) -> list[str]:
    return [str(v).strip() for v in value if str(v).strip()] if isinstance(value, list) else []


def choice(value: Any, allowed: tuple[str, ...]) -> str | None:
    return value if isinstance(value, str) and value in allowed else None


# ---------------------------------------------------------------------------- drafts

def fix_dashes(text: str) -> str:
    """En and em dashes replaced: a range of numbers reads "to", a dash opening a line becomes a hyphen,
    and any other becomes a comma."""
    text = re.sub(rf"(\d)\s*{DASH}\s*(\d)", r"\1 to \2", text)
    text = re.sub(rf"^(\s*){DASH}\s*", r"\1- ", text, flags=re.M)
    return re.sub(rf"\s*{DASH}\s*", ", ", text)


def count_dashes(text: str) -> int:
    return len(re.findall(DASH, text))


def numbered_drafts(work_dir: Path) -> list[Path]:
    """The pursuit's numbered drafts, newest first: v3, then each round of fixes to v2 (v2.2, v2.1; PRO-973), v2, v1."""
    found = [(match, path) for path in work_dir.glob("draft_v*.md") if (match := DRAFT_NAME.fullmatch(path.name))]
    return [path for match, path in sorted(found, key=lambda f: (int(f[0].group(1)), int(f[0].group(2) or 0)), reverse=True)]


def latest_draft(work_dir: Path) -> Path | None:
    """The newest draft in the pursuit's folder: the final version, then the numbered ones."""
    final = work_dir / "draft_final.md"
    return final if final.exists() else next(iter(numbered_drafts(work_dir)), None)


def draft_title(path: Path) -> str:
    """A draft's name in words, from its file's: Draft v2, Draft v2.1, the final version."""
    return "the final version" if path.name == "draft_final.md" else path.stem.replace("draft_", "Draft ")


# The numbered draft each step made, for a step saved before its content named it (PRO-976).
WROTE = {"draft": "draft_v1.md", "compliance": "draft_v2.md", "final": "draft_v3.md"}


def _version(name: str) -> tuple[int, int]:
    match = DRAFT_NAME.fullmatch(name)
    return (int(match.group(1)), int(match.group(2) or 0)) if match else (0, 0)


def saved_drafts(pursuit_id: int) -> list[str]:
    """The numbered drafts a pursuit's saved steps made or kept, newest first. They come from the ledger: the folder may
    also hold one from a step that was cut off."""
    names: set[str] = set()
    for step in lq.pursuit_steps(pursuit_id):
        if step["content"]:
            content = lq.step_content(step)
            names |= {str(n) for n in (content.get("draft") or WROTE.get(step["step"]), content.get("kept")) if n and DRAFT_NAME.fullmatch(str(n))}
    return sorted(names, key=_version, reverse=True)


def saved_draft(pursuit_id: int, work_dir: Path) -> Path | None:
    """The newest draft a saved step made or read, the one whose Word file people have on Drive. The folder may also hold a
    newer one, from a step that was cut off; only when no step has saved one does the folder's newest stand."""
    for step in reversed(lq.pursuit_steps(pursuit_id)):
        if step["step"] in WROTE or step["step"] == "reviews":
            made = lq.step_content(step).get("draft") or WROTE.get(step["step"]) if step["content"] else None
            path = work_dir / ("draft_final.md" if made and step["step"] == "final" else str(made or ""))
            if made and path.is_file():
                return path
    return latest_draft(work_dir)


def next_draft(pursuit_id: int, *others: Path | None) -> str:
    """The file name of the draft after the newest one, by whole numbers: draft_v1.md for the first."""
    taken = [*saved_drafts(pursuit_id), *(p.name for p in others if p is not None)]
    return f"draft_v{max((_version(name)[0] for name in taken), default=0) + 1}.md"


def next_round(path: Path) -> tuple[str, int]:
    """The file name a round of fixes to a draft gets, and the round's number: draft_v2.md gives draft_v2.1.md, 1."""
    match = DRAFT_NAME.fullmatch(path.name)
    version, n = (match.group(1), int(match.group(2) or 0)) if match else ("2", 0)
    return f"draft_v{version}.{n + 1}.md", n + 1


# ---------------------------------------------------------------------------- who does what

OWNER_WORDS = ("owner", "the owner", "proposal owner", "the proposal owner")


def owner_or(ctx: StepContext, who: Any) -> str:
    """Who a checklist item names: the draft's owner when it names nobody or only says the owner."""
    name = str(who or "").strip()
    return str(ctx.pursuit["owner"]) if not name or name.lower() in OWNER_WORDS else name


def submit_by(pursuit: Mapping[str, Any]) -> str | None:
    """The internal submit-by date from Requirements and checklist, or None."""
    try:
        return json.loads(pursuit.get("target_dates") or "{}").get("submit_by")
    except ValueError:
        return None


def placeholder_counts(text: str) -> dict[str, int]:
    """Open placeholders by kind: PERSON WRITES, NEEDS INPUT, NEEDS FACT, NEEDS EVIDENCE, and other bracketed notes."""
    counts = {"PERSON WRITES": 0, "NEEDS INPUT": 0, "NEEDS FACT": 0, "NEEDS EVIDENCE": 0, "other": 0}
    for match in PLACEHOLDER.finditer(text):
        counts[match.group(1).upper()] += 1
    counts["other"] = len(OTHER_NOTE.findall(text)) + len(FACT_POINTER.findall(text))
    return counts


def text_words(text: str) -> int:
    """The proposal's own words: placeholders, the instructions in them, are left out of the count, since filling one
    replaces its words (on 2 Nov, 92 placeholders held 1,110 of a final version's 5,320 words). Marks that only lay the
    text out, such as a table's bars and a heading's hashes, are not words (PRO-972)."""
    for pattern in (PLACEHOLDER, OTHER_NOTE, FACT_POINTER):
        text = pattern.sub(" ", text)
    return sum(1 for word in text.split() if any(c.isalnum() for c in word))


def placeholder_line(counts: Mapping[str, int]) -> str:
    found = [f"{n} {kind}" if kind != "other" else f"{n} other bracketed {'note' if n == 1 else 'notes'}"
             for kind, n in counts.items() if n]
    return f"Placeholders to fill: {', '.join(found)}" if found else "No placeholders left"


# ---------------------------------------------------------------------------- color team gates

def gate_reached(pursuit_id: int, stage: str) -> str:
    """Color team plan, step 4 (PRO-907): a built gate that finishes its review moves the draft's review stage to its
    gate, as the owner would by hand, with the worker's line in the history. Only forward: a stage already at this
    gate or later stays where the owner put it. Returns the card's line when the stage moved. The Blue team (end of
    Alignment) and the Pink team (end of Outline) call it."""
    now = (lq.get_pursuit(pursuit_id) or {}).get("review_stage")
    if now in lq.REVIEW_STAGES and lq.REVIEW_STAGES.index(now) >= lq.REVIEW_STAGES.index(stage):
        return ""
    return (f"- Review stage moved to {lq.REVIEW_STAGE_LABELS[stage]}"
            if lq.set_review_stage(pursuit_id, stage, lq.WORKER) else "")
