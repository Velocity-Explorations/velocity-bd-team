"""Workspace notices in Slack (PW18, phase 10 of docs/design/redesign-plan.md).

    workspace.announce()          # every few minutes: cards for pursued calls without one, then steps ready
    workspace.morning()           # at 08:00: steps behind their target, then a digest per owner
    workspace.drafts_needing_owners()   # every few minutes: a draft that has stopped for its owner (PRO-974)

A step ready for its owner, and a step behind its target date, are posted once each in the call's thread,
mentioning the owner by the Slack id DASHBOARD_USERS gives (`Name=<Slack id>`, comma separated). A pursued
call with no card gets one first, so its notices have a thread. Each morning every owner with steps waiting on
them (ready, failed, or past the budget) gets one digest in the channel. What was posted is kept as pursuit
events, so a notice goes out once; the digest's day is kept in data/slack/.

None of those posts until WORKSPACE_SLACK is on: the team asked for fewer automatic posts in the channel (28 Oct).
drafts_needing_owners has a switch of its own, DRAFT_SLACK (David, 10 Dec 2026): one message in the channel, tagging the
owner, each time a draft in Semi-Auto or Auto stops for them, and one when the rounds of fixes end with a problem the
text should have fixed. It posts counts and links, never the proposal's words.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.parse
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from config import get
from ledger import queries as lq
from slack.sink import SLACK_USER_ID, SlackClient, channel_id, dashboard_url, post_call

log = logging.getLogger("slack.workspace")

ROOT = Path(__file__).resolve().parent.parent
DIGEST_FILE = ROOT / "data" / "slack" / "workspace_digest.txt"
DASHBOARD_ENV = ROOT / "dashboard" / ".env.local"        # the dashboard's own settings, which list its people
WORK_ROOT = ROOT / "data" / "drafting" / "pursuits"      # the worker's folders, for what a draft's facts check left
POSTS_WITHIN = timedelta(hours=24)                       # a stop older than this is not posted, so switching on posts no old ones
TITLE_CHARS = 90
STEP_NAMES = {
    "discovery": "Step 1, Discovery",
    "summary": "Step 2, Opportunity summary",
    "alignment": "Step 3, Alignment",
    "requirements": "Step 4, Requirements and checklist",
    "go_no_go": "The Go or no-go gate",
    "outline": "Step 5, Outline",
    "draft": "Step 6, First draft",
    "compliance": "Step 7, Compliance check",
    "reviews": "Step 8, Reviews",
    "final": "Step 9, Final checks",
    "submit": "The submission packet",
}
WAITING_WORDS = {"ready": "ready for you", "failed": "failed: Retry it", "blocked": "budget reached: raise the cap"}


def enabled() -> bool:
    """Workspace posts are off until WORKSPACE_SLACK is on."""
    return (get("WORKSPACE_SLACK") or "").strip().lower() == "on"


def _people() -> str:
    """DASHBOARD_USERS from the pipeline's settings, or else from the dashboard's own."""
    found = (get("DASHBOARD_USERS") or "").strip()
    if found or not DASHBOARD_ENV.is_file():
        return found
    lines = DASHBOARD_ENV.read_text(encoding="utf-8").splitlines()
    return next((line.partition("=")[2].strip() for line in lines if line.startswith("DASHBOARD_USERS=")), "")


def slack_ids() -> dict[str, str]:
    """Each person's Slack id from DASHBOARD_USERS (`Name=<Slack id>, ...`, with the email they sign in with beside the name
    in the dashboard's own list); names without one are left out."""
    found = {}
    for entry in _people().split(","):
        name, _, slack_id = entry.rpartition("=")
        if SLACK_USER_ID.match(slack_id.strip()):
            found[re.sub(r"\s*<[^>]*>", "", name).strip()] = slack_id.strip()
    return found


def mention(name: str, ids: dict[str, str]) -> str:
    return f"<@{ids[name]}>" if name in ids else name


def step_name(step: str) -> str:
    return STEP_NAMES.get(step, step)


def workspace_link(call_id: str, step: str | None = None) -> str:
    """A link to the call's workspace at the step, or "" while the dashboard is not hosted."""
    if not dashboard_url():
        return ""
    query = f"?step={urllib.parse.quote(step)}" if step else ""
    return f"<{dashboard_url()}/proposals/{urllib.parse.quote(call_id, safe='')}{query}|Open the workspace>"


def _reply(client: Any, row: dict[str, Any], text: str) -> bool:
    payload = client.call("chat.postMessage", {"channel": row.get("slack_channel") or channel_id(), "thread_ts": row["slack_ts"],
                                               "text": text, "unfurl_links": False})
    return bool(payload)


def announce(client: Any = None) -> dict[str, Any]:
    """Cards for pursued calls without one, then each step newly ready for its owner, in the call's thread."""
    if not enabled():
        return {"off": True}
    client = client or SlackClient()
    cards = sum(1 for row in lq.pursued_calls_without_card() if post_call(row, client))
    ids = slack_ids()
    posted = 0
    for row in lq.steps_to_announce():
        if not lq.needs_owner(row, lq.draft_mode(row)) or not row["slack_ts"]:
            continue   # the worker approves it itself, or the call's card could not be posted
        text = f"{mention(row['owner'], ids)} {step_name(row['step'])} is ready for you. {workspace_link(row['call_id'], row['step'])}"
        if _reply(client, row, text.strip()):
            lq.add_event(row["pursuit_id"], "slack", "slack_ready", f"Posted to Slack: {step_name(row['step'])} is ready", row["id"])
            posted += 1
    return {"cards": cards, "ready": posted}


def _behind(client: Any, today: date, ids: dict[str, str]) -> int:
    posted = 0
    for row in lq.steps_behind_target():
        try:
            target = json.loads(row["target_dates"] or "{}").get(row["step"])
        except ValueError:
            target = None
        if not target or target >= today.isoformat() or not row["slack_ts"]:
            continue
        text = (f"{mention(row['owner'], ids)} {step_name(row['step'])} is behind its target of {target}. "
                f"{workspace_link(row['call_id'], row['step'])}")
        if _reply(client, row, text.strip()):
            lq.add_event(row["pursuit_id"], "slack", "slack_behind", f"Posted to Slack: {step_name(row['step'])} is behind its target",
                         row["id"])
            posted += 1
    return posted


def _digests(client: Any, today: date, ids: dict[str, str]) -> int:
    """One message per owner with what waits on them, once a day."""
    if DIGEST_FILE.exists() and DIGEST_FILE.read_text(encoding="utf-8").strip() == today.isoformat():
        return 0
    waiting: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in lq.steps_waiting_on_owners():
        if row["state"] != "ready" or lq.needs_owner(row, lq.draft_mode(row)):
            waiting[row["owner"]].append(row)
    posted = 0
    for owner, rows in waiting.items():
        head = f"{mention(owner, ids)} {len(rows)} {'step waits' if len(rows) == 1 else 'steps wait'} on you this morning:"
        lines = [f"• {r['title'] or r['call_id']}: {step_name(r['step'])}, {WAITING_WORDS[r['state']]}" for r in rows]
        link = f"<{dashboard_url()}/proposals?view=drafting|Proposals, Drafting>" if dashboard_url() else ""
        payload = client.call("chat.postMessage", {"channel": channel_id(), "text": "\n".join([head, *lines, link]).strip(),
                                                   "unfurl_links": False})
        posted += 1 if payload else 0
    DIGEST_FILE.parent.mkdir(parents=True, exist_ok=True)
    DIGEST_FILE.write_text(today.isoformat(), encoding="utf-8")
    return posted


def morning(client: Any = None, today: date | None = None) -> dict[str, Any]:
    """Steps behind their target, once each in the call's thread; then the digest per owner, once a day (PW18)."""
    if not enabled():
        return {"off": True}
    client = client or SlackClient()
    today = today or date.today()
    ids = slack_ids()
    return {"behind": _behind(client, today, ids), "digests": _digests(client, today, ids)}


# --------------------------------------------------------------- a draft that needs its owner (PRO-974, David, 10 Dec 2026)

ROUNDS_LEFT = re.compile(r"^(?:after (\d+) rounds?|round (\d+) left no fewer), (\d+) still open")


def short_title(title: str) -> str:
    """A call's title for a message: cut at a word, and with nothing Slack would read as markup."""
    words = " ".join(title.split())
    if len(words) > TITLE_CHARS:
        words = words[:TITLE_CHARS].rsplit(" ", 1)[0].rstrip(" ,:;.") + "..."
    return words.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _draft_link(call_id: str, text: str, **query: str) -> str:
    if not dashboard_url():
        return ""
    return f"<{dashboard_url()}/proposals/{urllib.parse.quote(call_id, safe='')}?{urllib.parse.urlencode(query)}|{text}>"


def _why_it_stopped(row: dict[str, Any]) -> str:
    """Where a draft got to and why it waits for its owner, in one sentence's end."""
    step, label, content = row["step"], lq.STEP_LABELS[row["step"]], lq.step_content(row)
    if row["state"] == "failed":
        return f"{label} failed and waits for Retry."
    if row["state"] == "blocked":
        return f"it has reached its ${float(row['budget_usd']):,.0f} cap at {label}."
    if step == "submit":
        return "its submission packet is ready, and only you can submit it."
    if step == "go_no_go":
        said = {"go": "Go", "go_with_conditions": "Go with conditions", "no_go": "No-go"}.get(str(content.get("recommendation")))
        return f"its Go or no-go brief recommends {said}." if said else "nobody could read what its Go or no-go brief recommends."
    if step == "reviews" and (content.get("gold_team") or {}).get("recommendation") == "no_bid":
        return "the Gold team says no-bid."
    from drafting import review_report   # here, since it brings the whole drafting package with it

    team = next((t for t in reversed(review_report.TEAMS) if t.step == step), None)
    if team is None or review_report.found_by(team.gate, content) is None:
        return f"{'the ' if step == 'outline' else ''}{label} {'are' if label.endswith('s') else 'is'} ready for you."
    verdict = review_report.verdict(team.gate, content)
    found = f"the {team.name} {'says ' + verdict.lower() if team.gate == 'gold' else 'passed it' if verdict.startswith(('Passed', 'Ready')) else 'found ' + verdict}"
    return f"{'the ' if step == 'outline' else ''}{label} {'are' if label.endswith('s') else 'is'} ready, and {found}."


def _still_open(row: dict[str, Any], today: date) -> str:
    """What is still open in the draft, in counts, and the next date on its checklist."""
    from drafting import review_report

    checklist = lq.checklist(row["pursuit_id"])
    counts = review_report.open_counts(review_report.still_open(lq.pursuit_steps(row["pursuit_id"]), checklist, WORK_ROOT / f"pursuit-{row['pursuit_id']}"))
    parts = [f"Still open: {', '.join(counts)}."] if counts else []
    due = sorted(i["due_date"] for i in checklist if i["due_date"] and not i["done"])
    if due:
        late = [d for d in due if d < today.isoformat()]
        first = date.fromisoformat((late or due)[0])
        n = len(late) or due.count(due[0])
        items = f"{n} {'item' if n == 1 else 'items'}"
        parts.append(f"Late: {items}, the oldest due {first.day} {first:%b}." if late else f"Next due: {first.day} {first:%b}, {items}.")
    return " ".join(parts)


def _send(client: Any, row: dict[str, Any], lines: list[str], kind: str, said: str) -> bool:
    """Post a draft's message in the channel and keep it in the draft's history, so it goes out once."""
    text = "\n".join(line for line in lines if line)
    if not client.call("chat.postMessage", {"channel": channel_id(), "text": text, "unfurl_links": False}):
        return False
    lq.add_event(row["pursuit_id"], "slack", kind, said, row["id"])
    return True


def drafts_needing_owners(client: Any = None, now: datetime | None = None) -> dict[str, Any]:
    """One message in the channel for each draft in Semi-Auto or Auto that has stopped for its owner since yesterday, tagging
    them: where it got to and why it stopped, what is still open in counts, and links. And one heads-up for each step
    whose rounds ended with something the text should have fixed, while the draft goes on (PRO-973). A Manual draft posts
    nothing: its owner starts every step."""
    if (get("DRAFT_SLACK") or "").strip().lower() != "on":
        return {"off": True}
    client = client or SlackClient()
    now = now or datetime.now(timezone.utc)
    since = (now - POSTS_WITHIN).strftime("%Y-%m-%dT%H:%M:%SZ")
    ids = slack_ids()
    needs = rounds = 0
    for row in lq.rounds_to_post(since):
        left = ROUNDS_LEFT.match(row["decision_note"] or "")
        if not left or lq.draft_mode(row) == "manual":
            continue
        after, still = int(left.group(1) or left.group(2)), int(left.group(3))
        label = lq.STEP_LABELS[row["step"]]
        text = (f"{mention(row['owner'], ids)} Heads-up on *{short_title(row['title'] or row['call_id'])}*: {still} "
                f"{'problem' if still == 1 else 'problems'} the text should have fixed {'is' if still == 1 else 'are'} still there after {after} "
                f"{'round' if after == 1 else 'rounds'} at {'the ' if row['step'] == 'outline' else ''}{label}. The draft went on.")
        rounds += _send(client, row, [text, _draft_link(row["call_id"], "Open the draft", step=row["step"])], "slack_rounds",
                        f"Posted to Slack: {still} still open after {label}'s rounds")
    for row in lq.stops_to_post(since):
        mode = lq.draft_mode(row)
        if mode == "manual" or (row["state"] == "ready" and not lq.needs_owner(row, mode)):
            continue
        links = [_draft_link(row["call_id"], "Open the draft", step=row["step"])]
        if any("color_team_review" in lq.step_content(s) for s in lq.pursuit_steps(row["pursuit_id"])):
            links.append(_draft_link(row["call_id"], "Color Team Review", step=row["step"], view="review"))
        head = f"{mention(row['owner'], ids)} *{short_title(row['title'] or row['call_id'])}* needs you: {_why_it_stopped(row)}"
        needs += _send(client, row, [head, _still_open(row, now.astimezone().date()), "   ".join(x for x in links if x)], "slack_needs_you",
                       f"Posted to Slack: the draft needs {row['owner']}")
    return {"needs": needs, "rounds": rounds}
