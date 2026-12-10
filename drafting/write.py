"""The steps after Go (PW11 to PW14, PRO-578): Outline, First draft, Compliance check, Reviews, Final checks
and the Submit gate, from Velocity's proposal-drafting workflow (drafting/skills/proposal_drafting.md) and
the reference pipeline's prompts, whose words stay unchanged (drafting/prompts.py).

    RUNNERS["outline"](ctx) -> StepResult

Outline, First draft and Compliance check send the reference prompt with a workspace block after it: the
owner's direction and chosen past work, the skill's part for the step, the no-dash rule, and on a redo the
owner's note. When the outline gives sections to more than one volume writer, the First draft runs each
writer in turn on its own sections and puts Draft v1 together in the outline's order (color team plan,
step 3; PRO-905). Reviews runs three reviewers in turn, who propose changes the owner decides one by one
(PW12). Final checks puts the decided changes into Draft v3, then runs the reference's last phases: the
readiness checklist, the formatting pass, the opening held for a person to write (PRO-494), the
compliance check once more as a report only, and the AI slop check (PRO-510), with the dashes replaced
before the scan. It reports eight checks in words and adds what is left to fill to the checklist (PW13).
The Submit gate checks what the skill asks before the owner submits and writes the packet: each file's
portal slot and the portal's steps (PW14). The owner submits on the portal, then chooses Mark submitted.

Drafts are numbered in the pursuit's folder: draft_v1 (First draft), draft_v2 (Compliance check),
draft_v3 (the reviewers' decided changes) and draft_final (Final checks).
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from drafting import llm, past_bids, pipeline, prompts, scan, slop_gate
from drafting.company import profile
from drafting.dates import deadline_day
from drafting.inputs import builds_on_text, call_facts, draft_inputs, hoverslam_bid, material_lines
from drafting.phases import Phase
from drafting.prompts import Prompt
from drafting.steps import (FACT_POINTER, OTHER_NOTE, PLACEHOLDER, StepContext, StepResult, bullets, count_dashes, fix_dashes, gate_checks,
                            gate_reached, latest_draft, text_words,
                            placeholder_counts, placeholder_line, points, skill_part, split_reply, strings, system_prompt,
                            user_prompt)
from ledger import queries as lq

SKILL = Path(__file__).resolve().parent / "skills" / "proposal_drafting.md"
QUESTIONS = {
    "outline": "Here is the proposed structure, page budget and the evidence it draws on. Does this look right? "
               "Any sections you want weighted differently, or evidence to add or drop?",
    "draft": "Here is the first complete draft. What are your first reactions before the compliance check and the reviews?",
    "compliance": "Here is what the compliance check found and fixed. Approve the fixes and move into the reviews?",
    "reviews": "Here is what the reviews found, as changes to decide. Accept, reject or edit each, then approve the draft.",
    "final": "The final version is saved. Here is the updated checklist, with what is complete and what is still open, "
             "and who owns each item. Tick what people have done, then go to the Submit gate.",
    "submit": "Nothing has been sent. Once you have submitted on the portal yourself, enter the confirmation number and the "
              "result expected by date, and choose Mark submitted.",
}
CORRECTION, WARNING = "❌", "⚠️"   # the reference compliance report's marks for items fixed and items to check
PLACEHOLDER_RULE = ("Keep every open item a person must close in one of four forms: [PERSON WRITES: ...] for text a person "
                    "must write in their own words, [NEEDS INPUT: ...] for files, figures or decisions that must come from "
                    "people, [NEEDS FACT: ...] for a fact about the company that VELOCITY FACTS does not hold, and "
                    "[NEEDS EVIDENCE: ...] for any other claim that needs a source. Do not write other bracketed notes such "
                    "as [CONFIRM ...], [UNVERIFIED] or [REVIEW NEEDED: ...], and keep notes to the team out of the document: "
                    "the gates count only these four forms.")
# The 4 Nov trial left every Phase I threshold to the stakeholder; the winner it was scored against set its own.
TARGETS_RULE = ("Give each success measure a starting target the proposal commits to, such as a word error rate, a latency "
                "or a translation-quality score, drawn from the solicitation, the published literature or the system's own "
                "measured record. State it as a target the work will test, never as a result already achieved, and never "
                "base one on a figure VELOCITY FACTS marks DO NOT USE. After the targets, add one [NEEDS INPUT: confirm the "
                "proposed targets with the stakeholder] for the owner, rather than leaving each target blank.")
PACKET_TOKENS = 6_000
OUTLINE_SPEC = """{"key_points": ["three to six short points for the step's card"],
 "page_limit": "the page limit, in words, or null when the call sets none",
 "pages": "the page limit as a number of pages, such as 13, or null when the call sets none",
 "sections": [{"title": "the section's number and title", "criteria": ["each evaluation criterion it answers"],
               "share": "its share of the page limit, for example 4 pages, about 1,400 words; or outside the page limit, for a part the limit does not cover, such as an abstract for a portal, a cost volume, a form or resumes",
               "pages": "that share as a number of pages, such as 4, or null for a part outside the limit",
               "writer": "who drafts it: technical (the approach, and any section no other writer owns), management (management, staffing, schedule, facilities) or past performance (relevant past work)",
               "evidence": ["the past work and evidence it draws on"]}],
 "unmapped_criteria": ["each evaluation criterion with no natural home"],
 "evidence": ["the past work and evidence the proposal draws on, for the owner to add to or drop"]}"""
PACKET_SPEC = """{"key_points": ["three to six short points for the step's card"],
 "files": [{"file": "each file to submit", "slot": "the portal slot it goes into, or how it is sent"}],
 "portal_steps": ["each step on the portal, in order"],
 "deadline": "the deadline with its time and time zone, as the call gives it"}"""


def _skill(heading: str) -> str:
    return skill_part(SKILL, heading)


def _workspace(ctx: StepContext, instructions: str = "", spec: str = "", direction: bool = True,
               placeholders: bool = False, past: str = "", budget: str = "", targets: bool = False) -> str:
    """What goes after a reference prompt in the workspace: the owner's direction and chosen past work, what people
    added (PRO-968), the past bids nearest the call, the page budget, the skill's part for the step, the
    placeholder, targets and no-dash rules, the json block to add, and on a redo the owner's note."""
    lines = ["", "", "---", "", "FOR THE PROPOSAL WORKSPACE"]
    if direction:
        lines += ["", "The owner's direction, which the proposal follows:",
                  (ctx.pursuit.get("direction") or "").strip() or "(none given)",
                  "", "Past work the owner chose to build on:", builds_on_text(ctx.record)]
    lines += material_lines(ctx.record)
    if past:
        lines += ["", past]
    if budget:
        lines += ["", budget]
    if instructions:
        lines += ["", "Also follow these steps from Velocity's proposal-drafting workflow:", "", instructions]
    if placeholders:
        lines += ["", PLACEHOLDER_RULE]
    if targets:
        lines += ["", TARGETS_RULE]
    lines += ["", "Never use an em dash or an en dash."]
    if spec:
        lines += ["After the document, add one fenced json block with these fields, and nothing after it:", spec]
    return "\n".join(lines) + ctx.redo_block()


def _draft(ctx: StepContext, label: str) -> tuple[Path, str]:
    path = latest_draft(ctx.work_dir)
    if path is None:
        raise llm.PhaseError(f"{label}: there is no draft yet; run the First draft step first")
    return path, path.read_text(encoding="utf-8")


def _scan(ctx: StepContext, name: str) -> dict[str, Any]:
    """The AI slop check on a new draft (PW12): the worker's own fixes, the scan, kept in slop_scans."""
    return scan.check(ctx.pursuit["id"], ctx.step["id"], ctx.work_dir / name, slop_gate.solicitation_text(draft_inputs(ctx.record)))


def _alignment(ctx: StepContext) -> str:
    alignment = ctx.earlier("alignment.md")
    return prompts.ALIGNMENT_BLOCK_HEADER + alignment[:15_000] if alignment else ""


WORDS_PER_PAGE = 350   # Velocity's submitted technical volumes run about 380 words a page, a winning one 315 (PRO-565)
PAGE_RATE = (f"Count about {WORDS_PER_PAGE} words a page when you share out the page limit: Velocity's submitted volumes "
             "run about that, tables and figures included.")
PAGES = re.compile(r"(\d+(?:\.\d+)?)\s*(?:[a-z]+\s+)?pages?\b", re.I)


def _pages(value: Any) -> float | None:
    """A page count given as a number, or the first one written in words such as "no more than 5 pages"."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if value > 0 else None
    found = PAGES.search(str(value or ""))
    return float(found.group(1)) if found and float(found.group(1)) > 0 else None


OUTSIDE_LIMIT = re.compile(r"\b(outside|beyond|excluded|exempt|not count(ed)?|no (page )?limit)\b", re.I)   # a share no limit covers
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t#]*$", re.M)


def _key(title: str) -> str:
    """A heading as two spellings of it compare: its words in lower case, with volume short as vol."""
    return re.sub(r"\bvolume\b", "vol", re.sub(r"[^a-z0-9]+", " ", title.lower())).strip()


def _blocks(text: str) -> list[tuple[str, str]]:
    """A draft cut at its main headings, each title with its text, its heading line included; what comes before the first
    has an empty title. The main headings are the highest level with more than one, so a title page stays in front."""
    found = list(HEADING.finditer(text))
    levels = [len(m.group(1)) for m in found]
    main = next((level for level in sorted(set(levels)) if levels.count(level) > 1), None)
    starts = [m for m, level in zip(found, levels) if level == main]
    cuts = [0, *(m.start() for m in starts), len(text)]
    return [(title, text[a:b]) for title, a, b in zip(["", *(m.group(2) for m in starts)], cuts, cuts[1:]) if title or text[a:b]]


@dataclass(frozen=True)
class Budget:
    """The page limit the outline found, in words at WORDS_PER_PAGE, with each section's share of it. The limit may cover
    part of the draft: sections the outline puts outside it are named, and their words do not count (PRO-972)."""
    pages: float
    sections: tuple[tuple[str, float], ...]
    outside: tuple[str, ...] = ()

    @property
    def words(self) -> int:
        return round(self.pages * WORDS_PER_PAGE)

    def covers(self, title: str) -> bool:
        return _key(title) not in {_key(t) for t in self.outside}

    def inside(self, text: str) -> str:
        """The draft without the sections outside the limit."""
        return "".join(block for title, block in _blocks(text) if self.covers(title)) if self.outside else text

    def count(self, text: str) -> int:
        """The words of the draft the limit counts, placeholders left out."""
        return text_words(self.inside(text))

    def lines(self, words_now: int | None = None, with_changes: int | None = None) -> str:
        """The budget as a prompt states it; with the draft's length once there is a draft, and what the changes
        reviewers proposed so far would make it."""
        text = [f"PAGE BUDGET: the call allows {self.pages:g} pages. Velocity's submitted volumes run about {WORDS_PER_PAGE} "
                f"words a page, so {'the sections the limit covers get' if self.outside else 'the whole document gets'} about "
                f"{self.words:,} words{' together' if self.outside else ''}, tables and captions included."]
        text += [f"- {title}: {pages:g} {'page' if pages == 1 else 'pages'}, about {round(pages * WORDS_PER_PAGE):,} words"
                 for title, pages in self.sections]
        if self.outside:
            text.append(f"Outside the page limit: {'; '.join(self.outside)}. Keep each of these in the document, whole; do not "
                        "count it or cut it to fit.")
        if words_now is not None:
            then = words_now if with_changes is None else with_changes
            over = then - self.words
            text.append(f"{'The sections under the limit now run' if self.outside else 'It now runs'} {words_now:,} words, not "
                        "counting placeholders" + (
                f", and the changes proposed so far would make it {then:,}" if then != words_now else "") + ", " + (
                f"{over:,} over: cut before you add, and pay for any addition with a cut of the same length." if over > 0
                else f"{-over:,} under: keep it within the budget."))
        return "\n".join(text)


def page_budget(ctx: StepContext) -> Budget | None:
    """The page budget from the newest Outline: its page limit and each section's share, or None when it found none."""
    return budget_for(ctx.pursuit["id"])


def _outline_content(pursuit_id: int) -> dict[str, Any]:
    """The newest Outline's content: its page limit and its sections."""
    found = lq.latest_steps(pursuit_id).get("outline")
    try:
        content = json.loads(found["content"] or "{}") if found else {}
    except ValueError:
        content = {}
    return content if isinstance(content, dict) else {}


def budget_for(pursuit_id: int) -> Budget | None:
    """page_budget for a pursuit, for the worker's Check again, which runs outside a step."""
    content = _outline_content(pursuit_id)
    pages = _pages(content.get("pages")) or _pages(content.get("page_limit"))
    if not pages:
        return None
    sections = [s for s in content.get("sections") or [] if isinstance(s, dict) and str(s.get("title") or "").strip()]
    outside = [s for s in sections if _outside(s)]
    shares = [(str(s["title"]).strip(), _pages(s.get("pages")) or _pages(s.get("share"))) for s in sections if s not in outside]
    return Budget(pages, tuple((title, share) for title, share in shares if share), tuple(str(s["title"]).strip() for s in outside))


def _outside(section: Mapping[str, Any]) -> bool:
    """Whether the outline puts a section outside the page limit, in its share's words."""
    return bool(OUTSIDE_LIMIT.search(str(section.get("share") or "")))


TIGHTEN_SYSTEM = prompts.role("editor")   # the editor cuts a draft to its page budget (drafting/roles/editor.md)
PINK_SYSTEM = prompts.role("pink-team")   # the Pink team's pass at the end of Outline (drafting/roles/pink-team.md)
PINK_TOKENS = 4000


def pink_team(ctx: StepContext, outline: str) -> tuple[dict[str, str], dict[str, Any], str]:
    """Color team plan, step 2 (PRO-904): the Pink team reads the plan, not prose, before anyone writes: every
    requirement has a home, every section fits its share of the page limit, every theme sits where it is scored. Its
    review is saved beside the outline, with its verdict, its gaps and the card's summary lines. The owner still
    approves the outline (David, 2 Dec 2026); since step 4 the review also moves the draft's review stage forward to
    Pink team (gate_reached)."""
    system = PINK_SYSTEM.replace("{company_name}", profile().get("company_name", "Velocity Explorations"))
    requirements = ctx.earlier("requirements.md", 25_000).strip() or "(no requirements analysis was saved)"
    user = "\n".join([f"THE OUTLINE\n{outline.strip()}\n\nTHE REQUIREMENTS ANALYSIS\n{requirements}", *material_lines(ctx.record)])
    reply = ctx.ask(Prompt(system, user), "pink team review", PINK_TOKENS)
    document, data = split_reply(reply)
    saved = ctx.save("pink_team_review.md", document or reply, "Pink team review")
    found = data.get("gaps") if isinstance(data.get("gaps"), list) else []
    gaps = [{"requirement": str(g.get("requirement") or "").strip(), "section": str(g.get("section") or "").strip(),
             "why": str(g.get("why") or "").strip()}
            for g in found if isinstance(g, dict) and str(g.get("requirement") or "").strip()]
    said = str(data.get("verdict") or "").strip().lower()
    verdict = "gaps" if gaps else "pass" if said == "pass" else "unread"
    if verdict == "pass":
        lines = ["- Pink team: pass, every requirement has a home in the outline"]
    elif verdict == "gaps":
        lines = ["- Pink team: 1 gap, with the section that should answer it" if len(gaps) == 1
                 else f"- Pink team: {len(gaps)} gaps, each with the section that should answer it",
                 *[f"- {g['requirement']}: {g['section'] or 'no section named'}" for g in gaps[:5]]]
    else:
        lines = ["- Pink team: read its review; it gave no verdict the dashboard could read"]
    return saved, {"verdict": verdict, "gaps": gaps, **gate_checks(data)}, "\n".join(lines)


def _headings(text: str) -> int:
    return sum(1 for line in text.splitlines() if line.lstrip().startswith("#"))


def _dropped(before_text: str, after_text: str) -> str:
    """A placeholder or a heading a rewrite of the draft dropped, in words; empty when it kept them all."""
    before, after = placeholder_counts(before_text), placeholder_counts(after_text)
    lost = [f"{before[k] - after[k]} {k if k != 'other' else 'other bracketed'} placeholder{'' if before[k] - after[k] == 1 else 's'}"
            for k in before if after[k] < before[k]]
    gone = _headings(before_text) - _headings(after_text)
    return (f"it dropped {' and '.join(lost)}" if lost
            else ("it dropped a heading" if gone == 1 else f"it dropped {gone} headings") if gone > 0 else "")


def _lost(before_text: str, cut: str) -> str:
    """Why a cut cannot stand: a placeholder or a heading it dropped, or nothing cut; empty when it can."""
    return _dropped(before_text, cut) or ("it cut nothing" if text_words(cut) >= text_words(before_text) else "")


def _unfit(before_text: str, fixed: str, budget: Budget | None) -> str:
    """Why the re-check's corrected final version cannot stand: a placeholder or a heading it dropped, text it lost (a
    reply cut short, or a rewrite), or a page budget it would break; empty when it can."""
    words, now = text_words(before_text), text_words(fixed)
    return (_dropped(before_text, fixed) or ("it lost text" if now < words * 0.9 else "")
            or ("it would run over the page budget" if budget
                and budget.count(fixed) > budget.words * 1.05 >= budget.count(before_text) else ""))


def _set_aside(budget: Budget, text: str) -> tuple[str, dict[str, str]]:
    """The draft with each section outside the limit down to its heading and a marker, so a cut to fit the limit cannot
    touch it; and the text each marker stands for."""
    if not budget.outside:
        return text, {}
    kept, aside = [], {}
    for title, block in _blocks(text):
        if budget.covers(title):
            kept.append(block)
            continue
        heading, _, body = block.partition("\n")
        marker = f"[SET ASIDE, OUTSIDE THE PAGE LIMIT: {title}]"
        aside[marker] = body.strip()
        kept.append(f"{heading}\n\n{marker}\n\n")
    return "".join(kept), aside


def _put_back(before: str, after: str, note: str = "") -> tuple[str, list[str]]:
    """A rewrite of a draft with each main section it left out put back as it was, after the section it followed, and
    those sections' titles (PRO-972). A section under a new name is not a dropped one, and a section the owner's note
    asks to take out stays out."""
    sections, there = _blocks(before), [m.group(2) for m in HEADING.finditer(after)]
    free = [title for title in there if _key(title) not in {_key(t) for t, _ in sections}]
    at: dict[str, str] = {}                                     # each section's title, as the rewrite has it
    for title, _ in sections:
        same = next((t for t in there if _key(t) == _key(title)), None)
        near = max(free, key=lambda t: SequenceMatcher(None, _key(t), _key(title)).ratio(), default=None)
        if same is None and near and SequenceMatcher(None, _key(near), _key(title)).ratio() >= 0.6:
            free.remove(near)
            same = near
        if same is not None:
            at[title] = same
    back = []
    for n, (title, block) in enumerate(sections):
        asked = re.search(rf"\b(drop|remove|delete|cut|take out|leave out)\b[^.\n]{{0,80}}{re.escape(title)}", note, re.I)
        if not title or title in at or asked:
            continue
        blocks = _blocks(after)
        before_it = next((at[t] for t, _ in reversed(sections[:n]) if t in at), None)
        place = next((i + 1 for i, (t, _) in enumerate(blocks) if t == before_it), len(blocks))
        parts = [b.strip() for _, b in blocks]
        after = "\n\n".join([*parts[:place], block.strip(), *parts[place:]])
        at[title] = title
        back.append(title)
    return after, back


def _tighten(ctx: StepContext, budget: Budget | None, text: str) -> tuple[str, str]:
    """Draft v3 cut to the page budget when its own words, placeholders left out, run more than a twentieth over
    (Final checks), in a pass of its own: the formatting pass may not change wording. A pass aims a twentieth under
    the budget, and a second follows when the first falls short. A cut that loses a placeholder or a heading, or cuts
    nothing, is thrown away; the card says which. Sections outside the limit are set aside while it cuts."""
    words = budget.count(text) if budget else 0
    if budget is None or words <= budget.words * 1.05:
        return text, ""
    (current, aside), passes = _set_aside(budget, text), 0
    for _ in range(2):
        try:
            cut = ctx.ask(Prompt(TIGHTEN_SYSTEM, f"{budget.lines(budget.count(current))}\n\nCut it to about "
                                                 f"{round(budget.words * 0.95):,} words.\n\nTHE DRAFT\n{current}"),
                          "tightening to the page budget", pipeline.rewrite_room("7.5", current)).strip()
        except llm.PhaseError as exc:
            if not passes:
                return text, f"Tightening did not run ({str(exc)[:150]})"
            break
        why = _lost(current, cut)
        if why:
            if not passes:
                return text, f"Tightening kept Draft v3: {why}"
            break   # the first pass's cut stands
        current, passes = cut, passes + 1
        if budget.count(current) <= budget.words * 1.05:
            break
    now = budget.count(current)
    for marker, body in aside.items():
        current = current.replace(marker, body)
    return current, (f"Tightened from {words:,} to {now:,} words{' in two passes' if passes == 2 else ''} "
                     f"for the {budget.pages:g}-page limit")


def page_fit(budget: Budget | None, document: str) -> dict[str, Any]:
    """Page fit (Final checks, the Submit gate and Check again): the final version's own words, placeholders left out,
    in pages at WORDS_PER_PAGE, against the limit, with what is left for the placeholders still to fill. A twentieth
    over still fits: the words-a-page figure is an estimate with a wider margin than that."""
    if budget is None:
        return _check("Page fit", None, "the outline found no page limit to check against", "not run")
    counted = budget.inside(document)
    words, open_items = text_words(counted), sum(placeholder_counts(counted).values())
    apart = len(budget.outside)
    rest = f"; {apart} {'section is' if apart == 1 else 'sections are'} outside the limit" if apart else ""
    about = (f"about {words / WORDS_PER_PAGE:.0f} pages of proposal text ({words:,} words at {WORDS_PER_PAGE} a page) "
             f"for a limit of {budget.pages:g} pages")
    if words <= budget.words * 1.05:
        room = budget.words - words
        left = f", with about {room:,} words of room" if room > 0 else ""
        filling = f" for the {open_items} {'placeholder' if open_items == 1 else 'placeholders'} still to fill" if open_items and room > 0 else ""
        return _check("Page fit", True, about + left + filling + rest, "fits")
    return _check("Page fit", False, f"{about}: cut about {words - budget.words:,} words{rest}", "over")


def _past_bids(ctx: StepContext) -> tuple[past_bids.PastBids, list[dict[str, str]]]:
    """The past bids nearest the call, read for this step, and their file for the card when any were read."""
    found = past_bids.read(ctx.record)
    return found, [ctx.save("past_bids.md", found.text, "Past bids read")] if found.read else []


FACTS_TOKENS = 8_000


def _facts_used(ctx: StepContext, text: str, version: str, title: str) -> tuple[dict[str, str] | None, str]:
    """A draft's Facts used notes (PRO-565): one more call lists each fact id the draft rests on and each claim about
    the company that rests on none; the notes add what needs a person's review. A failed check leaves the draft as it
    is and says so on the card."""
    found = ctx.record.facts
    if found is None:
        return None, "Facts used: no facts were read for this step"
    hoverslam = hoverslam_bid(ctx.record)
    try:
        reply = ctx.ask(found.trace_prompt(text), f"facts used: {title}", FACTS_TOKENS)
    except llm.PhaseError as exc:
        return None, f"Facts used: the check did not run ({str(exc)[:150]})"
    _, data = split_reply(reply)
    used = [u for u in data.get("used") or [] if isinstance(u, dict) and str(u.get("id") or "").strip()]
    unsupported = strings(data.get("unsupported"))
    needs = placeholder_counts(text)["NEEDS FACT"]
    saved = ctx.save(f"facts_used_{version}.md", found.notes(used, unsupported, title, hoverslam, needs), f"Facts used, {title}")
    return saved, (f"Facts used: {len(used)} cited, {len(found.to_review(used))} to review, "
                   f"{len(unsupported)} with no fact")


# ------------------------------------------------------------------------- Plan and Draft

def _sections(found: Any) -> list[dict[str, Any]]:
    sections = []
    for item in found if isinstance(found, list) else []:
        if isinstance(item, dict) and str(item.get("title") or "").strip():
            pages, writer = _pages(item.get("pages")), _writer(item.get("writer"))
            sections.append({"title": str(item["title"]).strip(), "criteria": strings(item.get("criteria")),
                             "share": str(item.get("share") or "").strip() or None, "evidence": strings(item.get("evidence")),
                             **({"pages": pages} if pages else {}), **({"writer": writer} if writer else {})})
    return sections


# ------------------------------------------------------- The volume writers (color team plan, step 3; PRO-905)

WRITERS = {   # each volume writer: its name on the card, and its call's label
    "technical": ("Technical volume writer", "drafting the technical volume"),
    "management": ("Management volume writer", "drafting the management volume"),
    "past performance": ("Past performance writer", "drafting past performance"),
}
WRITER_ROLES = {key: prompts.role(f"{key.replace(' ', '-')}-writer") for key in WRITERS}   # drafting/roles/
TECHNICAL_TITLE = re.compile(r"\btechnical\b", re.I)
PAST_TITLE = re.compile(r"\b(past performance|related (work|research|experience)|prior (work|experience|performance)|"
                        r"corporate experience|relevant experience|pending support|current and pending)\b", re.I)
MANAGEMENT_TITLE = re.compile(r"\b(management|personnel|staff(ing)?|key persons?|team(ing)?|organi[sz]ation(al)?|schedule|"
                              r"milestones?|facilities|equipment|subcontract(ors?|ing)?|consultants?|"
                              r"foreign (citizens|nationals))\b", re.I)


def _writer(value: Any) -> str | None:
    """The volume writer an outline named for a section, or None for a name it does not know."""
    text = str(value or "").lower()
    return ("past performance" if "past" in text else "management" if "manag" in text
            else "technical" if "techn" in text else None)


def writer_of(section: Mapping[str, Any]) -> str:
    """Who drafts a section: the volume writer the outline named, or, for an outline that named none, the one its
    title points to. The technical volume writer drafts whatever no other writer owns."""
    title = str(section.get("title") or "")
    return (_writer(section.get("writer")) or ("technical" if TECHNICAL_TITLE.search(title) else None)
            or ("past performance" if PAST_TITLE.search(title) else "management" if MANAGEMENT_TITLE.search(title)
                else "technical"))


def volume_shares(pursuit_id: int) -> list[tuple[dict[str, Any], str]]:
    """The newest Outline's sections, each with the writer who drafts it; empty when they all fall to one writer or
    the outline lists none, so the draft is written in one call as before."""
    shares = [(s, writer_of(s)) for s in _sections(_outline_content(pursuit_id).get("sections"))]
    return shares if len({writer for _, writer in shares}) > 1 else []


def _your_part(key: str, shares: list[tuple[dict[str, Any], str]], first: bool) -> str:
    """What a volume writer is told of its part: its sections in order and the heading each starts with, whether it
    writes the title page, the other writers' sections so it leaves them alone, and its share of the page limit."""
    mine = [section for section, writer in shares if writer == key]
    lines = ["", "", "YOUR PART OF THE DRAFT",
             "The volume writers each draft their own sections of this proposal, and the draft is put together in the "
             f"outline's order. You are the {WRITERS[key][0].lower()}. Write only these sections, in this order, each "
             "starting with its heading on a line of its own: two hash marks, a space, then the title exactly as listed.",
             *[f"- {section['title']}" for section in mine],
             "You start the document: write the title page first, as the formatting rules above ask, then your sections."
             if first else "Do not write a title page or an introduction: begin with the heading of your first section.",
             "The other writers draft these sections. Do not write them, and do not repeat what they cover:",
             *[f"- {section['title']} (the {WRITERS[writer][0].lower()})" for section, writer in shares if writer != key]]
    pages = sum(_pages(s.get("pages")) or _pages(s.get("share")) or 0.0 for s in mine if not _outside(s))
    if pages:
        lines.append(f"Your sections' share of the page limit: {pages:g} {'page' if pages == 1 else 'pages'}, "
                     f"about {round(pages * WORDS_PER_PAGE):,} words.")
    apart = [str(s["title"]) for s in mine if _outside(s)]
    if apart:
        lines.append(f"Outside the page limit, so write each as long as its own rules allow: {'; '.join(apart)}.")
    return "\n".join(lines)


def _heading_key(line: str) -> str:
    """A heading or a section title as the two are matched: no marks, no number, no case."""
    text = re.sub(r"[*_`]", "", line.strip().lstrip("#")).strip().lower()
    text = re.sub(r"^(section|volume|part)\s+", "", text)
    text = re.sub(r"^[0-9ivx]+(\.[0-9]+)*[.):]?\s+", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _cut(text: str, titles: list[str]) -> tuple[str, dict[str, str]]:
    """A writer's text cut at its sections' headings: what comes before the first, and each section's text from its
    heading on, by title. A section whose heading the writer left out has no entry; its text stays with the one before."""
    keys: dict[str, str] = {}
    for title in titles:
        keys.setdefault(_heading_key(title), title)
    lead: list[str] = []
    found: dict[str, list[str]] = {}
    current = ""
    for line in text.splitlines(keepends=True):
        title = keys.get(_heading_key(line)) if line.lstrip().startswith("#") else None
        if title and title not in found:
            current, found[title] = title, [line]
        elif current:
            found[current].append(line)
        else:
            lead.append(line)
    return "".join(lead), {title: "".join(lines) for title, lines in found.items()}


def assemble(order: list[str], parts: list[tuple[list[str], str]]) -> tuple[str, list[str]]:
    """Draft v1 from the volume writers' texts, each with its sections' titles, the first writer's first: that
    writer's opening (the title page), then every section in the outline's order. Another writer's opening words go
    under its first heading, and a writer that gave its one section no heading gets it. Returns the draft and the
    sections that still have no heading of their own; their text is kept, under the writer's section before."""
    opening, pieces, missing = "", {}, []
    for n, (titles, text) in enumerate(parts):
        lead, found = _cut(text, titles)
        if n == 0:
            opening = lead
        elif not found:
            found = {titles[0]: f"## {titles[0]}\n\n{text.strip()}"}
        elif lead.strip():
            first = next(iter(found))
            heading, _, rest = found[first].partition("\n")
            found[first] = f"{heading.strip()}\n\n{lead.strip()}\n\n{rest.strip()}"
        pieces.update(found)
        missing += [title for title in titles if title not in found]
    body = "\n\n".join(pieces[title].strip() for title in order if title in pieces)
    return "\n\n".join(part for part in (opening.strip(), body) if part) + "\n", missing


def _volume_writers(ctx: StepContext, p: Prompt, shares: list[tuple[dict[str, Any], str]],
                    workspace: Callable[[bool], str]) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Each volume writer drafts its own sections in turn, the writer of the outline's first section first, under its
    own role after the reference writer's; success measures and their targets are the technical writer's. Returns
    Draft v1, who wrote which sections, and the card's lines on it."""
    company = profile().get("company_name", "Velocity Explorations")
    keys = list(dict.fromkeys(writer for _, writer in shares))
    titles = {key: [section["title"] for section, writer in shares if writer == key] for key in keys}
    texts = [ctx.ask(Prompt(p.system + "\n\n" + WRITER_ROLES[key].replace("{company_name}", company),
                            p.user + workspace(key == "technical") + _your_part(key, shares, first=n == 0)),
                     WRITERS[key][1], pipeline.MAX_TOKENS["6"])
             for n, key in enumerate(keys)]
    text, missing = assemble([section["title"] for section, _ in shares], [(titles[key], t) for key, t in zip(keys, texts)])
    lines = ["Volume writers: " + "; ".join(f"{key}, {len(titles[key])} {'section' if len(titles[key]) == 1 else 'sections'}"
                                            for key in keys)]
    if missing:
        lines.append(f"Missing headings: {', '.join(missing)}; the writer's text is in Draft v1, without the heading")
    return text, [{"writer": WRITERS[key][0], "sections": titles[key]} for key in keys], lines


def outline(ctx: StepContext) -> StepResult:
    """Step 5 (PW11): the reference outline and compliance plan, with the sections, the criterion each answers,
    its share of the page limit and the evidence it draws on. Approving it locks the direction."""
    d = draft_inputs(ctx.record)
    p = prompts.p5_outline(company=profile(), knowledge_base=d.company_context, rag_context=d.past_experience[:20_000],
                           title=d.title, agency=d.agency, portal=d.portal, opp_type=d.opp_type, due_date=d.due_date,
                           requirements=ctx.earlier("requirements.md"), template=d.template.get("text") or prompts.DEFAULT_SECTIONS,
                           alignment=ctx.earlier("alignment.md", 20_000))
    instructions = _skill("## Phase 1:") + "\n\n" + _skill("## Phase 2:") + "\n\n" + PAGE_RATE
    bids, bid_files = _past_bids(ctx)
    reply = ctx.ask(Prompt(p.system, p.user + _workspace(ctx, instructions, OUTLINE_SPEC, past=bids.text)), "building outline",
                    pipeline.MAX_TOKENS["5"])
    document, data = split_reply(reply)
    saved = ctx.save("outline.md", document or reply, "Outline")
    pink_saved, pink, pink_lines = pink_team(ctx, document or reply)
    stage_line = gate_reached(ctx.pursuit["id"], "pink")
    summary = "\n".join(part for part in (points(data, document), f"- {bids.line}", pink_lines, stage_line) if part)
    sections = [{**s, "writer": writer_of(s)} for s in _sections(data.get("sections"))]   # as the card shows them (PRO-906)
    return StepResult(summary=summary, files=[saved, pink_saved, *bid_files],
                      content={"document": document, "sections": sections,
                               "page_limit": str(data.get("page_limit") or "").strip() or None, "pages": _pages(data.get("pages")),
                               "unmapped_criteria": strings(data.get("unmapped_criteria")), "evidence": strings(data.get("evidence")),
                               "direction": (ctx.pursuit.get("direction") or "").strip() or None, "pink_team": pink,
                               "question": QUESTIONS["outline"]})


def draft(ctx: StepContext) -> StepResult:
    """Step 6: the reference drafting prompt, section by section from the outline, with the skill's drafting
    principles; the card counts the placeholders a person must fill. When the outline gives sections to more than
    one volume writer, each drafts its own and the card says who wrote what (PRO-905)."""
    d = draft_inputs(ctx.record)
    p = prompts.p6_draft(company=profile(), knowledge_base=d.company_context, rag_context=d.past_experience[:30_000],
                         title=d.title, agency=d.agency, portal=d.portal, opp_type=d.opp_type, due_date=d.due_date,
                         requirements=ctx.earlier("requirements.md"),
                         outline=ctx.earlier("outline.md") or d.template.get("text") or prompts.DEFAULT_SECTIONS,
                         alignment=ctx.earlier("alignment.md", 20_000))
    bids, bid_files = _past_bids(ctx)
    budget = page_budget(ctx)

    def workspace(targets: bool) -> str:
        return _workspace(ctx, _skill("## Phase 3:"), placeholders=True, targets=targets, past=bids.text,
                          budget=budget.lines() if budget else "")

    shares = volume_shares(ctx.pursuit["id"])
    ctx.phases(len(dict.fromkeys(writer for _, writer in shares)) + 1 if shares else 2)   # the writers, then the facts check
    if shares:
        text, writers, writer_lines = _volume_writers(ctx, p, shares, workspace)
    else:
        text = ctx.ask(Prompt(p.system, p.user + workspace(True)), "drafting response", pipeline.MAX_TOKENS["6"])
        writers, writer_lines = [], []
    ctx.save("draft_v1.md", text, "Draft v1")
    slop = _scan(ctx, "draft_v1.md")
    saved = ctx.entry("draft_v1.md", "Draft v1")
    document = (ctx.work_dir / "draft_v1.md").read_text(encoding="utf-8")
    counts, words = placeholder_counts(document), len(document.split())
    notes, facts_line = _facts_used(ctx, document, "v1", "Draft v1")
    return StepResult(summary=bullets([f"{words:,} words", placeholder_line(counts), *writer_lines,
                                       f"AI slop check: {slop['verdict']}", bids.line, facts_line]),
                      files=[saved, *bid_files, *([notes] if notes else [])],
                      content={"document": document, "words": words, "placeholders": counts, "slop": slop["verdict"],
                               "writers": writers, "question": QUESTIONS["draft"]})


# ---------------------------------------------------------------------------------- Review

def compliance(ctx: StepContext) -> StepResult:
    """Step 7: the reference's mechanical check against the requirements' terminology section; its report, and
    the corrected draft as Draft v2. It always checks Draft v1: on a redo the newest draft is its own last version, which
    may have left a section out (PRO-972)."""
    first = ctx.work_dir / "draft_v1.md"
    current = first.read_text(encoding="utf-8") if first.exists() else _draft(ctx, "Compliance check")[1]
    d = draft_inputs(ctx.record)
    p = prompts.p675_compliance(company=profile(), knowledge_base=d.company_context, alignment_context=_alignment(ctx),
                                title=d.title, agency=d.agency, opp_type=d.opp_type, due_date=d.due_date,
                                requirements=ctx.earlier("requirements.md", 25_000), draft=current)
    budget = page_budget(ctx)
    reply = ctx.ask(Prompt(p.system, p.user + _workspace(ctx, direction=False, placeholders=True,
                                                         budget=budget.lines(budget.count(current)) if budget else "")),
                    "compliance check", pipeline.rewrite_room("6.75", current))
    report, corrected = reply.split(prompts.CORRECTED_DRAFT_SEPARATOR, 1) if prompts.CORRECTED_DRAFT_SEPARATOR in reply else ("", reply)
    files = [ctx.save("compliance_report.md", report.strip(), "Compliance report")] if report.strip() else []
    fixed, back = _put_back(current, corrected.strip() or current, ctx.note)
    ctx.save("draft_v2.md", fixed, "Draft v2")
    slop = _scan(ctx, "draft_v2.md")
    files.append(ctx.entry("draft_v2.md", "Draft v2"))
    corrections, warnings = report.count(CORRECTION), report.count(WARNING)
    lines = [f"{corrections} {'item' if corrections == 1 else 'items'} corrected in Draft v2",
             f"{warnings} {'warning' if warnings == 1 else 'warnings'} to check"]
    if not report.strip():
        lines = ["The check gave no report; its corrected text is Draft v2"]
    if back:
        lines.append(f"Put back as {'it was' if len(back) == 1 else 'they were'}, since the check left "
                     f"{'it' if len(back) == 1 else 'them'} out: {'; '.join(back)}")
    lines.append(f"AI slop check: {slop['verdict']}")
    notes, facts_line = _facts_used(ctx, (ctx.work_dir / "draft_v2.md").read_text(encoding="utf-8"), "v2", "Draft v2")
    files += [notes] if notes else []
    lines.append(facts_line)
    return StepResult(summary=bullets(lines), files=files,
                      content={"document": fix_dashes(report.strip()), "corrections": corrections, "warnings": warnings,
                               "slop": slop["verdict"], "question": QUESTIONS["compliance"]})


REVIEWERS = [   # code (step_changes.reviewer), name, the role the model takes, the skill's part, whether it rates the criteria
    ("evaluator_1", "External evaluator", "an independent government evaluator scoring proposals against the published criteria",
     "### Review 1:", True),
    ("evaluator_2", "Second independent evaluator", "a second, independent government evaluator", "### Review 2:", True),
    ("leadership", "Velocity leadership", "a member of Velocity Explorations' leadership, who knows what the company can deliver",
     "### Review 3:", False),
]
REVIEW_TOKENS = 16_000
MAX_CHANGES = 25
KEY_POINTS_SPEC = """{"key_points": ["three to six short points for the step's card"],
"""
RATINGS_SPEC = """ "ratings": [{"criterion": "each evaluation criterion", "rating": "Outstanding, Good, Acceptable, Marginal or Unacceptable, or the call's own scale",
              "strengths": "the strengths an evaluator would record, each citing its page",
              "weaknesses": "the weaknesses and significant weaknesses, each named as such and citing its page",
              "deficiencies": ["each requirement the draft fails to meet, citing its page; an empty list when there are none"],
              "risks": "the risks an evaluator would record, citing its page"}],
"""
CHANGES_SPEC = """ "changes": [{"section": "the section", "now": "the exact text in the draft to change, copied character for character",
              "suggested": "the text to put in its place", "why": "why, in a sentence"}]}
Propose at most 25 changes, the ones that matter most. Each change's now must appear in the draft exactly as written."""
# What the Red team checked against and a check per factor (layout v2, assumption A1, David, 8 Dec 2026).
RED_TEAM_SPEC = """ "rules": "the evaluation factors, subfactors and rating scale you scored against, in one line",
 "checks": [{"name": "each evaluation factor", "pass": true when it has no deficiency, "evidence": "its rating and the finding that decides it, citing its page"}],
"""
RATED_SPEC = KEY_POINTS_SPEC + RATINGS_SPEC + RED_TEAM_SPEC + CHANGES_SPEC   # the two evaluators, who score as the Red team (PRO-911)
UNRATED_SPEC = KEY_POINTS_SPEC + CHANGES_SPEC
RED_TEAM_ROLE = prompts.role("red-team")   # added to the two evaluators' prompts (drafting/roles/red-team.md)
RED_TEAM_CODES = ("evaluator_1", "evaluator_2")
NO_DEFICIENCY = {"none", "none.", "n/a", "no deficiencies", "no deficiencies."}


def _review_part(heading: str) -> str:
    """One reviewer's part of the skill's Phase 4: from its heading to the next subsection or rule."""
    section = _skill("## Phase 4:")
    start = section.index(heading)
    ends = [i for i in (section.find("\n### ", start + 1), section.find("\n**After each review", start + 1)) if i >= 0]
    return section[start:min(ends) if ends else len(section)].strip()


def _changes(found: Any, draft: str) -> tuple[list[dict[str, Any]], int]:
    """A reviewer's changes whose text is in the draft, so each can be applied as decided; and how many were not."""
    kept, dropped = [], 0
    for item in found if isinstance(found, list) else []:
        now = str(item.get("now") or "") if isinstance(item, dict) else ""
        if not now.strip() or now not in draft:
            dropped += 1
            continue
        kept.append({"section": str(item.get("section") or "").strip() or None, "before": now,
                     "after": str(item.get("suggested") or ""), "reason": str(item.get("why") or "").strip() or None})
    return kept[:MAX_CHANGES], dropped + max(0, len(kept) - MAX_CHANGES)


def _deficiencies(value: Any) -> list[str]:
    """A rating's deficiencies as a list, whether the model gave a list or one string, without "none"."""
    found = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return [str(d).strip() for d in found if str(d or "").strip() and str(d).strip().lower() not in NO_DEFICIENCY]


def _ratings(found: Any) -> list[dict[str, Any]]:
    return [{**{key: str(r.get(key) or "").strip() for key in ("criterion", "rating", "strengths", "weaknesses", "risks")},
             "deficiencies": _deficiencies(r.get("deficiencies"))}
            for r in found if isinstance(r, dict) and str(r.get("criterion") or "").strip() and str(r.get("rating") or "").strip()
            ] if isinstance(found, list) else []


def red_team_line(passes: list[dict[str, Any]]) -> str:
    """Color team gate 4 (PRO-911): the Red team's line on the Reviews card, how many deficiencies the two evaluators
    recorded, each disqualifying until it is fixed; empty when neither evaluator ran."""
    scored = [p for p in passes if p.get("code") in RED_TEAM_CODES and p.get("status") == "done"]
    if not scored:
        return ""
    n = sum(len(r.get("deficiencies") or []) for p in scored for r in p.get("ratings") or [])
    return ("Red team: no deficiencies" if n == 0
            else f"Red team: {n} {'deficiency' if n == 1 else 'deficiencies'}, disqualifying until fixed")


GOLD_SYSTEM = prompts.role("gold-team")   # the Gold team's recommendation at the end of Reviews (drafting/roles/)
GOLD_TOKENS = 4000
GOLD_WORDS = {"submit": "submit", "fix_first": "fix first", "no_bid": "no-bid"}


def gold_team(ctx: StepContext, current: str, passes: list[dict[str, Any]],
              documents: list[str]) -> tuple[dict[str, str] | None, dict[str, Any] | None, str]:
    """Color team gate 6 (PRO-910): after the reviewers, the Gold team weighs what they found, their ratings, the open
    placeholders, the compliance report, the Go or no-go brief and the time left into one recommendation, submit, fix
    first or no-bid, with cited reasons and any hard blockers. It runs no new review and gives no new score. Returns its
    file, what it recommended, and the card's line; a pass that fails says so, and Reviews stands. The decision stays
    with a person."""
    _, time_left = _time_left(ctx)
    ratings = "\n".join(f"- {p['reviewer']}: {r['criterion']}: {r['rating']}"
                        for p in passes if p["status"] == "done" for r in p.get("ratings") or [])
    deficient = "\n".join(f"- {p['reviewer']}: {r['criterion']}: {d}" for p in passes if p["status"] == "done"
                          for r in p.get("ratings") or [] for d in r.get("deficiencies") or [])
    proposed = "\n".join(f"- {p['reviewer']}: " + (f"{p['changes']} changes proposed" if p["status"] == "done" else "failed")
                         for p in passes)
    reviewed = "\n\n".join(text[:12_000] for text in documents if text.strip())
    user = "\n\n".join([time_left, f"THE REVIEWS\n{reviewed or '(no review text)'}", f"THE RATINGS\n{ratings or '(none)'}",
                        f"THE DEFICIENCIES THE EVALUATORS RECORDED, EACH DISQUALIFYING UNTIL FIXED\n{deficient or '(none)'}",
                        f"THE CHANGES PROPOSED\n{proposed}",
                        f"OPEN PLACEHOLDERS IN THE DRAFT\n{placeholder_line(placeholder_counts(current))}",
                        f"THE COMPLIANCE REPORT\n{ctx.earlier('compliance_report.md', 15_000).strip() or '(none saved)'}",
                        f"THE GO OR NO-GO BRIEF\n{ctx.earlier('go_no_go_brief.md', 10_000).strip() or '(none saved)'}",
                        call_facts(ctx.record, ctx.today)])
    system = GOLD_SYSTEM.replace("{company_name}", profile().get("company_name", "Velocity Explorations"))
    try:
        reply = ctx.ask(Prompt(system, user), "gold team review", GOLD_TOKENS)
    except llm.PhaseError as exc:
        return None, None, f"Gold team: did not run ({str(exc)[:150]})"
    document, data = split_reply(reply)
    saved = ctx.save("gold_team_review.md", document or reply, "Gold team review")
    said = str(data.get("recommendation") or "").strip().lower().replace(" ", "_").replace("-", "_")
    recommendation = said if said in GOLD_WORDS else None
    reasons, blockers = strings(data.get("reasons")), strings(data.get("blockers"))
    if recommendation is None:
        return saved, {"recommendation": None, "reasons": reasons, "blockers": blockers, **gate_checks(data)}, \
            "Gold team: read its review; it gave no recommendation the dashboard could read"
    first = ([*blockers, *reasons] if recommendation == "fix_first" else reasons) or [""]
    line = f"Gold team: {GOLD_WORDS[recommendation]}" + (f": {first[0]}" if first[0] else "")
    return saved, {"recommendation": recommendation, "reasons": reasons, "blockers": blockers, **gate_checks(data)}, line


def reviews(ctx: StepContext) -> StepResult:
    """Step 8 (PW12, PW25): three reviewers in turn (two evaluators who rate each criterion in words, then Velocity's
    leadership) read the newest draft and propose changes, one per row, for the owner to accept, reject or edit.
    The draft changes once the owner has decided; Final checks applies the accepted changes as Draft v3. A
    reviewer sees what the earlier ones proposed, so it does not repeat them."""
    _, current = _draft(ctx, "Reviews")
    budget = page_budget(ctx)   # reviewers' additions grew the 1 Nov rerun by about 1,300 words, past its limit
    words_now, added = budget.count(current) if budget else 0, 0   # what the changes proposed so far add, for the next reviewer
    counted = budget.inside(current) if budget else current
    passes: list[dict[str, Any]] = []
    files: list[dict[str, str]] = []
    documents: list[str] = []
    proposed: list[str] = []
    for n, (code, name, role, heading, rates) in enumerate(REVIEWERS, start=1):
        system = system_prompt(role, "Reviews", "proposal-drafting", _review_part(heading), RATED_SPEC if rates else UNRATED_SPEC)
        if rates:   # the two evaluators score as the Red team (color team gate 4, PRO-911)
            system += "\n\n" + RED_TEAM_ROLE
        length = budget.lines(words_now, words_now + added) if budget else ""
        user = user_prompt(ctx, ("REQUIREMENTS ANALYSIS, FROM STEP 4", ctx.earlier("requirements.md")),
                           ("THE DRAFT TO REVIEW", current), ("ITS LENGTH AGAINST THE PAGE LIMIT", length),
                           ("CHANGES EARLIER REVIEWERS PROPOSED; DO NOT PROPOSE THEM AGAIN", "\n".join(proposed)))
        try:
            reply = ctx.ask(Prompt(system, user + "\n\n" + PLACEHOLDER_RULE), f"review {n} of 3: {name}", REVIEW_TOKENS)
        except llm.PhaseError as exc:
            passes.append({"pass": n, "code": code, "reviewer": name, "status": "failed", "error": str(exc)[:300]})
            continue
        document, data = split_reply(reply)
        if not isinstance(data.get("changes"), list):   # cut off at max_tokens, or no json: not the same as no changes
            passes.append({"pass": n, "code": code, "reviewer": name, "status": "failed",
                           "error": "its answer had no readable list of changes"})
            continue
        changes, dropped = _changes(data.get("changes"), current)
        lq.add_step_changes(ctx.step["id"], code, changes)
        added += sum(text_words(c["after"]) - text_words(c["before"]) for c in changes if c["before"] in counted)
        proposed += [f"- {c['section'] or 'the draft'}: change {c['before'][:300]!r} to {c['after'][:300]!r}" for c in changes]
        files.append(ctx.save(f"review_{n}.md", document or reply, f"Review {n}, {name}"))
        documents.append(document)
        passes.append({"pass": n, "code": code, "reviewer": name, "status": "done", "ratings": _ratings(data.get("ratings")) if rates else [],
                       **(gate_checks(data) if rates else {}),
                       "changes": len(changes), "dropped": dropped, "points": strings(data.get("key_points"))})
    if not any(p["status"] == "done" for p in passes):
        raise llm.PhaseError("Reviews: every review pass failed")
    red_line = red_team_line(passes)   # color team gate 4 (PRO-911)
    red_stage = gate_reached(ctx.pursuit["id"], "red") if red_line else ""
    gold_file, gold, gold_line = gold_team(ctx, current, passes, documents)   # color team gate 6 (PRO-910)
    files += [gold_file] if gold_file else []
    stage_line = (gate_reached(ctx.pursuit["id"], "gold") if gold else "") or red_stage
    total = sum(p.get("changes", 0) for p in passes)
    lines = [f"{p['reviewer']}: " + (f"{p['changes']} {'change' if p['changes'] == 1 else 'changes'} proposed" if p["status"] == "done"
                                     else "failed") for p in passes]
    lines += [*([red_line] if red_line else []), gold_line, *([stage_line.removeprefix("- ")] if stage_line else [])]
    return StepResult(summary=bullets(lines, limit=8), files=files,
                      content={"document": "\n\n".join(documents), "passes": passes, "changes": total, "gold_team": gold,
                               "question": QUESTIONS["reviews"]})


# ------------------------------------------------------------------------------- Finalize

class _Quiet:
    """Hooks for the reference phases: the worker reports progress itself."""

    def phase_started(self, phase: Phase) -> None:
        pass

    def phase_finished(self, phase: Phase, status: str, stats: dict[str, Any]) -> None:
        pass


def _pipeline_state(ctx: StepContext, current: str) -> pipeline.State:
    """The reference pipeline's state for its last phases, asking the model through the worker's meter."""

    def generate(prompt: str, system: str = "", model: str | None = None, max_tokens: int = 8000, timeout: float = 600,
                 phase_label: str = "", **_: Any) -> str:
        return ctx.ask(Prompt(system, prompt), phase_label, max_tokens)

    state = pipeline.State(run=pipeline.RunContext(generate=generate, model=None, company=profile(), abort=None))
    # What people added goes first: the readiness checklist reads only the start of the requirements
    added = "\n".join(material_lines(ctx.record)).strip()
    state.requirements = "\n\n".join(part for part in (added, ctx.earlier("requirements.md")) if part)
    state.alignment = ctx.earlier("alignment.md")
    state.outline, state.draft = ctx.earlier("outline.md"), current
    return state


def _undash(path: Path) -> int:
    """Replace the dashes in a saved file; how many there were."""
    if not path.exists():
        return 0
    text = path.read_text(encoding="utf-8")
    found = count_dashes(text)
    if found:
        path.write_text(fix_dashes(text), encoding="utf-8")
    return found


def _apply_changes(ctx: StepContext) -> tuple[str, int, int]:
    """Draft v3: the reviewers' changes the owner accepted or edited (PW12), applied to the draft they reviewed.
    A change whose text no longer matches is counted, not forced. Once Draft v3 exists it stands, so a redo of
    Final checks never applies the changes twice."""
    v3 = ctx.work_dir / "draft_v3.md"
    if v3.exists():
        return v3.read_text(encoding="utf-8"), 0, 0
    base = next((ctx.work_dir / name for name in ("draft_v2.md", "draft_v1.md") if (ctx.work_dir / name).exists()), None)
    if base is None:
        raise llm.PhaseError("Final checks: there is no draft yet; run the First draft step first")
    current = base.read_text(encoding="utf-8")
    first, checked = ctx.work_dir / "draft_v1.md", lq.latest_steps(ctx.pursuit["id"]).get("compliance") or {}
    if first.exists() and base != first:   # a Compliance check from before PRO-972 could leave a section out of Draft v2
        current, _ = _put_back(first.read_text(encoding="utf-8"), current, str(checked.get("request_note") or ""))
    applied = missed = 0
    found = lq.latest_steps(ctx.pursuit["id"]).get("reviews")
    for change in lq.step_changes(found["id"]) if found else []:
        if change["state"] not in ("accepted", "edited"):
            continue
        before = change["before_text"] or ""
        if before and before in current:
            current = current.replace(before, (change["edited_text"] if change["state"] == "edited" else change["after_text"]) or "", 1)
            applied += 1
        else:
            missed += 1
    ctx.save("draft_v3.md", current, "Draft v3")
    return (ctx.work_dir / "draft_v3.md").read_text(encoding="utf-8"), applied, missed


def _check(name: str, ok: bool | None, detail: str, result: str | None = None) -> dict[str, Any]:
    """One check's outcome: passing, failing, or not known yet; with the word the page shows when it has one."""
    found = {"check": name, "ok": ok, "detail": detail}
    return found | {"result": result} if result is not None else found


FIX_IN_PLACE = ("\n\nThis is the final version, checked once more before submission. In the corrected draft, fix only what "
                "can be fixed where it stands: a keyword, term or threshold missing or misquoted, a reference the "
                "solicitation names, a glossary entry, two sections that disagree. Keep every section and heading, every "
                "bracketed placeholder exactly as written, and the points held for a person to write. Add no facts and no "
                f"claims. Mark an item {CORRECTION} only when the corrected draft fixes it, and mark {WARNING} what you leave "
                "for the owner.")
KIND_TASKS = {"PERSON WRITES": ("Write the place marked PERSON WRITES in the final version, in your own words",
                                "Write the {n} places marked PERSON WRITES in the final version, in your own words"),
              "NEEDS INPUT": ("Fill the NEEDS INPUT placeholder in the final version", "Fill the {n} NEEDS INPUT placeholders in the final version"),
              "NEEDS FACT": ("Give the company fact marked NEEDS FACT, and add it to 01 Company Reference",
                             "Give the {n} company facts marked NEEDS FACT, and add them to 01 Company Reference"),
              "NEEDS EVIDENCE": ("Give a source for the claim marked NEEDS EVIDENCE", "Give sources for the {n} claims marked NEEDS EVIDENCE"),
              "other": ("Clear the other bracketed note in the final version", "Clear the {n} other bracketed notes in the final version")}


def placeholder_list(text: str) -> list[dict[str, Any]]:
    """Each open placeholder in a text, in order: its kind, its text, its line and the heading it sits under (PW13)."""
    found = []
    section = ""
    for n, line in enumerate(text.splitlines(), start=1):
        if line.lstrip().startswith("#"):
            section = line.strip().lstrip("#").strip()
        for match in PLACEHOLDER.finditer(line):
            found.append({"kind": match.group(1).upper(), "text": match.group(0)[:300], "line": n, "section": section})
        for match in [*OTHER_NOTE.finditer(line), *FACT_POINTER.finditer(line)]:
            found.append({"kind": "other", "text": match.group(0)[:300], "line": n, "section": section})
    return found


def checklist_check(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Checklist updated (PW13): how much is done, and whether every open item has an owner and a date."""
    if not items:
        return _check("Checklist updated", None, "no checklist yet", "not run")
    done = sum(1 for item in items if item["done"])
    loose = sum(1 for item in items if not item["done"] and not (item["owner"] and item["due_date"]))
    head = f"{done} of {len(items)} done"
    if not loose:
        return _check("Checklist updated", True, f"{head}; every open item has an owner and a date", "updated")
    return _check("Checklist updated", False, f"{head}; {loose} open {'item has' if loose == 1 else 'items have'} no owner or no date",
                  "updated")


def _recheck(ctx: StepContext, path: Path, budget: Budget | None) -> tuple[dict[str, Any], dict[str, str] | None]:
    """The compliance check once more on the final version (PW13). What it can fix where it stands, such as a keyword, a
    reference the solicitation names or a glossary entry, goes into the final version; a corrected version that drops
    a placeholder or a heading, loses text or breaks the page budget is not used. The rest stays in its report."""
    name = "Final compliance re-check"
    text = path.read_text(encoding="utf-8")
    d = draft_inputs(ctx.record)
    p = prompts.p675_compliance(company=profile(), knowledge_base=d.company_context, alignment_context=_alignment(ctx),
                                title=d.title, agency=d.agency, opp_type=d.opp_type, due_date=d.due_date,
                                requirements=ctx.earlier("requirements.md", 25_000), draft=text)
    try:
        reply = ctx.ask(Prompt(p.system, p.user + _workspace(ctx, direction=False, placeholders=True) + FIX_IN_PLACE),
                        "final compliance re-check", pipeline.rewrite_room("6.75", text))
    except llm.PhaseError as exc:
        return _check(name, None, f"did not run: {str(exc)[:200]}", "not run"), None
    report, _, corrected = (part.strip() for part in reply.partition(prompts.CORRECTED_DRAFT_SEPARATOR))
    if not report:
        return _check(name, None, "the check gave no report", "not run"), None
    saved = ctx.save("final_compliance.md", report, name)
    fix, warn = report.count(CORRECTION), report.count(WARNING)
    if fix:
        reason = _unfit(text, corrected, budget) if corrected else ""
        if corrected and not reason:
            path.write_text(corrected + "\n", encoding="utf-8")   # Final checks replaces its dashes next
            return _check(name, True, f"{fix} fixed in the final version, {warn} to check; the report is final_compliance.md",
                          f"{fix} fixed"), saved
        why = f"its corrected version was not used: {reason}" if corrected else "it gave no corrected version"
        return _check(name, False, f"{fix} to fix, {warn} to check; {why}; the report is final_compliance.md", f"{fix} to fix"), saved
    if warn:
        return _check(name, True, f"{warn} to check; the report is final_compliance.md", "passed"), saved
    return _check(name, True, "every check from step 7 passes on the final version", "passed"), saved


WHITE_GLOVE_SYSTEM = prompts.role("white-glove")   # the White glove's pass at the end of Final checks (drafting/roles/)
WHITE_GLOVE_TOKENS = 6000


def _time_left(ctx: StepContext) -> tuple[int | None, str]:
    """Days from today to the deadline, and the line the White glove reads, with the internal submit-by date."""
    deadline = deadline_day(ctx.record.call.get("due_date"))
    days = (deadline - ctx.today).days if deadline else None
    try:
        submit_by = json.loads(ctx.pursuit.get("target_dates") or "{}").get("submit_by")
    except ValueError:
        submit_by = None
    head = ("the deadline is not a date" if deadline is None or days is None
            else f"the deadline, {deadline.isoformat()}, has passed" if days < 0
            else f"{days} {'day' if days == 1 else 'days'} to the deadline, {deadline.isoformat()}")
    return days, f"TIME LEFT: {head}" + (f"; the internal submit-by date is {submit_by}" if submit_by else "") + "."


def white_glove(ctx: StepContext, final_text: str) -> tuple[dict[str, Any], dict[str, str] | None, dict[str, Any] | None]:
    """Color team gate 7 (PRO-909): the White glove reads the final version the way the government will receive it,
    against the call's rules for volumes, forms, markings, format and delivery, with the days left, and says what to
    fix before submitting and the portal's steps. Returns its check for Final checks, its file, and what it found;
    a pass that fails reports that it did not run, and Final checks stands. The submission stays with a person."""
    name = "White glove review"
    days, time_left = _time_left(ctx)
    checklist = "\n".join(f"- [{'x' if i['done'] else ' '}] {i['text']}" + (f", {i['owner']}" if i["owner"] else "")
                          + (f", due {i['due_date']}" if i["due_date"] else "") for i in lq.checklist(ctx.pursuit["id"]))
    system = WHITE_GLOVE_SYSTEM.replace("{company_name}", profile().get("company_name", "Velocity Explorations"))
    user = "\n\n".join([time_left, f"THE FINAL VERSION\n{final_text.strip()}",
                        f"THE REQUIREMENTS ANALYSIS\n{ctx.earlier('requirements.md', 25_000).strip() or '(none saved)'}",
                        f"THE SUBMISSION CHECKLIST\n{checklist or '(no checklist yet)'}", call_facts(ctx.record, ctx.today)])
    try:
        reply = ctx.ask(Prompt(system, user), "white glove review", WHITE_GLOVE_TOKENS)
    except llm.PhaseError as exc:
        return _check(name, None, f"did not run: {str(exc)[:200]}", "not run"), None, None
    document, data = split_reply(reply)
    saved = ctx.save("white_glove_review.md", document or reply, name)
    findings = [{"item": str(f.get("item") or "").strip(), "fix": str(f.get("fix") or "").strip()}
                for f in data.get("findings") or [] if isinstance(f, dict) and str(f.get("item") or "").strip()]
    said = str(data.get("verdict") or "").strip().lower()
    verdict = "fixes" if findings else "ready" if said == "ready" else "unread"
    when = ("" if days is None else "; the deadline has passed" if days < 0
            else f"; {days} {'day' if days == 1 else 'days'} to the deadline")
    if verdict == "ready":
        check = _check(name, True, f"nothing to fix before submitting{when}; the review is white_glove_review.md", "ready")
    elif verdict == "fixes":
        named = "; ".join(f["item"] for f in findings[:3]) + ("; and more" if len(findings) > 3 else "")
        check = _check(name, False, f"{len(findings)} to fix before submitting: {named}{when}; the review is "
                       "white_glove_review.md", f"{len(findings)} to fix")
    else:
        check = _check(name, None, f"read its review; it gave no verdict the dashboard could read{when}", "read it")
    return check, saved, {"verdict": verdict, "findings": findings, "portal_steps": strings(data.get("portal_steps")), **gate_checks(data),
                          "days_left": days}


def _final_checklist(ctx: StepContext, counts: dict[str, int]) -> None:
    """What is left to fill joins the checklist for the owner, due by the internal submit-by date (PW13)."""
    try:
        due = json.loads(ctx.pursuit.get("target_dates") or "{}").get("submit_by")
    except ValueError:
        due = None
    items = [{"part": "inputs", "text": (one if n == 1 else many.format(n=n)), "source": "Final checks", "owner": ctx.pursuit["owner"],
              "due_date": due} for kind, (one, many) in KIND_TASKS.items() if (n := counts.get(kind, 0))]
    lq.save_checklist(ctx.pursuit["id"], items, "final")


def final(ctx: StepContext) -> StepResult:
    """Step 9 (PW13): Draft v3 with the decided changes, the readiness checklist, the formatting pass, the opening held
    for a person to write, the dashes replaced, the compliance check once more, and the AI slop check's verdict on
    the final version; then the White glove's review of what the evaluator will receive, which moves the review stage
    forward to White glove (PRO-909); then the nine checks in words, the open placeholders, and the checklist
    updated."""
    current, applied, missed = _apply_changes(ctx)
    budget = page_budget(ctx)
    current, tightened = _tighten(ctx, budget, current)
    d, hooks = draft_inputs(ctx.record), _Quiet()
    state = _pipeline_state(ctx, current)
    state.stats = {}
    pipeline.phase_7_checklist(d, state, ctx.work_dir, hooks)
    state.stats = {}
    pipeline.phase_75_polish(d, state, ctx.work_dir, hooks)
    final_path = ctx.work_dir / "draft_final.md"
    whole, back = _put_back(current, final_path.read_text(encoding="utf-8"))
    if back:
        final_path.write_text(whole, encoding="utf-8")
    dashes = _undash(final_path)
    state.draft = final_path.read_text(encoding="utf-8")
    state.stats = {}
    pipeline.phase_76_opening(d, state, ctx.work_dir, hooks)
    person_writes = int(state.stats.get("person_writes") or 0)
    dashes += _undash(final_path)
    _undash(ctx.work_dir / "checklist.md")
    recheck, report = _recheck(ctx, final_path, budget)
    dashes += _undash(final_path)   # a corrected version from the re-check may bring dashes back
    slop = _scan(ctx, "draft_final.md")
    verdict = slop["verdict"]
    document = final_path.read_text(encoding="utf-8")
    files = [ctx.entry("draft_final.md", "Final version"), ctx.entry("checklist.md", "Submission readiness checklist")]
    if (ctx.work_dir / "slop_report.md").exists():
        files.append(ctx.entry("slop_report.md", "AI slop check report"))
    if report:
        files.append(report)
    counts = placeholder_counts(document)
    _final_checklist(ctx, counts)
    glove_check, glove_file, glove = white_glove(ctx, document)   # color team gate 7 (PRO-909)
    files += [glove_file] if glove_file else []
    notes, facts_line = _facts_used(ctx, document, "final", "final version")
    files += [notes] if notes else []
    stage_line = gate_reached(ctx.pursuit["id"], "white_glove") if glove else ""
    left = sum(counts.values())
    dashes_left = count_dashes(document)
    found = [f"{n} {kind if kind != 'other' else 'other bracketed notes'}" for kind, n in counts.items() if n]
    checks = [
        _check("Formatting check", True, "the formatting pass ran on the final version", "done"),
        page_fit(budget, document),
        recheck,
        _check("Placeholder sweep", not left, f"{', '.join(found)}, for {ctx.pursuit['owner']}" if left else "none left",
               f"{left} left" if left else "none left"),
        _check("AI slop check, final pass", bool(slop["ready"]) if slop["scan_id"] else None,
               f"{verdict}. " + ("Dash check passed: no en or em dashes" if not dashes_left else f"Dash check: {dashes_left} left"),
               ("ready" if slop["ready"] else "not ready") if slop["scan_id"] else "not run"),
        _check("Submission package check", None, "Runs once Drive is set up: file format, names, size limits, markings, PDF "
               "fonts and page count", "not run"),
        glove_check,
        checklist_check(lq.checklist(ctx.pursuit["id"])),
        _check("Final version saved", True, "draft_final.md and its Word file; the numbered drafts are kept", "saved"),
    ]
    lines = [f"AI slop check: {verdict}", placeholder_line(counts)]
    if applied or missed:
        lines.insert(0, f"{applied} {'change' if applied == 1 else 'changes'} applied in Draft v3"
                        + (f"; {missed} no longer matched the draft" if missed else ""))
    if dashes:
        lines.append(f"{dashes} {'dash' if dashes == 1 else 'dashes'} replaced")
    if tightened:
        lines.append(tightened)
    if back:
        lines.append(f"Put back as {'it was' if len(back) == 1 else 'they were'}, since the formatting pass left "
                     f"{'it' if len(back) == 1 else 'them'} out: {'; '.join(back)}")
    if stage_line:
        lines.append(stage_line.removeprefix("- "))
    lines.append(facts_line)
    passed = sum(1 for c in checks if c["ok"])
    lines.insert(0, f"{passed} of {len(checks)} final checks passed")
    return StepResult(summary=bullets(lines, limit=8), files=files,
                      content={"document": document, "verdict": verdict, "ready": bool(slop["ready"]), "band": slop["band"],
                               "open_placeholders": slop["placeholders"], "person_writes": person_writes, "dashes_fixed": dashes,
                               "changes_applied": applied, "changes_missed": missed, "checks": checks, "white_glove": glove,
                               "placeholders": placeholder_list(document), "question": QUESTIONS["final"]})


# --------------------------------------------------------------------------------- Submit

def _gate_checks(ctx: StepContext, final_text: str) -> list[dict[str, Any]]:
    """What the skill confirms before the owner submits, each passing, failing, or not known yet; and the page fit
    once more, since filling the placeholders in the pursuit's folder adds words."""
    items = lq.checklist(ctx.pursuit["id"])
    still_open = sum(1 for item in items if not item["done"])
    checklist = (_check("Checklist", None, "no checklist yet") if not items
                 else _check("Checklist", still_open == 0, "every item is ticked" if still_open == 0
                             else f"{still_open} {'item is' if still_open == 1 else 'items are'} still open"))
    counts = placeholder_counts(final_text)
    scan_path = ctx.work_dir / "slop_scan.json"
    if scan_path.exists():
        gate = slop_gate.summarize(json.loads(scan_path.read_text(encoding="utf-8")))
        slop = _check("AI slop check", gate.ready, slop_gate.verdict(gate))
    else:
        slop = _check("AI slop check", None, "not run")
    dashes = count_dashes(final_text)
    try:
        submit_by = json.loads(ctx.pursuit.get("target_dates") or "{}").get("submit_by")
    except ValueError:
        submit_by = None
    if submit_by:
        passed = ctx.today.isoformat() > submit_by
        deadline = _check("Internal submit-by date", not passed, f"{submit_by} has passed" if passed else f"by {submit_by}")
    else:
        deadline = _check("Internal submit-by date", None, "not set")
    return [checklist, _check("Placeholders", not any(counts.values()), placeholder_line(counts)),
            page_fit(page_budget(ctx), final_text), slop,
            _check("Dashes", dashes == 0, "none in the final version" if dashes == 0 else f"{dashes} in the final version"),
            deadline]


def submit(ctx: StepContext) -> StepResult:
    """The Submit gate (PW14): the gate's checks, and the packet the owner submits from: each file's portal slot,
    the portal's steps and the deadline. The owner submits on the portal, never the worker."""
    path = ctx.work_dir / "draft_final.md"
    if not path.exists():
        raise llm.PhaseError("Submit gate: there is no final version yet; run Final checks first")
    final_text = path.read_text(encoding="utf-8")
    checks = _gate_checks(ctx, final_text)
    section = _skill("## Phase 6:")
    instructions = section[:section.index("### After submission")].strip() if "### After submission" in section else section
    said = "\n".join(f"- {c['check']}: {c['detail']}" for c in checks)
    reply = ctx.ask(Prompt(system_prompt("a proposal manager", "the Submit gate", "proposal-drafting", instructions, PACKET_SPEC),
                           user_prompt(ctx, ("THE GATE'S CHECKS, FROM THE WORKER", said),
                                       ("REQUIREMENTS ANALYSIS, FROM STEP 4", ctx.earlier("requirements.md")),
                                       ("SUBMISSION CHECKLIST AND DATES, FROM STEP 4", ctx.earlier("submission_checklist.md")),
                                       ("THE FINAL VERSION", final_text))),
                    "writing the submission packet", PACKET_TOKENS)
    document, data = split_reply(reply)
    saved = ctx.save("submission_packet.md", document or reply, "Submission packet")
    files = [{"file": str(f["file"]).strip(), "slot": str(f.get("slot") or "").strip()}
             for f in data.get("files") or [] if isinstance(f, dict) and str(f.get("file") or "").strip()]
    passing = sum(1 for c in checks if c["ok"])
    lines = [f"{passing} of {len(checks)} checks pass"] + [f"{c['check']}: {c['detail']}" for c in checks if c["ok"] is False]
    return StepResult(summary=bullets(lines), files=[saved],
                      content={"document": document, "checks": checks, "files": files,
                               "portal_steps": strings(data.get("portal_steps")),
                               "deadline": str(data.get("deadline") or "").strip() or ctx.record.call.get("due_date"),
                               "call_page": ctx.record.call.get("url"), "question": QUESTIONS["submit"]})


RUNNERS = {"outline": outline, "draft": draft, "compliance": compliance, "reviews": reviews, "final": final, "submit": submit}
