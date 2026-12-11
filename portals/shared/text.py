"""What every scanner keeps of a call's page (PRO-961): its whole text, and the files it links on the portal's own site.

    whole(text)                        # the text, up to a safety cap no call has reached
    documents(markup, "nstxl.org")     # [{"name", "url"}] for the files linked there

Until 11 Dec 2026 each scanner cut the text, at 1,500 to 4,000 characters. Half of the calls the team had open ran past what
their judges read, and the keyword filter rejected calls whose matching words came after the cut. The longest of 40 cut
SAM.gov notices was 19,003 characters; DOE's longest page is 42,863.
"""
from __future__ import annotations

import html
import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

TEXT_CHARS = 50_000
LINK = re.compile(r"""(?is)<a\b[^>]*?\bhref\s*=\s*["']([^"']+)["']""")
DOCUMENTS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip")


def whole(text: str) -> str:
    """The text, cut only past TEXT_CHARS: at the end of a line when there is one near, and saying so."""
    if len(text) <= TEXT_CHARS:
        return text
    kept = text[:TEXT_CHARS]
    at = kept.rfind("\n")
    return f"{kept[:at] if at > TEXT_CHARS - 2_000 else kept}\n[The page's text goes on past {TEXT_CHARS:,} characters.]"


def documents(markup: str, site: str) -> list[dict[str, str]]:
    """The files a page links on this site, each once, in order: its name there and its address. A document on another site
    is a reference, such as the DoD's financial rules, and stays out."""
    found: dict[str, str] = {}
    for href in LINK.findall(markup or ""):
        url = html.unescape(href).strip()
        try:
            parts = urlsplit(url)
            host = (parts.hostname or "").lower()
        except ValueError:
            continue
        name = " ".join(unquote(parts.path.rsplit("/", 1)[-1]).split())
        if parts.scheme == "https" and (host == site or host.endswith(f".{site}")) and PurePosixPath(name).suffix.lower() in DOCUMENTS:
            found.setdefault(url, name)
    return [{"name": name, "url": url} for url, name in found.items()]
