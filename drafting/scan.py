"""The AI slop check on every new draft (PW12, PW20 to PW23, phase 8a).

    found = check(pursuit_id, step_id, work_dir / "draft_v1.md", solicitation)

First the fixes the worker makes on its own: the house rule's dashes, and tracking parameters left in
links. Then the private scanner (drafting/slop_gate.py, from AI_SLOP_SCAN) with the proposal profile and
the solicitation's own words exempt. The scan is kept in `slop_scans` with the verdict the page and Slack
show, beside the draft as slop_scan.json and slop_report.md; the page never runs the scanner. Without the
scanner nothing is kept, and the verdict says the check did not run. On a new draft the Writer then
rewrites what the scan flags, and it is scanned again (drafting/slop_rewrite.py, PRO-954). Everything here
reports writing patterns and their fixes only (PW23).
"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from drafting import slop_gate
from drafting.steps import count_dashes, fix_dashes
from ledger import queries as lq

URL = re.compile(r"https?://[^\s)\]>\"']+")
TRACKING = re.compile(r"^(utm_[a-z_]+|fbclid|gclid|dclid|msclkid|mc_cid|mc_eid|igshid)$", re.I)


def strip_tracking(text: str) -> tuple[str, int]:
    """Links without their tracking parameters, and how many were removed."""
    removed = 0

    def clean(match: re.Match[str]) -> str:
        nonlocal removed
        url = match.group(0)
        trailing = ""
        while url and url[-1] in ".,;:":
            url, trailing = url[:-1], url[-1] + trailing
        parts = urlsplit(url)
        if not parts.query:
            return match.group(0)
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        kept = [(key, value) for key, value in pairs if not TRACKING.match(key)]
        if len(kept) == len(pairs):
            return match.group(0)
        removed += len(pairs) - len(kept)
        return urlunsplit(parts._replace(query=urlencode(kept))) + trailing

    return URL.sub(clean, text), removed


def fix_text(text: str) -> tuple[str, int]:
    """The fixes the worker makes before a scan: dashes replaced, tracking parameters removed; how many."""
    dashes = count_dashes(text)
    fixed, removed = strip_tracking(fix_dashes(text))
    return fixed, dashes + removed


def fix(draft: Path) -> int:
    """The worker's own fixes, made in a draft's file; how many."""
    text = draft.read_text(encoding="utf-8")
    fixed, count = fix_text(text)
    if count:
        draft.write_text(fixed, encoding="utf-8")
    return count


def read(draft: Path, solicitation: str) -> dict[str, Any]:
    """The scanner's report on a draft's file, the solicitation's own words exempt. Raises slop_gate.ScanError."""
    source = None
    if solicitation.strip():
        source = draft.parent / "source" / "solicitation.txt"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(solicitation, encoding="utf-8")
    return slop_gate.run_scan(draft, source)


def not_checked(why: slop_gate.ScanError, fixed: int) -> dict[str, Any]:
    """What a draft's step says when the scanner did not run; nothing is kept."""
    return {"verdict": f"Not checked: {why}", "ready": False, "band": None, "placeholders": {}, "fixed": fixed, "scan_id": None}


def keep(pursuit_id: int, step_id: int | None, draft: Path, report: Mapping[str, Any], fixed: int,
         extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Keep a scan of a draft, with `extra` beside the scanner's report (the page fit Check again measures, the passages
    rewritten): in slop_scans, and beside the draft. Returns the verdict, whether the draft is Ready (PW21), the band, the
    fixes made, the scan's id and what went beside the report."""
    gate = slop_gate.summarize(report)
    verdict = slop_gate.verdict(gate)
    kept = {**report, **(extra or {})}
    scan_id = lq.save_slop_scan(pursuit_id, step_id, draft.name, kept, verdict=verdict, ready=gate.ready, fixed_count=fixed,
                                text=draft.read_text(encoding="utf-8"))
    (draft.parent / "slop_scan.json").write_text(json.dumps(kept, indent=2, ensure_ascii=False), encoding="utf-8")
    (draft.parent / "slop_report.md").write_text(slop_gate.render_report(gate, draft), encoding="utf-8")
    return {**(extra or {}), "verdict": verdict, "ready": gate.ready, "band": gate.band, "placeholders": dict(gate.placeholders),
            "fixed": fixed, "scan_id": scan_id}


def check(pursuit_id: int, step_id: int | None, draft: Path, solicitation: str,
          extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Fix a draft where the worker can, scan it and keep the scan. Check again runs this; a new draft's own check also has
    the Writer rewrite what the scan flags (drafting/slop_rewrite.py)."""
    fixed = fix(draft)
    try:
        report = read(draft, solicitation)
    except slop_gate.ScanError as exc:
        return not_checked(exc, fixed)
    return keep(pursuit_id, step_id, draft, report, fixed, extra)
