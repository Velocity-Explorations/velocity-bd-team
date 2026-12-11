"""The call's attachments, fetched into its draft's 00_solicitation folder on Drive (PRO-958), where every step reads them
(drafting/solicitation.py).

    got = fetch(found, folder_id, call, work_dir)   # at the start of a step; got.new came, got.left is for the owner
    came = origins(work_dir)                        # the Drive ids the worker fetched, each with its portal

The scan keeps each call's links: SAM.gov's attachments, which its public API gives as direct downloads, Space Florida's
documents with their names, and the files an NSTXL post or a DOE SBIR page links on its own site. Each is fetched once, by
one plain GET with no key and no login, and saved under the name the portal gives it. A file a person put there stands:
one of the same name and size counts as fetched, and one that differs keeps its name while the fetched one gets a number.
What did not come is listed for the owner with its link and the reason, and tried again at the next step. After it come
the files no robot may have, Vulcan SOF's and DSIP's among them (drafting/owner_files.py). Each leaves the list once a
file with its name is in the folder.
"""
from __future__ import annotations

import http.client
import json
import logging
import mimetypes
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from email.message import Message
from pathlib import Path, PurePosixPath
from typing import Any

from drafting import drive, owner_files
from drafting.solicitation import FOLDER, KEPT
from portals.sam_gov.api import ipv4_urlopen   # sam.gov publishes an IPv6 address that hangs from the scan PC

log = logging.getLogger("drafting.attachments")

INDEX = "fetched.json"          # beside the files' text: each link fetched, with the Drive file it became
MAX_BYTES = 100 * 1024 * 1024
MAX_FILES = 100                 # of one call; the most on 10 Dec 2026 was 84
TIMEOUT_S = 90
USER_AGENT = "document-fetcher/1.0"
LABEL = "fetching the call's files"
SAM, SPACE_FLORIDA, NSTXL, DOE = "SAM.gov", "Space Florida", "NSTXL", "DOE SBIR"

Opener = Callable[..., Any]     # an urlopen-like callable, or a test's stand-in


@dataclass(frozen=True)
class Link:
    """One of the call's files as the scan kept it."""
    name: str          # as the portal names it, or "Attachment 3" for SAM.gov's, which come without a name
    url: str
    portal: str


@dataclass
class Fetched:
    """What one look brought: the names of the files that came, and each one that did not, for the owner."""
    new: list[str] = field(default_factory=list)
    left: list[owner_files.Left] = field(default_factory=list)   # name, url, why, and what its name says once it is here


class _Refused(Exception):
    """Why a file did not come, in words for the page."""


def links(call: dict[str, Any]) -> list[Link]:
    """The call's files the worker may fetch, as dashboard/lib/workspace.ts knownAttachments lists them."""
    extra = owner_files.extra_of(call)

    def each(key: str) -> list[Any]:
        return extra[key] if isinstance(extra.get(key), list) else []

    found = [Link(f"Attachment {n}", url.strip(), SAM) for n, url in enumerate((u for u in each("samgov_attachments") if isinstance(u, str) and u.strip()), start=1)]
    for key, portal in (("spacefl_document_links", SPACE_FLORIDA), ("nstxl_documents", NSTXL), ("doe_documents", DOE)):
        found += [Link(str(d["name"]).strip(), str(d["url"]).strip(), portal) for d in each(key)
                  if isinstance(d, dict) and str(d.get("name") or "").strip() and str(d.get("url") or "").strip()]
    return found


def _done(work_dir: Path) -> dict[str, dict[str, str]]:
    try:
        found = json.loads((work_dir / KEPT / INDEX).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def waiting(call: dict[str, Any], work_dir: Path) -> bool:
    """Whether the call has a file the worker can fetch and has not."""
    done = _done(work_dir)
    return any(link.url not in done for link in links(call))


def origins(work_dir: Path) -> dict[str, str]:
    """The portal each fetched file came from, by its Drive id, for the workspace's list."""
    return {f["id"]: f["portal"] for f in _done(work_dir).values()}


# ------------------------------------------------------------------------------ one file

def _file_name(disposition: str | None) -> str:
    """The name a reply gives its file, made safe."""
    message = Message()
    message["content-disposition"] = disposition or ""
    return _safe(urllib.parse.unquote_plus(message.get_filename() or ""))


def _safe(name: str) -> str:
    """A file's name with no folders and nothing Windows or Drive refuses, at most 150 characters."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = " ".join(re.sub(r'[\x00-\x1f<>:"|?*]+', " ", name).split()).strip(" .")
    suffix = PurePosixPath(name).suffix
    return name if len(name) <= 150 else name[:150 - len(suffix)].rstrip() + suffix


def _get(link: Link, opener: Opener) -> tuple[str, bytes]:
    """One file's name and bytes, by one plain GET. _Refused says why it did not come."""
    request = urllib.request.Request(link.url, headers={"User-Agent": USER_AGENT})
    try:
        with opener(request, timeout=TIMEOUT_S) as reply:
            size = int(reply.headers.get("Content-Length") or 0)
            data = b"" if size > MAX_BYTES else reply.read(MAX_BYTES + 1)
            name = _file_name(reply.headers.get("Content-Disposition"))
    except urllib.error.HTTPError as exc:
        raise _Refused(f"{link.portal} does not give it without a login" if exc.code in (401, 403)
                       else f"{link.portal} no longer has it" if exc.code in (404, 410) else f"{link.portal} answered {exc.code}") from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise _Refused(f"{link.portal} could not be reached") from exc
    if size > MAX_BYTES or len(data) > MAX_BYTES:
        raise _Refused(f"too big to fetch, at {size / 1024 / 1024:,.0f} MB" if size else "too big to fetch")
    if not data:
        raise _Refused(f"{link.portal} gave an empty file")
    name = name or _safe(_named_by_link(link)) or link.portal
    if data.lstrip()[:1] == b"<" and PurePosixPath(name).suffix.lower() not in (".htm", ".html", ".xml", ".svg"):
        raise _Refused(f"{link.portal} gave a web page in its place, so it may need a login")
    return name, data


def _named_by_link(link: Link) -> str:
    """A name for a file whose reply gives none: the link's own, or the portal's with the link's extension."""
    last = urllib.parse.unquote(urllib.parse.urlsplit(link.url).path.rsplit("/", 1)[-1])
    suffix = PurePosixPath(last).suffix
    return f"{link.name}{suffix}" if suffix and not link.name.lower().endswith(suffix.lower()) else link.name


def _free(name: str, held: dict[str, Any]) -> str:
    """The name, or the first numbered one nothing in the folder has."""
    suffix = PurePosixPath(name).suffix
    stem = name[:-len(suffix)] if suffix else name
    return next(candidate for n in range(1, 10_000) if (candidate := name if n == 1 else f"{stem} ({n}){suffix}") not in held)


# ------------------------------------------------------------------------------ all of them

def fetch(found: drive.Drive, folder_id: str, call: dict[str, Any], work_dir: Path, opener: Opener = ipv4_urlopen) -> Fetched:
    """Every file of the call not fetched yet, into the draft's 00_solicitation. Each is recorded as it lands, so a step cut
    off here fetches none twice, and one a person then deletes stays deleted. The folder is made for what the owner is to put
    there too."""
    got, done = Fetched(left=owner_files.wanted(call)), _done(work_dir)
    todo = [link for link in links(call) if link.url not in done]
    refused: list[owner_files.Left] = []

    def left(link: Link, why: str) -> None:
        refused.append(owner_files.left(link.name, link.url, why, owner_files.own_name(link.name) if link.portal != SAM else ()))

    if not todo and not got.left:
        return got
    kept = work_dir / KEPT
    kept.mkdir(parents=True, exist_ok=True)
    try:
        folder = found.find(folder_id, FOLDER, folder=True) or found.make_folder(folder_id, FOLDER)
        held = {i["name"]: i for i in found.children(folder["id"])}
    except drive.DriveError as exc:
        log.warning("The call's files wait for Drive: %s", exc)
        for link in todo:
            left(link, f"Drive could not be reached to save it ({exc})")
        got.left = refused + got.left
        return got
    for link in todo:
        if len(done) >= MAX_FILES:
            left(link, f"past the first {MAX_FILES} files")
            continue
        try:
            name, data = _get(link, opener)
            item = held.get(name)
            if item is None or int(item.get("size") or 0) != len(data):
                name, path = _free(name, held), kept / "arriving"
                path.write_bytes(data)
                item = found.upload(folder["id"], path, name, mimetypes.guess_type(name)[0] or "application/octet-stream")
                path.unlink()
                got.new.append(name)
        except _Refused as exc:
            left(link, str(exc))
            continue
        except drive.DriveError as exc:
            left(link, f"Drive did not take it ({exc})")
            continue
        held[name] = {"size": len(data), **item}
        done[link.url] = {"id": item["id"], "name": name, "portal": link.portal}
        (kept / INDEX).write_text(json.dumps(done, indent=1), encoding="utf-8")
    got.left = refused + got.left
    log.info("Fetched %d of the call's files; %d left for the owner", len(got.new), len(got.left))
    return got
