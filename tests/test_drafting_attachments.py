"""The call's attachments, fetched into its draft's 00_solicitation folder (PRO-958). A fake Drive and a fake web stand in:
nothing here reaches Google, SAM.gov or any other portal."""
from __future__ import annotations

import io
import json
import urllib.error
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

from drafting import attachments, drive, worker
from ledger import queries as lq
from tests.test_drafting_drive import FOLDER, FakeDrive, fake, local   # noqa: F401 (fixtures)
from tests.test_drafting_solicitation import Reading
from tests.test_drafting_worker import _pursuit

attachments_fetch = attachments.fetch

SAM_A, SAM_B = "https://sam.example.invalid/files/a/download", "https://sam.example.invalid/files/b/download"
RFP = "https://cdn.example.invalid/docs/RFP-SF-02%20final.pdf"
NSTXL_A, NSTXL_B = "https://nstxl.example.invalid/uploads/RFS-Rev-1.pdf", "https://nstxl.example.invalid/uploads/Questions.xlsx"


class Reply(io.BytesIO):
    def __init__(self, body: bytes, name: str | None = None, size: int | None = None) -> None:
        super().__init__(body)
        self.headers = Message()
        self.headers["Content-Length"] = str(len(body) if size is None else size)
        if name:
            self.headers["Content-Disposition"] = f"attachment; filename={name}"


class Web:
    """Stands in for urlopen: each address gives its reply, or raises its error. It keeps what was asked."""

    def __init__(self, **pages: Any) -> None:
        self.pages: dict[str, Any] = pages.get("pages", {})
        self.asked: list[str] = []
        self.agents: set[str] = set()

    def __call__(self, request: Any, timeout: float = 0) -> Reply:
        self.asked.append(request.full_url)
        self.agents.add(request.get_header("User-agent"))
        page = self.pages[request.full_url]
        if isinstance(page, int):
            raise urllib.error.HTTPError(request.full_url, page, "refused", Message(), io.BytesIO(b"{}"))
        if isinstance(page, Exception):
            raise page
        return page()


def call(**extra: Any) -> dict[str, Any]:
    return {"id": "sam-1", "extra": json.dumps(extra)}


class Draft:
    def __init__(self, tmp_path: Path) -> None:
        self.drive = FakeDrive()
        self.folder = self.drive.add("2026-12-01_sam-gov_edge", FOLDER, self.drive.submissions)["id"]
        self.work = tmp_path / "pursuit-1"

    def fetch(self, row: dict[str, Any], web: Web) -> attachments.Fetched:
        return attachments.fetch(self.drive, self.folder, row, self.work, opener=web)

    def held(self) -> dict[str, bytes]:
        inside = self.drive.find(self.folder, "00_solicitation", folder=True)
        return {i["name"]: i["content"] for i in self.drive.children(inside["id"])} if inside else {}


@pytest.fixture
def draft(tmp_path: Path) -> Draft:
    return Draft(tmp_path)


def test_sam_govs_attachments_land_in_the_folder_under_the_names_it_gives(draft: Draft) -> None:
    web = Web(pages={SAM_A: lambda: Reply(b"%PDF one", "Tab+10+RFQ+Open+Market.pdf"),
                     SAM_B: lambda: Reply(b"PK two", "Attachment+L-5+%28SOW%29.docx")})
    row = call(samgov_attachments=[SAM_A, SAM_B])
    assert attachments.waiting(row, draft.work)
    got = draft.fetch(row, web)
    assert got.new == ["Tab 10 RFQ Open Market.pdf", "Attachment L-5 (SOW).docx"] and got.left == []
    assert draft.held() == {"Tab 10 RFQ Open Market.pdf": b"%PDF one", "Attachment L-5 (SOW).docx": b"PK two"}
    assert web.agents == {"document-fetcher/1.0"}   # a plain name: nothing of ours goes to the portal
    assert set(attachments.origins(draft.work).values()) == {"SAM.gov"} and len(attachments.origins(draft.work)) == 2
    assert not attachments.waiting(row, draft.work)
    again = draft.fetch(row, web)
    assert (again.new, again.left, len(web.asked)) == ([], [], 2)   # each is fetched once


def test_an_attachment_posted_later_is_fetched_at_the_next_step(draft: Draft) -> None:
    web = Web(pages={SAM_A: lambda: Reply(b"one", "RFQ.pdf"), SAM_B: lambda: Reply(b"two", "Amendment 1.pdf")})
    draft.fetch(call(samgov_attachments=[SAM_A]), web)
    assert draft.fetch(call(samgov_attachments=[SAM_A, SAM_B]), web).new == ["Amendment 1.pdf"] and web.asked == [SAM_A, SAM_B]


def test_space_floridas_documents_have_their_names_and_one_without_a_link_waits_for_the_owner(draft: Draft) -> None:
    web = Web(pages={RFP: lambda: Reply(b"%PDF")})
    got = draft.fetch(call(spacefl_document_links=[{"name": "RFP-SF-02", "url": RFP}, {"name": "Addendum 1"}]), web)
    assert got.new == ["RFP-SF-02.pdf"]   # the reply gives no name, so the page's goes with the link's extension
    assert got.left == [{"name": "Addendum 1", "url": "", "why": "behind Space Florida's login", "named": ["addendum 1"]}]
    assert set(attachments.origins(draft.work).values()) == {"Space Florida"}


def test_an_nstxl_posts_own_files_are_fetched_and_its_key_documents_wait_for_the_owner(draft: Draft) -> None:
    """PRO-960. One the site no longer gives is the owner's too, ahead of what no robot may have."""
    files = [{"name": "RFS Rev 1.pdf", "url": NSTXL_A}, {"name": "Questions.xlsx", "url": NSTXL_B}]
    web = Web(pages={NSTXL_A: lambda: Reply(b"%PDF rfs"), NSTXL_B: 404})
    got = draft.fetch({**call(nstxl_documents=files), "portal": "NSTXL", "url": "https://nstxl.example.invalid/opportunity/a/"}, web)
    assert got.new == ["RFS Rev 1.pdf"] and draft.held() == {"RFS Rev 1.pdf": b"%PDF rfs"}
    assert [(f["name"], f["why"]) for f in got.left] == [
        ("Questions.xlsx", "NSTXL no longer has it"),
        ("Key Documents", "on the post's page; NSTXL gives them through its request form or to members")]
    assert set(attachments.origins(draft.work).values()) == {"NSTXL"}


def test_a_doe_solicitations_files_are_fetched(draft: Draft) -> None:
    """PRO-961: the hub's page lists its topics document and templates, with public links."""
    url = "https://hub.example.invalid/uploads/Phase-I-Topics.pdf"
    got = draft.fetch({**call(doe_documents=[{"name": "Phase-I-Topics.pdf", "url": url}]), "portal": "DOE SBIR"}, Web(pages={url: lambda: Reply(b"%PDF topics")}))
    assert got.new == ["Phase-I-Topics.pdf"] and got.left == [] and set(attachments.origins(draft.work).values()) == {"DOE SBIR"}


@pytest.mark.parametrize("row", [
    {"portal": "Vulcan SOF", "url": "https://vulcan.example.invalid/call/1", "extra": json.dumps({"vulcan_documents": ["Pricing template"]})},
    {"portal": "DSIP", "url": "https://sbir.example.invalid/1", "extra": json.dumps({"dsip_topic": "DON27BZ02-NV099"})},
])
def test_a_portal_no_robot_may_visit_is_never_asked_and_the_owner_gets_the_folder_and_the_list(row: dict[str, Any], draft: Draft) -> None:
    web = Web()   # any address asked for raises
    assert not attachments.waiting(row, draft.work)
    got = draft.fetch(row, web)
    assert web.asked == [] and got.new == [] and got.left and all(f["url"].startswith("https://") and f["why"] for f in got.left)
    assert draft.drive.find(draft.folder, "00_solicitation", folder=True) is not None   # somewhere to put them
    before = len(draft.drive.children(draft.folder))
    draft.fetch(row, web)
    assert len(draft.drive.children(draft.folder)) == before   # made once


@pytest.mark.parametrize(("page", "why"), [
    (403, "SAM.gov does not give it without a login"), (404, "SAM.gov no longer has it"), (500, "SAM.gov answered 500"),
    (urllib.error.URLError("timed out"), "SAM.gov could not be reached"), (TimeoutError(), "SAM.gov could not be reached"),
    (lambda: Reply(b"<!DOCTYPE html><html>Sign in</html>", "Controlled.pdf"), "SAM.gov gave a web page in its place, so it may need a login"),
    (lambda: Reply(b"", "Empty.pdf"), "SAM.gov gave an empty file"),
    (lambda: Reply(b"x", "Drawings.zip", size=3_000_000_000), "too big to fetch, at 2,861 MB"),
])
def test_a_file_that_does_not_come_is_the_owners_with_the_reason_and_tried_again(page: Any, why: str, draft: Draft) -> None:
    row = call(samgov_attachments=[SAM_A])
    got = draft.fetch(row, Web(pages={SAM_A: page}))
    assert got.left == [{"name": "Attachment 1", "url": SAM_A, "why": why}] and draft.held() == {} and attachments.waiting(row, draft.work)
    assert draft.fetch(row, Web(pages={SAM_A: lambda: Reply(b"%PDF", "RFQ.pdf")})).new == ["RFQ.pdf"]


def test_a_file_a_person_put_there_is_never_written_over(draft: Draft) -> None:
    inside = draft.drive.add("00_solicitation", FOLDER, draft.folder)["id"]
    same = draft.drive.add("RFQ.pdf", "application/pdf", inside)
    same["content"], same["size"] = b"%PDF one", "8"
    marked = draft.drive.add("SOW.docx", "application/octet-stream", inside)
    marked["content"], marked["size"] = b"with our notes in it", "20"
    got = draft.fetch(call(samgov_attachments=[SAM_A, SAM_B]), Web(pages={SAM_A: lambda: Reply(b"%PDF one", "RFQ.pdf"), SAM_B: lambda: Reply(b"as posted", "SOW.docx")}))
    assert got.new == ["SOW (2).docx"]   # the person's own copy of the first counts as fetched
    assert draft.held() == {"RFQ.pdf": b"%PDF one", "SOW.docx": b"with our notes in it", "SOW (2).docx": b"as posted"}
    assert attachments.origins(draft.work)[same["id"]] == "SAM.gov"


def test_a_file_a_person_deletes_stays_deleted(draft: Draft) -> None:
    row, web = call(samgov_attachments=[SAM_A]), Web(pages={SAM_A: lambda: Reply(b"%PDF", "Parking map.pdf")})
    draft.fetch(row, web)
    next(i for i in draft.drive.items.values() if i["name"] == "Parking map.pdf")["trashed"] = True
    assert draft.fetch(row, web).new == [] and draft.held() == {} and len(web.asked) == 1


def test_names_are_made_safe(draft: Draft) -> None:
    web = Web(pages={SAM_A: lambda: Reply(b"1", '"..%2F..%2FWindows%2Fhosts: a?.pdf"'), SAM_B: lambda: Reply(b"2", "x" * 300 + ".pdf")})
    first, second = draft.fetch(call(samgov_attachments=[SAM_A, SAM_B]), web).new
    assert first == "hosts a .pdf"
    assert len(second) == 150 and second.endswith(".pdf")


def test_when_drive_fails_every_file_waits_and_nothing_is_asked_of_the_portal(draft: Draft) -> None:
    draft.drive.fail = True
    web = Web(pages={SAM_A: lambda: Reply(b"1", "RFQ.pdf")})
    got = draft.fetch(call(samgov_attachments=[SAM_A]), web)
    assert got.left == [{"name": "Attachment 1", "url": SAM_A, "why": "Drive could not be reached to save it (Drive answered 503)"}] and not web.asked
    draft.drive.fail = False

    def refuse(*args: Any) -> None:
        raise drive.DriveError("Drive answered 500")

    draft.drive.upload = refuse   # type: ignore[method-assign]
    assert draft.fetch(call(samgov_attachments=[SAM_A]), web).left[0]["why"] == "Drive did not take it (Drive answered 500)"


@pytest.mark.parametrize("extra", [None, "", "not json", "[]", json.dumps({"samgov_attachments": "x", "vulcan_documents": [3, ""]}), json.dumps({"dsip_topic_id": "1"})])
def test_a_call_whose_files_the_scan_does_not_know_asks_for_none(extra: str | None, draft: Draft) -> None:
    row = {"id": "dsip-1", "extra": extra}
    assert attachments.links(row) == [] and not attachments.waiting(row, draft.work) and draft.fetch(row, Web()).new == []
    assert draft.held() == {}


# ------------------------------------------------------------------------------ the worker

def test_a_sam_gov_draft_starts_with_its_attachments_in_the_folder_and_read(ledger_db: str, local: Path, fake: FakeDrive,
                                                                            monkeypatch: pytest.MonkeyPatch) -> None:
    """The folder is made as Discovery starts, so what is fetched has a place before the Writer reads (David, 9 Dec 2026:
    "any attachments should be saved to that folder")."""
    web = Web(pages={SAM_A: lambda: Reply(b"The statement of work: hear every net", "SOW.txt"), SAM_B: 403})
    monkeypatch.setattr(worker.attachments, "fetch", lambda *args: attachments_fetch(*args, opener=web))
    pursuit_id, model = _pursuit(), Reading()
    with_links(pursuit_id, [SAM_A, SAM_B])
    phases: list[str] = []
    step_phase = lq.step_phase
    monkeypatch.setattr(lq, "step_phase", lambda step_id, phase, index, count: (phases.append(phase), step_phase(step_id, phase, index, count))[1])
    assert worker.work_once(generate=model) is True
    assert phases[:3] == ["Reading the record", "fetching the call's files", "discovery"]
    pursuit = lq.get_pursuit(pursuit_id)
    inside = fake.find(pursuit["drive_folder_id"], "00_solicitation", folder=True)
    assert [i["name"] for i in fake.children(inside["id"])] == ["SOW.txt"]
    assert len(fake.children(fake.submissions)) == 1   # one folder for the draft, though its step also saves files there
    assert "hear every net" in model.files[0]
    said = model.calls[0]["prompt"]
    assert "SOW.txt." in said and f"Still for the owner to fetch: Attachment 2 (SAM.gov does not give it without a login; {SAM_B})." in said
    found = json.loads(lq.latest_steps(pursuit_id)["discovery"]["content"])["call_files"]
    assert [(f["name"], f["origin"]) for f in found["files"]] == [("SOW.txt", "SAM.gov")]
    assert found["to_fetch"] == [{"name": "Attachment 2", "url": SAM_B, "why": "SAM.gov does not give it without a login"}]
    assert [e["text"] for e in lq.pursuit_events(pursuit_id) if e["kind"] == "drive"][1:] == [
        "Fetched one of the call's files into 00_solicitation: SOW.txt"]   # after the folder's own line


def test_a_dsip_draft_lists_what_its_owner_fetches_until_each_is_in_the_folder(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    """PRO-960: each file with where it is, in the step's content for the page and in the prompt, so Discovery does not ask
    for it again. DSIP itself is never opened."""
    from ledger.db import q, tx

    pursuit_id, model = _pursuit(), Reading()
    extra = {"dsip_topic": "DON27BZ02-NV099", "dsip_program": "SBIR", "dsip_solicitation": "27.BZ", "dsip_release": 2, "dsip_component": "DON"}
    with tx() as conn:
        q(conn, "UPDATE calls SET portal = 'DSIP', extra = ? WHERE id = ?", (json.dumps(extra), lq.get_pursuit(pursuit_id)["call_id"]))
    assert worker.work_once(generate=model) is True
    found = json.loads(lq.latest_steps(pursuit_id)["discovery"]["content"])["call_files"]
    assert [f["name"] for f in found["to_fetch"]] == [
        "The topic DON27BZ02-NV099", "Department of the Navy (DON) instructions for SBIR 27.BZ, Release 2", "The topic's questions and answers"]
    assert found["folder"] and "Still for the owner to fetch: The topic DON27BZ02-NV099 (search DSIP's topics" in model.calls[0]["prompt"]
    inside = fake.find(lq.get_pursuit(pursuit_id)["drive_folder_id"], "00_solicitation", folder=True)
    fake.add("topic_DON27BZ02-NV099_Edge.txt", "text/plain", inside["id"])["content"] = b"The topic's words"
    lq.approve_step(lq.latest_steps(pursuit_id)["discovery"]["id"], "Dana Lee")
    assert worker.work_once(generate=model) is True
    found = json.loads(lq.latest_steps(pursuit_id)["summary"]["content"])["call_files"]
    assert [f["name"] for f in found["to_fetch"]] == ["Department of the Navy (DON) instructions for SBIR 27.BZ, Release 2", "The topic's questions and answers"]


def test_a_draft_whose_folder_cannot_be_made_runs_without_files(ledger_db: str, local: Path, fake: FakeDrive) -> None:
    pursuit_id = _pursuit()
    with_links(pursuit_id, [SAM_A])
    fake.fail = True
    assert worker.work_once(generate=Reading()) is True
    step = lq.latest_steps(pursuit_id)["discovery"]
    assert step["state"] == "ready" and "could not be read" in json.loads(step["content"])["call_files"]["note"]


def with_links(pursuit_id: int, urls: list[str]) -> None:
    """The scan's links on the pursuit's call."""
    from ledger.db import q, tx

    with tx() as conn:
        q(conn, "UPDATE calls SET extra = ? WHERE id = ?", (json.dumps({"samgov_attachments": urls}), lq.get_pursuit(pursuit_id)["call_id"]))
