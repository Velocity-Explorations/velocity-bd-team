"""The Color Team Review (PRO-975): one report of what each color team checked, what it found at each look, what changed
because of it and how it ended, put together from what every attempt at its step saved. It asks the model nothing.

    add(ctx, result)   # at the end of a step that ends with a color team: the report in the pursuit's folder, and its
                       # text in the step's content for the page

The worker calls it after Alignment, the Outline, Reviews and Final checks, so the report is there from the first team's
review on and complete once the White glove has finished. Each time replaces the one before it.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from drafting.facts import claims_without_a_fact
from drafting.steps import StepContext, StepResult, check_said, draft_title, gate_findings, glove_findings, person_item, strings, waiting_for
from ledger import queries as lq
from ledger.db import now_iso

FILE, TITLE = "color_team_review.md", "Color Team Review"
OWN_WORDS = 2_600          # how much of a team's own review its final analysis quotes; the whole review is its own file
# The parts of a review that sum it up, by their headings: the opening always counts.
SUMS_UP = re.compile(r"\b(overall|summary|bottom line|verdict|conclusion|no-bid|no surviving|not counted|only a person|clears each)\b", re.I)
RED_CODES = ("evaluator_1", "evaluator_2")
GOLD_WORDS = {"submit": "Submit", "fix_first": "Fix first", "no_bid": "No-bid"}
TASK_ORIGINS = ("outline", "reviews", "condition", "final")   # what the teams, the gate and Final checks left for people


@dataclass(frozen=True)
class Team:
    """A color team as the report tells it: its gate, the step it ends, what it reads, what it is for, and its files."""
    gate: str
    step: str
    name: str
    reads: str
    does: str
    files: tuple[str, ...]


TEAMS = (
    Team("blue", "alignment", "Blue team", "the win themes",
         "It keeps a win theme only when this buyer's evaluators could record it as a strength against a stated factor, with Velocity's "
         "evidence behind it.", ("blue_team_review.md",)),
    Team("pink", "outline", "Pink team", "the plan",
         "It checks the outline before anyone writes: every requirement has a home, every section fits its share of the pages, and "
         "every theme sits where it is scored.", ("pink_team_review.md",)),
    Team("red", "reviews", "Red team", "the full draft",
         "Two evaluators score the draft as the buyer would, on the call's own factors and scale. A deficiency makes the proposal "
         "unawardable until it is fixed.", ("review_1.md", "review_2.md")),
    Team("gold", "reviews", "Gold team", "whether to submit",
         "It weighs what the reviews found, the rules that can stop the bid and the time left into one recommendation. It gives no "
         "new score. Velocity leadership reads the draft before it.", ("gold_team_review.md", "review_3.md")),
    Team("white_glove", "final", "White glove", "what the evaluator will receive",
         "It checks the final version as the government will open it: the volumes, forms, page counts and markings, and the portal's "
         "steps. It changes nothing itself: what it finds is for whoever submits, or for the next round when the draft goes back.",
         ("white_glove_review.md",)),
)


def _block(content: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    return content[key] if isinstance(content.get(key), Mapping) else {}


def _items(value: Any) -> list[Mapping[str, Any]]:
    return [i for i in value if isinstance(i, Mapping)] if isinstance(value, list) else []


def _scored(content: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The evaluators' finished passes, who score as the Red team."""
    return [p for p in _items(content.get("passes")) if p.get("code") in RED_CODES and p.get("status") == "done"]


def found_by(gate: str, content: Mapping[str, Any]) -> list[str] | None:
    """What a team found at a look, a line each, with what a person must do where no text can fix it; None when the content
    holds no review from it."""
    if gate == "blue":
        return gate_findings("alignment", content)[1] if _block(content, "blue_team") else None
    if gate == "pink":
        _, text, person = gate_findings("outline", content)
        return [*text, *person] if _block(content, "pink_team") else None
    if gate == "red":
        lines = []
        for passed in _scored(content):
            for rating in _items(passed.get("ratings")):
                waits = waiting_for(rating.get("waiting"))
                for finding in strings(rating.get("deficiencies")):
                    line = f"{rating.get('criterion')}: {finding}"
                    lines.append(person_item(line, waits[finding]) if finding in waits else line)
        return lines if _scored(content) else None
    if gate == "gold":
        gold = _block(content, "gold_team")
        waits = waiting_for(gold.get("waiting"))
        return [person_item(b, waits[b]) if b in waits else b for b in strings(gold.get("blockers"))] if gold else None
    glove = _block(content, "white_glove")
    return [person_item(line, who) if who else line for line, who in glove_findings(content)] if glove else None


def verdict(gate: str, content: Mapping[str, Any]) -> str:
    """A team's verdict in words, as the page's review rows say it."""
    found = len(found_by(gate, content) or [])
    if gate == "blue":
        kept = len(_items(_block(content, "blue_team").get("themes")))
        said = _block(content, "blue_team").get("verdict")
        if found:
            return f"{found} win {'theme' if found == 1 else 'themes'} cut, {kept} kept"
        return f"Passed, {kept} win {'theme' if kept == 1 else 'themes'} kept" if said == "pass" else "No verdict given"
    if gate == "pink":
        if found:
            return f"{found} {'gap' if found == 1 else 'gaps'}"
        return "Passed" if _block(content, "pink_team").get("verdict") == "pass" else "No verdict given"
    if gate == "red":
        return f"{found} {'deficiency' if found == 1 else 'deficiencies'}" if found else "No deficiencies"
    if gate == "gold":
        return GOLD_WORDS.get(str(_block(content, "gold_team").get("recommendation")), "No recommendation given")
    if found:
        return f"{found} to fix before submitting"
    return "Ready" if _block(content, "white_glove").get("verdict") == "ready" else "No verdict given"


def _when(iso: Any) -> str:
    """A time as the report writes it, on this PC's clock: 10 Dec 2026, 06:10."""
    try:
        at = datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return ""
    return f"{at.day} {at:%b %Y, %H:%M}"


def _after(row: Mapping[str, Any]) -> str:
    """What happened after a look: the draft went on, or the step went back, and who said so."""
    decision, who, note = row.get("decision"), str(row.get("decided_by") or ""), str(row.get("decision_note") or "").strip()
    if not decision:
        return ""
    worker = lq.by_worker(who)
    if worker:
        note = note.split(":")[0]   # how many are left and why the rounds stopped; what they are is listed above
        note = "with what it found still open" if note == "still open" else note   # as it was said before the rounds (PRO-973)
    if decision == "changes_asked":
        return f"Then it went back to the Writer{'' if worker else f', asked by {who}'}: {note.rstrip('.')}."
    if decision == "sent_back":
        return f"Then {who} sent the draft back to an earlier step: {note.rstrip('.')}."
    if decision in ("approved", "go", "go_with_conditions"):
        went = f"by itself {who.partition(' ')[2]}" if worker else f"when {who} approved it"
        return f"Then the draft went on {went}{f', {note}' if note else ''}."
    return ""


def _changes(row: Mapping[str, Any]) -> str:
    """The changes of text the reviewers proposed at a look, and what became of them, in one line."""
    changes = lq.step_changes(int(row["id"])) if row.get("id") else []
    if not changes:
        return ""
    words = {"accepted": "accepted", "edited": "edited, then accepted", "rejected": "turned down", "proposed": "still to decide"}
    counts = Counter(c["state"] for c in changes)
    return (f"The reviewers proposed {len(changes)} {'change' if len(changes) == 1 else 'changes'} of text: "
            + ", ".join(f"{counts[state]} {said}" for state, said in words.items() if counts[state]) + ".")


def _ratings(content: Mapping[str, Any]) -> list[str]:
    """Each evaluator's ratings as a table: the factor, its rating, and how many deficiencies."""
    lines: list[str] = []
    for passed in _scored(content):
        ratings = _items(passed.get("ratings"))
        if ratings:
            lines += ["", f"**{passed.get('reviewer')}**", "", "| Factor | Rating | Deficiencies |", "|---|---|---|",
                      *(f"| {_cell(r.get('criterion'))} | {_cell(r.get('rating'))} | {len(strings(r.get('deficiencies'))) or 'none'} |" for r in ratings)]
    return lines


def _cell(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("|", "/")).strip()


def _look(team: Team, row: Mapping[str, Any], n: int, of: int) -> list[str]:
    """One look of a team's: when, what a round fixed before it, its verdict, what it found, and what came of it."""
    content = lq.step_content(row)
    found = found_by(team.gate, content) or []
    when = _when(row.get("finished_at"))
    lines = ["", f"### {f'Look {n} of {of}' if of > 1 else 'What it found'}{f', {when}' if when else ''}", ""]
    fixes = _items(content.get("fixes")) if team.gate == "red" else []
    if fixes:
        fixed = [f for f in fixes if f.get("fixed") is True]
        lines += [f"Before this look, round {content.get('round')} of fixes made {draft_title(Path(str(content.get('draft') or 'draft')))}: "
                  f"{len(fixed)} of {len(fixes)} findings fixed in the text.", "",
                  *(f"- Fixed: {str(f.get('finding') or '').rstrip('. ')}. {f.get('how') or ''}".rstrip() for f in fixed), *([""] if fixed else [])]
    lines.append(f"**{verdict(team.gate, content)}.**")
    if team.gate == "red":
        lines += _ratings(content)
    if found:
        lines += ["", *(f"- {line}" for line in found)]
    after = [text for text in (_changes(row) if team.gate == "red" else "", _after(row)) if text]
    return [*lines, *(["", " ".join(after)] if after else [])]


def _checked(team: Team, content: Mapping[str, Any]) -> list[str]:
    """What a team checked against at its last look, and each check it made."""
    reviews = _scored(content) if team.gate == "red" else [_block(content, {"blue": "blue_team", "pink": "pink_team", "gold": "gold_team",
                                                                           "white_glove": "white_glove"}[team.gate])]
    lines: list[str] = []
    for review in reviews:
        who = f"{review.get('reviewer')}: " if team.gate == "red" else ""
        rules = str(review.get("rules") or "").strip()
        if rules:
            lines += ["", f"**Checked against.** {who}{rules}"]
        lines += [""] if _items(review.get("checks")) else []
        for c in _items(review.get("checks")):
            passes, said = check_said(c, len(_items(review.get("cut"))))
            lines.append(f"- {'Pass' if passes else 'Fail'}: {str(c.get('name') or '').strip()}{f', {said}' if said else ''}. "
                         f"{str(c.get('evidence') or '').strip()}".rstrip())
    return lines


def own_words(text: str) -> str:
    """What a team's own review says in sum: its opening, then the parts whose headings say they sum it up, whole
    paragraphs up to OWN_WORDS. Its title is left out, and its headings become bold lines, so they do not read as the
    report's. Empty when all it says is the verdict."""
    kept: list[str] = []
    size, sums_up = 0, True
    for part in re.split(r"\n\s*\n", text.strip()):
        part = part.strip()
        head = re.match(r"(#{1,6})\s+(.*)", part)
        if head and len(head.group(1)) == 1 and "\n" not in part:
            continue   # its title
        if head and len(head.group(1)) == 2:
            sums_up = bool(SUMS_UP.search(head.group(2)))
        if not part or not sums_up:
            continue
        part = "\n".join(f"**{line.lstrip('#').strip().strip('*')}**" if line.lstrip().startswith("#") else line for line in part.splitlines())
        if kept and size + len(part) > OWN_WORDS:
            break
        kept.append(part)
        size += len(part)
    while kept and re.fullmatch(r"\*\*[^*]+\*\*", kept[-1]):   # a heading, or a verdict, with nothing under it
        kept.pop()
    words = "\n\n".join(kept)
    return words if len(words) > 80 else ""


def _team(team: Team, looks: Sequence[Mapping[str, Any]], folder: Path, direction: str) -> list[str]:
    lines = ["", f"## {team.name}: {team.reads}", "", team.does]
    if not looks:
        return [*lines, "", "It has not reviewed this draft yet."]
    last = lq.step_content(looks[-1])
    lines += _checked(team, last)
    for n, row in enumerate(looks, start=1):
        lines += _look(team, row, n, len(looks))
    if team.gate == "blue" and direction and looks[-1].get("decision"):
        lines += ["", f"The direction that went forward: {direction}"]
    said: list[str] = []
    for name in team.files:
        path = folder / name
        words = own_words(path.read_text(encoding="utf-8")) if path.is_file() else ""
        if words:
            who = (next((str(p.get("reviewer")) for p in _scored(last) if f"review_{p.get('pass')}.md" == name), "") if team.gate == "red"
                   else "Velocity leadership" if name == "review_3.md" else "")
            said += ["", *([f"**{who}**", ""] if who else []), words, "", f"*From {path.with_suffix('.docx').name}, which has the whole review.*"]
    return [*lines, *(["", "### Its final analysis, in its own words", *said] if said else [])]


def _claims(latest: Mapping[str, Mapping[str, Any]], folder: Path) -> list[str]:
    """The claims the newest facts check found no fact for; from its notes, when its step was saved before 10 Dec 2026."""
    for step, notes in (("final", "facts_used_final.md"), ("reviews", ""), ("compliance", "facts_used_v2.md")):
        if step in latest:
            content, path = lq.step_content(latest[step]), folder / notes
            if "unsupported" in content:
                return strings(content["unsupported"])
            if notes and path.is_file():
                return claims_without_a_fact(path.read_text(encoding="utf-8"))
    return []


def still_open(steps: Sequence[Mapping[str, Any]], checklist: Sequence[Mapping[str, Any]], folder: Path) -> dict[str, Any]:
    """What is still open in a draft: the findings its text could fix, from the last Red and Gold team look, the claims the
    newest facts check found no fact for, the tasks the teams, the gate and Final checks left for people, and the final
    version's placeholders by kind. The report lists it and the Slack notice counts it; the page's lib/needs.ts reads the
    same from the steps (PRO-974)."""
    latest = {row["step"]: row for row in steps if row.get("content")}
    reviews, final = lq.step_content(latest.get("reviews") or {}), lq.step_content(latest.get("final") or {})
    return {"findings": gate_findings("reviews", {**reviews, "unsupported": []})[1], "claims": _claims(latest, folder),
            "tasks": [i for i in checklist if i["origin"] in TASK_ORIGINS and not i["done"]],
            "placeholders": dict(Counter(str(p.get("kind")) for p in _items(final.get("placeholders"))).most_common())}


def open_counts(found: Mapping[str, Any]) -> list[str]:
    """How much of each kind is still open, in words, leaving out what there is none of."""
    text, claims, tasks, left = len(found["findings"]), len(found["claims"]), len(found["tasks"]), sum(found["placeholders"].values())
    return [said for n, said in (
        (text, f"{text} {'finding' if text == 1 else 'findings'} in the text"),
        (claims, f"{claims} {'claim' if claims == 1 else 'claims'} with no fact behind {'it' if claims == 1 else 'them'}"),
        (tasks, f"{tasks} {'task' if tasks == 1 else 'tasks'} for a person"),
        (left, f"{left} {'placeholder' if left == 1 else 'placeholders'} to fill")) if n]


def _open_lines(found: Mapping[str, Any]) -> list[str]:
    """What is still open, once, as the report lists it."""
    lines: list[str] = []
    if found["findings"]:
        lines += ["", "### In the text, from the last Red and Gold team look", "", *(f"- {line}" for line in found["findings"])]
    if found["claims"]:
        lines += ["", "### Claims with no fact behind them", "", *(f"- {claim}" for claim in found["claims"])]
    if found["tasks"]:
        lines += ["", "### For a person, from the submission checklist", "", "| What | Who | By |", "|---|---|---|",
                  *(f"| {_cell(i['text'])} | {_cell(i['owner']) or 'nobody yet'} | {i['due_date'] or 'no date'} |" for i in found["tasks"])]
    left = found["placeholders"]
    if left:
        kinds = ", ".join(f"{n} {kind}" for kind, n in left.items())
        lines += ["", f"The final version has {sum(left.values())} placeholders to fill: {kinds}."]
    return lines


def _reviewers_changes(steps: Sequence[Mapping[str, Any]]) -> list[str]:
    """Every change of text the reviewers made, by section, with why and who proposed it; those turned down apart."""
    names = {"evaluator_1": "External evaluator", "evaluator_2": "Second independent evaluator", "leadership": "Velocity leadership"}
    changes = [c for row in steps if row["step"] == "reviews" and row.get("id") for c in lq.step_changes(int(row["id"]))]

    def listed(heading: str, states: tuple[str, ...]) -> list[str]:
        mine = [c for c in changes if c["state"] in states]
        return ["", f"### {heading}, {len(mine)}", "",
                *(f"- {c['section'] or 'The draft'}: {str(c['reason'] or 'no reason given').rstrip('. ')}. ({names.get(c['reviewer'], c['reviewer'])})"
                  for c in mine)] if mine else []

    lines = [*listed("Put in the draft", ("accepted", "edited")), *listed("Turned down", ("rejected",)), *listed("Still to decide", ("proposed",))]
    return ["", "## The changes the reviewers proposed", *lines] if lines else []


def build(title: str, steps: Sequence[Mapping[str, Any]], checklist: Sequence[Mapping[str, Any]], folder: Path, now: str,
          direction: str = "") -> tuple[str, int]:
    """The report's text, in Markdown, and how many of the teams have reviewed the draft."""
    looks = {team.gate: [row for row in steps if row["step"] == team.step and row.get("content")
                         and found_by(team.gate, lq.step_content(row)) is not None] for team in TEAMS}
    done = sum(1 for team in TEAMS if looks[team.gate])
    found = still_open(steps, checklist, folder)
    still, counts = _open_lines(found), open_counts(found)
    again = any(len(rows) > 1 for rows in looks.values())
    gold = verdict("gold", lq.step_content(looks["gold"][-1])) if looks["gold"] else ""
    lines = [f"# {TITLE}", "", f"**{title}**", "",
             f"Put together on {_when(now)} from what each team saved. {done} of {len(TEAMS)} teams have reviewed this draft.",
             "", "## Where the proposal stands", "",
             (f"**The Gold team recommends: {gold[0].lower() + gold[1:]}.**" if gold in GOLD_WORDS.values() else "The Gold team has made no recommendation yet.")
             + (f" Still open: {', '.join(counts)}." if counts else " Nothing is listed as still open."),
             "", *(["| Team | What it read | Looks | Found at first | Found at last | Verdict |", "|---|---|---|---|---|---|"] if again
                   else ["| Team | What it read | Found | Verdict |", "|---|---|---|---|"])]
    for team in TEAMS:
        rows = looks[team.gate]
        each = [len(found_by(team.gate, lq.step_content(row)) or []) for row in rows]
        cells = ([len(rows), each[0], each[-1]] if again else [each[0]]) if rows else (["none yet", "", ""] if again else [""])
        said = verdict(team.gate, lq.step_content(rows[-1])) if rows else "Has not reviewed it yet"
        lines.append(f"| {team.name} | {team.reads} | {' | '.join(str(c) for c in cells)} | {said} |")
    if still:
        lines += ["", "## What is still open", *still]
    for team in TEAMS:
        lines += _team(team, looks[team.gate], folder, direction.strip())
    lines += _reviewers_changes(steps)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n", done


def add(ctx: StepContext, result: StepResult) -> None:
    """Put the report together at the end of a step that ends with a color team, with the step's own review as its newest
    look: the file joins the step's files, and the text its content, where the page reads it."""
    now = now_iso()
    mine = {**ctx.step, "content": json.dumps(result.content), "finished_at": now, "decision": None}
    steps = [mine if row["id"] == ctx.step["id"] else row for row in lq.pursuit_steps(ctx.pursuit["id"])]
    text, done = build(str(ctx.record.call.get("title") or ctx.record.call["id"]), steps, lq.checklist(ctx.pursuit["id"]), ctx.work_dir, now,
                       str((lq.get_pursuit(ctx.pursuit["id"]) or {}).get("direction") or ""))
    result.files = [*(result.files or []), ctx.save(FILE, text, TITLE)]
    result.content = {**(result.content or {}), "color_team_review": {"text": text, "done": done, "of": len(TEAMS)}}
