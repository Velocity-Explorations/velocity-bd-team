"""The call's files that are its owner's to fetch (PRO-960): what each is, where to find it, and when it has come.

    wanted(call)          # what the owner fetches by hand: name, url, why, and the names that mark it as here
    still(left, names)    # the ones no file in 00_solicitation matches yet

A portal's files are the owner's when no robot may have them. DSIP's robots.txt keeps robots out (PRO-536), and AFWERX's
and SpaceWERX's cycles have their topics there. Vulcan SOF's terms of use bar automated access (David, 11 Dec 2026), so
only the names its scan kept are known. NSTXL gives a post's Key Documents through a request form or to its members. Each
is listed in the workspace with a link for a person to open, never one the worker follows.

`named` holds what a file's name says when it is the one: each entry is words the name must all have, in any order. DSIP
calls a topic "topic_DAF27BZ01-DV007_Title.docx", and people write "DAF27BZ01-DV007 topic details (DSIP).pdf".
dashboard/lib/callfiles.ts reads it the same way between steps, so the two stay together.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from drafting.steps import fix_dashes
from portals.dsip.records import TOPICS_URL
from portals.dsip.topics import component_name

INSTRUCTIONS_URL = "https://www.dodsbirsttr.mil/submissions/solicitation-documents/active-solicitations"   # for people, never fetched
EXTENSION = re.compile(r"\.(?:pdf|docx?|xlsx?|pptx?|txt|rtf|csv|zip)$", re.I)
CALL_IMAGE = re.compile(r"call image \d+", re.I)      # Vulcan SOF's own name for a call's picture
INSTRUCTIONS, QUESTIONS = ("instructions",), ("q a", "qa", "questions answers")
NSTXL_PAPERS = ("key documents", "rfs", "rwp", "rpp", "rfp", "rfi", "soo", "sow", "solicitation")   # what its Key Documents are called

Left = dict[str, Any]


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def own_name(name: str) -> tuple[str, ...]:
    """What marks a file the portal names: every word of its name."""
    words = " ".join(_words(EXTENSION.sub("", name.strip())))
    return (words,) if words else ()


def left(name: str, url: str, why: str, named: Iterable[str] = ()) -> Left:
    """One file for the owner, as the workspace lists it."""
    return {"name": name, "url": url, "why": why, **({"named": list(named)} if named else {})}


def extra_of(call: dict[str, Any]) -> dict[str, Any]:
    try:
        extra = json.loads(call.get("extra") or "{}")
    except ValueError:
        return {}
    return extra if isinstance(extra, dict) else {}


def _topic(extra: dict[str, Any]) -> list[Left]:
    """A DSIP topic's three files."""
    topic = str(extra["dsip_topic"]).strip()
    cycle = " ".join(str(extra[k]) for k in ("dsip_program", "dsip_solicitation") if extra.get(k))
    if cycle and extra.get("dsip_release"):
        cycle += f", Release {extra['dsip_release']}"
    component = component_name(str(extra.get("dsip_component") or ""))
    return _on_dsip(f"The topic {topic}", f"search DSIP's topics for {topic}, then Download Topic Details", (f"topic {' '.join(_words(topic))}",),
                    f"{component or 'The component'} instructions" + (f" for {cycle}" if cycle else ""))


def _on_dsip(topic: str, find: str, named: tuple[str, ...], instructions: str) -> list[Left]:
    return [left(topic, TOPICS_URL, find, named),
            left(instructions, INSTRUCTIONS_URL, "among DSIP's documents for active solicitations, with the solicitation's own announcement", INSTRUCTIONS),
            left("The topic's questions and answers", TOPICS_URL, "on the topic's page on DSIP; save them with Q&A in the name", QUESTIONS)]


def wanted(call: dict[str, Any]) -> list[Left]:
    """The call's files that only a person may fetch, each with where it is. Empty for a portal that gives its own, and for an
    NSTXL post only members can read (PRO-531)."""
    extra, portal, url = extra_of(call), call.get("portal"), str(call.get("url") or "")

    def each(key: str) -> list[Any]:
        return extra[key] if isinstance(extra.get(key), list) else []

    if extra.get("dsip_topic"):
        return _topic(extra)
    if portal in ("AFWERX", "SpaceWERX"):
        title = fix_dashes(str(call.get("title") or "this listing"))
        if url.startswith(TOPICS_URL):
            return _on_dsip("The topic you are answering", f"filter DSIP's topics to {title}, then Download Topic Details", ("topic",),
                            f"{component_name('DAF')} instructions for {title}")
        return [left(title, url, f"on {portal}'s page, with its forms", ("notice", "instructions"))]
    if portal == "NSTXL" and not extra.get("nstxl_members_only"):
        return [left("Key Documents", url, "on the post's page; NSTXL gives them through its request form or to members", NSTXL_PAPERS)]
    found = [left(str(d["name"]).strip(), url, "behind Space Florida's login", own_name(str(d["name"])))
             for d in each("spacefl_document_links") if isinstance(d, dict) and str(d.get("name") or "").strip() and not str(d.get("url") or "").strip()]
    return found + [left(name.strip(), url, "on the call's page on Vulcan SOF; sign in to open it", own_name(name))
                    for name in each("vulcan_documents") if isinstance(name, str) and name.strip() and not CALL_IMAGE.fullmatch(name.strip())]


def here(item: Left, names: Iterable[str]) -> bool:
    """Whether a file of one of these names is the one."""
    held = [set(_words(name)) for name in names]
    return any(set(entry.split()) <= words for entry in item.get("named") or () for words in held)


def still(items: list[Left], names: Iterable[str]) -> list[Left]:
    held = list(names)
    return [item for item in items if not here(item, held)]
