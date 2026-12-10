"""Each drafting role's prompt lives in its own file (color team plan, step 1, PRO-903): drafting/roles/<role>.md holds
the role's text exactly, and the code reads it from there. tests/test_drafting_prompts.py still proves every word matches
the reference pipeline, so moving the texts changed none of them."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from drafting import prompts, qualify, slop_rewrite, write
from tests.drafting_reference import DASHES

ROLES = Path(prompts.__file__).resolve().parent / "roles"

# role file: the text it holds, read through the module that uses it
ROLE_TEXTS = {
    "bd-analyst": lambda: prompts.REQUIREMENTS_SYSTEM_PROMPT,
    "capture-strategist": lambda: prompts.ALIGNMENT_SYSTEM_PROMPT,
    "proposal-strategist": lambda: prompts.OUTLINE_SYSTEM_PROMPT,
    "proposal-writer": lambda: prompts.DRAFT_SYSTEM_PROMPT,
    "evaluator": lambda: prompts.REVIEW_PASSES[0]["system"],
    "second-evaluator": lambda: prompts.REVIEW_PASSES[1]["system"],
    "leadership-reviewer": lambda: prompts.REVIEW_PASSES[2]["system"],
    "credibility-reviewer": lambda: prompts.REVIEW_PASSES[3]["system"],
    "compliance-checker": lambda: prompts.COMPLIANCE_SYSTEM_PROMPT,
    "compliance-reviewer": lambda: prompts.CHECKLIST_SYSTEM_PROMPT,
    "formatter": lambda: prompts.FORMAT_SYSTEM_PROMPT,
    "editor": lambda: write.TIGHTEN_SYSTEM,
    "pink-team": lambda: write.PINK_SYSTEM,   # the Pink team's pass at the end of Outline (PRO-904)
    "technical-writer": lambda: write.WRITER_ROLES["technical"],   # the volume writers of the First draft (PRO-905)
    "management-writer": lambda: write.WRITER_ROLES["management"],
    "past-performance-writer": lambda: write.WRITER_ROLES["past performance"],
    "blue-team": lambda: qualify.BLUE_SYSTEM,   # the Blue team's pass at the end of Alignment (PRO-908)
    "white-glove": lambda: write.WHITE_GLOVE_SYSTEM,   # the White glove's pass at the end of Final checks (PRO-909)
    "gold-team": lambda: write.GOLD_SYSTEM,   # the Gold team's recommendation at the end of Reviews (PRO-910)
    "red-team": lambda: write.RED_TEAM_ROLE,   # added to the two evaluators in Reviews (PRO-911)
    "reviser": lambda: write.REVISER_SYSTEM,   # the fixing pass when Reviews comes back (PRO-973)
    "line-editor": lambda: slop_rewrite.SYSTEM,   # rewriting what the AI slop check flags (PRO-954)
}


@pytest.mark.parametrize("name", sorted(ROLE_TEXTS))
def test_each_role_has_its_file_and_the_code_reads_it(name: str) -> None:
    path = ROLES / f"{name}.md"
    assert path.is_file(), path
    raw = path.read_text(encoding="utf-8")
    assert raw.endswith("\n") and not raw.endswith("\n\n"), "one newline at the end, as the loader expects"
    assert prompts.role(name) == raw[:-1] == ROLE_TEXTS[name]()


def test_the_roles_folder_holds_only_the_listed_roles_and_its_readme() -> None:
    assert sorted(p.stem for p in ROLES.glob("*.md") if p.name != "README.md") == sorted(ROLE_TEXTS)
    readme = (ROLES / "README.md").read_text(encoding="utf-8")
    for name in ROLE_TEXTS:
        assert f"`{name}.md`" in readme, name


def test_the_role_texts_left_the_code() -> None:
    """The texts are read from the files, so none of them is written out in prompts.py or write.py any more."""
    for module in (prompts, write, qualify, slop_rewrite):
        source = Path(module.__file__).read_text(encoding="utf-8")
        for name, text in ROLE_TEXTS.items():
            opening = text().split("\n", 1)[0][:60]
            assert opening not in source, (module.__name__, name)


def test_the_role_files_have_no_dashes() -> None:
    for path in ROLES.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert not any(d in text for d in DASHES), path.name


def test_a_missing_role_says_which_file() -> None:
    with pytest.raises(FileNotFoundError, match=re.escape("no-such-role.md")):
        prompts.role("no-such-role")
