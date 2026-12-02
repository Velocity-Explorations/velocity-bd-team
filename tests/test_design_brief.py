"""docs/design is the dashboard redesign brief that Claude Design reads from GitHub: its parts must be
there, every link between them must resolve, and the text we wrote follows the no-dash rule."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
DESIGN = REPO / "docs" / "design"
SNAPSHOT = DESIGN / "dashboard-snapshot"
THEME = DESIGN / "velocity-theme"
TEXT = {".md", ".html", ".css", ".json"}
MD_LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
HTML_LINK = re.compile(r"""(?:href|src)=["']([^"']+)["']""")
CSS_URL = re.compile(r"""url\(\s*["']?([^"')]+)""")
GITHUB = re.compile(r"https://github\.com/Velocity-Explorations/velocity-bd-team/(?:blob|tree)/main/([^\s)\"'`>]+)")
DASHES = re.compile("[" + chr(0x2013) + chr(0x2014) + "]")   # en dash, em dash
SPEC = DESIGN / "dashboard-design-spec.md"
PROMPTS = DESIGN / "dashboard-build-prompts.md"
SPEC_ID = re.compile(r"^\| ([A-Z]{1,2}\d+) \|", flags=re.M)   # Q4, and two-letter areas such as PW12
ID_RANGE = re.compile(r"\b([A-Z]{1,2})(\d+) to \1(\d+)\b")
ID_ONE = re.compile(r"\(([A-Z]{1,2}\d+)\)")


def _local(target: str) -> bool:
    """A path in this repo: not a URL or anchor, and not a template placeholder such as {{ r.url }}."""
    return not re.match(r"([a-z]+:|#)", target) and "{{" not in target and "${" not in target


def _resolves(base: Path, target: str) -> bool:
    return (base / target.split("#")[0].split("?")[0]).exists()


def test_the_brief_has_its_parts() -> None:
    for part in ("README.md", "dashboard-design-spec.md", "dashboard-build-prompts.md",
                 "dashboard-snapshot/README.md", "dashboard-snapshot/queue.html", "dashboard-snapshot/screens",
                 "velocity-theme/README.md", "velocity-theme/tokens.css", "velocity-theme/components/bundle.css",
                 "redesign-plan.md", "handoff/README.md", "handoff/docs/build-plan.md", "handoff/docs/spec-updates.md",
                 "handoff/velocity-theme/tokens-app.css", "handoff/design/Review Queue Prototype.dc.html"):
        assert (DESIGN / part).exists(), part


@pytest.mark.parametrize("doc", sorted(DESIGN.rglob("*.md")), ids=lambda p: p.relative_to(DESIGN).as_posix())
def test_markdown_links_resolve(doc: Path) -> None:
    text = re.sub(r"```.*?```", "", doc.read_text(encoding="utf-8"), flags=re.S)   # code blocks hold sample markup
    for target in MD_LINK.findall(text):
        if _local(target):
            assert _resolves(doc.parent, target), f"{doc.relative_to(DESIGN).as_posix()}: {target}"


@pytest.mark.parametrize("page", sorted(DESIGN.rglob("*.html")), ids=lambda p: p.relative_to(DESIGN).as_posix())
def test_html_links_resolve(page: Path) -> None:
    text = page.read_text(encoding="utf-8")
    for target in HTML_LINK.findall(text) + CSS_URL.findall(text):
        if _local(target):
            assert _resolves(page.parent, target), f"{page.relative_to(DESIGN).as_posix()}: {target}"


def test_theme_fonts_resolve() -> None:
    css = THEME / "tokens.css"
    fonts = [t for t in CSS_URL.findall(css.read_text(encoding="utf-8")) if _local(t)]
    assert fonts
    for target in fonts:
        assert _resolves(css.parent, target), target


def test_github_links_point_at_files_on_main() -> None:
    """Prompt 0 sends Claude Design to GitHub, so those links must name real paths in this repo."""
    found = 0
    for doc in DESIGN.rglob("*.md"):
        for path in GITHUB.findall(doc.read_text(encoding="utf-8")):
            found += 1
            assert (REPO / path.rstrip("/.,;:")).exists(), f"{doc.name}: {path}"
    assert found


def _kept(root: Path) -> list[Path]:
    """The files git keeps under this folder: what we wrote, not a Claude Design export dropped in locally (9 Nov 2026:
    the top bar board's design system bundle stays on the PC, in .gitignore)."""
    out = subprocess.run(["git", "ls-files", "-z", "--", root.relative_to(REPO).as_posix()], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    return [REPO / name for name in out.split("\0") if name]


def test_no_en_or_em_dash_in_what_we_wrote() -> None:
    """The guides, spec, prompts and theme follow the writing rule; the snapshot pages keep portal data as captured."""
    written = [p for p in _kept(DESIGN) if p.suffix in TEXT and not (p.parent == SNAPSHOT and p.suffix == ".html")]
    assert written
    for path in written:
        assert not DASHES.search(path.read_text(encoding="utf-8")), path.relative_to(DESIGN).as_posix()


def test_prompt_ids_exist_in_the_spec() -> None:
    """Every requirement ID a build prompt names, alone or as a range such as Q1 to Q12, is a row in the spec."""
    prompts = PROMPTS.read_text(encoding="utf-8")
    spec_ids = set(SPEC_ID.findall(SPEC.read_text(encoding="utf-8")))
    named = {f"{letter}{n}" for letter, first, last in ID_RANGE.findall(prompts) for n in range(int(first), int(last) + 1)}
    named |= set(ID_ONE.findall(prompts))
    assert named, "the prompts name no requirement IDs"
    assert sorted(named - spec_ids) == []


def test_prompts_are_numbered_in_order() -> None:
    """Prompt 0 is for Claude Design; prompts 1 to N are phases 1 to N of N."""
    text = PROMPTS.read_text(encoding="utf-8")
    headings = [int(n) for n in re.findall("^## Prompt ([0-9]+):", text, flags=re.M)]
    phases = re.findall("Phase ([0-9]+) of ([0-9]+)", text)
    last = len(headings) - 1
    assert headings == list(range(last + 1))
    assert [int(n) for n, _ in phases] == list(range(1, last + 1))
    assert {int(total) for _, total in phases} == {last}


def test_update_prompt_covers_the_new_structure() -> None:
    """A design made before 26 Oct is updated in Claude Design, not redrawn; the build phases then use it."""
    text = PROMPTS.read_text(encoding="utf-8")
    blocks = re.findall(r"^## Update prompt: Claude Design.*?```text\n(.*?)```", text, flags=re.M | re.S)
    assert len(blocks) == 1
    for ids in ("N1 to N6", "H1 to H5", "P1 to P8", "U1 to U6", "Q9"):
        assert ids in blocks[0]


def test_the_redesign_rows_are_in_the_spec() -> None:
    """The handoff's spec updates (PRO-566): view cards, the new Home, Calls, badges, Proposals, the workspace, sign-in."""
    ids = set(SPEC_ID.findall(SPEC.read_text(encoding="utf-8")))
    wanted = {f"VC{n}" for n in range(1, 5)} | {f"DB{n}" for n in range(1, 4)} | {f"PW{n}" for n in range(1, 26)}
    wanted |= {f"H{n}" for n in range(1, 6)} | {f"Q{n}" for n in range(13, 18)} | {f"P{n}" for n in range(1, 9)} | {"U7"}
    assert sorted(wanted - ids) == []
    assert not {"H6", "H7"} & ids, "H6 and H7 were folded into H4 and H5"


SHAUN = DESIGN / "shaun-round"
BOARDS = ("Main", "Overview", "Pipeline", "InProgress", "Outcomes", "Review")


def test_shauns_round_package_has_its_parts() -> None:
    """Shaun's round (2 Dec 2026): the handoff, its sample data warning, the assumptions and David's answers, the data
    map, the spec updates, the build plan, the six boards with their runtime, and the screenshots."""
    for part in ("README.md", "SAMPLE_DATA.md", "ASSUMPTIONS.md", "ANSWERS.md", "docs/data-map.md", "docs/spec-updates.md",
                 "docs/build-plan.md", "design/bd-team.css", "design/support.js", *(f"design/{b}.dc.html" for b in BOARDS)):
        assert (SHAUN / part).exists(), part
    assert list((SHAUN / "screenshots").glob("*.png"))


def test_shauns_round_rows_are_in_the_spec() -> None:
    """Shaun's round adds the ranking (RK), the review stage (RS), the outcome measures (OC) and Fit review (FR);
    Home keeps H1 to H5, rewritten in place."""
    ids = set(SPEC_ID.findall(SPEC.read_text(encoding="utf-8")))
    wanted = {f"RK{n}" for n in range(1, 7)} | {"RS1", "RS2", "OC1", "OC2", "FR1", "FR2", "FR3"}
    assert sorted(wanted - ids) == []


def test_review_stages_follow_the_color_team_white_paper() -> None:
    """RS1 names the seven color team gates in the white paper's order (David, 2 Dec 2026)."""
    row = re.search(r"^\| RS1 \|(.*)$", SPEC.read_text(encoding="utf-8"), flags=re.M)
    assert row, "RS1 is missing"
    gates = ["Blue team", "Black hat", "Pink team", "Red team", "Green team", "Gold team", "White glove"]
    places = [row.group(1).find(gate) for gate in gates]
    assert -1 not in places, dict(zip(gates, places))
    assert places == sorted(places)


def test_the_design_runtime_has_no_en_or_em_dash() -> None:
    """support.js is the boards' runtime; its comments follow the writing rule like the rest of the package."""
    assert not DASHES.search((SHAUN / "design" / "support.js").read_text(encoding="utf-8"))


def test_shauns_round_is_marked_built_with_the_answers_given_during_it() -> None:
    """PR 9 of the round (PRO-900): the package says it is built and by which pull requests, ANSWERS.md carries the
    answers David gave while it was built, and the spec matches them."""
    readme = (SHAUN / "README.md").read_text(encoding="utf-8")
    assert "Built on 2 Dec 2026" in readme
    for pr in range(204, 214):
        if pr != 205:   # 205 is the Coordinator issue, not a pull request
            assert f"#{pr}" in readme, pr
    answers = (SHAUN / "ANSWERS.md").read_text(encoding="utf-8")
    assert "## Answers given during the build" in answers
    for point in ("ruled out", "pool card", "Fit review's queue", "Who rates", "quarters", "Register"):
        assert point in answers, point
    fr1 = re.search(r"^\| FR1 \|(.*)$", SPEC.read_text(encoding="utf-8"), flags=re.M)
    assert fr1 and "Anyone signed in may rate" in fr1.group(1) and "Anyone in `DASHBOARD_USERS` may rate" not in fr1.group(1)


def test_the_color_team_plan_follows_the_white_papers_gates_as_rs1_does() -> None:
    """PRO-890: docs/plans/color-team.md gives each of the seven gates its own section, in the white paper's order, which is
    RS1's, and says where each sits in the proposal workspace."""
    plan = (REPO / "docs" / "plans" / "color-team.md").read_text(encoding="utf-8")
    gates = ["Blue team", "Black hat", "Pink team", "Red team", "Green team", "Gold team", "White glove"]
    heads = re.findall(r"^### \d\. (.+)$", plan, flags=re.M)
    assert [h.split(":")[0].strip() for h in heads] == gates, heads
    sections = re.split(r"^### \d\. ", plan, flags=re.M)[1:]
    for gate, section in zip(gates, sections):
        assert "**In the workspace:**" in section, gate
        assert "**It checks:**" in section, gate
