"""The Writer's worker (Writer Plan W2a; redesign phase 5, PRO-577): one always-on process on David's PC
that runs the proposal workspace's steps, one at a time.

    python -m drafting.worker             # until stopped: claim a queued step, else wait 20 seconds
    python -m drafting.worker --once      # run at most one step, then exit (to try it by hand)

It holds data/drafting/worker.lock while it runs, never data/pipeline.lock, so it never holds up
Sunday's scan, and a second worker finds the lock and leaves. It beats in the `workers` table on
every poll, and every 30 seconds while a step runs: that beat is how the dashboard knows drafting is
set up (P8). At start it fails any step a stopped worker left working, so the owner can Retry it
(PW15); in Semi-Auto and Auto it retries that step itself, once.

Each step runs only while its pursuit is under its spending cap; otherwise it waits as "budget
reached" (PW19). The step's work (drafting/qualify.py, drafting/write.py) asks the model through a
meter that adds each call's cost (drafting/costs.py) to the step and stops the step once spending
crosses the cap. Before each call, and every 30 seconds during one, the worker checks that the
pursuit is still being worked and stops the step when the owner closed it. The work is saved ready,
or failed with the reason. As a step starts, the worker fetches the call's attachments its portal gives
without a login into the draft's 00_solicitation folder (drafting/attachments.py) and reads every file
there (drafting/solicitation.py); each call gets Velocity's facts and then those files, whole.

Before it takes a step, the worker approves each one that waits where its
draft's mode, Semi-Auto or Auto, does not stop (PRO-969): as the owner's click would, with the Writer's
angle, the brief's conditions and the reviewers' changes. In Auto, Alignment, the Outline and Reviews go back with
what their color team found that the text can fix, up to three rounds while each leaves less than the one before
(PRO-970, PRO-973). With no step waiting it runs the oldest job, such as Check again on the AI slop check (PW22) or a refresh of the Proposal Library's index. Files are written
under data/drafting/pursuits/pursuit-<id>/, and once Drive is set up (docs/RUNBOOK.md) each step's Word files also go
to the pursuit's folder in the Proposal Library, its 02_working/, made the first time a step runs (phase 6b). Drive
failing never fails a step: the files stay on the PC and the card says so. While idle the worker refreshes the
library's index every 15 minutes and moves a no-go pursuit's folder to 02 Submissions/_no-go/. The card's text, like
every file, has its dashes replaced. The worker logs ids, states and costs, never a call's text or title.

    python -m drafting.worker --drive-check   # can the service account read the library? It only reads
"""
from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from drafting import (attachments, costs, dates, inputs, llm, owner_files, people, qualify, review_report, scan, slop_gate, slop_rewrite, solicitation,
                      word, word_edits, write)
from drafting import drive as gdrive
from drafting.pipeline import PHASE_TIMEOUT_S
from drafting.prompts import Prompt
from drafting.steps import (ROUND_STEPS, StepContext, StepResult, cut_themes, draft_title, fix_dashes, gate_findings, leave_out, placeholder_counts,
                            saved_draft)
from ledger import queries as lq
from ledger.db import now_iso
from ledger.db import release as release_connection

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "drafting"
LOCK_FILE = DATA_DIR / "worker.lock"
WORK_ROOT = DATA_DIR / "pursuits"
POLL_S = 20
WATCH_S = 30
BUDGET_REACHED = "budget reached"
LEFT_WORKING = "The worker stopped while it worked on this step. Retry runs it again."
RUNNERS: dict[str, Callable[[StepContext], StepResult]] = {**qualify.RUNNERS, **write.RUNNERS}
OPEN_CHARS = 1500        # what the history keeps of a color team's open findings
MAX_ROUNDS = 3           # how often the worker sends a step back for what its color team found (PRO-973, David, 10 Dec 2026)
REFRESH_S = 15 * 60   # how often the idle worker refreshes the Proposal Library's index
LOOK_S = 2 * 60       # and how often it looks for files people put in the drafts' folders, and for changes in their Word files
QUIET_S = 5 * 60      # how long a draft's Word file has been left alone before the worker checks it again by itself (PRO-983)
REMADE = ("draft", "compliance", "final")   # the steps that, asked for changes, make their version again from an older draft
_refreshed_at: list[float] = []
_looked_at: list[float] = []

log = logging.getLogger("drafting.worker")


# ------------------------------------------------------------------------------ the lock

class WorkerRunning(RuntimeError):
    pass


def _pid_alive(pid: int) -> bool:
    """Whether a Python process with this id is running. On Windows a reused id belongs to some other
    program, so only a python or pythonw process counts."""
    if sys.platform == "win32":
        # os.kill(pid, 0) would TERMINATE the process on Windows; ask tasklist instead.
        try:
            out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True,
                                 text=True, timeout=15)
        except Exception:   # noqa: BLE001 (cannot tell: assume it runs, so two workers never start)
            return True
        return any(line.lower().startswith('"python') and f'"{pid}"' in line for line in out.stdout.splitlines())
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _holder(path: Path) -> int | None:
    """The process id in a lock file: None without one, -1 when it cannot be read."""
    try:
        return int(path.read_text(encoding="utf-8").split()[0])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, IndexError):
        return -1


def take_lock() -> None:
    """Take the worker's lock, or raise WorkerRunning while another worker holds it. A lock whose worker is
    gone is taken over."""
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    holder = _holder(LOCK_FILE)
    if holder is not None:
        if holder > 0 and _pid_alive(holder):
            raise WorkerRunning(f"Another worker is running (pid {holder}, lock {LOCK_FILE}). Not starting.")
        log.warning("Taking over the lock of worker pid %s, which is not running", holder)
        LOCK_FILE.unlink(missing_ok=True)
    try:
        with LOCK_FILE.open("x", encoding="utf-8") as f:
            f.write(f"{os.getpid()} {datetime.now(timezone.utc).isoformat()}\n")
    except FileExistsError as exc:
        raise WorkerRunning(f"Another worker took the lock {LOCK_FILE} just now. Not starting.") from exc


def release_lock() -> None:
    """Remove the lock if this process holds it."""
    if _holder(LOCK_FILE) == os.getpid():
        LOCK_FILE.unlink(missing_ok=True)


# ----------------------------------------------------------------------- one step

class Meter:
    """What a step has spent, against what its pursuit may still spend. Crossing the cap stops every call
    after the one that crossed it."""

    def __init__(self, spent: float, budget: float, abort: llm.AbortToken,
                 on_cost: Callable[[llm.Usage, float], None] | None = None) -> None:
        self.spent, self.budget, self.abort = spent, budget, abort
        self.on_cost = on_cost   # the step's progress hears each call's cost (PRO-927)
        self.cost = 0.0
        self.over = False

    def record(self, usage: llm.Usage) -> None:
        cost = costs.cost_of(usage)
        self.cost += cost
        if self.on_cost is not None:
            self.on_cost(usage, cost)
        if self.spent + self.cost >= self.budget:
            self.over = True
            self.abort.set()


def _stopped(pursuit_id: int) -> bool:
    return (lq.get_pursuit(pursuit_id) or {}).get("state") != "working"


class Watcher(threading.Thread):
    """While a step runs: the heartbeat every WATCH_S, and the stop when its pursuit is closed."""

    def __init__(self, pursuit_id: int, doing: str, abort: llm.AbortToken) -> None:
        super().__init__(daemon=True, name="worker-watch")
        self.pursuit_id, self.doing, self.abort = pursuit_id, doing, abort
        self.done = threading.Event()

    def run(self) -> None:
        try:
            while not self.done.wait(WATCH_S):
                try:
                    lq.worker_beat(lq.WORKER, "working", self.doing)
                    if _stopped(self.pursuit_id):
                        log.info("Pursuit %s was closed; stopping its step", self.pursuit_id)
                        self.abort.set()
                except Exception as exc:   # noqa: BLE001 (the ledger may be unreachable for a moment)
                    log.warning("Heartbeat failed: %s", type(exc).__name__)
        finally:
            release_connection()

    def stop(self) -> None:
        self.done.set()
        self.join(timeout=10)


# The model calls each step makes (PRO-927); its phases are these plus reading the record and saving to Drive. A step
# that makes more grows its count, and the First draft says how many writers it has (StepContext.phases).
CALLS = {"discovery": 1, "summary": 1, "alignment": 2, "requirements": 2, "go_no_go": 1, "outline": 2, "draft": 2,
         "compliance": 2, "reviews": 4, "final": 7, "submit": 1}
READING, SAVING, FILES_READ = "Reading the record", "Saving to Drive", "reading the call's files"


class Progress:
    """Where a running step has got to (PRO-927, David, 7 Dec 2026): reading the record, each model call by its label,
    then saving to Drive, with what the step has spent and each finished call's time and cost. The workspace shows it
    and learns its estimates from it. Progress is only shown, so a ledger hiccup is logged and the step goes on."""

    def __init__(self, step_id: int, step: str, watcher: Watcher | None, doing: str) -> None:
        self.step_id, self.watcher, self.doing = step_id, watcher, doing
        self.calls = CALLS.get(step, 1)
        self.index = 0
        self.phase = ""
        self.saving = False
        self.spent = 0.0
        self.finished: list[dict[str, Any]] = []

    def _count(self) -> int:
        return self.index if self.saving else max(self.calls + 2, self.index + 1)

    def _write(self) -> None:
        try:
            lq.step_phase(self.step_id, self.phase, self.index, self._count())
        except Exception as exc:   # noqa: BLE001 (progress is a view; the step goes on)
            log.warning("Could not record step %s's phase: %s", self.step_id, type(exc).__name__)
        if self.watcher is not None:
            self.watcher.doing = f"{self.doing}: {self.phase}"

    def begin(self, phase: str, saving: bool = False) -> None:
        self.index += 1
        self.phase, self.saving = phase, saving
        self._write()

    def expect(self, calls: int) -> None:
        """A runner that learns how many calls it will make says so (the First draft, once it knows its writers)."""
        self.calls = max(1, calls)
        if self.index:
            self._write()

    def _finish(self, phase: dict[str, Any]) -> None:
        self.finished.append(phase)
        try:
            lq.step_spent(self.step_id, self.spent, self.finished)
        except Exception as exc:   # noqa: BLE001
            log.warning("Could not record step %s's spend: %s", self.step_id, type(exc).__name__)

    def spend(self, usage: llm.Usage, cost: float) -> None:
        self.spent += cost
        self._finish({"label": usage.phase_label, "seconds": round(usage.seconds, 1), "cost": round(cost, 4)})

    def read_files(self, files: solicitation.CallFiles, seconds: float) -> None:
        """The call's files as this step found them, kept with its phases at once, so the page lists them while the step runs
        rather than half an hour later (PRO-959). Copying scans has a phase of its own, so its time is left out."""
        if files.folder:
            copying = sum(p["seconds"] for p in self.finished)
            self._finish({"label": FILES_READ, "seconds": round(max(seconds - copying, 0.1), 1), "cost": 0.0, "call_files": files.listed()})


def _previous(step: Mapping[str, Any]) -> dict[str, Any] | None:
    """The last attempt at the same step that saved its work, which is what Ask for changes is about. An attempt cut off
    or failed in between saved none."""
    earlier = [s for s in lq.pursuit_steps(step["pursuit_id"])
               if s["step"] == step["step"] and int(s["attempt"]) < int(step["attempt"]) and s["content"]]
    return max(earlier, key=lambda s: int(s["attempt"]), default=None)


def _undashed(value: Any) -> Any:
    """A step's card text and content with the en and em dashes replaced, as its files are."""
    if isinstance(value, str):
        return fix_dashes(value)
    if isinstance(value, list):
        return [_undashed(v) for v in value]
    if isinstance(value, dict):
        return {key: _undashed(v) for key, v in value.items()}
    return value


def _word_format(pursuit_id: int) -> word.Format:
    """The format the solicitation sets, as Requirements and checklist found it; plain defaults before then."""
    found = lq.latest_steps(pursuit_id).get("requirements")
    try:
        content = json.loads(found["content"]) if found and found.get("content") else {}
    except ValueError:
        content = {}
    return word.format_from(content.get("format") if isinstance(content, dict) else None)


def _why(exc: Exception) -> str:
    """Why a step failed, in words for the step's card (PW15)."""
    text = str(exc) if isinstance(exc, llm.PhaseError) else f"{type(exc).__name__}: {exc}"
    return text[:300]


# ------------------------------------------------------------------------------ Drive (phase 6b)

def _drive() -> gdrive.Drive | None:
    """The worker's Drive, or None until it is set up; a key that will not load is logged, not raised."""
    try:
        return gdrive.client()
    except Exception as exc:   # noqa: BLE001 (a bad key file must not stop the steps)
        log.warning("Drive could not start: %s", type(exc).__name__)
        return None


def _started_on(pursuit: Mapping[str, Any]) -> str:
    """The day the draft started, on this PC's clock, as Start the draft named the folder."""
    return datetime.fromisoformat(str(pursuit["created_at"]).replace("Z", "+00:00")).astimezone().date().isoformat()


def _folder(found: gdrive.Drive, pursuit: Mapping[str, Any]) -> str:
    """The pursuit's folder in the Proposal Library, made the first time one of its steps runs."""
    made_before = pursuit.get("drive_folder_id") or (lq.get_pursuit(pursuit["id"]) or {}).get("drive_folder_id")   # by this step, maybe
    if made_before:
        return str(made_before)
    call = lq.get_call(pursuit["call_id"]) or {}
    name = gdrive.folder_name(_started_on(pursuit), str(call.get("portal") or "other"), call.get("title"))
    made = gdrive.pursuit_folder(found, str(gdrive.library_id()), name, lq.drive_folder_ids())
    if lq.set_drive_folder(pursuit["id"], made["id"], made["path"]):
        lq.add_event(pursuit["id"], lq.WORKER, "drive", f"Made the Drive folder {made['path']}")
        return made["id"]
    return str((lq.get_pursuit(pursuit["id"]) or {}).get("drive_folder_id") or made["id"])


def _to_drive(files: list[dict[str, Any]], pursuit: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each file's Word version (or the file itself) into the pursuit's 02_working/, its entry given the link. On a
    Drive failure the entries stay as they were: the files are on the PC and the card says so."""
    found = _drive() if files else None
    if found is None:
        return files
    try:
        folder = _folder(found, pursuit)
        out = []
        for entry in files:
            path = WORK_ROOT / str(entry.get("word") or entry.get("local") or "")
            if path.is_file():
                saved = gdrive.upload(found, folder, path)
                entry = {**entry, "link": saved["link"], "drive_id": saved["id"]}
                if saved.get("aside"):
                    lq.add_event(pursuit["id"], lq.WORKER, "drive",
                                 f"Kept the {gdrive.drive_name(path.name)} people worked in as {saved['aside']}, beside the new one")
                if path.stem.startswith("draft_") and path.suffix == ".docx":
                    word_edits.remember(path, known=word_edits.version(path.read_bytes()))
            out.append(entry)
        return out
    except gdrive.DriveError as exc:
        log.warning("Drive: %s; pursuit %s's files stay on this PC", exc, pursuit["id"])
        return files


def _call_files(pursuit: Mapping[str, Any], call: dict[str, Any], transcribe: solicitation.Transcribe,
                begin: Callable[[str], None]) -> solicitation.CallFiles:
    """The call's own files: the ones its portal gives without a login, fetched into the draft's 00_solicitation folder
    (PRO-958), then every file there, read (PRO-959). Without Drive they are the ones last read, if any."""
    work, found = WORK_ROOT / f"pursuit-{pursuit['id']}", _drive()
    if found is None:
        return solicitation.saved(work)
    try:
        folder = _folder(found, pursuit)   # made as the first step starts, so there is a place for them
    except gdrive.DriveError as exc:
        log.warning("Drive: %s; pursuit %s goes on with the files as last read", exc, pursuit["id"])
        return solicitation.saved(work, f"The folder could not be read ({exc}), so these are the files as last read.")
    if attachments.waiting(call, work):
        begin(attachments.LABEL)
    got = attachments.fetch(found, folder, call, work)
    if got.new:
        count = f"{len(got.new)} of the call's files" if len(got.new) > 1 else "one of the call's files"
        lq.add_event(pursuit["id"], lq.WORKER, "drive", f"Fetched {count} into 00_solicitation: {'; '.join(got.new)}"[:OPEN_CHARS])
    files = solicitation.read(found, folder, work, transcribe, attachments.origins(work))
    files.to_fetch = owner_files.still(got.left, [f.name for f in files.files])
    return files


def name_drafts(dry_run: bool = False) -> list[str]:
    """Every pursuit's drafts in its Drive folder under their names in 02_working (PRO-991), for run.py --name-drafts: what
    was done, or would be, a line each. A DriveError when Drive is not set up or does not answer."""
    found = _drive()
    if found is None:
        raise gdrive.DriveError("Drive is not set up on this PC")
    lines: list[str] = []
    for pursuit in lq.list_pursuits():
        if pursuit.get("drive_folder_id"):
            work = WORK_ROOT / f"pursuit-{pursuit['id']}"
            lines += [f"Pursuit {pursuit['id']}: {line}" for line in gdrive.name_drafts(found, str(pursuit["drive_folder_id"]), work, dry_run)]
    return lines


def _newest(pursuit_id: int) -> Path | None:
    """The draft people have: the newest a step has saved."""
    return saved_draft(pursuit_id, WORK_ROOT / f"pursuit-{pursuit_id}")


def _file_id(pursuit_id: int, draft: Path) -> str:
    """The Drive id of a draft's Word file, as the last step that uploaded it saved it."""
    name = draft.with_suffix(".docx").name
    for step in reversed(lq.pursuit_steps(pursuit_id)):
        files = json.loads(step["files"] or "[]")
        for entry in files if isinstance(files, list) else []:
            if str(entry.get("word") or "").endswith(f"/{name}") and entry.get("drive_id"):
                return str(entry["drive_id"])
    return ""


def _read_word(found: gdrive.Drive | None, pursuit: Mapping[str, Any]) -> word_edits.Edits | None:
    """What people changed in the newest draft's Word file on Drive, put in the draft (PRO-983); None when nobody touched it. A
    file that cannot be read is told once in the history and left alone, and no upload writes over it."""
    draft, folder = _newest(pursuit["id"]), pursuit.get("drive_folder_id")
    if found is None or not folder or draft is None:
        return None
    item = None
    try:
        item = word_edits.changed(found, str(folder), draft, _file_id(pursuit["id"], draft))
        edits = word_edits.read(found, item, draft) if item else None
    except gdrive.DriveError as exc:
        log.warning("Drive: %s; pursuit %s's Word file was not looked at", exc, pursuit["id"])
        return None
    except Exception as exc:   # noqa: BLE001 (a file Word itself may not open must not stop the step)
        log.warning("Pursuit %s: %s could not be read back: %s", pursuit["id"], draft.with_suffix(".docx").name, type(exc).__name__)
        word_edits.remember(draft.with_suffix(".docx"), unread=str((item or {}).get("md5Checksum") or ""))
        why = str(exc) if isinstance(exc, ValueError) else "the file could not be opened"
        lq.add_event(pursuit["id"], lq.WORKER, "drive", f"Did not read {gdrive.saver(item or {})}'s changes to {draft_title(draft)} in its Word "
                     f"file: {why}. The file is kept. Put the changes in Add material.")
        return None
    if edits and (edits.changes or edits.missed or edits.comments):
        lq.add_event(pursuit["id"], lq.WORKER, "drive", edits.line())
    return edits


def _changed_meanwhile(pursuit: Mapping[str, Any], draft: Path | None, label: str) -> None:
    """Tell, once, of changes someone saved in a draft's Word file while a step worked from it: the step's own draft has none."""
    found, folder = _drive() if draft else None, (lq.get_pursuit(pursuit["id"]) or {}).get("drive_folder_id")
    if found is None or draft is None or not folder:
        return
    try:
        item = word_edits.changed(found, str(folder), draft, _file_id(pursuit["id"], draft))
    except gdrive.DriveError as exc:
        log.warning("Drive: %s; pursuit %s's Word file was not looked at", exc, pursuit["id"])
        return
    if item and _newest(pursuit["id"]) != draft:
        word_edits.remember(draft.with_suffix(".docx"), unread=str(item.get("md5Checksum") or ""))
        lq.add_event(pursuit["id"], lq.WORKER, "drive", f"{gdrive.saver(item)} saved changes to {draft_title(draft)}'s Word file while {label} "
                     "ran, so the new draft does not have them. Make them in its Word file, or put them in Add material.")


def _check_draft(pursuit_id: int, record: inputs.CallRecord, draft: Path, edits: word_edits.Edits | None) -> dict[str, Any]:
    """The newest draft scanned as people left it (Check again, PW22), with its page fit, what was rewritten in it (PRO-954)
    and what was read from its Word file; the final version's open placeholders are listed and counted again too. It asks no
    model."""
    fixed, _ = scan.fix_text(draft.read_text(encoding="utf-8"))   # the text as the scan reads it
    extra = {"page_fit": write.page_fit(write.budget_for(pursuit_id), fixed), **slop_rewrite.carried(pursuit_id, draft.name)}
    if edits and edits.changes:
        extra["edits"] = edits.saved()
    if draft.name == "draft_final.md":   # Final checks shows these in place of its own once people have filled some in
        extra["placeholders"] = write.placeholder_list(fixed)
        write.final_checklist(record.pursuit, placeholder_counts(fixed))
    return scan.check(pursuit_id, None, draft, slop_gate.solicitation_text(inputs.draft_inputs(record)), extra=extra)


def look_for_edits(found: gdrive.Drive, now: datetime | None = None) -> int:
    """A Check again for each working draft whose newest Word file someone saved and has since left alone, so what they filled
    in counts without anyone asking (PRO-983). The check reads the file. How many it queued."""
    now, queued = now or datetime.now().astimezone(), 0
    for pursuit in lq.working_folders():
        draft = _newest(pursuit["id"])
        try:
            item = word_edits.changed(found, pursuit["drive_folder_id"], draft, _file_id(pursuit["id"], draft)) if draft else None
        except gdrive.DriveError as exc:
            log.warning("Could not look at pursuit %s's Word file: %s", pursuit["id"], exc)
            continue
        if item and (now - gdrive.saved_at(item)).total_seconds() >= QUIET_S:
            lq.queue_job("slop_scan", pursuit["id"], None, lq.WORKER)
            queued += 1
    return queued


def look_in_folders(found: gdrive.Drive) -> int:
    """What stands in each working draft's 00_solicitation now, so its page lists a file people put there before the next step
    reads it (PRO-959). How many drafts' lists changed."""
    changed = 0
    for draft in lq.working_folders():
        try:
            changed += lq.save_call_files(draft["drive_folder_name"], solicitation.index(found, draft["drive_folder_id"], draft["drive_folder_name"], now_iso()))
        except gdrive.DriveError as exc:
            log.warning("Could not look in pursuit %s's folder: %s", draft["id"], exc)
    return changed


def refresh_library() -> int | None:
    """The Proposal Library's index for Builds on (drive_items); None without Drive."""
    found = _drive()
    if found is None:
        return None
    return lq.save_drive_items(gdrive.index_library(found, str(gdrive.library_id())))


def _local_day(iso: str) -> str:
    return datetime.fromisoformat(str(iso).replace("Z", "+00:00")).astimezone().date().isoformat()


def _file_submissions(found: gdrive.Drive, sheets: gdrive.Sheets) -> int:
    """Each proposal marked submitted at the gate, filed in the Proposal Library once (phase 6b)."""
    filed = 0
    for pursuit in lq.pursuits_to_file():
        call = lq.get_call(pursuit["call_id"]) or {}
        final = WORK_ROOT / f"pursuit-{pursuit['id']}" / "draft_final.docx"
        _read_word(found, pursuit)   # what goes in 01_submitted is the Word file as people left it (PRO-983)
        try:
            done = gdrive.file_submission(found, sheets, str(gdrive.library_id()), pursuit, call, final if final.is_file() else None,
                                          _local_day(pursuit["submitted_at"]), lq.drive_folder_ids())
        except gdrive.DriveError as exc:
            log.warning("Could not file pursuit %s: %s", pursuit["id"], exc)
            continue
        lq.set_filed(pursuit["id"], done["folder_id"], done["path"], done["name"])
        copied = (f"the final version is in 01_submitted/ as {done['copied']}" if done["copied"]
                  else "there was no final version to put in 01_submitted/")
        lq.add_event(pursuit["id"], lq.WORKER, "filed", f"Filed in the Proposal Library as {done['path']}; {copied}; {done['register']}")
        filed += 1
    return filed


def _file_results(found: gdrive.Drive, sheets: gdrive.Sheets) -> int:
    """Each recorded result, filed with its proposal once: the note in 03_outcome/ and the outcome on the Register."""
    filed = 0
    for pursuit in lq.results_to_file():
        work = WORK_ROOT / f"pursuit-{pursuit['id']}"
        work.mkdir(parents=True, exist_ok=True)
        lines = [f"# Result: {str(pursuit['result']).replace('_', ' ')}", "",
                 f"Recorded by {pursuit.get('result_by') or 'the team'} on {str(pursuit.get('result_at') or '')[:10]}."]
        if pursuit.get("debrief"):
            lines += ["", "## Debrief", "", str(pursuit["debrief"]).strip()]
        if pursuit.get("next_time"):
            lines += ["", "## What to do differently next time", "", str(pursuit["next_time"]).strip()]
        note = work / "outcome.md"
        note.write_text(fix_dashes("\n".join(lines)) + "\n", encoding="utf-8")
        try:
            saved = word.to_docx(note.read_text(encoding="utf-8"), note.with_suffix(".docx"), _word_format(pursuit["id"]))
            said = gdrive.file_outcome(found, sheets, str(gdrive.library_id()), pursuit, saved)
        except gdrive.DriveError as exc:
            log.warning("Could not file pursuit %s's result: %s", pursuit["id"], exc)
            continue
        lq.add_event(pursuit["id"], lq.WORKER, "outcome_filed", f"Filed the result in 03_outcome/; {said}")
        filed += 1
    return filed


def close_drafts_of_closed_calls(today: date | None = None) -> int:
    """A draft whose call has closed is closed as Stop closes it (PRO-924, David, 7 Dec 2026): the day after the call's
    deadline day in Denver, as the dashboard shows it, or once its portal marks the call closed. A draft at the Submit
    gate stays, since it may have gone in on the deadline day without being marked; the call's decision is left alone."""
    day = today or datetime.now(dates.DASHBOARD_ZONE).date()
    closed = 0
    for draft in lq.working_drafts_with_deadlines():
        if draft["current_step"] == "submit":
            continue
        why = _closed_because(draft, day)
        if why and lq.close_pursuit(int(draft["id"]), lq.WORKER, why):
            closed += 1
            log.info("Pursuit %s closed: %s", draft["id"], why)
    return closed


def _closed_because(draft: Mapping[str, Any], today: date) -> str | None:
    """Why the draft's call counts as closed today, or None while it is open."""
    try:
        flags = json.loads(draft.get("extra") or "{}")
    except ValueError:
        flags = {}
    if isinstance(flags, dict) and any(str(key).endswith("_closed") and value is True for key, value in flags.items()):
        return "the call's portal marked it closed"
    deadline = dates.deadline_day(draft.get("due_date"))
    if deadline is not None and deadline < today:
        return f"the call closed on {deadline.day} {deadline:%b %Y}"
    return None


def housekeeping(now: float | None = None, today: date | None = None) -> dict[str, Any]:
    """While idle: drafts whose call has closed closed (PRO-924), the library's index every 15 minutes, a look in the working
    drafts' 00_solicitation folders (PRO-959) and at their newest Word files (PRO-983) every two, each no-go pursuit's folder moved to 02 Submissions/_no-go/, and
    each submitted proposal and recorded result filed in the Proposal Library. Closing needs no Drive, so it runs first."""
    closed = close_drafts_of_closed_calls(today)
    found = _drive()
    if found is None:
        return {"refreshed": False, "moved": 0, "filed": 0, "results": 0, "closed": closed}
    now = time.monotonic() if now is None else now
    refreshed = False
    if not _refreshed_at or now < _refreshed_at[-1] or now - _refreshed_at[-1] >= REFRESH_S:
        _refreshed_at[:] = [now]
        try:
            lq.save_drive_items(gdrive.index_library(found, str(gdrive.library_id())))
            refreshed = True
        except gdrive.DriveError as exc:
            log.warning("Could not refresh the library's index: %s", exc)
    if not _looked_at or now < _looked_at[-1] or now - _looked_at[-1] >= LOOK_S:
        _looked_at[:] = [now]
        look_in_folders(found)
        look_for_edits(found)
    moved = 0
    for pursuit in lq.pursuits_to_tidy():
        try:
            gdrive.move_to_no_go(found, str(gdrive.library_id()), pursuit["drive_folder_id"])
        except gdrive.DriveError as exc:
            log.warning("Could not move pursuit %s's folder: %s", pursuit["id"], exc)
            continue
        lq.add_event(pursuit["id"], lq.WORKER, "folder_moved", f"Moved the Drive folder to {gdrive.SUBMISSIONS}/{gdrive.NO_GO}/")
        moved += 1
    filed = results = 0
    try:
        sheets = gdrive.sheets_client()
    except Exception as exc:   # noqa: BLE001 (a key that will not load for Sheets is logged; filing waits)
        log.warning("Sheets could not start: %s", type(exc).__name__)
        sheets = None
    if sheets is not None:
        filed = _file_submissions(found, sheets)
        results = _file_results(found, sheets)
    return {"refreshed": refreshed, "moved": moved, "filed": filed, "results": results, "closed": closed}


# ------------------------------------------------------------------------------ steps and jobs

def _run(step: dict[str, Any], pursuit: dict[str, Any], label: str, doing: str, generate: Callable[..., str],
         model: str, today: date) -> None:
    runner = RUNNERS.get(step["step"])
    if runner is None:
        lq.fail_step(step["id"], f"The worker cannot run {label} yet.")
        log.warning("Step %s: no work for %s yet", step["id"], step["step"])
        return
    if float(pursuit["cost_usd"]) >= float(pursuit["budget_usd"]):
        lq.block_step(step["id"], BUDGET_REACHED)
        log.info("Step %s waits: pursuit %s reached its cap", step["id"], pursuit["id"])
        return
    abort = llm.AbortToken()
    progress = Progress(step["id"], step["step"], None, doing)
    meter = Meter(float(pursuit["cost_usd"]), float(pursuit["budget_usd"]), abort, on_cost=progress.spend)
    first = ""   # Velocity's facts, read for this step: sent first in every call, so the API caches them
    files = ""   # and after them the call's own files, whole (PRO-959)
    newest: Path | None = None   # the draft people have as the step starts
    notes: list[Mapping[str, Any]] = []   # what people added (Add material)
    read: set[int] = set()                # and which of it this step's prompts hold, for the page to show (PRO-971)

    def begin(call_label: str) -> None:
        if _stopped(pursuit["id"]):
            abort.set()
            raise llm.DraftCancelled(f"{call_label}: the pursuit was closed")
        progress.begin(call_label)

    def ask(prompt: Prompt, call_label: str, max_tokens: int) -> str:
        begin(call_label)
        read.update(int(m["id"]) for m in notes if str(m["text"]).strip() in prompt.user)
        return generate(prompt.user, prompt.system, model=model, max_tokens=max_tokens, timeout=PHASE_TIMEOUT_S,
                        phase_label=call_label, abort=abort, on_usage=meter.record, prefix=first, files=files,
                        effort=write.call_effort(call_label))

    def transcribe(prompt: Prompt, pdf: bytes) -> str:
        """Scanned pages copied into text, by Claude whichever model writes, since Grok's path takes text alone."""
        begin(solicitation.SCAN_LABEL)
        return generate(prompt.user, prompt.system, model=llm.DEFAULT_MODEL if llm.is_grok(model) else model,
                        max_tokens=solicitation.SCAN_TOKENS, timeout=PHASE_TIMEOUT_S, phase_label=solicitation.SCAN_LABEL, abort=abort,
                        on_usage=meter.record, documents=[pdf], effort=llm.at_most(solicitation.SCAN_EFFORT))

    watcher = Watcher(pursuit["id"], doing, abort)
    progress.watcher = watcher
    watcher.start()
    try:
        progress.begin(READING)
        record, started = inputs.gather(pursuit["id"]), time.monotonic()
        record.files = _call_files(pursuit, record.call, transcribe, begin)
        progress.read_files(record.files, time.monotonic() - started)
        first, files = inputs.facts_block(record), record.files.block()
        notes[:] = record.material
        edits, newest = _read_word(_drive(), pursuit), _newest(pursuit["id"])
        if edits and edits.changes and newest:
            _check_draft(pursuit["id"], record, newest, edits)
        ctx = StepContext(pursuit=pursuit, step=step, record=record,
                          work_dir=WORK_ROOT / f"pursuit-{pursuit['id']}", ask=ask,
                          progress=lambda states: lq.set_task_states(step["id"], states), previous=_previous(step),
                          today=today, word_format=_word_format(pursuit["id"]), phases=progress.expect,
                          edited=step["step"] in REMADE and people.edited(pursuit["id"], newest))
        kept = write.keep_final(ctx) if ctx.sent_back else None   # PRO-976
        record.set_words = list(people.set_by(ctx).values())
        result = runner(ctx)
        if kept is not None and ctx.kept is not None:
            result.files, result.content = [kept, *(result.files or [])], {**(result.content or {}), "kept": ctx.kept.name}
        if step["step"] in lq.COLOR_TEAM_STEPS:
            _report(ctx, result)
    except llm.DraftCancelled:
        if meter.over:
            lq.block_step(step["id"], BUDGET_REACHED, meter.cost)
            log.info("Step %s stopped at the cap after $%.2f", step["id"], meter.cost)
        elif not lq.stop_step(step["id"], meter.cost):
            lq.fail_step(step["id"], LEFT_WORKING, meter.cost)
        else:
            log.info("Step %s stopped: its pursuit was closed", step["id"])
        return
    except KeyboardInterrupt:
        lq.fail_step(step["id"], LEFT_WORKING, meter.cost)
        raise
    except Exception as exc:   # noqa: BLE001 (any failure is the step's, said in words on its card)
        lq.fail_step(step["id"], _why(exc), meter.cost)
        log.error("Step %s failed: %s", step["id"], type(exc).__name__)
        return
    finally:
        watcher.stop()
    progress.begin(SAVING, saving=True)
    files = _to_drive(list(result.files or []), pursuit)
    if not lq.finish_step(step["id"], summary=_undashed(result.summary) or None, files=files or None,
                          content={**_undashed(result.content or {}), "material_read": sorted(read),
                                   "call_files": record.files.listed()}, cost_usd=meter.cost):
        lq.stop_step(step["id"], meter.cost)
        log.info("Step %s finished after its pursuit was closed; stopped", step["id"])
        return
    log.info("Step %s ready, $%.4f", step["id"], meter.cost)
    _changed_meanwhile(pursuit, newest, label)


def _report(ctx: StepContext, result: StepResult) -> None:
    """The Color Team Review, brought up to date with the review this step ends with (PRO-975). It retells what is saved, so
    one that cannot be made is logged and the step stands."""
    try:
        review_report.add(ctx, result)
    except Exception as exc:   # noqa: BLE001 (a view of the reviews, never a reason to lose one)
        log.warning("Step %s: the Color Team Review was not made: %s", ctx.step["id"], type(exc).__name__)


def _rounds(step: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The attempts at this step the worker sent back itself since the owner last decided it, oldest first: a round of fixes
    each. One the owner approved, or asked for changes to, starts the count again (PRO-976)."""
    found: list[dict[str, Any]] = []
    for s in reversed([s for s in lq.pursuit_steps(step["pursuit_id"]) if s["step"] == step["step"] and s["id"] < step["id"]]):
        if s["state"] in ("failed", "blocked"):
            continue   # tried again as the same round
        if s["decision"] != "changes_asked" or not lq.by_worker(s["decided_by"]):
            break
        found.append(s)
    return found[::-1]


# What a round asks for at each step: one finding, several, and the words for the first round and the later ones
ROUND_WORDS = {"alignment": ("win theme", "win themes", "Drop the {} the Blue team cut", "Drop the {} the Blue team still cuts"),
               "outline": ("gap", "gaps", "Fix the {} the Pink team found", "Fix the {} the Pink team still finds"),
               "reviews": ("problem", "problems", "Fix the {} the reviews found", "Fix the {} the reviews still find")}


def _round_note(step: str, found: int, number: int, before: int | None) -> str:
    one, several, first, later = ROUND_WORDS[step]
    count = f"{found} {one if found == 1 else several}"
    said = first.format(count) if before is None else f"{later.format(count)}, down from {before}"
    return f"{said} (round {number} of {MAX_ROUNDS})."


def _left(step: str, found: list[str], person: list[str], rounds: int) -> str:
    """What the history says when the worker goes on from a color team: why the rounds stopped, what is still open, and what
    waits for a person."""
    said = []
    if found:
        why = (f"after {MAX_ROUNDS} rounds, " if rounds >= MAX_ROUNDS else f"round {rounds} left no fewer, " if rounds else "")
        said.append(f"{why}{len(found)} still open: {'; '.join(found)}")
    elif rounds:
        said.append(f"nothing left for the text to fix after {rounds} {'round' if rounds == 1 else 'rounds'}")
    if person and step == "final":
        said.append(f"{len(person)} to fix before submitting: {'; '.join(person)}")
    waits = f"{len(person)} {'waits' if len(person) == 1 else 'wait'} for a person, on the submission checklist" if person and step != "final" else ""
    room = OPEN_CHARS - (len(waits) + 2 if waits else 0)
    return "; ".join(part for part in ("; ".join(said)[:room], waits) if part)


def go_on() -> int:
    """Move each step that waits where its draft's mode does not stop (PRO-969). In Auto, one whose color team found
    something the text can fix goes back with it, as long as each round leaves less than the one before and at most
    MAX_ROUNDS times (PRO-970, PRO-973); Reviews goes back with the reviewers' changes accepted. Any other is approved,
    recording what the owner's click would: the Writer's angle as the direction when the owner gave none (PW8), the brief's
    recommendation and its conditions (PW10), and the reviewers' changes accepted (PW12), with what is still open, and why
    the rounds stopped, in the history. How many it moved."""
    moved = 0
    for step in lq.steps_to_go_on():
        by, content = lq.auto_approver(lq.draft_mode(step)), lq.step_content(step)
        _, found, person = gate_findings(step["step"], content)
        rounds = _rounds(step)
        before = len(gate_findings(step["step"], lq.step_content(rounds[-1]))[1]) if rounds else None
        if step["step"] == "reviews":
            lq.accept_open_changes(step["id"], by)
        if found and step["step"] in ROUND_STEPS and len(rounds) < MAX_ROUNDS and (before is None or len(found) < before):
            note = _round_note(step["step"], len(found), len(rounds) + 1, before)
            if lq.ask_changes(step["id"], by, note, expected_updated_at=step["updated_at"]) is not None:
                log.info("Step %s sent back, round %d: %d to fix", step["id"], len(rounds) + 1, len(found))
                moved += 1
            continue
        note = _left(step["step"], found, person, len(rounds))
        given: dict[str, Any] = {"note": note} if note else {}
        if step["step"] == "alignment" and not (step["direction"] or "").strip():
            given["direction"] = leave_out(str(content.get("angle") or "").strip(), cut_themes(content))
        if step["step"] == "go_no_go":
            given = {"decision": content["recommendation"], "conditions": [str(c) for c in content.get("conditions") or []]}
        if lq.approve_step(step["id"], by, expected_updated_at=step["updated_at"], **given) is not None:
            log.info("Step %s approved by the %s", step["id"], by)
            moved += 1
    return moved


def run_job(job: dict[str, Any]) -> None:
    """A job other than a step: Check again (PW22) scans the pursuit's newest draft; a Drive refresh indexes the
    Proposal Library for Builds on; fit scores scores every call again after a rating changes on the dashboard."""
    lq.worker_beat(lq.WORKER, "working", f"{job['kind']} (job {job['id']})")
    log.info("Job %s claimed: %s, pursuit %s", job["id"], job["kind"], job["pursuit_id"])
    try:
        if job["kind"] == "drive_refresh":
            count = refresh_library()
            if count is None:
                lq.finish_job(job["id"], "failed", "Drive is not set up yet.")
            else:
                lq.finish_job(job["id"], "done", f"Indexed {count} {'item' if count == 1 else 'items'} from the Proposal Library.")
            return
        if job["kind"] == "fit_scores":
            from review.fit import band_line, score_all

            bands, _ = score_all()
            lq.finish_job(job["id"], "done", f"Scored: {band_line(bands)}." if bands else "No call has a score yet.")
            return
        if job["kind"] != "slop_scan":
            lq.finish_job(job["id"], "failed", f"The worker has no job called {job['kind']}.")
            return
        draft = _newest(job["pursuit_id"])
        if draft is None:
            lq.finish_job(job["id"], "failed", "There is no draft to check yet.")
            return
        record = inputs.gather(job["pursuit_id"])
        record.files = solicitation.saved(WORK_ROOT / f"pursuit-{job['pursuit_id']}")
        found = _check_draft(job["pursuit_id"], record, draft, _read_word(_drive(), lq.get_pursuit(job["pursuit_id"]) or {"id": job["pursuit_id"]}))
        lq.finish_job(job["id"], "done" if found["scan_id"] else "failed", found["verdict"])
    except Exception as exc:   # noqa: BLE001 (the job's failure is said on the page that asked for it)
        lq.finish_job(job["id"], "failed", _why(exc))
        log.error("Job %s failed: %s", job["id"], type(exc).__name__)
    finally:
        lq.worker_beat(lq.WORKER, "idle")


def work_once(generate: Callable[..., str] | None = None, model: str | None = None, today: date | None = None) -> bool:
    """Go on from the steps no mode stops at, then claim the oldest queued step and run it; with no step waiting, the
    oldest job. False when nothing is waiting."""
    go_on()
    step = lq.claim_next_step()
    if step is None:
        job = lq.claim_next_job()
        if job is None:
            return False
        run_job(job)
        return True
    pursuit = lq.get_pursuit(step["pursuit_id"])
    assert pursuit is not None
    label = lq.STEP_LABELS.get(step["step"], step["step"])
    doing = f"{label} (pursuit {pursuit['id']})"
    log.info("Step %s claimed: %s, attempt %s, pursuit %s", step["id"], step["step"], step["attempt"], pursuit["id"])
    lq.worker_beat(lq.WORKER, "working", doing)
    try:
        _run(step, pursuit, label, doing, generate or llm.generate, model or llm.writer_model(), today or date.today())
    finally:
        lq.worker_beat(lq.WORKER, "idle")
    return True


# ------------------------------------------------------------------------------ serving

def recover() -> int:
    """Fail every step a stopped worker left working, with what it had spent and Retry for the owner. Only one worker
    runs, so a working step at start has nobody working on it. In Semi-Auto and Auto nobody is waiting to press Retry,
    so the worker queues the step again itself, once (PRO-969): a step cut off twice in a row waits for the owner."""
    left = lq.steps_in_state("working")
    for step in left:
        lq.fail_step(step["id"], LEFT_WORKING, float(step["spent_usd"] or 0))
        pursuit = lq.get_pursuit(step["pursuit_id"])
        mode = lq.draft_mode(pursuit) if pursuit else "manual"
        before = next((s for s in lq.pursuit_steps(step["pursuit_id"])
                       if s["step"] == step["step"] and int(s["attempt"]) == int(step["attempt"]) - 1), None)
        if mode != "manual" and not (before and before["error"] == LEFT_WORKING):
            lq.retry_step(step["id"], lq.auto_approver(mode))
    return len(left)


def serve(once: bool = False, poll_s: float = POLL_S, generate: Callable[..., str] | None = None,
          stop: threading.Event | None = None) -> int:
    """Run steps until stopped, or one with once. Returns the exit code."""
    stop = stop or threading.Event()
    try:
        take_lock()
    except WorkerRunning as exc:
        log.info("%s", exc)
        return 0
    try:
        lq.worker_started(lq.WORKER)
        log.info("Writer model: %s", llm.writer_model())
        left = recover()
        if left:
            log.warning("Failed %d step(s) a stopped worker left working", left)
        while not stop.is_set():
            try:
                ran = work_once(generate=generate)
            except Exception as exc:   # noqa: BLE001 (the ledger may be unreachable: say so, wait, try again)
                log.error("Could not work: %s", type(exc).__name__)
                ran = False
            if once:
                break
            if not ran:
                try:
                    housekeeping()
                except Exception as exc:   # noqa: BLE001 (the steps go on whatever Drive does)
                    log.warning("Housekeeping failed: %s", type(exc).__name__)
                stop.wait(poll_s)
                try:
                    lq.worker_beat(lq.WORKER, "idle")
                except Exception as exc:   # noqa: BLE001
                    log.warning("Heartbeat failed: %s", type(exc).__name__)
        return 0
    finally:
        try:
            lq.worker_beat(lq.WORKER, "stopped")
        except Exception as exc:   # noqa: BLE001
            log.warning("Could not record the stop: %s", type(exc).__name__)
        release_lock()


def setup_logging(debug: bool = False) -> Path:
    """data/drafting/logs/worker.log, a new file each midnight, a month kept."""
    log_dir = DATA_DIR / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / "worker.log"
    handlers: list[logging.Handler] = [
        logging.handlers.TimedRotatingFileHandler(path, when="midnight", backupCount=30, encoding="utf-8", delay=True)]
    if sys.stderr is not None:   # none under pythonw, as Task Scheduler runs it
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(level=logging.DEBUG if debug else logging.INFO, handlers=handlers, force=True,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m drafting.worker",
                                     description="Run the proposal workspace's steps (docs/RUNBOOK.md, The worker)")
    parser.add_argument("--once", action="store_true", help="run at most one queued step, then exit")
    parser.add_argument("--debug", action="store_true", help="log full prompts (DEBUG); never in production")
    parser.add_argument("--drive-check", action="store_true",
                        help="check that the service account can read the Proposal Library, then exit; it only reads")
    args = parser.parse_args(argv)
    if args.drive_check:
        found = _drive()
        if found is None:
            print("Drive is not set up: set GOOGLE_SERVICE_ACCOUNT_FILE and LIBRARY_DRIVE_FOLDER_ID in .env (docs/RUNBOOK.md).")
            return 1
        for line in gdrive.check(found, str(gdrive.library_id())):
            print(line)
        return 0
    setup_logging(debug=args.debug)
    try:
        return serve(once=args.once)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
