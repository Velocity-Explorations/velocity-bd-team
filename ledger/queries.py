"""The ledger's query functions. Every component talks to the database through these.

Conventions:
- Every function opens its own transaction; callers never pass connections.
- Timestamps are ISO-8601 UTC text (see ledger.db.now_iso).
- JSON columns (stage_counts, matched_keywords, extra, themes, payload, preview, and the
  workspace's collaborators, builds_on, files, content, task_states) accept a dict/list and are
  stored as JSON text; they come back as text.
"""
from __future__ import annotations

import csv
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from ledger.db import now_iso, one, q, rows, tx

# Columns a portal adapter is allowed to write. Everything else on `calls` belongs to a
# downstream component and is never touched by upsert_call.
SCRAPED_COLUMNS = [
    "portal", "title", "type", "department", "naics_code", "set_aside",
    "posted_date", "due_date", "description", "url", "source_type", "extra",
]

PROPOSAL_COLUMNS = [
    "title", "portal", "agency", "solicitation_id", "type", "role", "partners",
    "submitted_date", "due_date", "requested_value", "outcome", "outcome_date",
    "award_value", "strength_rating", "strength_reason", "why_won_or_lost",
    "use_as_exemplar", "themes", "drive_link", "brief",
]


def _jsonify(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _placeholders(n: int) -> str:
    return ", ".join(["?"] * n)


# ----------------------------------------------------------------------------- runs

def start_run(portal: str | None, dry_run: bool = False, component: str | None = None) -> int:
    """Insert a 'running' row and return its id. component defaults to the portal slug."""
    with tx() as conn:
        cur = q(
            conn,
            "INSERT INTO runs (component, portal, started_at, status, dry_run) "
            "VALUES (?, ?, ?, 'running', ?) RETURNING id",
            (component or portal or "pipeline", portal, now_iso(), 1 if dry_run else 0),
        )
        return int(cur.fetchone()[0])


def finish_run(
    run_id: int,
    status: str,
    stage_counts: Mapping[str, int] | str | None,
    error: str | None = None,
    log_path: str | Path | None = None,
) -> None:
    with tx() as conn:
        q(
            conn,
            "UPDATE runs SET finished_at = ?, status = ?, stage_counts = ?, error = ?, log_path = ? WHERE id = ?",
            (now_iso(), status, _jsonify(stage_counts), error, str(log_path) if log_path else None, run_id),
        )


def latest_run_id(portal: str | None = None, component: str | None = None) -> int | None:
    """Id of the most recent run, optionally for one portal or component."""
    clauses: list[str] = []
    params: list[Any] = []
    if portal is not None:
        clauses.append("portal = ?")
        params.append(portal)
    if component is not None:
        clauses.append("component = ?")
        params.append(component)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with tx() as conn:
        row = one(q(conn, f"SELECT id FROM runs{where} ORDER BY id DESC LIMIT 1", params))
        return int(row["id"]) if row else None


def recent_runs(component: str | None = None, limit: int = 10) -> list[dict[str, Any]]:
    """Newest runs first, optionally for one component (a portal's slug, "slack", ...)."""
    where = " WHERE component = ?" if component else ""
    params: list[Any] = [component] if component else []
    with tx() as conn:
        return rows(q(conn, f"SELECT * FROM runs{where} ORDER BY id DESC LIMIT ?", [*params, limit]))


def get_run(run_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM runs WHERE id = ?", (run_id,)))


# ---------------------------------------------------------------------------- calls

def upsert_call(record: Mapping[str, Any], run_id: int) -> bool:
    """Insert a scraped call or refresh its scraped fields. Returns True when the id is new.

    On update only the keys present in ``record`` (restricted to SCRAPED_COLUMNS) plus
    last_seen_at / last_run_id / updated_at change. filter_*, ai_*, slack_* and human_*
    columns are never written here.
    """
    rec = {k: _jsonify(v) for k, v in record.items()}
    call_id = rec["id"]
    now = now_iso()
    with tx() as conn:
        exists = one(q(conn, "SELECT 1 AS x FROM calls WHERE id = ?", (call_id,)))
        if exists is None:
            cols = ["id", *SCRAPED_COLUMNS, "first_seen_at", "last_seen_at", "first_run_id", "last_run_id", "updated_at"]
            vals = [call_id, *(rec.get(c) for c in SCRAPED_COLUMNS), now, now, run_id, run_id, now]
            q(conn, f"INSERT INTO calls ({', '.join(cols)}) VALUES ({_placeholders(len(cols))})", vals)
            return True
        present = [c for c in SCRAPED_COLUMNS if c in rec]
        sets = "".join(f"{c} = ?, " for c in present)
        vals = [*(rec[c] for c in present), now, run_id, now, call_id]
        q(conn, f"UPDATE calls SET {sets}last_seen_at = ?, last_run_id = ?, updated_at = ? WHERE id = ?", vals)
        return False


def get_call(call_id: str) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM calls WHERE id = ?", (call_id,)))


def calls_on(portals: Sequence[str]) -> list[dict[str, Any]]:
    """Every call on these portals: id, portal, title, type, due_date and extra, read from its JSON (an empty dict
    when it is not an object). DSIP reads AFWERX's and SpaceWERX's cycles here, and its own topics."""
    if not portals:
        return []
    with tx() as conn:
        found = rows(q(conn, f"SELECT id, portal, title, type, due_date, extra FROM calls WHERE portal IN ({_placeholders(len(portals))})",
                       tuple(portals)))
    for row in found:
        try:
            extra = json.loads(row["extra"] or "{}")
        except (TypeError, ValueError):
            extra = {}
        row["extra"] = extra if isinstance(extra, dict) else {}
    return found


def sam_notices_on(portal: str, key: str) -> dict[str, str]:
    """SAM.gov notice ids that a portal's calls carry in extra[key], each with its call id.
    SSC Front Door reposts SAM.gov notices; the SAM.gov adapter skips those (PRO-525)."""
    with tx() as conn:
        found = rows(q(conn, "SELECT id, extra FROM calls WHERE portal = ?", (portal,)))
    notices: dict[str, str] = {}
    for row in found:
        try:
            extra = json.loads(row["extra"] or "{}")
        except (TypeError, ValueError):
            continue
        notice = extra.get(key) if isinstance(extra, dict) else None
        if notice:
            notices[str(notice).lower()] = row["id"]
    return notices


def set_filter(
    call_id: str,
    result: str,
    reason: str | None = None,
    tier: str | None = None,
    keywords: list[str] | None = None,
) -> None:
    with tx() as conn:
        q(
            conn,
            "UPDATE calls SET filter_result = ?, filter_reason = ?, match_tier = ?, matched_keywords = ?, "
            "updated_at = ? WHERE id = ?",
            (result, reason, tier, _jsonify(keywords), now_iso(), call_id),
        )


def set_review(call_id: str, verdict: str, reasoning: str | None) -> None:
    now = now_iso()
    with tx() as conn:
        q(
            conn,
            "UPDATE calls SET ai_verdict = ?, ai_reasoning = ?, reviewed_at = ?, updated_at = ? WHERE id = ?",
            (verdict, reasoning, now, now, call_id),
        )


def set_summary(call_id: str, summary: str) -> None:
    """The review's summary of a call for an executive (phase 9c)."""
    now = now_iso()
    with tx() as conn:
        q(conn, "UPDATE calls SET ai_summary = ?, updated_at = ? WHERE id = ?", (summary, now, call_id))


def calls_without_summary(portal: str | None = None) -> list[dict[str, Any]]:
    """Every call with no summary yet, newest first, from one portal when named: the keyword filter's rejects and
    decided calls too, since All calls and Home show them all."""
    with tx() as conn:
        if portal:
            return rows(q(conn, "SELECT * FROM calls WHERE ai_summary IS NULL AND portal = ? ORDER BY first_seen_at DESC, id", (portal,)))
        return rows(q(conn, "SELECT * FROM calls WHERE ai_summary IS NULL ORDER BY first_seen_at DESC, id"))


def set_slack(call_id: str, channel: str, ts: str) -> None:
    now = now_iso()
    with tx() as conn:
        q(
            conn,
            "UPDATE calls SET slack_channel = ?, slack_ts = ?, posted_at = ?, updated_at = ? WHERE id = ?",
            (channel, ts, now, now, call_id),
        )


def set_human(call_id: str, status: str, by: str, at: str | None = None) -> None:
    """Record a person's decision. It becomes the call's current decision (calls.human_*) and is
    added to the call's history in `decisions`, so an earlier decision by someone else is kept."""
    at = at or now_iso()
    with tx() as conn:
        cur = q(
            conn,
            "UPDATE calls SET human_status = ?, human_by = ?, human_at = ?, updated_at = ? WHERE id = ?",
            (status, by, at, now_iso(), call_id),
        )
        if cur.rowcount == 1:
            q(conn, "INSERT INTO decisions (call_id, decided_by, status, decided_at) VALUES (?, ?, ?, ?)",
              (call_id, by, status, at))


def append_note(call_id: str, text: str, by: str, at: str | None = None) -> str:
    """Append '[at by] text' as a new line on human_notes. Returns the full notes."""
    line = f"[{at or now_iso()} {by}] {text}"
    with tx() as conn:
        row = one(q(conn, "SELECT human_notes FROM calls WHERE id = ?", (call_id,)))
        if row is None:
            raise KeyError(f"no call with id {call_id}")
        notes = f"{row['human_notes']}\n{line}" if row["human_notes"] else line
        q(conn, "UPDATE calls SET human_notes = ?, updated_at = ? WHERE id = ?", (notes, now_iso(), call_id))
        return notes


def calls_for_review(run_id: int) -> list[dict[str, Any]]:
    """Calls seen in this run that passed the filter and have no AI verdict yet."""
    with tx() as conn:
        return rows(q(
            conn,
            "SELECT * FROM calls WHERE last_run_id = ? AND filter_result = 'kept' AND ai_verdict IS NULL "
            "ORDER BY first_seen_at, id",
            (run_id,),
        ))


def calls_where(
    portal: str | None = None,
    filter_result: str | None = None,
    reviewed: bool | None = None,
) -> list[dict[str, Any]]:
    """All calls, narrowed by portal, filter_result ('pending', 'kept', 'rejected') and/or
    whether an AI verdict exists (reviewed=False means ai_verdict IS NULL)."""
    clauses: list[str] = []
    params: list[Any] = []
    if portal is not None:
        clauses.append("portal = ?")
        params.append(portal)
    if filter_result is not None:
        clauses.append("filter_result = ?")
        params.append(filter_result)
    if reviewed is True:
        clauses.append("ai_verdict IS NOT NULL")
    elif reviewed is False:
        clauses.append("ai_verdict IS NULL")
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with tx() as conn:
        return rows(q(conn, f"SELECT * FROM calls{where} ORDER BY first_seen_at, id", params))


def calls_in_run(run_id: int) -> list[dict[str, Any]]:
    """Every call seen (inserted or refreshed) by this run."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM calls WHERE last_run_id = ? ORDER BY first_seen_at, id", (run_id,)))


def new_calls(run_id: int) -> list[dict[str, Any]]:
    """Calls first seen in this run whose verdict is yes or maybe: what gets posted to Slack."""
    with tx() as conn:
        return rows(q(
            conn,
            "SELECT * FROM calls WHERE first_run_id = ? AND ai_verdict IN ('yes', 'maybe') ORDER BY first_seen_at, id",
            (run_id,),
        ))


def pending_feedback() -> list[dict[str, Any]]:
    """Posted to Slack, no human decision yet."""
    with tx() as conn:
        return rows(q(
            conn,
            "SELECT * FROM calls WHERE slack_ts IS NOT NULL AND human_status IS NULL ORDER BY posted_at, id",
        ))


def recent_decisions(limit: int = 20) -> list[dict[str, Any]]:
    """Calls with a human decision, newest decision first."""
    with tx() as conn:
        return rows(q(
            conn,
            "SELECT * FROM calls WHERE human_status IS NOT NULL ORDER BY human_at DESC, updated_at DESC, id LIMIT ?",
            (limit,),
        ))


def export_csv(path: str | Path) -> int:
    """Write every calls row to a UTF-8 CSV. Returns the row count."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tx() as conn:
        data = rows(q(conn, "SELECT * FROM calls ORDER BY first_seen_at, id"))
    with target.open("w", newline="", encoding="utf-8") as fh:
        if data:
            writer = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            writer.writeheader()
            writer.writerows(data)
    return len(data)


# ------------------------------------------------------------------------ proposals

def upsert_proposal(row: Mapping[str, Any]) -> bool:
    """Insert or update a past submission by submission_id. Returns True when new."""
    rec = {k: _jsonify(v) for k, v in row.items()}
    sid = rec["submission_id"]
    now = now_iso()
    present = [c for c in PROPOSAL_COLUMNS if c in rec]
    with tx() as conn:
        exists = one(q(conn, "SELECT 1 AS x FROM proposals WHERE submission_id = ?", (sid,)))
        if exists is None:
            cols = ["submission_id", *present, "synced_at", "updated_at"]
            vals = [sid, *(rec[c] for c in present), now, now]
            q(conn, f"INSERT INTO proposals ({', '.join(cols)}) VALUES ({_placeholders(len(cols))})", vals)
            return True
        sets = "".join(f"{c} = ?, " for c in present)
        vals = [*(rec[c] for c in present), now, now, sid]
        q(conn, f"UPDATE proposals SET {sets}synced_at = ?, updated_at = ? WHERE submission_id = ?", vals)
        return False


def list_proposals(portal: str | None = None, outcome: str | None = None) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if portal is not None:
        clauses.append("portal = ?")
        params.append(portal)
    if outcome is not None:
        clauses.append("outcome = ?")
        params.append(outcome)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    with tx() as conn:
        return rows(q(conn, f"SELECT * FROM proposals{where} ORDER BY submitted_date DESC, submission_id", params))


# ------------------------------------------------------------------ change requests
# The assistant's approval queue (docs/ASSISTANT.md). Every status change is guarded by the
# status it expects, so a request is decided once and carried out once.

# No 'draft' since 9 Nov 2026 (David): a draft starts from Start the draft. The table's check still allows it.
REQUEST_KINDS = ("keyword_change", "rereview", "scan", "fault_report")
REQUEST_OUTCOMES = ("applied", "failed")
OPEN_REQUEST_STATUSES = ("proposed", "approved", "applying")


def _request_json(value: Any) -> str | None:
    """Payloads and previews as JSON text with sorted keys, so equal payloads compare equal."""
    return None if value is None else json.dumps(value, ensure_ascii=False, sort_keys=True)


def create_request(
    kind: str,
    summary: str,
    requested_by: str,
    *,
    portal: str | None = None,
    call_id: str | None = None,
    reason: str | None = None,
    payload: Any = None,
    preview: Any = None,
) -> int:
    """Record a proposed change request. Returns its id."""
    if kind not in REQUEST_KINDS:
        raise ValueError(f"unknown request kind: {kind}")
    now = now_iso()
    with tx() as conn:
        cur = q(
            conn,
            "INSERT INTO change_requests (kind, portal, call_id, summary, reason, payload, preview, status, "
            "requested_by, requested_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'proposed', ?, ?, ?) RETURNING id",
            (kind, portal, call_id, summary, reason or None, _request_json(payload), _request_json(preview),
             requested_by, now, now),
        )
        return int(cur.fetchone()[0])


def get_request(request_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM change_requests WHERE id = ?", (request_id,)))


def list_requests(
    statuses: str | Sequence[str] | None = None,
    limit: int = 50,
    oldest_first: bool = False,
) -> list[dict[str, Any]]:
    """Requests, newest first (or oldest first), optionally with one of the given statuses."""
    wanted = (statuses,) if isinstance(statuses, str) else tuple(statuses or ())
    where = f" WHERE status IN ({_placeholders(len(wanted))})" if wanted else ""
    order = "ASC" if oldest_first else "DESC"
    with tx() as conn:
        return rows(q(conn, f"SELECT * FROM change_requests{where} ORDER BY id {order} LIMIT ?", [*wanted, limit]))


def count_requests(status: str) -> int:
    with tx() as conn:
        row = one(q(conn, "SELECT COUNT(*) AS n FROM change_requests WHERE status = ?", (status,)))
        return int(row["n"]) if row else 0


def find_open_request(kind: str, portal: str | None, call_id: str | None, payload: Any) -> dict[str, Any] | None:
    """An open request (proposed, approved or applying) asking for exactly the same thing."""
    clauses = ["kind = ?", f"status IN ({_placeholders(len(OPEN_REQUEST_STATUSES))})"]
    params: list[Any] = [kind, *OPEN_REQUEST_STATUSES]
    for column, value in (("portal", portal), ("call_id", call_id), ("payload", _request_json(payload))):
        if value is None:
            clauses.append(f"{column} IS NULL")
        else:
            clauses.append(f"{column} = ?")
            params.append(value)
    with tx() as conn:
        return one(q(conn, f"SELECT * FROM change_requests WHERE {' AND '.join(clauses)} ORDER BY id LIMIT 1", params))


def decide_request(request_id: int, approve: bool, by: str, note: str | None = None) -> bool:
    """Approve or reject a proposed request. False when it was not waiting for a decision."""
    now = now_iso()
    with tx() as conn:
        cur = q(
            conn,
            "UPDATE change_requests SET status = ?, decided_by = ?, decided_at = ?, decision_note = ?, updated_at = ? "
            "WHERE id = ? AND status = 'proposed'",
            ("approved" if approve else "rejected", by, now, note or None, now, request_id),
        )
        return cur.rowcount == 1


def _move_request(request_id: int, expected: str, status: str, result: str | None) -> bool:
    now = now_iso()
    applied_at = now if status == "applied" else None
    with tx() as conn:
        cur = q(
            conn,
            "UPDATE change_requests SET status = ?, result = COALESCE(?, result), "
            "applied_at = COALESCE(?, applied_at), updated_at = ? WHERE id = ? AND status = ?",
            (status, result, applied_at, now, request_id, expected),
        )
        return cur.rowcount == 1


def claim_request(request_id: int) -> bool:
    """approved -> applying. False when someone else claimed it first, or it is not approved."""
    return _move_request(request_id, "approved", "applying", None)


def release_request(request_id: int, result: str) -> bool:
    """applying -> approved, with a note saying what it is waiting for."""
    return _move_request(request_id, "applying", "approved", result)


def finish_request(request_id: int, status: str, result: str) -> bool:
    """applying -> applied or failed, with what happened."""
    if status not in REQUEST_OUTCOMES:
        raise ValueError(f"finish_request takes applied or failed, not {status}")
    return _move_request(request_id, "applying", status, result)


def note_request(request_id: int, result: str) -> bool:
    """Update an approved request's note (what it is waiting for) without changing its status."""
    with tx() as conn:
        cur = q(conn, "UPDATE change_requests SET result = ?, updated_at = ? WHERE id = ? AND status = 'approved'",
                (result, now_iso(), request_id))
        return cur.rowcount == 1


# --------------------------------------------------------------------------------- judgments
# Each judge's verdict on each call (migration 003). calls.ai_verdict stays the Claude review's
# and decides what is posted; these rows let the judges be compared.

def add_judgment(call_id: str, judge: str, model: str, verdict: str, reasoning: str | None,
                 rated_at: str | None = None) -> None:
    """Record one judge's verdict on a call. A newer row for the same call and judge supersedes older ones."""
    with tx() as conn:
        q(conn, "INSERT INTO judgments (call_id, judge, model, verdict, reasoning, rated_at) VALUES (?, ?, ?, ?, ?, ?)",
          (call_id, judge, model, verdict, reasoning, rated_at or now_iso()))


def set_main_work(call_id: str, judge: str, tag: str) -> None:
    """The work tag a judge named as most of what the buyer wants, on its newest judgment of the call (PRO-487)."""
    with tx() as conn:
        q(conn, "UPDATE judgments SET main_work = ? WHERE id = "
                "(SELECT MAX(id) FROM judgments WHERE call_id = ? AND judge = ?)", (tag, call_id, judge))


def main_work_by_call() -> dict[str, dict[str, str]]:
    """What each judge's newest judgment names as each call's main work; a judge that named none is left out."""
    with tx() as conn:
        found = rows(q(conn, "SELECT call_id, judge, main_work FROM judgments ORDER BY id"))
    named: dict[str, dict[str, str]] = {}
    for row in found:
        judges = named.setdefault(row["call_id"], {})
        if row["main_work"]:
            judges[row["judge"]] = row["main_work"]
        else:
            judges.pop(row["judge"], None)
    return {call_id: judges for call_id, judges in named.items() if judges}


def verdicts_by_call() -> dict[str, dict[str, str]]:
    """Each judge's newest verdict on each call."""
    with tx() as conn:
        found = rows(q(conn, "SELECT call_id, judge, verdict FROM judgments ORDER BY id"))
    verdicts: dict[str, dict[str, str]] = {}
    for row in found:
        verdicts.setdefault(row["call_id"], {})[row["judge"]] = row["verdict"]
    return verdicts


def rated_at_by_call() -> dict[str, dict[str, str]]:
    """When each judge last rated each call (run.py --rejudge-open --judged-before)."""
    with tx() as conn:
        found = rows(q(conn, "SELECT call_id, judge, MAX(rated_at) AS rated_at FROM judgments GROUP BY call_id, judge"))
    rated: dict[str, dict[str, str]] = {}
    for row in found:
        rated.setdefault(row["call_id"], {})[row["judge"]] = row["rated_at"]
    return rated


def latest_judgments(call_id: str) -> dict[str, dict[str, Any]]:
    """The newest judgment from each judge on one call, keyed by judge."""
    with tx() as conn:
        found = rows(q(conn, "SELECT judge, model, verdict, reasoning, rated_at FROM judgments "
                             "WHERE call_id = ? ORDER BY id", (call_id,)))
    return {row["judge"]: row for row in found}


# The judge scoreboard, also in docs/LEDGER_SCHEMA.md ("Judge scoreboard"). The team's decision is
# calls.human_status; pursue and submitted mean yes, not_relevant and dismissed mean no. A judge's
# verdict counts only if it was given before the call's first decision, because decided calls are
# among the examples in the judges' prompt.
JUDGE_RECORDS_SQL = """
SELECT j.judge,
       COUNT(*) AS decided,
       SUM(CASE WHEN (j.verdict = 'yes' AND c.human_status IN ('pursue', 'submitted'))
                  OR (j.verdict = 'no' AND c.human_status IN ('not_relevant', 'dismissed')) THEN 1 ELSE 0 END) AS matches,
       SUM(CASE WHEN j.verdict = 'no' AND c.human_status IN ('pursue', 'submitted') THEN 1 ELSE 0 END) AS misses,
       SUM(CASE WHEN j.verdict = 'yes' AND c.human_status IN ('not_relevant', 'dismissed') THEN 1 ELSE 0 END) AS false_alarms
FROM calls AS c
JOIN judgments AS j ON j.call_id = c.id
WHERE c.human_status IS NOT NULL
  AND j.id = (SELECT MAX(e.id) FROM judgments AS e
              WHERE e.call_id = c.id AND e.judge = j.judge
                AND e.rated_at < COALESCE((SELECT MIN(d.decided_at) FROM decisions AS d WHERE d.call_id = c.id AND d.status <> 'unsure'),
                                          c.human_at))
GROUP BY j.judge
ORDER BY j.judge
"""


def calls_without_judgment(judge: str) -> list[dict[str, Any]]:
    """Kept, reviewed calls this judge has not rated yet, oldest first."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM calls WHERE filter_result = 'kept' AND ai_verdict IS NOT NULL "
                            "AND NOT EXISTS (SELECT 1 FROM judgments AS j WHERE j.call_id = calls.id AND j.judge = ?) "
                            "ORDER BY first_seen_at, id", (judge,)))


def judge_records() -> list[dict[str, Any]]:
    """Each judge against the team's decisions: calls it judged before they were decided, matches,
    misses (it said no, the team pursued) and false alarms (it said yes, the team passed)."""
    with tx() as conn:
        return rows(q(conn, JUDGE_RECORDS_SQL))


# --------------------------------------------------------------------------------- tags
# Tags from the set list in review/tags.yaml on each call (migration 006), kept per source: "rule"
# for what the call's own data makes certain, "claude" and "grok" for each judge's picks.

def set_tags(call_id: str, source: str, tags: Sequence[str]) -> None:
    """Replace one source's tags on a call; the other sources' tags stay."""
    now = now_iso()
    with tx() as conn:
        q(conn, "DELETE FROM call_tags WHERE call_id = ? AND source = ?", (call_id, source))
        for tag in dict.fromkeys(tags):
            q(conn, "INSERT INTO call_tags (call_id, tag, source, tagged_at) VALUES (?, ?, ?, ?)",
              (call_id, tag, source, now))


def tags_on(call_id: str) -> dict[str, list[str]]:
    """One call's tags by source, each in the order it was set."""
    with tx() as conn:
        found = rows(q(conn, "SELECT tag, source FROM call_tags WHERE call_id = ? ORDER BY id", (call_id,)))
    by_source: dict[str, list[str]] = {}
    for row in found:
        by_source.setdefault(row["source"], []).append(row["tag"])
    return by_source


def save_tag_list(entries: Sequence[tuple[str, str, str]]) -> None:
    """Rewrite the tag list (migration 007) as (name, group, what it covers), in the list's order."""
    with tx() as conn:
        q(conn, "DELETE FROM tag_list")
        for position, (name, group, covers) in enumerate(entries):
            q(conn, "INSERT INTO tag_list (name, tag_group, covers, position) VALUES (?, ?, ?, ?)",
              (name, group, covers or None, position))


def tag_catalog() -> list[dict[str, Any]]:
    """The tag list as the dashboard reads it, in order."""
    with tx() as conn:
        return rows(q(conn, "SELECT name, tag_group, covers, position FROM tag_list ORDER BY position"))


def tags_by_call() -> dict[str, dict[str, list[str]]]:
    """Every call's tags by source."""
    with tx() as conn:
        found = rows(q(conn, "SELECT call_id, tag, source FROM call_tags ORDER BY id"))
    by_call: dict[str, dict[str, list[str]]] = {}
    for row in found:
        by_call.setdefault(row["call_id"], {}).setdefault(row["source"], []).append(row["tag"])
    return by_call


def calls_without_tags(source: str) -> list[dict[str, Any]]:
    """Kept, reviewed calls with no tags from this judge yet, oldest first."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM calls WHERE filter_result = 'kept' AND ai_verdict IS NOT NULL "
                            "AND NOT EXISTS (SELECT 1 FROM call_tags AS t WHERE t.call_id = calls.id AND t.source = ?) "
                            "ORDER BY first_seen_at, id", (source,)))


# --------------------------------------------------------------------------------- the fit score
# The team's rating of each tag, keyword and NAICS code (migration 013), and each call's score from review/fit.py.

def save_fit_ratings(ratings: Sequence[Mapping[str, Any]]) -> None:
    """Replace the ratings with these: a rating cleared on the page goes from here too."""
    now = now_iso()
    with tx() as conn:
        q(conn, "DELETE FROM fit_ratings")
        for row in ratings:
            q(conn, "INSERT INTO fit_ratings (key, section, name, rating, note, loaded_at) VALUES (?, ?, ?, ?, ?, ?)",
              (row["key"], row["section"], row["name"], row["rating"], row.get("note") or None, now))


def fit_ratings() -> dict[str, str]:
    """Each rated tag, keyword and NAICS code's rating, by its key on the page (work.software, naics.541511)."""
    with tx() as conn:
        return {row["key"]: row["rating"] for row in rows(q(conn, "SELECT key, rating FROM fit_ratings"))}


def set_fit(call_id: str, score: int, band: str, why: Sequence[str]) -> None:
    with tx() as conn:
        q(conn, "UPDATE calls SET fit_score = ?, fit_band = ?, fit_why = ?, updated_at = ? WHERE id = ?",
          (score, band, json.dumps(list(why)), now_iso(), call_id))


def set_listing(call_id: str, listing: str | None) -> None:
    """What kind of listing the call is: Call, Umbrella or Announcement (migration 015); None counts as a call."""
    with tx() as conn:
        q(conn, "UPDATE calls SET listing = ?, updated_at = ? WHERE id = ?", (listing, now_iso(), call_id))


# --------------------------------------------------------------------------------- decisions
# Every decision on every call, kept per person (migration 004). calls.human_status is the
# latest of them, the team's current decision.

def decision_history(call_id: str) -> list[dict[str, Any]]:
    """Every decision on one call, oldest first: who decided, what, when, and any note."""
    with tx() as conn:
        return rows(q(conn, "SELECT decided_by, status, note, decided_at FROM decisions WHERE call_id = ? ORDER BY id",
                      (call_id,)))


# ------------------------------------------------------------------------------ briefs
# The Monday brief, kept per week for the dashboard (migration 005): one row per portal and one
# with no portal for the Top 10 across portals. A newer row for the same week and portal replaces it.

def save_brief(week_of: str, portal: str | None, body: Mapping[str, Any], written_by: str) -> None:
    """Store one part of a week's brief, replacing what that week already held for the portal."""
    with tx() as conn:
        if portal is None:
            q(conn, "DELETE FROM briefs WHERE week_of = ? AND portal IS NULL", (week_of,))
        else:
            q(conn, "DELETE FROM briefs WHERE week_of = ? AND portal = ?", (week_of, portal))
        q(conn, "INSERT INTO briefs (week_of, portal, body, written_by, created_at) VALUES (?, ?, ?, ?, ?)",
          (week_of, portal, json.dumps(dict(body), ensure_ascii=False), written_by, now_iso()))


def briefs_for_week(week_of: str) -> list[dict[str, Any]]:
    """A week's brief rows in the order they were written; `body` is JSON text."""
    with tx() as conn:
        return rows(q(conn, "SELECT id, week_of, portal, body, written_by, created_at FROM briefs "
                            "WHERE week_of = ? ORDER BY id", (week_of,)))


def brief_weeks(limit: int = 52) -> list[str]:
    """The weeks that have a brief, newest first."""
    with tx() as conn:
        found = rows(q(conn, "SELECT DISTINCT week_of FROM briefs ORDER BY week_of DESC LIMIT ?", (limit,)))
    return [r["week_of"] for r in found]


# ------------------------------------------------------------------------------ pursuits
# The proposal workspace (migration 008). A pursuit is one call being drafted, at most one per
# call, and each attempt at a step is a pursuit_steps row. The worker claims queued rows and saves
# its work (ready); the owner approves (the next step is queued), asks for changes (a new attempt
# with the note), retries a failed or blocked attempt, or stops. Every change is guarded by the
# state it expects, so the owner and the worker never both win. Who may decide (only the owner,
# PW17) is the dashboard's check; these record who did.

STEPS = ("discovery", "summary", "alignment", "requirements", "go_no_go", "outline", "draft", "compliance",
         "reviews", "final", "submit")
STEP_LABELS = {
    "discovery": "Discovery", "summary": "Opportunity summary", "alignment": "Alignment",
    "requirements": "Requirements and checklist", "go_no_go": "Go or no-go", "outline": "Outline",
    "draft": "First draft", "compliance": "Compliance check", "reviews": "Reviews", "final": "Final checks",
    "submit": "Submission packet",   # the owner submits on the portal, and Mark submitted records it (PRO-977)
}
NO_GO_STEPS = STEPS[:5]                            # Stop here, no-go: steps 1 to 4 and the gate (PW4, PW10)
# How far a draft runs before it stops for its owner (PRO-969): manual after every step; semi_auto after each color
# team's review and at the two gates; auto at Submit, and where the work says not to bid.
MODES = ("manual", "semi_auto", "auto")
MODE_LABELS = {"manual": "Manual", "semi_auto": "Semi-Auto", "auto": "Auto"}
COLOR_TEAM_STEPS = ("alignment", "outline", "reviews", "final")   # each ends with a color team: Blue; Pink; Red and Gold; White glove
SEMI_AUTO_STOPS = (*COLOR_TEAM_STEPS, "go_no_go", "submit")
DEFAULT_BUDGET_USD = 200.0
WORKER = "worker"
EVENT_KINDS = (
    "started", "step_saved", "approved", "auto_approved", "go", "go_with_conditions", "changes_asked", "retried",
    "failed", "blocked", "stopped", "no_go", "closed", "material", "collaborators", "builds_on", "direction",
    "checklist", "budget", "submitted", "result", "result_date", "check_again", "no_news", "slack_ready", "slack_behind",
    "drive", "folder_moved", "filed", "outcome_filed", "stage", "blocker", "mode",
    "material_off", "material_removed", "sent_back", "slack_needs_you", "slack_rounds",
)
# Shaun's round (PRO-891): a draft's review stage follows the seven gates of Shaun's color team white paper, in order.
REVIEW_STAGES = ("blue", "black_hat", "pink", "red", "green", "gold", "white_glove")
REVIEW_STAGE_LABELS = {"blue": "Blue team", "black_hat": "Black hat", "pink": "Pink team", "red": "Red team",
                       "green": "Green team", "gold": "Gold team", "white_glove": "White glove"}
# The step each built gate ends; sending a draft back returns its review stage to the last gate before the step (PRO-976).
GATE_STEPS = {"blue": "alignment", "pink": "outline", "red": "reviews", "gold": "reviews", "white_glove": "final"}
BLOCKER_MAX = 300
FEEDBACK_KINDS = ("rank", "fit")
FIT_FEEDBACK = ("good_fit", "not_a_fit", "unsure")
FEEDBACK_NOTE_MAX = 2000
_LIVE = "pursuit_id IN (SELECT id FROM pursuits WHERE state = 'working')"


class PursuitRefused(ValueError):
    """Start the draft was refused; the message says why, in words for the person."""


def next_step(step: str) -> str | None:
    """The step after this one, or None after Submit."""
    at = STEPS.index(step)
    return STEPS[at + 1] if at + 1 < len(STEPS) else None


def draft_mode(pursuit: Mapping[str, Any]) -> str:
    """The draft's mode (PRO-969). One started before migration 025 has none, and keeps what its approval setting meant."""
    return pursuit.get("mode") or ("semi_auto" if pursuit.get("approval_mode") == "key_gates" else "manual")


def auto_approver(mode: str) -> str:
    """Who decided a step the worker went on from by itself, as the history says it."""
    return f"{WORKER} ({MODE_LABELS[mode]})"


def by_worker(who: str | None) -> bool:
    """Whether a decision was the worker's own, in Semi-Auto or Auto."""
    return (who or "").startswith(f"{WORKER} (")


def step_content(step: Mapping[str, Any]) -> dict[str, Any]:
    """What a step saved for its card, or nothing when it saved none that can be read."""
    try:
        found = json.loads(step.get("content") or "{}")
    except (TypeError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def needs_owner(step: Mapping[str, Any], mode: str) -> bool:
    """Whether this step waits for the owner in this mode, or the worker goes on by itself (PRO-969, David, 10 Dec
    2026). Submit always waits. Auto also waits where the work says not to bid: a brief that does not recommend Go, one
    nobody could read, or a Gold team that says no-bid."""
    name = step["step"]
    if mode == "manual" or name == "submit":
        return True
    if mode == "semi_auto":
        return name in SEMI_AUTO_STOPS
    if name == "go_no_go":
        return step_content(step).get("recommendation") not in ("go", "go_with_conditions")
    gold = step_content(step).get("gold_team") if name == "reviews" else None
    return isinstance(gold, dict) and gold.get("recommendation") == "no_bid"


def _label(step: Mapping[str, Any]) -> str:
    label = STEP_LABELS.get(step["step"], step["step"])
    return label if int(step["attempt"]) == 1 else f"{label} (attempt {step['attempt']})"


def _with_note(text: str, note: str | None) -> str:
    return f"{text}: {note}" if note else text


def _event(conn: Any, pursuit_id: int, who: str, kind: str, text: str, step_id: int | None, at: str) -> None:
    if kind not in EVENT_KINDS:
        raise ValueError(f"unknown event kind: {kind}")
    q(conn, "INSERT INTO pursuit_events (pursuit_id, step_id, at, who, kind, text) VALUES (?, ?, ?, ?, ?, ?)",
      (pursuit_id, step_id, at, who, kind, text))


def _queue_step(conn: Any, pursuit_id: int, step: str, by: str, note: str | None, now: str) -> int:
    """Queue the next attempt at a step for the worker and make it the pursuit's current step."""
    last = one(q(conn, "SELECT MAX(attempt) AS n FROM pursuit_steps WHERE pursuit_id = ? AND step = ?", (pursuit_id, step)))
    attempt = int((last or {}).get("n") or 0) + 1
    cur = q(conn, "INSERT INTO pursuit_steps (pursuit_id, step, attempt, state, requested_by, request_note, queued_at, "
                  "updated_at) VALUES (?, ?, ?, 'queued', ?, ?, ?, ?) RETURNING id",
            (pursuit_id, step, attempt, by, note, now, now))
    step_id = int(cur.fetchone()[0])
    q(conn, "UPDATE pursuits SET current_step = ?, updated_at = ? WHERE id = ?", (step, now, pursuit_id))
    return step_id


def _spend(conn: Any, step_id: int, cost_usd: float, now: str) -> dict[str, Any]:
    """Add what a step cost to its pursuit's total. Returns the step's row."""
    step = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))
    assert step is not None
    if cost_usd:
        q(conn, "UPDATE pursuits SET cost_usd = cost_usd + ?, updated_at = ? WHERE id = ?", (cost_usd, now, step["pursuit_id"]))
    return step


# The listings never drafted (PRO-922), with the refusal: an umbrella's calls are drafted one by one, and an
# announcement has nothing to submit yet. The dashboard's startRefusal (lib/proposals.ts) says the same.
NOT_DRAFTED = {
    "Umbrella": "This is an umbrella: start the draft on one of its calls.",
    "Announcement": "This is an announcement: there is nothing to submit yet.",
}


def start_pursuit(
    call_id: str,
    owner: str,
    *,
    format: str | None = None,
    mode: str = "manual",
    direction: str | None = None,
    collaborators: Sequence[str] = (),
    builds_on: Sequence[Mapping[str, Any]] = (),
    budget_usd: float = DEFAULT_BUDGET_USD,
) -> int:
    """Start the draft (P6): the pursuit, its Discovery step queued for the worker, and the first line of
    its history. Refused, with the reason, for an unknown call, an umbrella or an announcement (PRO-922),
    a call marked Not relevant, or a call that already has a draft. Returns the pursuit's id."""
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode}")
    now = now_iso()
    with tx() as conn:
        call = one(q(conn, "SELECT human_status, listing FROM calls WHERE id = ?", (call_id,)))
        if call is None:
            raise PursuitRefused(f"No call with id {call_id}.")
        if call["listing"] in NOT_DRAFTED:
            raise PursuitRefused(NOT_DRAFTED[call["listing"]])
        if call["human_status"] == "not_relevant":
            raise PursuitRefused("This call is marked Not relevant.")
        held = one(q(conn, "SELECT owner, created_at FROM pursuits WHERE call_id = ?", (call_id,)))
        if held is not None:
            raise PursuitRefused(f"This call already has a draft, started by {held['owner']} on {held['created_at'][:10]}.")
        cur = q(conn, "INSERT INTO pursuits (call_id, owner, collaborators, format, mode, direction, builds_on, "
                      "current_step, state, budget_usd, created_at, updated_at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'working', ?, ?, ?) RETURNING id",
                (call_id, owner, _jsonify(list(collaborators)) if collaborators else None, format, mode,
                 direction or None, _jsonify([dict(b) for b in builds_on]) if builds_on else None, STEPS[0],
                 budget_usd, now, now))
        pursuit_id = int(cur.fetchone()[0])
        step_id = _queue_step(conn, pursuit_id, STEPS[0], owner, None, now)
        _event(conn, pursuit_id, owner, "started", f"Started the draft: {format or 'format not set'}, {MODE_LABELS[mode]}", step_id, now)
        return pursuit_id


def get_pursuit(pursuit_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM pursuits WHERE id = ?", (pursuit_id,)))


def pursuit_for_call(call_id: str) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM pursuits WHERE call_id = ?", (call_id,)))


def list_pursuits(states: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Pursuits, oldest first, optionally only those in the given states."""
    wanted = tuple(states or ())
    where = f" WHERE state IN ({_placeholders(len(wanted))})" if wanted else ""
    with tx() as conn:
        return rows(q(conn, f"SELECT * FROM pursuits{where} ORDER BY id", wanted))


def get_step(step_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))


def pursuit_steps(pursuit_id: int) -> list[dict[str, Any]]:
    """Every attempt at every step of a pursuit, oldest first."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuit_steps WHERE pursuit_id = ? ORDER BY id", (pursuit_id,)))


def latest_steps(pursuit_id: int) -> dict[str, dict[str, Any]]:
    """The newest attempt at each step the pursuit has reached, keyed by step."""
    return {row["step"]: row for row in pursuit_steps(pursuit_id)}


def claim_next_step() -> dict[str, Any] | None:
    """The worker takes the oldest queued step of a pursuit being worked: queued -> working.
    Returns the step's row, or None when nothing is waiting."""
    with tx() as conn:
        waiting = rows(q(conn, f"SELECT id FROM pursuit_steps WHERE state = 'queued' AND {_LIVE} ORDER BY id LIMIT 5"))
        for row in waiting:
            now = now_iso()
            cur = q(conn, f"UPDATE pursuit_steps SET state = 'working', started_at = ?, updated_at = ? "
                          f"WHERE id = ? AND state = 'queued' AND {_LIVE}", (now, now, row["id"]))
            if cur.rowcount == 1:
                return one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (row["id"],)))
    return None


def step_phase(step_id: int, phase: str, index: int, count: int) -> bool:
    """Where a running step has got to (PRO-927): its phase, the phase's place among the step's phases, and when it
    began. Only while the step is working; updated_at is left alone, since progress is shown, never decided on."""
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET phase = ?, phase_index = ?, phase_count = ?, phase_at = ? "
                      "WHERE id = ? AND state = 'working'", (phase, index, count, now_iso(), step_id))
        return cur.rowcount == 1


def step_spent(step_id: int, spent_usd: float, phases: Sequence[Mapping[str, Any]]) -> bool:
    """What a running step has spent so far and each finished model call's label, seconds and cost (PRO-927), only while
    the step is working. cost_usd is still added when the step ends."""
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET spent_usd = ?, phases = ? WHERE id = ? AND state = 'working'",
                (spent_usd, _jsonify([dict(p) for p in phases]), step_id))
        return cur.rowcount == 1


def set_task_states(step_id: int, states: Mapping[str, str]) -> bool:
    """Discovery's tasks and their states (PW6), updated while the worker works the step."""
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET task_states = ?, updated_at = ? WHERE id = ? AND state = 'working'",
                (_jsonify(dict(states)), now_iso(), step_id))
        return cur.rowcount == 1


def finish_step(step_id: int, *, summary: str | None = None, files: Any = None, content: Any = None,
                cost_usd: float = 0.0) -> bool:
    """The worker saved the step's work: working -> ready, with what it cost. False when the step is not
    working, or its pursuit stopped meanwhile; the worker then calls stop_step."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, f"UPDATE pursuit_steps SET state = 'ready', summary = ?, files = ?, content = ?, error = NULL, "
                      f"cost_usd = cost_usd + ?, finished_at = ?, updated_at = ? WHERE id = ? AND state = 'working' AND {_LIVE}",
                (summary, _jsonify(files), _jsonify(content), cost_usd, now, now, step_id))
        if cur.rowcount != 1:
            return False
        step = _spend(conn, step_id, cost_usd, now)
        _event(conn, step["pursuit_id"], WORKER, "step_saved", f"{_label(step)} saved", step_id, now)
        return True


def fail_step(step_id: int, error: str, cost_usd: float = 0.0) -> bool:
    """The step failed: working -> failed, with the reason in words (PW15) and what it cost."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET state = 'failed', error = ?, cost_usd = cost_usd + ?, finished_at = ?, "
                      "updated_at = ? WHERE id = ? AND state = 'working'", (error, cost_usd, now, now, step_id))
        if cur.rowcount != 1:
            return False
        step = _spend(conn, step_id, cost_usd, now)
        _event(conn, step["pursuit_id"], WORKER, "failed", f"{_label(step)} failed: {error}", step_id, now)
        return True


def block_step(step_id: int, reason: str, cost_usd: float = 0.0) -> bool:
    """The step cannot run until a person acts, for example budget reached (PW19): queued or working -> blocked,
    with what it cost when the worker stopped it mid-way."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET state = 'blocked', error = ?, cost_usd = cost_usd + ?, finished_at = ?, "
                      "updated_at = ? WHERE id = ? AND state IN ('queued', 'working')", (reason, cost_usd, now, now, step_id))
        if cur.rowcount != 1:
            return False
        step = _spend(conn, step_id, cost_usd, now)
        _event(conn, step["pursuit_id"], WORKER, "blocked", f"{_label(step)} is waiting: {reason}", step_id, now)
        return True


def stop_step(step_id: int, cost_usd: float = 0.0) -> bool:
    """The worker stops a step whose pursuit stopped while it worked: working -> stopped, with what it cost."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuit_steps SET state = 'stopped', cost_usd = cost_usd + ?, finished_at = ?, updated_at = ? "
                      "WHERE id = ? AND state = 'working' AND pursuit_id IN (SELECT id FROM pursuits WHERE state <> 'working')",
                (cost_usd, now, now, step_id))
        if cur.rowcount != 1:
            return False
        step = _spend(conn, step_id, cost_usd, now)
        _event(conn, step["pursuit_id"], WORKER, "stopped", f"{_label(step)} stopped", step_id, now)
        return True


def _decision_for(step: str, decision: str | None) -> str:
    """What approving this step records: go or go_with_conditions at the gate, approved elsewhere."""
    if step == "submit":
        raise ValueError("Submit is recorded by Mark submitted, not approved like a step")
    allowed = ("go", "go_with_conditions") if step == "go_no_go" else ("approved",)
    chosen = decision or allowed[0]
    if chosen not in allowed:
        raise ValueError(f"{STEP_LABELS.get(step, step)} takes {' or '.join(allowed)}, not {chosen}")
    return chosen


def _decide(conn: Any, step_id: int, state: str, decision: str, by: str, note: str | None,
            expected_updated_at: str | None, now: str) -> bool:
    """ready -> state, recording the decision. Guarded by the pursuit still being worked and, when the
    form carried it, the step's updated_at (C8's pattern), so a stale form changes nothing."""
    sql = (f"UPDATE pursuit_steps SET state = ?, decision = ?, decided_by = ?, decided_at = ?, decision_note = ?, "
           f"updated_at = ? WHERE id = ? AND state = 'ready' AND {_LIVE}")
    params: list[Any] = [state, decision, by, now, note or None, now, step_id]
    if expected_updated_at is not None:
        sql += " AND updated_at = ?"
        params.append(expected_updated_at)
    return q(conn, sql, params).rowcount == 1


def approve_step(step_id: int, by: str, *, decision: str | None = None, note: str | None = None,
                 expected_updated_at: str | None = None, direction: str | None = None,
                 conditions: Sequence[str] = ()) -> int | None:
    """Approve and continue: ready -> approved, and the next step queued. At the gate the decision is go
    or go_with_conditions (PW10), and each condition joins the checklist; at Alignment the direction given is
    carried forward (PW8). By auto_approver is the worker going on in the draft's mode (PRO-969). The dashboard's
    approveStep writes the same. Returns the next step's id, or None when the step was not waiting for this decision."""
    now = now_iso()
    with tx() as conn:
        step = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))
        if step is None:
            return None
        chosen = _decision_for(step["step"], decision)
        following = next_step(step["step"])
        wanted = [c.strip() for c in conditions if c.strip()] if chosen == "go_with_conditions" else []
        if following is None or not _decide(conn, step_id, "approved", chosen, by, note or "\n".join(wanted) or None,
                                            expected_updated_at, now):
            return None
        pursuit_id = step["pursuit_id"]
        if direction and direction.strip() and step["step"] == "alignment":
            q(conn, "UPDATE pursuits SET direction = ?, updated_at = ? WHERE id = ?", (direction.strip(), now, pursuit_id))
            _event(conn, pursuit_id, by, "direction", f"Direction: {direction.strip()}", step_id, now)
        queued = _queue_step(conn, pursuit_id, following, by, None, now)
        _add_conditions(conn, pursuit_id, wanted, now)
        mode = next((label for key, label in MODE_LABELS.items() if by == auto_approver(key)), None)
        if mode and chosen == "approved":
            kind, text = "auto_approved", f"{_label(step)} approved automatically ({mode}){f', {note}' if note else ''}"
        elif chosen == "approved":
            kind, text = "approved", _with_note(f"{_label(step)} approved", note)
        else:
            said = "Go" if chosen == "go" else "Go with conditions"
            kind, text = chosen, f"{said}, as the brief recommends ({mode})" if mode else _with_note(said, note)
        _event(conn, pursuit_id, by, kind, text, step_id, now)
        return queued


def _add_conditions(conn: Any, pursuit_id: int, conditions: Sequence[str], now: str) -> None:
    """The conditions of a Go, each a checklist item the owner owns (PW10), after the items already there."""
    if not conditions:
        return
    owner = one(q(conn, "SELECT owner FROM pursuits WHERE id = ?", (pursuit_id,)))["owner"]
    last = one(q(conn, "SELECT MAX(position) AS n FROM checklist_items WHERE pursuit_id = ?", (pursuit_id,)))["n"]
    for position, text in enumerate(conditions, start=0 if last is None else int(last) + 1):
        q(conn, "INSERT INTO checklist_items (pursuit_id, part, position, text, source, owner, due_date, origin, done, "
                "created_at, updated_at) VALUES (?, 'inputs', ?, ?, 'Go with conditions', ?, NULL, 'condition', 0, ?, ?)",
          (pursuit_id, position, text, owner, now, now))


def set_mode(pursuit_id: int, mode: str, by: str) -> bool:
    """Change a working draft's mode (PRO-969), with a line in its history. False when the draft is no longer worked or
    is in that mode already. A step already waiting that the new mode does not stop at goes on at the worker's next look."""
    if mode not in MODES:
        raise ValueError(f"unknown mode: {mode}")
    now = now_iso()
    with tx() as conn:
        pursuit = one(q(conn, "SELECT * FROM pursuits WHERE id = ? AND state = 'working'", (pursuit_id,)))
        if pursuit is None or draft_mode(pursuit) == mode:
            return False
        q(conn, "UPDATE pursuits SET mode = ?, updated_at = ? WHERE id = ?", (mode, now, pursuit_id))
        _event(conn, pursuit_id, by, "mode", f"Mode: {MODE_LABELS[mode]}, was {MODE_LABELS[draft_mode(pursuit)]}", None, now)
        return True


def steps_to_go_on() -> list[dict[str, Any]]:
    """Steps waiting in a draft whose mode does not stop at them, each with its draft's mode and direction: the worker
    approves these before it takes a step, so a switch of mode works while a step runs or waits."""
    with tx() as conn:
        waiting = rows(q(conn, "SELECT s.*, p.mode, p.approval_mode, p.direction FROM pursuit_steps s "
                               "JOIN pursuits p ON p.id = s.pursuit_id WHERE s.state = 'ready' AND p.state = 'working' "
                               "AND s.step = p.current_step ORDER BY s.id"))
    return [step for step in waiting if not needs_owner(step, draft_mode(step))]


def ask_changes(step_id: int, by: str, note: str, *, expected_updated_at: str | None = None) -> int | None:
    """Ask for changes: ready -> changes_asked, and the step queued again as a new attempt carrying the
    note, which the worker puts in its prompt. Returns the new attempt's id, or None when refused."""
    note = (note or "").strip()
    if not note:
        raise ValueError("Ask for changes needs a note saying what to change")
    now = now_iso()
    with tx() as conn:
        step = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))
        if step is None or not _decide(conn, step_id, "changes_asked", "changes_asked", by, note, expected_updated_at, now):
            return None
        redo = _queue_step(conn, step["pursuit_id"], step["step"], by, note, now)
        said = f"{_label(step)} sent back" if by_worker(by) else f"Asked for changes to {_label(step)}"   # a round of fixes (PRO-973)
        _event(conn, step["pursuit_id"], by, "changes_asked", f"{said}: {note}", step_id, now)
        return redo


def retry_step(step_id: int, by: str) -> int | None:
    """Retry a failed or blocked attempt (PW15, PW19) as a new one; the old attempt keeps its error. A redo keeps the
    note it was asked for. Returns the new attempt's id, or None when it was retried already or is not failed or blocked."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, f"UPDATE pursuit_steps SET decision = 'retried', decided_by = ?, decided_at = ?, updated_at = ? "
                      f"WHERE id = ? AND state IN ('failed', 'blocked') AND decision IS NULL AND {_LIVE}",
                (by, now, now, step_id))
        if cur.rowcount != 1:
            return None
        step = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))
        assert step is not None
        redo = _queue_step(conn, step["pursuit_id"], step["step"], by, step["request_note"], now)
        _event(conn, step["pursuit_id"], by, "retried", f"Retried {STEP_LABELS.get(step['step'], step['step'])}", redo, now)
        return redo


def send_back(pursuit_id: int, step: str, by: str, note: str, *, waiting_id: int | None = None) -> int | None:
    """Send a draft back to a step it has passed (PRO-976): the attempt that waits is closed as sent back, the step is
    queued again with the note, the steps after it follow as the mode has it, and the review stage returns to the last
    gate before the step. Earlier attempts keep their decisions. None when refused: the worker has a step, the draft has
    not passed the step, or the page was out of date (waiting_id, the attempt it showed waiting). The dashboard's sendBack
    writes the same. Returns the new attempt's id."""
    if step not in STEPS or step == "submit":
        raise ValueError(f"no step to send a draft back to: {step}")
    note = (note or "").strip()
    if not note:
        raise ValueError("Sending a draft back needs a note saying why")
    now = now_iso()
    with tx() as conn:
        pursuit = one(q(conn, "SELECT * FROM pursuits WHERE id = ? AND state = 'working'", (pursuit_id,)))
        if pursuit is None or STEPS.index(step) >= STEPS.index(pursuit["current_step"]):
            return None
        passed = one(q(conn, "SELECT id FROM pursuit_steps WHERE pursuit_id = ? AND step = ? AND state = 'approved' LIMIT 1", (pursuit_id, step)))
        waiting = one(q(conn, "SELECT * FROM pursuit_steps WHERE pursuit_id = ? AND step = ? ORDER BY id DESC LIMIT 1",
                        (pursuit_id, pursuit["current_step"])))
        if passed is None or waiting is None or (waiting_id is not None and waiting["id"] != waiting_id):
            return None
        closed = q(conn, "UPDATE pursuit_steps SET state = CASE WHEN state = 'ready' THEN 'changes_asked' ELSE state END, decision = 'sent_back', "
                         "decided_by = ?, decided_at = ?, decision_note = ?, updated_at = ? "
                         "WHERE id = ? AND state IN ('ready', 'failed', 'blocked') AND decision IS NULL", (by, now, note, now, waiting["id"]))
        if closed.rowcount != 1:
            return None
        redo = _queue_step(conn, pursuit_id, step, by, note, now)
        _event(conn, pursuit_id, by, "sent_back", f"Sent back to {STEP_LABELS[step]}: {note}", redo, now)
        before = [gate for gate in REVIEW_STAGES if gate in GATE_STEPS and STEPS.index(GATE_STEPS[gate]) < STEPS.index(step)]
        stage, was = before[-1] if before else None, pursuit["review_stage"]
        if was in REVIEW_STAGES and (stage is None or REVIEW_STAGES.index(was) > REVIEW_STAGES.index(stage)):
            q(conn, "UPDATE pursuits SET review_stage = ?, updated_at = ? WHERE id = ?", (stage, now, pursuit_id))
            _event(conn, pursuit_id, by, "stage", f"Review stage: {REVIEW_STAGE_LABELS[stage]}" if stage else "Review stage cleared", None, now)
        return redo


def no_go(step_id: int, by: str, note: str, *, expected_updated_at: str | None = None) -> bool:
    """Stop here, no-go (PW4) or No-go at the gate (PW10): the step stops with the note and the pursuit
    becomes no_go. The dashboard records the call as Not relevant through its own guard (P7)."""
    note = (note or "").strip()
    if not note:
        raise ValueError("No-go needs the reason and what would change the answer")
    now = now_iso()
    with tx() as conn:
        step = one(q(conn, "SELECT * FROM pursuit_steps WHERE id = ?", (step_id,)))
        if step is None:
            return False
        if step["step"] not in NO_GO_STEPS:
            raise ValueError(f"no-go is offered on steps 1 to 4 and the gate, not on {STEP_LABELS.get(step['step'], step['step'])}")
        if not _decide(conn, step_id, "stopped", "no_go", by, note, expected_updated_at, now):
            return False
        q(conn, "UPDATE pursuits SET state = 'no_go', updated_at = ? WHERE id = ? AND state = 'working'", (now, step["pursuit_id"]))
        _event(conn, step["pursuit_id"], by, "no_go", f"No-go at {_label(step)}: {note}", step_id, now)
        return True


def close_pursuit(pursuit_id: int, by: str, note: str | None = None) -> bool:
    """Close a pursuit being worked. Steps waiting for the worker or the owner stop at once; a working
    step is left to the worker, which stops it at its next phase boundary (stop_step)."""
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET state = 'closed', updated_at = ? WHERE id = ? AND state = 'working'", (now, pursuit_id))
        if cur.rowcount != 1:
            return False
        q(conn, "UPDATE pursuit_steps SET state = 'stopped', updated_at = ? "
                "WHERE pursuit_id = ? AND state IN ('queued', 'ready', 'blocked')", (now, pursuit_id))
        _event(conn, pursuit_id, by, "closed", _with_note("Closed", note), None, now)
        return True


def set_review_stage(pursuit_id: int, stage: str | None, by: str) -> bool:
    """Set a working pursuit's review stage by hand (RS1, PRO-891), or clear it with None. False when the pursuit is no
    longer working. Each change adds a line to its history."""
    if stage is not None and stage not in REVIEW_STAGES:
        raise ValueError(f"unknown review stage: {stage}")
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET review_stage = ?, updated_at = ? WHERE id = ? AND state = 'working'",
                (stage, now, pursuit_id))
        if cur.rowcount != 1:
            return False
        text = f"Review stage: {REVIEW_STAGE_LABELS[stage]}" if stage else "Review stage cleared"
        _event(conn, pursuit_id, by, "stage", text, None, now)
        return True


def set_blocker(pursuit_id: int, text: str | None, by: str) -> bool:
    """Set a working pursuit's next blocker (RS1, PRO-891); blank clears it. False when the pursuit is no longer
    working. Each change adds a line to its history."""
    blocker = (text or "").strip() or None
    if blocker is not None and len(blocker) > BLOCKER_MAX:
        raise ValueError(f"a blocker is at most {BLOCKER_MAX} characters")
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET blocker = ?, updated_at = ? WHERE id = ? AND state = 'working'",
                (blocker, now, pursuit_id))
        if cur.rowcount != 1:
            return False
        _event(conn, pursuit_id, by, "blocker", f"Next blocker: {blocker}" if blocker else "Next blocker cleared", None, now)
        return True


def save_call_feedback(call_id: str, by: str, kind: str, *, rating: str | None = None, note: str | None = None,
                       week_of: str) -> None:
    """Keep what one person says about a call (RK5, FR1, PRO-891): a note on its rank (kind rank), or a fit rating
    with an optional reason (kind fit), in the week starting on the Monday `week_of`. One row per call, person and
    kind; giving it again replaces the row."""
    text = (note or "").strip() or None
    if kind not in FEEDBACK_KINDS:
        raise ValueError(f"unknown feedback kind: {kind}")
    if kind == "rank" and (rating is not None or text is None):
        raise ValueError("a note on a call's rank needs its text and carries no rating")
    if kind == "fit" and rating not in FIT_FEEDBACK:
        raise ValueError(f"a fit rating is one of {', '.join(FIT_FEEDBACK)}")
    if text is not None and len(text) > FEEDBACK_NOTE_MAX:
        raise ValueError(f"feedback is at most {FEEDBACK_NOTE_MAX} characters")
    if date.fromisoformat(week_of).weekday() != 0:
        raise ValueError(f"week_of is the Monday a week starts on, not {week_of}")
    with tx() as conn:
        q(conn, "INSERT INTO call_feedback (call_id, given_by, kind, rating, note, week_of, given_at) VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT (call_id, given_by, kind) DO UPDATE SET rating = excluded.rating, note = excluded.note, "
                "week_of = excluded.week_of, given_at = excluded.given_at",
          (call_id, by, kind, rating, text, week_of, now_iso()))


def call_feedback_for_week(week_of: str) -> list[dict[str, Any]]:
    """Every piece of feedback given in the week starting on the Monday `week_of`, by kind, person and call."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM call_feedback WHERE week_of = ? ORDER BY kind, given_by, call_id", (week_of,)))


def add_event(pursuit_id: int, who: str, kind: str, text: str, step_id: int | None = None) -> None:
    """Add a line to a pursuit's history (PW16), for example material someone added."""
    with tx() as conn:
        _event(conn, pursuit_id, who, kind, text, step_id, now_iso())


def remove_material(event_id: int, by: str) -> bool:
    """Take a note or link off the material the worker reads (PRO-971): its line stays in the history as material_off, and
    another says who removed it. Only the draft's owner and the person who added it may. False when it is neither, when it
    was removed already, or when the draft is no longer worked."""
    now = now_iso()
    with tx() as conn:
        note = one(q(conn, "SELECT e.*, p.owner, p.state AS pursuit_state FROM pursuit_events e JOIN pursuits p ON p.id = e.pursuit_id "
                           "WHERE e.id = ? AND e.kind = 'material'", (event_id,)))
        if note is None or note["pursuit_state"] != "working" or by not in (note["owner"], note["who"]):
            return False
        if q(conn, "UPDATE pursuit_events SET kind = 'material_off' WHERE id = ? AND kind = 'material'", (event_id,)).rowcount != 1:
            return False
        _event(conn, note["pursuit_id"], by, "material_removed", f"Removed added material: {note['text']}", note["step_id"], now)
        return True


def pursuit_events(pursuit_id: int) -> list[dict[str, Any]]:
    """A pursuit's history, oldest first."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuit_events WHERE pursuit_id = ? ORDER BY id", (pursuit_id,)))


# ------------------------------------------------------------------------------ the worker
# The Writer's worker (drafting/worker.py, PRO-577): its heartbeat, which tells the dashboard drafting
# is set up (P8); what Discovery and Requirements and checklist leave on the pursuit; and the facts
# Discovery's clash check reads.

WORKER_STATES = ("idle", "working", "stopped")
CHECKLIST_PARTS = ("registrations", "documents", "inputs", "formatting", "reviews", "submission")
# Who put an item on the checklist: Requirements and checklist, a condition of Go, what the Pink team says only a person can
# close, what the Gold team says only a person can do (PRO-973), and what Final checks finds still to fill.
CHECKLIST_ORIGINS = ("requirements", "condition", "outline", "reviews", "final")
# A pursuit's result as the Proposal Register records it: the Register has no "cancelled by the agency", so that
# result is written as no_award (docs/design/handoff/docs/decisions.md).
REGISTER_OUTCOMES = {"won": "won", "lost": "lost", "withdrawn": "withdrawn", "cancelled_by_agency": "no_award"}


def _iso_date(value: str) -> str:
    """A YYYY-MM-DD date, or ValueError."""
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError(f"not a YYYY-MM-DD date: {value!r}")
    return date.fromisoformat(value).isoformat()


def worker_started(name: str) -> None:
    """The worker started: seen now, idle."""
    now = now_iso()
    with tx() as conn:
        q(conn, "INSERT INTO workers (name, started_at, seen_at, state, doing) VALUES (?, ?, ?, 'idle', NULL) "
                "ON CONFLICT (name) DO UPDATE SET started_at = excluded.started_at, seen_at = excluded.seen_at, "
                "state = 'idle', doing = NULL", (name, now, now))


def worker_beat(name: str, state: str, doing: str | None = None) -> None:
    """The worker's heartbeat: seen now, idle, working on something (said in words), or stopped."""
    if state not in WORKER_STATES:
        raise ValueError(f"unknown worker state: {state}")
    now = now_iso()
    with tx() as conn:
        q(conn, "INSERT INTO workers (name, started_at, seen_at, state, doing) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT (name) DO UPDATE SET seen_at = excluded.seen_at, state = excluded.state, doing = excluded.doing",
          (name, now, now, state, doing))


def get_worker(name: str) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM workers WHERE name = ?", (name,)))


# ------------------------------------------------------------------------------ Ask Grok

CHAT_STATES = ("queued", "working", "done", "failed")


def ask_question(thread_id: str, asked_by: str, question: str, page: str | None) -> int:
    """A question for Ask Grok, waiting for run.py --assistant (migration 016). The dashboard writes these; this is
    for tests and the command line."""
    with tx() as conn:
        cur = q(conn, "INSERT INTO chat_messages (thread_id, asked_by, page, question, state, asked_at) "
                      "VALUES (?, ?, ?, ?, 'queued', ?) RETURNING id", (thread_id, asked_by, page, question, now_iso()))
        return int(cur.fetchone()[0])


def get_question(question_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM chat_messages WHERE id = ?", (question_id,)))


def claim_next_question() -> dict[str, Any] | None:
    """The assistant takes the oldest waiting question: queued -> working, guarded so only one process takes it."""
    with tx() as conn:
        for row in rows(q(conn, "SELECT id FROM chat_messages WHERE state = 'queued' ORDER BY id LIMIT 3")):
            cur = q(conn, "UPDATE chat_messages SET state = 'working', started_at = ? WHERE id = ? AND state = 'queued'",
                    (now_iso(), row["id"]))
            if cur.rowcount == 1:
                return one(q(conn, "SELECT * FROM chat_messages WHERE id = ?", (row["id"],)))
    return None


def finish_question(question_id: int, state: str, answer: str, sources: Any = None, tools: Any = None,
                    model: str | None = None, cost_usd: float | None = None) -> None:
    """The answer, or why there is none: working -> done or failed."""
    if state not in ("done", "failed"):
        raise ValueError(f"a question finishes done or failed, not {state}")
    with tx() as conn:
        q(conn, "UPDATE chat_messages SET state = ?, answer = ?, sources = ?, tools = ?, model = ?, cost_usd = ?, "
                "answered_at = ? WHERE id = ?",
          (state, answer, _jsonify(sources) if sources is not None else None, _jsonify(tools) if tools is not None else None,
           model, cost_usd, now_iso(), question_id))


def thread_history(thread_id: str, asked_by: str, before_id: int, limit: int = 8) -> list[dict[str, Any]]:
    """The thread's answered exchanges before this question, oldest first: what Grok is reminded of."""
    with tx() as conn:
        found = rows(q(conn, "SELECT question, answer FROM chat_messages WHERE thread_id = ? AND asked_by = ? AND id < ? "
                             "AND state = 'done' ORDER BY id DESC LIMIT ?", (thread_id, asked_by, before_id, limit)))
    return list(reversed(found))


def chat_spend_today(now: datetime | None = None) -> float:
    """What Ask Grok's answers have cost since midnight UTC, for the day's budget."""
    moment = now or datetime.now(timezone.utc)
    midnight = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    with tx() as conn:
        row = one(q(conn, "SELECT COALESCE(SUM(cost_usd), 0) AS spent FROM chat_messages WHERE answered_at >= ?", (midnight,)))
    return float(row["spent"]) if row else 0.0


def requeue_working_questions() -> int:
    """Questions and draft suggestions a stopped assistant left half done wait again; how many."""
    with tx() as conn:
        found = q(conn, "UPDATE chat_messages SET state = 'queued', started_at = NULL WHERE state = 'working'").rowcount
        return found + q(conn, "UPDATE draft_suggestions SET state = 'queued', started_at = NULL WHERE state = 'working'").rowcount


# ----------------------------------------------------------------- Start the draft's suggestions

def ask_suggestion(call_id: str, asked_by: str) -> int:
    """A request for Start the draft's suggestion (migration 017); the one already waiting for this call, if any."""
    with tx() as conn:
        waiting = one(q(conn, "SELECT id FROM draft_suggestions WHERE call_id = ? AND state IN ('queued', 'working') "
                              "ORDER BY id LIMIT 1", (call_id,)))
        if waiting:
            return int(waiting["id"])
        cur = q(conn, "INSERT INTO draft_suggestions (call_id, asked_by, state, asked_at) VALUES (?, ?, 'queued', ?) RETURNING id",
                (call_id, asked_by, now_iso()))
        return int(cur.fetchone()[0])


def get_suggestion(suggestion_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM draft_suggestions WHERE id = ?", (suggestion_id,)))


def latest_suggestion(call_id: str) -> dict[str, Any] | None:
    """A call's newest suggestion request, whatever its state."""
    with tx() as conn:
        return one(q(conn, "SELECT * FROM draft_suggestions WHERE call_id = ? ORDER BY id DESC LIMIT 1", (call_id,)))


def claim_next_suggestion() -> dict[str, Any] | None:
    """The assistant takes the oldest waiting request: queued -> working, guarded."""
    with tx() as conn:
        for row in rows(q(conn, "SELECT id FROM draft_suggestions WHERE state = 'queued' ORDER BY id LIMIT 3")):
            cur = q(conn, "UPDATE draft_suggestions SET state = 'working', started_at = ? WHERE id = ? AND state = 'queued'",
                    (now_iso(), row["id"]))
            if cur.rowcount == 1:
                return one(q(conn, "SELECT * FROM draft_suggestions WHERE id = ?", (row["id"],)))
    return None


def finish_suggestion(suggestion_id: int, state: str, suggestion: Any = None, note: str | None = None,
                      model: str | None = None, cost_usd: float | None = None) -> None:
    if state not in ("done", "failed"):
        raise ValueError(f"a suggestion finishes done or failed, not {state}")
    with tx() as conn:
        q(conn, "UPDATE draft_suggestions SET state = ?, suggestion = ?, note = ?, model = ?, cost_usd = ?, answered_at = ? "
                "WHERE id = ?", (state, _jsonify(suggestion) if suggestion is not None else None, note, model, cost_usd,
                                 now_iso(), suggestion_id))


def assistant_spend_today(now: datetime | None = None) -> float:
    """What Ask Grok's answers and Start the draft's suggestions have cost since midnight UTC: one daily budget."""
    moment = now or datetime.now(timezone.utc)
    midnight = moment.astimezone(timezone.utc).strftime("%Y-%m-%dT00:00:00Z")
    with tx() as conn:
        row = one(q(conn, "SELECT COALESCE(SUM(cost_usd), 0) AS spent FROM draft_suggestions WHERE answered_at >= ?", (midnight,)))
    return chat_spend_today(moment) + (float(row["spent"]) if row else 0.0)


def steps_in_state(state: str) -> list[dict[str, Any]]:
    """Every attempt in one state, oldest first. At start the worker fails any left working (PW15)."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuit_steps WHERE state = ? ORDER BY id", (state,)))


def set_result_expected(pursuit_id: int, expected_by: str, source: str) -> bool:
    """When the result is expected (P4) and where that came from, from Discovery."""
    expected_by = _iso_date(expected_by)
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET result_expected_by = ?, result_expected_source = ?, updated_at = ? "
                      "WHERE id = ? AND state = 'working'", (expected_by, source, now_iso(), pursuit_id))
        return cur.rowcount == 1


def set_target_dates(pursuit_id: int, dates: Mapping[str, str]) -> bool:
    """Each step's target date and the internal submit-by date (PW9, PW18), from Requirements and checklist."""
    checked = {str(key): _iso_date(value) for key, value in dates.items()}
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET target_dates = ?, updated_at = ? WHERE id = ? AND state = 'working'",
                (_jsonify(checked), now_iso(), pursuit_id))
        return cur.rowcount == 1


def save_checklist(pursuit_id: int, items: Sequence[Mapping[str, Any]], origin: str) -> int:
    """The submission checklist (PW9) as rows, in the order given. Items already met start ticked by the
    worker. A redo replaces the open items of the same origin and keeps the ticked ones, each in its new
    place when it is listed again, so nothing ticked is lost or repeated. Returns the rows added."""
    if origin not in CHECKLIST_ORIGINS:
        raise ValueError(f"unknown checklist origin: {origin}")
    for item in items:
        if item.get("part") not in CHECKLIST_PARTS:
            raise ValueError(f"unknown checklist part: {item.get('part')!r}")
        if not str(item.get("text") or "").strip():
            raise ValueError("a checklist item needs its text")
    now = now_iso()
    added = 0
    with tx() as conn:
        q(conn, "DELETE FROM checklist_items WHERE pursuit_id = ? AND origin = ? AND done = 0", (pursuit_id, origin))
        kept = {r["text"]: r["id"] for r in rows(q(conn, "SELECT id, text FROM checklist_items WHERE pursuit_id = ? "
                                                         "AND origin = ? ORDER BY position, id", (pursuit_id, origin)))}
        for position, item in enumerate(items):
            text = str(item["text"]).strip()
            if text in kept:
                q(conn, "UPDATE checklist_items SET position = ?, updated_at = ? WHERE id = ?", (position, now, kept.pop(text)))
                continue
            done = bool(item.get("done"))
            due = item.get("due_date")
            q(conn, "INSERT INTO checklist_items (pursuit_id, part, position, text, source, owner, due_date, origin, done, "
                    "done_by, done_at, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (pursuit_id, item["part"], position, text, item.get("source") or None, item.get("owner") or None,
               _iso_date(due) if due else None, origin, 1 if done else 0, WORKER if done else None,
               now if done else None, now, now))
            added += 1
        for extra, item_id in enumerate(kept.values(), start=len(items)):
            q(conn, "UPDATE checklist_items SET position = ?, updated_at = ? WHERE id = ?", (extra, now, item_id))
    return added


def checklist(pursuit_id: int) -> list[dict[str, Any]]:
    """A pursuit's checklist in order."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM checklist_items WHERE pursuit_id = ? ORDER BY position, id", (pursuit_id,)))


def calls_titled(title: str, exclude_id: str | None = None) -> list[dict[str, Any]]:
    """Calls with the same title, ignoring case and spaces at the ends: the same call on another portal."""
    with tx() as conn:
        return rows(q(conn, "SELECT id, portal, title, due_date, url, human_status FROM calls "
                            "WHERE LOWER(TRIM(title)) = LOWER(TRIM(?)) AND id <> ? ORDER BY id", (title, exclude_id or "")))


def pursued_calls(exclude_id: str | None = None) -> list[dict[str, Any]]:
    """Calls marked Pursue, for Discovery's check on other pursued calls closing near the same date."""
    with tx() as conn:
        return rows(q(conn, "SELECT id, portal, title, due_date FROM calls WHERE human_status = 'pursue' AND id <> ? "
                            "ORDER BY id", (exclude_id or "",)))


# --------------------------------------------------------------- reviews and the AI slop check
# Phase 8 of the redesign: each scan of a new draft (PW20 to PW23), the reviewers' changes the owner
# decides one by one (PW12), and the worker's jobs other than steps, such as Check again (PW22).

CHANGE_DECISIONS = ("accepted", "rejected", "edited")
REVIEWER_CODES = ("evaluator_1", "evaluator_2", "leadership")   # the external evaluator, the second evaluator, Velocity leadership
WORKER_JOBS = ("slop_scan", "drive_refresh", "fit_scores")
ASSISTANT_JOBS = ("judge_call",)   # a call a person added, for both judges (PRO-985): run.py --assistant may call the review
JOB_KINDS = WORKER_JOBS + ASSISTANT_JOBS
NO_BAND_UNDER_WORDS = 150   # PW21: a scan of a shorter text has no band


def save_slop_scan(pursuit_id: int, step_id: int | None, draft_name: str, report: Mapping[str, Any], *, verdict: str,
                   ready: bool, fixed_count: int, text: str, draft_file_id: str | None = None) -> int:
    """One AI slop check of a draft, as the scanner returned it, with the verdict the page and Slack show."""
    words = int(report.get("words") or 0)
    calibrated = bool((report.get("thresholds") or {}).get("calibrated"))
    with tx() as conn:
        cur = q(conn, "INSERT INTO slop_scans (pursuit_id, step_id, draft_file_id, draft_name, scanned_at, words, band, confidence, "
                      "points, provisional, ready, verdict, fixed_count, result_json, text_lines) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (pursuit_id, step_id, draft_file_id, draft_name, now_iso(), words,
                 report.get("band") if words >= NO_BAND_UNDER_WORDS else None, report.get("confidence"), report.get("points"),
                 0 if calibrated else 1, 1 if ready else 0, verdict, fixed_count, _jsonify(dict(report)), text))
        return int(cur.fetchone()[0])


def latest_slop_scan(pursuit_id: int) -> dict[str, Any] | None:
    """The newest scan of a pursuit's drafts (PW20)."""
    with tx() as conn:
        return one(q(conn, "SELECT * FROM slop_scans WHERE pursuit_id = ? ORDER BY id DESC LIMIT 1", (pursuit_id,)))


def scanned_texts(pursuit_id: int) -> list[dict[str, Any]]:
    """Every scanned draft's text, oldest first: a step's own (step_id), or as people had left it when they chose Check again."""
    with tx() as conn:
        return rows(q(conn, "SELECT id, step_id, draft_name, text_lines FROM slop_scans WHERE pursuit_id = ? ORDER BY id", (pursuit_id,)))


def add_step_changes(step_id: int, reviewer: str, changes: Sequence[Mapping[str, Any]]) -> list[int]:
    """A reviewer's proposed changes to the draft (PW12), one row each: the section, the text now, the suggestion, why."""
    if reviewer not in REVIEWER_CODES:
        raise ValueError(f"unknown reviewer: {reviewer}")
    now = now_iso()
    ids = []
    with tx() as conn:
        for change in changes:
            cur = q(conn, "INSERT INTO step_changes (step_id, reviewer, section, before_text, after_text, reason, state, created_at) "
                          "VALUES (?, ?, ?, ?, ?, ?, 'proposed', ?) RETURNING id",
                    (step_id, reviewer, change.get("section"), change.get("before"), change.get("after"), change.get("reason"), now))
            ids.append(int(cur.fetchone()[0]))
    return ids


def step_changes(step_id: int) -> list[dict[str, Any]]:
    """A step's proposed changes in the order the reviewers made them."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM step_changes WHERE step_id = ? ORDER BY id", (step_id,)))


def decide_change(change_id: int, by: str, decision: str, edited_text: str | None = None) -> bool:
    """Accept, reject or edit one change (PW12), guarded on it still being proposed."""
    if decision not in CHANGE_DECISIONS:
        raise ValueError(f"unknown change decision: {decision}")
    with tx() as conn:
        cur = q(conn, "UPDATE step_changes SET state = ?, edited_text = ?, decided_by = ?, decided_at = ? "
                      "WHERE id = ? AND state = 'proposed'",
                (decision, edited_text if decision == "edited" else None, by, now_iso(), change_id))
        return cur.rowcount == 1


def accept_open_changes(step_id: int, by: str) -> int:
    """In Auto, the worker accepts every change still proposed before it sends Reviews back or goes on from it (PRO-969)."""
    with tx() as conn:
        cur = q(conn, "UPDATE step_changes SET state = 'accepted', decided_by = ?, decided_at = ? WHERE step_id = ? AND state = 'proposed'",
                (by, now_iso(), step_id))
        return cur.rowcount


def queue_job(kind: str, pursuit_id: int | None, payload: Any, requested_by: str) -> int:
    """A job other than a step: Check again (`slop_scan`) or a Drive refresh for the worker, a call to judge for the assistant."""
    if kind not in JOB_KINDS:
        raise ValueError(f"unknown job kind: {kind}")
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "INSERT INTO worker_jobs (kind, pursuit_id, payload, state, requested_by, requested_at, updated_at) "
                      "VALUES (?, ?, ?, 'queued', ?, ?, ?) RETURNING id", (kind, pursuit_id, _jsonify(payload), requested_by, now, now))
        return int(cur.fetchone()[0])


def claim_next_job(kinds: Sequence[str] = WORKER_JOBS) -> dict[str, Any] | None:
    """The worker takes the oldest queued job of its kinds, and the assistant of its own: queued -> working."""
    with tx() as conn:
        for row in rows(q(conn, f"SELECT id FROM worker_jobs WHERE state = 'queued' AND kind IN ({_placeholders(len(kinds))}) "
                                "ORDER BY id LIMIT 5", tuple(kinds))):
            now = now_iso()
            cur = q(conn, "UPDATE worker_jobs SET state = 'working', started_at = ?, updated_at = ? WHERE id = ? AND state = 'queued'",
                    (now, now, row["id"]))
            if cur.rowcount == 1:
                return one(q(conn, "SELECT * FROM worker_jobs WHERE id = ?", (row["id"],)))
    return None


def requeue_working_jobs(kinds: Sequence[str]) -> int:
    """Jobs of these kinds that a stopped program left half done wait again; how many."""
    with tx() as conn:
        return q(conn, f"UPDATE worker_jobs SET state = 'queued', started_at = NULL, updated_at = ? WHERE state = 'working' "
                       f"AND kind IN ({_placeholders(len(kinds))})", (now_iso(), *kinds)).rowcount


def finish_job(job_id: int, state: str, result: str) -> bool:
    """working -> done or failed, with what happened in words."""
    if state not in ("done", "failed"):
        raise ValueError(f"a job finishes done or failed, not {state}")
    now = now_iso()
    with tx() as conn:
        cur = q(conn, "UPDATE worker_jobs SET state = ?, result = ?, finished_at = ?, updated_at = ? WHERE id = ? AND state = 'working'",
                (state, result, now, now, job_id))
        return cur.rowcount == 1


def get_job(job_id: int) -> dict[str, Any] | None:
    with tx() as conn:
        return one(q(conn, "SELECT * FROM worker_jobs WHERE id = ?", (job_id,)))


def register_outcome(result: str | None) -> str | None:
    """The Register's outcome for a pursuit's result (P5): cancelled by the agency becomes no_award."""
    if result is None:
        return None
    if result not in REGISTER_OUTCOMES:
        raise ValueError(f"unknown result: {result}")
    return REGISTER_OUTCOMES[result]


def lessons(limit: int = 8) -> list[dict[str, Any]]:
    """What earlier results taught (P4): the newest recorded results with a note for next time or a debrief, for
    the next alignment check."""
    with tx() as conn:
        return rows(q(conn, "SELECT c.title, c.portal, p.result, p.result_at, p.next_time, p.debrief FROM pursuits p "
                            "JOIN calls c ON c.id = p.call_id WHERE p.result IS NOT NULL "
                            "AND (p.next_time IS NOT NULL OR p.debrief IS NOT NULL) ORDER BY p.result_at DESC, p.id DESC LIMIT ?",
                      (limit,)))


# ------------------------------------------------------------------- workspace notices in Slack (PW18, phase 10)

_NOTICE_COLUMNS = ("s.*, p.owner, p.mode, p.approval_mode, p.call_id, p.target_dates, c.title, c.slack_channel, c.slack_ts "
                   "FROM pursuit_steps s JOIN pursuits p ON p.id = s.pursuit_id JOIN calls c ON c.id = p.call_id")
_LATEST = "s.id = (SELECT MAX(x.id) FROM pursuit_steps x WHERE x.pursuit_id = s.pursuit_id AND x.step = s.step)"


def pursued_calls_without_card() -> list[dict[str, Any]]:
    """Calls with a pursuit under way and no Slack card yet, so their notices have a thread (PW18)."""
    with tx() as conn:
        return rows(q(conn, "SELECT c.* FROM calls c JOIN pursuits p ON p.call_id = c.id WHERE p.state = 'working' "
                            "AND c.slack_ts IS NULL ORDER BY p.id"))


def steps_to_announce() -> list[dict[str, Any]]:
    """Steps ready for their owner that Slack has not been told about, with the owner and the call's thread."""
    with tx() as conn:
        return rows(q(conn, f"SELECT {_NOTICE_COLUMNS} WHERE s.state = 'ready' AND p.state = 'working' "
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.step_id = s.id AND e.kind = 'slack_ready') "
                            "ORDER BY s.id"))


def stops_to_post(since: str) -> list[dict[str, Any]]:
    """Each working draft's current step that has waited on its owner since this time, ready, failed or past the budget, and
    that Slack has not been told about (PRO-974); the caller leaves out those the worker goes on from."""
    with tx() as conn:
        return rows(q(conn, f"SELECT {_NOTICE_COLUMNS.replace('p.target_dates', 'p.target_dates, p.budget_usd')} "
                            f"WHERE p.state = 'working' AND s.step = p.current_step AND {_LATEST} "
                            "AND (s.state = 'ready' OR (s.state IN ('failed', 'blocked') AND s.decision IS NULL)) "
                            "AND COALESCE(s.finished_at, s.updated_at) >= ? "
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.step_id = s.id AND e.kind = 'slack_needs_you') "
                            "ORDER BY s.id", (since,)))


def rounds_to_post(since: str) -> list[dict[str, Any]]:
    """Each step the worker went on from since this time, in a draft still worked, that Slack has not been told about
    (PRO-974): the caller keeps those whose rounds left something open."""
    with tx() as conn:
        return rows(q(conn, f"SELECT {_NOTICE_COLUMNS} WHERE p.state = 'working' AND s.state = 'approved' AND s.decided_at >= ? "
                            "AND s.decided_by LIKE ? AND s.decision_note IS NOT NULL "   # a % in the text itself would be Postgres's own
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.step_id = s.id AND e.kind = 'slack_rounds') "
                            "ORDER BY s.id", (since, f"{WORKER} (%")))


def steps_behind_target() -> list[dict[str, Any]]:
    """Each pursuit's current step, not done yet and not yet said to be behind; the caller compares its target date."""
    with tx() as conn:
        return rows(q(conn, f"SELECT {_NOTICE_COLUMNS} WHERE p.state = 'working' AND s.step = p.current_step AND {_LATEST} "
                            "AND s.state NOT IN ('approved', 'stopped', 'skipped') "
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.step_id = s.id AND e.kind = 'slack_behind') "
                            "ORDER BY s.id"))


def steps_waiting_on_owners() -> list[dict[str, Any]]:
    """Steps waiting on their owner, for the morning digest: ready, failed or past the budget, not yet acted on."""
    with tx() as conn:
        return rows(q(conn, f"SELECT {_NOTICE_COLUMNS} WHERE p.state = 'working' AND {_LATEST} "
                            "AND (s.state = 'ready' OR (s.state IN ('failed', 'blocked') AND s.decision IS NULL)) "
                            "ORDER BY p.owner, s.id"))


# ------------------------------------------------------------------------- Google Drive (phase 6b)

def set_drive_folder(pursuit_id: int, folder_id: str, name: str) -> bool:
    """The pursuit's folder in the Proposal Library, once: False when it has one already."""
    with tx() as conn:
        cur = q(conn, "UPDATE pursuits SET drive_folder_id = ?, drive_folder_name = ?, updated_at = ? "
                      "WHERE id = ? AND drive_folder_id IS NULL", (folder_id, name, now_iso(), pursuit_id))
        return cur.rowcount == 1


def drive_folder_ids() -> set[str]:
    """Every pursuit's Drive folder, so a new folder never takes one that is in use."""
    with tx() as conn:
        return {r["drive_folder_id"] for r in rows(q(conn, "SELECT drive_folder_id FROM pursuits WHERE drive_folder_id IS NOT NULL"))}


def pursuit_folder_names() -> set[str]:
    """The names of the folders pursuits own in 02 Submissions (drive_folder_name is "02 Submissions/<name>"), so the
    Register sync can tell a draft's folder, which has no row until the worker files it (PRO-902)."""
    with tx() as conn:
        found = rows(q(conn, "SELECT drive_folder_name FROM pursuits WHERE drive_folder_name IS NOT NULL"))
    return {r["drive_folder_name"].rsplit("/", 1)[-1] for r in found if r["drive_folder_name"]}


_IN_A_DRAFTS_FOLDER = "%/00_solicitation/%"   # a parameter, never in the SQL, where psycopg would read it as its own


def _add_drive_items(conn: Any, items: Sequence[Mapping[str, Any]]) -> None:
    for item in items:
        q(conn, "INSERT INTO drive_items (id, name, mime, path, parent_id, web_link, modified_at, indexed_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
          (item["id"], item["name"], item.get("mime"), item.get("path"), item.get("parent_id"), item.get("web_link"),
           item.get("modified_at"), item["indexed_at"]))


def save_drive_items(items: Sequence[Mapping[str, Any]]) -> int:
    """The index of the Proposal Library for Builds on, replaced whole so it mirrors the library. The files in the working
    drafts' 00_solicitation folders stay: the worker lists those apart (save_call_files)."""
    with tx() as conn:
        q(conn, "DELETE FROM drive_items WHERE path IS NULL OR path NOT LIKE ?", (_IN_A_DRAFTS_FOLDER,))
        _add_drive_items(conn, items)
    return len(items)


def save_call_files(folder: str, items: Sequence[Mapping[str, Any]]) -> bool:
    """What stands in one draft's 00_solicitation (PRO-959), replaced whole; `folder` is the draft's, "02 Submissions/<name>".
    Written only when something came, went or changed, so indexed_at says since when. Whether it was."""
    with tx() as conn:
        held = [r for r in rows(q(conn, "SELECT id, name, modified_at, path FROM drive_items WHERE path LIKE ?", (_IN_A_DRAFTS_FOLDER,)))
                if r["path"].startswith(f"{folder}/00_solicitation/")]
        if {(r["id"], r["name"], r["modified_at"]) for r in held} == {(i["id"], i["name"], i.get("modified_at")) for i in items}:
            return False
        for item_id in {r["id"] for r in held} | {i["id"] for i in items}:
            q(conn, "DELETE FROM drive_items WHERE id = ?", (item_id,))
        _add_drive_items(conn, items)
    return True


def working_folders() -> list[dict[str, Any]]:
    """Each draft being worked that has a Drive folder: its id, and the folder's id and name."""
    with tx() as conn:
        return rows(q(conn, "SELECT id, drive_folder_id, drive_folder_name FROM pursuits WHERE state = 'working' "
                            "AND drive_folder_id IS NOT NULL AND drive_folder_name IS NOT NULL ORDER BY id"))


def drive_items() -> list[dict[str, Any]]:
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM drive_items ORDER BY path, id"))


def working_drafts_with_deadlines() -> list[dict[str, Any]]:
    """Every pursuit being worked, with its call's deadline and the portal's flags, for the worker's check on calls that
    have closed (PRO-924)."""
    with tx() as conn:
        return rows(q(conn, "SELECT p.id, p.current_step, p.call_id, c.due_date, c.extra FROM pursuits p "
                            "JOIN calls c ON c.id = p.call_id WHERE p.state = 'working' ORDER BY p.id"))


def pursuits_to_tidy() -> list[dict[str, Any]]:
    """Pursuits stopped with a no-go whose Drive folder has not moved to 02 Submissions/_no-go/ yet."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuits p WHERE p.state = 'no_go' AND p.drive_folder_id IS NOT NULL "
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.pursuit_id = p.id AND e.kind = 'folder_moved') "
                            "ORDER BY p.id"))


def pursuits_to_file() -> list[dict[str, Any]]:
    """Proposals marked submitted at the Submit gate and not yet filed in the Proposal Library."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuits p WHERE p.state = 'submitted' AND EXISTS (SELECT 1 FROM pursuit_steps s "
                            "WHERE s.pursuit_id = p.id AND s.step = 'submit' AND s.decision = 'submitted') "
                            "AND NOT EXISTS (SELECT 1 FROM pursuit_events e WHERE e.pursuit_id = p.id AND e.kind = 'filed') ORDER BY p.id"))


def results_to_file() -> list[dict[str, Any]]:
    """Filed proposals whose result is recorded and not yet filed with it."""
    with tx() as conn:
        return rows(q(conn, "SELECT * FROM pursuits p WHERE p.result IS NOT NULL AND p.submission_id IS NOT NULL "
                            "AND p.drive_folder_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM pursuit_events e "
                            "WHERE e.pursuit_id = p.id AND e.kind = 'outcome_filed') ORDER BY p.id"))


def set_filed(pursuit_id: int, folder_id: str, path: str, submission_id: str) -> None:
    """The filed proposal's folder, as it is named now, and its Register submission_id."""
    with tx() as conn:
        q(conn, "UPDATE pursuits SET drive_folder_id = ?, drive_folder_name = ?, submission_id = ?, updated_at = ? WHERE id = ?",
          (folder_id, path, submission_id, now_iso(), pursuit_id))


# ------------------------------------------------------------------------- Linear's Pursuits project

def pursuit_issue_rows() -> list[dict[str, Any]]:
    """Every call pursued, being drafted, submitted, or with a Linear issue: its decision, its draft (if any), Grok's
    newest judgment and its issue (if any), for the Pursuits sync (linear/pursuits.py)."""
    with tx() as conn:
        return rows(q(conn, """
            SELECT c.id, c.portal, c.title, c.url, c.type, c.department, c.naics_code, c.set_aside, c.due_date, c.extra,
                   c.ai_verdict, c.ai_reasoning, c.ai_summary, c.human_status, c.human_by, c.human_at,
                   p.state AS pursuit_state, p.submitted_by, p.submitted_at, p.confirmation_number,
                   p.result, p.result_by, p.result_at, p.debrief,
                   (SELECT j.verdict FROM judgments j WHERE j.call_id = c.id AND j.judge = 'grok' ORDER BY j.id DESC LIMIT 1)
                     AS grok_verdict,
                   (SELECT j.reasoning FROM judgments j WHERE j.call_id = c.id AND j.judge = 'grok' ORDER BY j.id DESC LIMIT 1)
                     AS grok_reasoning,
                   li.issue_id, li.identifier, li.url AS issue_url, li.stage AS synced
            FROM calls c
            LEFT JOIN pursuits p ON p.call_id = c.id
            LEFT JOIN linear_issues li ON li.call_id = c.id
            WHERE c.human_status IN ('pursue', 'submitted') OR p.id IS NOT NULL OR li.call_id IS NOT NULL
            ORDER BY c.human_at, c.id"""))


def save_linear_issue(call_id: str, issue: Mapping[str, str], stage: str) -> None:
    """The issue opened for a call, replacing one it had before (a canceled issue is never reopened)."""
    now = now_iso()
    with tx() as conn:
        q(conn, "DELETE FROM linear_issues WHERE call_id = ?", (call_id,))
        q(conn, "INSERT INTO linear_issues (call_id, issue_id, identifier, url, stage, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", (call_id, issue["id"], issue["identifier"], issue["url"], stage, now, now))


def set_linear_stage(call_id: str, stage: str) -> None:
    with tx() as conn:
        q(conn, "UPDATE linear_issues SET stage = ?, updated_at = ? WHERE call_id = ?", (stage, now_iso(), call_id))


def email_of_person(name: str) -> str | None:
    """The address a person signed in to the dashboard with (people, migration 010), or None."""
    with tx() as conn:
        found = one(q(conn, "SELECT email FROM people WHERE name = ?", (name,)))
    return found["email"] if found else None
