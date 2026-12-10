"""The Qualify steps (PW6 to PW10, PRO-577): Discovery, Opportunity summary, Alignment, Requirements and
checklist, and the Go or no-go brief, each run with a stand-in model."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from drafting import inputs, qualify, steps
from drafting.solicitation import CallFile, CallFiles
from drafting.prompts import Prompt
from ledger import queries as lq

FENCE = "`" * 3

DISCOVERY = f"""# Discovery summary

The call asks for an edge AI white paper. The attachments are not in the ledger.

{FENCE}json
{{"key_points": ["Due 1 Dec 2026", "Attachments must be fetched"],
  "tasks": {{"call_page": "for_owner", "attachments": "for_owner", "parent_instructions": "done", "key_facts": "done",
            "past_work": "done", "clashes": "done", "record": "done", "summary": "done"}},
  "owner_fetch": ["The call page on SAM.gov, for amendments"],
  "result_expected": {{"date": "2027-02-15", "words": "Selections are notified within 75 days", "where": "Section 6.2"}}}}
{FENCE}
"""
SUMMARY = f"# Opportunity summary\n\nArmy, edge AI, white paper.\n\n{FENCE}json\n{{\"key_points\": [\"Army edge AI\"], \"worth_it\": \"yes\"}}\n{FENCE}"
ALIGNMENT = (f"# Alignment\n\nStrong on C2, a gap on Army past performance.\n\n{FENCE}json\n"
             '{"key_points": ["Strong on C2"], "verdict": "Strong fit on C2, one gap", '
             '"angle": "Lead with Echo C2 at Cobra Gold; team for Army past performance", '
             '"comparison": "Both lead with Echo C2; the angle adds a teaming partner", '
             '"points": [{"tag": "fits", "text": "Army C2 work matches Echo C2", "source": "Claude and Grok"}, '
             '{"tag": "risk", "text": "No Army past performance", "source": "Grok"}, '
             '{"tag": "banana", "text": "Not a tag", "source": "nowhere"}, {"tag": "needs", "text": "", "source": "x"}]}\n' + FENCE)
REQUIREMENTS = "# Requirements analysis\n\n## 6. SOLICITATION TERMINOLOGY\nKEYWORDS: edge AI"
CHECKLIST = json.dumps({
    "key_points": ["Ten pages, PDF", "Submit by 30 Nov"],
    "checklist": [
        {"part": "registrations", "text": "SAM.gov registration active, UEI and CAGE", "source": "per notice", "owner": "David Wood",
         "due": "2026-11-20", "done": True},
        {"part": "documents", "text": "White paper: 10 pages max, PDF", "source": "per notice section 3", "owner": "Claude",
         "due": "not a date", "done": False},
        {"part": "snacks", "text": "Order lunch", "owner": "David Wood", "due": None, "done": False},
        {"part": "inputs", "text": "Key personnel bios", "source": None, "owner": "", "due": None, "done": False},
    ],
    "submit_by": "2026-12-05",
    "format": {"font": "Arial", "size": 11, "margins": 1, "spacing": None},
    "requirements": {"volumes": "One white paper", "page_limit": "10 pages, 12 point, PDF", "evaluation": "Technical merit",
                     "eligibility": "Small business", "keywords": "edge AI; C2", "snacks": "not a field"},
    "milestones": {"outline": "2026-11-10", "draft": "2026-11-18", "final": "2026-12-04", "lunch": "2026-11-01"},
    "questions": [{"question": "Is a cost volume required?", "deadline": "2026-11-15", "channel": "the contracting officer by email"}],
    "sources": [{"name": "Notice W1-26-R-0001", "what": "the call", "version": "original"}],
})
GO_NO_GO = (f"# Go or no-go brief\n\nModerate fit.\n\n{FENCE}json\n"
            '{"key_points": ["Moderate fit"], "fit": "Moderate fit", "recommendation": "go_with_conditions", '
            '"conditions": ["Sign a teaming partner with Army past performance"], '
            '"fit_reason": "C2 matches; no Army past performance", "win_themes": ["Echo C2 offline", "Fast fielding"], '
            '"gaps": [{"gap": "No Army past performance", "mitigation": "Team with a partner"}, {"gap": "", "mitigation": "x"}], '
            '"effort": "30 days to the deadline; the milestones fit", "recommendation_text": "Go once a partner signs"}\n' + FENCE)
BLUE = f"""# Blue team review

One theme cut.

{FENCE}json
{{"verdict": "cuts", "themes": [{{"theme": "Echo C2 runs offline at the edge", "factor": "Technical merit", "evidence": "Cobra Gold 2026"}},
                               {{"theme": "", "factor": "x", "evidence": "dropped: no theme"}}],
  "cut": [{{"theme": "Fast fielding", "why": "No stated factor scores speed"}}, {{"theme": "", "why": "dropped: no theme"}}]}}
{FENCE}"""
REPLIES = {"discovery": DISCOVERY, "opportunity summary": SUMMARY, "alignment": ALIGNMENT, "blue team review": BLUE,
           "analyzing requirements": REQUIREMENTS, "submission checklist": CHECKLIST, "go or no-go brief": GO_NO_GO}


class Model:
    def __init__(self, replies: dict[str, str] | None = None) -> None:
        self.asked: list[tuple[str, Prompt, int]] = []
        self.replies = replies or REPLIES

    def __call__(self, prompt: Prompt, label: str, max_tokens: int) -> str:
        self.asked.append((label, prompt, max_tokens))
        return self.replies[label]

    def prompt(self, label: str) -> Prompt:
        return next(p for asked, p, _ in self.asked if asked == label)


def _context(tmp_path: Path, model: Model, step: str = "discovery", direction: str | None = "Lead with Echo C2",
             note: str | None = None, previous: dict[str, Any] | None = None) -> tuple[steps.StepContext, list[dict[str, str]]]:
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": "sam-1", "portal": "SAM.gov", "title": "Edge AI for C2", "type": "Sources Sought",
                    "department": "DEPT OF THE ARMY", "due_date": "2026-12-01", "url": "https://sam.gov/opp/1",
                    "description": "The Army seeks edge AI."}, run_id)
    lq.set_human("sam-1", "pursue", "David Wood")
    pursuit_id = lq.start_pursuit("sam-1", "David Wood", format="White paper", direction=direction)
    row = lq.claim_next_step()
    progress: list[dict[str, str]] = []
    ctx = steps.StepContext(pursuit=lq.get_pursuit(pursuit_id), step={**row, "step": step, "request_note": note},
                            record=inputs.gather(pursuit_id), work_dir=tmp_path / f"pursuit-{pursuit_id}", ask=model,
                            progress=lambda states: progress.append(dict(states)), previous=previous, today=date(2026, 10, 28))
    return ctx, progress


def test_a_reply_splits_into_its_document_and_its_data() -> None:
    assert steps.split_reply(f"# Doc\ntext\n{FENCE}json\n{{\"a\": 1}}\n{FENCE}\n") == ("# Doc\ntext", {"a": 1})
    document, data = steps.split_reply(f"# Doc\n{FENCE}json\n{{bad\n{FENCE}")
    assert document.startswith("# Doc") and data == {}
    assert steps.split_reply('{"items": []}') == ("", {"items": []})
    assert steps.split_reply("# Only prose") == ("# Only prose", {})


def test_each_step_follows_its_part_of_the_skill() -> None:
    skill = qualify.SKILL.read_text(encoding="utf-8")
    for step, phase in (("discovery", 1), ("summary", 2), ("alignment", 3), ("requirements", 4), ("go_no_go", 5)):
        assert qualify.skill_section(step).startswith(f"## Phase {phase}:")
        assert qualify.QUESTIONS[step] in skill, step
    assert "Section 2, submission checklist" in qualify.checklist_instructions()


def test_discovery_reports_its_tasks_and_when_the_result_is_expected(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, progress = _context(tmp_path, model)
    result = qualify.discovery(ctx)
    saved = (ctx.work_dir / "discovery.md").read_text(encoding="utf-8")
    assert saved.startswith("# Discovery summary") and "json" not in saved
    assert result.files == [{"name": "Discovery summary", "local": f"{ctx.work_dir.name}/discovery.md",
                             "word": f"{ctx.work_dir.name}/discovery.docx"}]
    assert (ctx.work_dir / "discovery.docx").exists()
    assert result.summary == "- Due 1 Dec 2026\n- Attachments must be fetched"
    assert result.content["tasks"]["call_page"] == "for_owner" and result.content["tasks"]["summary"] == "done"
    assert result.content["owner_fetch"] == ["The call page on SAM.gov, for amendments"]
    assert result.content["question"] == qualify.QUESTIONS["discovery"]
    assert progress[0] == {task: "working" for task in qualify.TASKS} and progress[-1] == result.content["tasks"]
    pursuit = lq.get_pursuit(ctx.pursuit["id"])
    assert (pursuit["result_expected_by"], pursuit["result_expected_source"]) == (
        "2027-02-15", '"Selections are notified within 75 days" (Section 6.2)')
    system, user = model.prompt("discovery")
    assert "## Phase 1: Discovery" in system and "cannot open web pages" in system
    assert "Edge AI for C2" in user and "CLASH CHECK" in user


def test_without_a_date_in_the_call_the_result_is_expected_90_days_after_the_deadline(ledger_db: str, tmp_path: Path) -> None:
    reply = DISCOVERY.replace('"date": "2027-02-15"', '"date": null')
    ctx, _ = _context(tmp_path, Model({**REPLIES, "discovery": reply}))
    qualify.discovery(ctx)
    pursuit = lq.get_pursuit(ctx.pursuit["id"])
    assert (pursuit["result_expected_by"], pursuit["result_expected_source"]) == ("2027-03-01", "default, 90 days after the deadline")


def test_unknown_task_states_are_left_for_the_owner(ledger_db: str, tmp_path: Path) -> None:
    reply = DISCOVERY.replace('"call_page": "for_owner"', '"call_page": "maybe later"').replace('"summary": "done"', '"summary": "x"')
    ctx, _ = _context(tmp_path, Model({**REPLIES, "discovery": reply}))
    tasks = qualify.discovery(ctx).content["tasks"]
    assert (tasks["call_page"], tasks["summary"]) == ("for_owner", "done")


def test_the_opportunity_summary_reads_discovery(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, "summary")
    ctx.save("discovery.md", "# Discovery summary\nFound the BAA.", "Discovery summary")
    result = qualify.summary(ctx)
    assert (ctx.work_dir / "opportunity_summary.md").exists()
    assert result.content["worth_it"] == "yes" and result.summary == "- Army edge AI"
    assert "Found the BAA." in model.prompt("opportunity summary").user


def test_alignment_sets_the_angle_beside_the_owners_direction(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, "alignment")
    result = qualify.alignment(ctx)
    assert result.content["verdict"] == "Strong fit on C2, one gap"
    assert result.content["angle"].startswith("Lead with Echo C2 at Cobra Gold")
    assert result.content["direction"] == "Lead with Echo C2"
    assert result.content["points"] == [{"tag": "fits", "text": "Army C2 work matches Echo C2", "source": "Claude and Grok"},
                                        {"tag": "risk", "text": "No Army past performance", "source": "Grok"}]
    assert "## Phase 3: Alignment" in model.prompt("alignment").system


def test_a_gate_keeps_the_rules_it_applied_and_each_check_with_its_evidence() -> None:
    """Layout v2, assumption A1 (David, 8 Dec 2026): a color team gate's json block may name the rules it checked against
    and each check, whether it passed and its evidence; anything malformed is dropped, and nothing is kept when the reply
    gives neither, so reviews saved before still read the same."""
    data = {"rules": "  The topic's instructions and evaluation criteria A to D.  ",
            "checks": [{"name": "Every requirement has a home", "pass": True, "evidence": "38 of 38"},
                       {"name": "Every section fits", "pass": False, "evidence": "15.5 of 15 pages"},
                       {"name": "", "pass": True, "evidence": "dropped: no name"},
                       {"name": "Half a verdict", "pass": "yes", "evidence": "dropped: pass is neither true nor false"},
                       "dropped: not an object"]}
    assert steps.gate_checks(data) == {
        "rules": "The topic's instructions and evaluation criteria A to D.",
        "checks": [{"name": "Every requirement has a home", "pass": True, "evidence": "38 of 38"},
                   {"name": "Every section fits", "pass": False, "evidence": "15.5 of 15 pages"}]}
    assert steps.gate_checks({"verdict": "pass"}) == {}
    assert steps.gate_checks({"rules": " ", "checks": "none"}) == {}
    assert steps.gate_checks({"checks": [{"name": "A", "pass": True}]}) == {"checks": [{"name": "A", "pass": True, "evidence": ""}]}
    many = {"checks": [{"name": f"Check {n}", "pass": True, "evidence": ""} for n in range(20)]}
    assert len(steps.gate_checks(many)["checks"]) == 12


def test_each_color_team_role_asks_for_the_rules_it_applied_and_its_checks() -> None:
    from drafting import prompts, write

    for role in ("blue-team", "pink-team", "gold-team", "white-glove"):
        text = prompts.role(role)
        assert '"rules"' in text and '"checks"' in text and '"evidence"' in text, role
    assert '"rules"' in write.RATED_SPEC and '"checks"' in write.RATED_SPEC   # the two evaluators, scoring as the Red team
    assert '"rules"' not in write.UNRATED_SPEC   # Velocity leadership is not a gate


def test_the_blue_team_keeps_the_rules_it_applied_and_its_checks(ledger_db: str, tmp_path: Path) -> None:
    reply = (f"# Blue team review\n\nPass.\n\n{FENCE}json\n" + json.dumps({
        "verdict": "pass", "rules": "Section M, factors 1 to 3",
        "checks": [{"name": "Each theme scores against a stated factor", "pass": True, "evidence": "3 of 3"}],
        "themes": [{"theme": "Echo C2 offline", "factor": "Technical merit", "evidence": "Cobra Gold 2026"}], "cut": []}) + f"\n{FENCE}")
    ctx, _ = _context(tmp_path, Model({**REPLIES, "blue team review": reply}), "alignment")
    blue = qualify.alignment(ctx).content["blue_team"]
    assert blue["rules"] == "Section M, factors 1 to 3"
    assert blue["checks"] == [{"name": "Each theme scores against a stated factor", "pass": True, "evidence": "3 of 3"}]


def blue_reply(opening: str, checks: list[dict[str, Any]], cut: list[dict[str, str]]) -> str:
    return f"{opening}\n\n{FENCE}json\n" + json.dumps({"verdict": "cuts" if cut else "pass", "checks": checks, "cut": cut, "themes": [
        {"theme": "Echo C2 offline", "factor": "Technical merit", "evidence": "Cobra Gold 2026"}]}) + f"\n{FENCE}"


CUT = [{"theme": "Fast fielding (45 days)", "why": "No stated factor scores speed"}, {"theme": "Prize wins", "why": "No factor records them"}]


def test_the_blue_teams_checks_are_kept_before_and_after_its_cuts(ledger_db: str, tmp_path: Path) -> None:
    """A check passes when every theme kept does. Judged on the themes as they came, a review that cut three showed three fails
    (David, 9 Dec 2026: "why are all the blue team checks failing?")."""
    checks = [{"name": "Themes score", "pass": True, "before": [1, 3], "after": [1, 1], "evidence": "Speed and prizes score nowhere"},
              {"name": "Discriminators hold", "pass": False, "before": [1, 2], "after": [0, 1], "evidence": "A rival can claim it"},
              {"name": "Evidence on file", "pass": True, "before": [4, 3], "after": "all", "evidence": "counts that cannot be"}]
    ctx, _ = _context(tmp_path, Model({**REPLIES, "blue team review": blue_reply("# Blue team review\n\n2 themes cut", checks, CUT)}), "alignment")
    kept = qualify.alignment(ctx).content["blue_team"]["checks"]
    assert [(c["pass"], c.get("before"), c.get("after")) for c in kept] == [(True, [1, 3], [1, 1]), (False, [1, 2], [0, 1]), (True, None, None)]


@pytest.mark.parametrize(("check", "cut", "said"), [
    ({"pass": True, "before": [7, 9], "after": [6, 6]}, 3, (True, "7 of 9 before the cuts; the 6 kept all pass")),
    ({"pass": False, "before": [7, 9], "after": [5, 6]}, 3, (False, "7 of 9 before the cuts; 1 of the 6 kept fails")),
    ({"pass": False, "before": [7, 9], "after": [4, 6]}, 3, (False, "7 of 9 before the cuts; 2 of the 6 kept fail")),
    ({"pass": True, "before": [1, 2], "after": [1, 1]}, 1, (True, "1 of 2 before the cuts; the 1 kept passes")),
    ({"pass": False, "before": [1, 2], "after": [0, 1]}, 1, (False, "1 of 2 before the cuts; the 1 kept fails")),
    ({"pass": False, "before": [0, 2], "after": [0, 0]}, 2, (False, "0 of 2 before the cuts; none was kept")),
    ({"pass": True, "before": [6, 6], "after": [6, 6]}, 0, (True, "6 of 6 pass")),
    ({"pass": False, "before": [5, 6], "after": [5, 6]}, 0, (False, "5 of 6 pass")),
    ({"pass": False, "evidence": "3 of 5 hold (Echo-EDGE); speed fails"}, 3, (True, "3 of 5 before the cuts; what it kept passes")),   # a review from
    ({"pass": False, "evidence": "Speed scores nowhere"}, 3, (True, "judged before the cuts; what it kept passes")),                  # before PRO-965
    ({"pass": False, "evidence": "3 of 5 hold"}, 0, (False, "")),                      # another team's check, or nothing was cut
    ({"pass": True, "evidence": "12 of 12"}, 0, (True, "")),
])
def test_a_check_reads_before_and_after_the_cuts(check: dict[str, Any], cut: int, said: tuple[bool, str]) -> None:
    assert steps.check_said(check, cut) == said


def test_what_the_blue_team_cut_reaches_the_direction_and_every_later_step(ledger_db: str, tmp_path: Path) -> None:
    """The angle offered at approval marks the cuts, and the assessment the later steps read names them, whichever direction
    the owner keeps (PRO-965)."""
    ctx, _ = _context(tmp_path, Model({**REPLIES, "blue team review": blue_reply("# Blue team review\n\n2 themes cut", [], CUT)}), "alignment")
    result = qualify.alignment(ctx)
    assert result.content["angle"].endswith(" Leave out what the Blue team cut: Fast fielding (45 days); Prize wins.")
    saved = (ctx.work_dir / "alignment.md").read_text(encoding="utf-8")
    assert saved == result.content["document"] + "\n"
    assert saved.endswith("## Cut by the Blue team\n\nLeave these win themes out of the outline and the draft, whatever this assessment says of them:\n\n"
                          "- Fast fielding (45 days): No stated factor scores speed\n- Prize wins: No factor records them\n")
    ctx.previous = {"content": json.dumps(result.content), "state": "changes_asked"}   # done again, its last version is in the prompt
    again = Model({**REPLIES, "alignment": REPLIES["alignment"].replace(FENCE + "json", saved.split("\n", 1)[1] + "\n" + FENCE + "json", 1),
                   "blue team review": blue_reply("# Blue team review\n\n1 theme cut", [], CUT[:1])})
    ctx.ask = again
    redone = qualify.alignment(ctx).content
    assert redone["document"].count("## Cut by the Blue team") == 1 and "Prize wins" not in redone["document"].split("## Cut by the Blue team")[1]
    ctx.ask, ctx.previous = Model({**REPLIES, "blue team review": blue_reply("# Blue team review\n\nPass", [], [])}), None
    content = qualify.alignment(ctx).content
    assert "Blue team" not in content["document"] and "Leave out" not in (content["angle"] or "")


def test_a_direction_names_the_cuts_once_and_fits_the_box() -> None:
    assert steps.leave_out("Lead with Echo.", ["Speed", "Prizes"], 200) == "Lead with Echo. Leave out what the Blue team cut: Speed; Prizes."
    assert steps.leave_out("Lead with Echo. Leave out what the Blue team cut: Speed.", ["Speed"], 200) == "Lead with Echo. Leave out what the Blue team cut: Speed."
    long = steps.leave_out("a" * 300, ["Speed"], 100)
    assert len(long) == 100 and long.endswith("a. Leave out what the Blue team cut: Speed.")
    assert (steps.leave_out("Lead with Echo.", [], 200), steps.leave_out("", ["Speed"], 200)) == ("Lead with Echo.", "")


@pytest.mark.parametrize(("document", "saved"), [
    ("3 themes cut\n\n# Blue Team Review: themes\n\n## Kept\n\nOne.", "# Blue Team Review: themes\n\n3 themes cut\n\n## Kept\n\nOne."),
    ("**Fix first**\n\n## Rules\n\nTwo.", "# Blue team review\n\n**Fix first**\n\n## Rules\n\nTwo."),
    ("# Blue team review\n\nPass.", "# Blue team review\n\nPass."),
    ("The themes look thin.", "# Blue team review\n\nThe themes look thin."),
])
def test_a_review_opens_with_its_heading_and_the_verdict_under_it(document: str, saved: str) -> None:
    assert steps.titled(document, "Blue team review") == saved


def test_alignment_ends_with_a_blue_team_review_of_the_win_themes(ledger_db: str, tmp_path: Path) -> None:
    """Color team gate 1 (PRO-908): the Blue team keeps each win theme an evaluator could record against a stated
    factor, with that factor and the evidence behind it, and cuts the rest, saying why; its review sits beside the
    alignment."""
    model = Model()
    ctx, _ = _context(tmp_path, model, "alignment")
    ctx.work_dir.mkdir(parents=True, exist_ok=True)
    (ctx.work_dir / "opportunity_summary.md").write_text("# Opportunity summary\n\nArmy, edge AI, white paper.", encoding="utf-8")
    result = qualify.alignment(ctx)
    assert [label for label, _, _ in model.asked] == ["alignment", "blue team review"]
    review = (ctx.work_dir / "blue_team_review.md").read_text(encoding="utf-8")
    assert review.startswith("# Blue team review") and "json" not in review
    assert [f["name"] for f in result.files] == ["Alignment", "Blue team review"]
    assert result.content["blue_team"] == {
        "verdict": "cuts",
        "themes": [{"theme": "Echo C2 runs offline at the edge", "factor": "Technical merit", "evidence": "Cobra Gold 2026"}],
        "cut": [{"theme": "Fast fielding", "why": "No stated factor scores speed"}]}
    lines = result.summary.splitlines()
    assert "- Blue team: 1 theme cut, 1 kept" in lines and "- Cut: Fast fielding: No stated factor scores speed" in lines
    system, user = model.prompt("blue team review")
    assert "Blue team" in system and "{company_name}" not in system
    for expected in ("Strong on C2, a gap on Army past performance.", "Army, edge AI, white paper.", "The Army seeks edge AI."):
        assert expected in user, expected


def test_a_set_of_themes_with_nothing_cut_passes_the_blue_team(ledger_db: str, tmp_path: Path) -> None:
    passing = (f'# Blue team review\n\nPass.\n\n{FENCE}json\n{{"verdict": "pass", "themes": [{{"theme": "Echo C2 offline", '
               f'"factor": "Technical merit", "evidence": "Cobra Gold 2026"}}], "cut": []}}\n{FENCE}')
    ctx, _ = _context(tmp_path, Model({**REPLIES, "blue team review": passing}), "alignment")
    result = qualify.alignment(ctx)
    assert result.content["blue_team"]["verdict"] == "pass"
    assert "- Blue team: pass, every win theme scores against a stated factor" in result.summary.splitlines()


def test_a_blue_team_reply_without_a_verdict_says_to_read_the_review(ledger_db: str, tmp_path: Path) -> None:
    ctx, _ = _context(tmp_path, Model({**REPLIES, "blue team review": "# Blue team review\n\nThe themes look thin."}), "alignment")
    result = qualify.alignment(ctx)
    assert result.content["blue_team"] == {"verdict": "unread", "themes": [], "cut": []}
    assert "- Blue team: read its review; it gave no verdict the dashboard could read" in result.summary.splitlines()


def test_the_blue_team_moves_the_review_stage_to_blue_team(ledger_db: str, tmp_path: Path) -> None:
    """Step 4 (PRO-907) for gate 1: the review stage moves forward to Blue team, with the worker's line."""
    ctx, _ = _context(tmp_path, Model(), "alignment")
    result = qualify.alignment(ctx)
    assert lq.get_pursuit(ctx.pursuit["id"])["review_stage"] == "blue"
    last = lq.pursuit_events(ctx.pursuit["id"])[-1]
    assert (last["who"], last["kind"], last["text"]) == (lq.WORKER, "stage", "Review stage: Blue team")
    assert "- Review stage moved to Blue team" in result.summary.splitlines()


def test_the_go_or_no_go_brief_carries_the_themes_the_blue_team_kept(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, "go_no_go")
    ctx.work_dir.mkdir(parents=True, exist_ok=True)
    (ctx.work_dir / "blue_team_review.md").write_text("# Blue team review\n\nKept: Echo C2 offline.", encoding="utf-8")
    qualify.go_no_go(ctx)
    user = model.prompt("go or no-go brief").user
    assert "BLUE TEAM REVIEW, FROM STEP 3" in user and "Kept: Echo C2 offline." in user
    assert "the Blue team kept" in qualify.GO_NO_GO_SPEC


def test_requirements_save_the_analysis_the_checklist_and_the_dates(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, "requirements")
    result = qualify.requirements(ctx)
    assert (ctx.work_dir / "requirements.md").read_text(encoding="utf-8").startswith("# Requirements analysis")
    rendered = (ctx.work_dir / "submission_checklist.md").read_text(encoding="utf-8")
    assert "2.1 Registrations and eligibility" in rendered and "☑" in rendered and "☐" in rendered
    assert "Is a cost volume required?" in rendered and "Notice W1-26-R-0001" in rendered

    items = lq.checklist(ctx.pursuit["id"])
    assert [(i["part"], i["text"], i["owner"], i["due_date"], i["done"]) for i in items] == [
        ("registrations", "SAM.gov registration active, UEI and CAGE", "David Wood", "2026-11-20", 1),
        ("documents", "White paper: 10 pages max, PDF", "Claude", None, 0),
        ("inputs", "Key personnel bios", "David Wood", None, 0),
    ]
    # The model's submit-by fell after the deadline, so it is one business day before; milestones after it go.
    dates = json.loads(lq.get_pursuit(ctx.pursuit["id"])["target_dates"])
    assert dates == {"submit_by": "2026-11-30", "outline": "2026-11-10", "draft": "2026-11-18"}
    assert result.content["submit_by"] == "2026-11-30" and result.content["checklist_items"] == 3
    assert result.content["format"] == {"font": "Arial", "size": 11.0, "margins": 1.0, "spacing": 1.0}
    assert result.content["requirements"] == {"volumes": "One white paper", "page_limit": "10 pages, 12 point, PDF",
                                              "evaluation": "Technical merit", "eligibility": "Small business",
                                              "keywords": "edge AI; C2"}
    from docx import Document
    assert Document(str(ctx.work_dir / "requirements.docx")).styles["Normal"].font.name == "Arial"
    assert Document(str(ctx.work_dir / "submission_checklist.docx")).tables
    assert [f["name"] for f in result.files] == ["Requirements analysis", "Requirements and submission checklist"]
    assert "Section 2, submission checklist" in model.prompt("submission checklist").system
    assert "KEYWORDS: edge AI" in model.prompt("submission checklist").user


def test_the_go_or_no_go_brief_recommends_and_names_its_conditions(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, "go_no_go")
    result = qualify.go_no_go(ctx)
    assert (result.content["fit"], result.content["recommendation"]) == ("Moderate fit", "go_with_conditions")
    assert result.content["conditions"] == ["Sign a teaming partner with Army past performance"]
    assert (result.content["fit_reason"], result.content["win_themes"], result.content["effort"]) == (
        "C2 matches; no Army past performance", ["Echo C2 offline", "Fast fielding"], "30 days to the deadline; the milestones fit")
    assert result.content["gaps"] == [{"gap": "No Army past performance", "mitigation": "Team with a partner"}]
    assert result.content["recommendation_text"] == "Go once a partner signs"
    ctx.ask = Model({**REPLIES, "go or no-go brief": GO_NO_GO.replace(
        '"Moderate fit", "recommendation": "go_with_conditions"', '"Great", "recommendation": "maybe"')})
    again = qualify.go_no_go(ctx).content
    assert (again["fit"], again["recommendation"]) == (None, None)


def test_asking_for_changes_puts_the_note_and_the_last_version_in_the_prompt(ledger_db: str, tmp_path: Path) -> None:
    model = Model()
    previous = {"content": json.dumps({"document": "# Opportunity summary\nThe first version."})}
    ctx, _ = _context(tmp_path, model, "summary", note="Say more about the funding", previous=previous)
    qualify.summary(ctx)
    user = model.prompt("opportunity summary").user
    assert "YOUR LAST VERSION CAME BACK FOR CHANGES\nSay more about the funding" in user
    assert "The first version." in user


@pytest.mark.parametrize("step", list(qualify.RUNNERS))
def test_no_prompt_or_document_carries_a_dash(ledger_db: str, tmp_path: Path, step: str) -> None:
    model = Model()
    ctx, _ = _context(tmp_path, model, step)
    qualify.RUNNERS[step](ctx)
    for _, prompt, _ in model.asked:
        for text in (prompt.system, prompt.user):
            assert chr(0x2013) not in text and chr(0x2014) not in text


def test_alignment_reads_what_earlier_results_taught(ledger_db: str, tmp_path: Path) -> None:
    from ledger.db import q, tx

    model = Model()
    ctx, _ = _context(tmp_path, model, "alignment")
    run_id = lq.start_run("sam_gov")
    lq.upsert_call({"id": "sam-old", "portal": "SAM.gov", "title": "Earlier C2 call", "due_date": "2026-01-15"}, run_id)
    lq.set_human("sam-old", "pursue", "David Wood")
    old = lq.start_pursuit("sam-old", "David Wood", format="White paper")
    with tx() as conn:
        q(conn, "UPDATE pursuits SET state = 'submitted', result = 'lost', result_at = '2026-05-01T12:00:00Z', "
                "next_time = 'Name the research partner before the outline.', debrief = 'Weak teaming' WHERE id = ?", (old,))
    assert [(r["title"], r["result"], r["next_time"]) for r in lq.lessons()] == [
        ("Earlier C2 call", "lost", "Name the research partner before the outline.")]
    qualify.alignment(ctx)
    user = model.prompt("alignment").user
    assert "LESSONS FROM EARLIER RESULTS" in user
    assert "Earlier C2 call (lost): Name the research partner before the outline. Debrief: Weak teaming" in user


def test_discoverys_tasks_name_what_it_does_with_what_it_has() -> None:
    """PRO-957 (9 Dec 2026): the worker cannot open the portal, so no task reads as if it does; it reads the files in the
    draft's folder (PRO-959)."""
    assert qualify.TASKS["call_page"] == "Read the call's saved page"
    assert qualify.TASKS["attachments"] == "Read the call's files"
    assert qualify.TASKS["parent_instructions"] == "Find the parent instructions"


def test_the_qualify_prompts_say_which_files_come_first_and_which_to_fetch(ledger_db: str, tmp_path: Path) -> None:
    """PRO-959: the files' text is in the request's cached start; each prompt names them, and says so when there are none."""
    model = Model()
    ctx, _ = _context(tmp_path, model)
    qualify.discovery(ctx)
    system, user = model.prompt("discovery")
    assert "THE CALL'S OWN FILES\n(none: nobody has put a file in the draft's 00_solicitation folder yet)" in user
    assert "come first under THE CALL'S FILES" in system and "**Read every file**" in system and "Download every attachment" not in system
    ctx.record.files = CallFiles([CallFile("d1", "BAA.pdf", how="PDF, 50 pages", text="Ten pages at most", sent=17),
                                  CallFile("d2", "Rates.xlsx", why="a spreadsheet")])
    qualify.discovery(ctx)
    again = [p for label, p, _ in model.asked if label == "discovery"][-1].user
    assert "The file in the draft's 00_solicitation folder comes first in this request, under THE CALL'S FILES: BAA.pdf." in again
    assert "In the folder but not read: Rates.xlsx (a spreadsheet)." in again and "Ten pages at most" not in again
    qualify.requirements(ctx)
    analysis = model.prompt("analyzing requirements").user
    assert "under THE CALL'S FILES: BAA.pdf" in analysis and "(no solicitation documents available)" not in analysis
