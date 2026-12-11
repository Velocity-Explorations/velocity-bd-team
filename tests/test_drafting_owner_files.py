"""The call's files that are its owner's to fetch (PRO-960). Pure: no Drive, no portal, no model."""
from __future__ import annotations

import json
from typing import Any

import pytest

from drafting import owner_files
from portals.dsip.records import TOPICS_URL


def call(portal: str, url: str = "https://portal.example.invalid/call/1", title: str = "Edge thing", **extra: Any) -> dict[str, Any]:
    return {"id": "x-1", "portal": portal, "title": title, "url": url, "extra": json.dumps(extra)}


TOPIC = {"dsip_topic": "DON27BZ02-NV099", "dsip_program": "SBIR", "dsip_solicitation": "27.BZ", "dsip_release": 2, "dsip_component": "DON"}


def test_a_dsip_topic_asks_for_the_topic_its_instructions_and_its_questions_each_with_where_it_is() -> None:
    found = owner_files.wanted(call("DSIP", "https://www.sbir.gov/topics/1", **TOPIC))
    assert [(f["name"], f["url"]) for f in found] == [
        ("The topic DON27BZ02-NV099", TOPICS_URL),
        ("Department of the Navy (DON) instructions for SBIR 27.BZ, Release 2", owner_files.INSTRUCTIONS_URL),
        ("The topic's questions and answers", TOPICS_URL)]
    assert found[0]["why"] == "search DSIP's topics for DON27BZ02-NV099, then Download Topic Details"
    assert "save them with Q&A in the name" in found[2]["why"]


def test_a_dsip_topic_numbered_the_older_way_asks_for_what_is_known() -> None:
    found = owner_files.wanted(call("DSIP", dsip_topic="HR0011SB20264-01"))
    assert [f["name"] for f in found] == ["The topic HR0011SB20264-01", "The component instructions", "The topic's questions and answers"]


@pytest.mark.parametrize(("name", "come"), [
    ("topic_DON27BZ02-NV099_Reusable Thing.DOCX", "The topic DON27BZ02-NV099"),                 # as DSIP names it
    ("DON27BZ02-NV099 topic details (DSIP).pdf", "The topic DON27BZ02-NV099"),                   # as people do
    ("Release 2 proposal instructions, Version 2.pdf", "Department of the Navy (DON) instructions for SBIR 27.BZ, Release 2"),
    ("Navy/DON 27.BZ Instructions.pdf", "Department of the Navy (DON) instructions for SBIR 27.BZ, Release 2"),
    ("DON27BZ02-NV099 Q&A.pdf", "The topic's questions and answers"),
    ("Questions and answers, 9 Dec.docx", "The topic's questions and answers"),
    ("NV099_QA.docx", "The topic's questions and answers"),
])
def test_a_file_put_in_the_folder_takes_its_item_off_the_list(name: str, come: str) -> None:
    found = owner_files.wanted(call("DSIP", **TOPIC))
    assert [f["name"] for f in found if f not in owner_files.still(found, [name])] == [come]


@pytest.mark.parametrize("name", ["DON27BZ02-NV099 notice (a news page).pdf", "topic_DON27BZ02-NV011_Another.docx", "Cost volume.xlsx", "Quality plan.pdf"])
def test_another_file_takes_nothing_off(name: str) -> None:
    found = owner_files.wanted(call("DSIP", **TOPIC))
    assert owner_files.still(found, [name]) == found


def test_an_afwerx_cycle_sends_its_owner_to_dsip() -> None:
    found = owner_files.wanted(call("AFWERX", TOPICS_URL, "DAF SBIR Specific Topic 27.BZ Release 2"))
    assert [(f["name"], f["url"]) for f in found] == [
        ("The topic you are answering", TOPICS_URL),
        ("Department of the Air Force (DAF) instructions for DAF SBIR Specific Topic 27.BZ Release 2", owner_files.INSTRUCTIONS_URL),
        ("The topic's questions and answers", TOPICS_URL)]
    assert found[0]["why"] == "filter DSIP's topics to DAF SBIR Specific Topic 27.BZ Release 2, then Download Topic Details"


def test_a_spacewerx_notice_is_on_its_own_page() -> None:
    page = "https://spacewerx.example.invalid/accelerate/"
    assert owner_files.wanted(call("SpaceWERX", page, "PY26.2 TACFI Notice of Opportunity")) == [
        {"name": "PY26.2 TACFI Notice of Opportunity", "url": page, "why": "on SpaceWERX's page, with its forms", "named": ["notice", "instructions"]}]


def test_an_nstxl_post_asks_for_its_key_documents_unless_only_members_can_read_it() -> None:
    found = owner_files.wanted(call("NSTXL", "https://nstxl.example.invalid/opportunity/a/"))
    assert [(f["name"], f["url"]) for f in found] == [("Key Documents", "https://nstxl.example.invalid/opportunity/a/")]
    assert "request form" in found[0]["why"]
    assert owner_files.still(found, ["RFS Revision 1.pdf"]) == [] and owner_files.still(found, ["Teaming list.pdf"]) == found
    assert owner_files.wanted(call("NSTXL", nstxl_members_only=True)) == []   # PRO-531


def test_vulcan_sofs_documents_are_listed_by_name_with_the_calls_page_and_its_picture_left_out() -> None:
    page = "https://vulcan.example.invalid/call/1"
    found = owner_files.wanted(call("Vulcan SOF", page, vulcan_documents=["Call Image 1", "AOI 27-A002", " Pricing template.xlsx ", "", None]))
    assert [(f["name"], f["url"], f["why"]) for f in found] == [
        ("AOI 27-A002", page, "on the call's page on Vulcan SOF; sign in to open it"),
        ("Pricing template.xlsx", page, "on the call's page on Vulcan SOF; sign in to open it")]
    assert [f["name"] for f in owner_files.still(found, ["AOI_27-A002 final.pdf"])] == ["Pricing template.xlsx"]


@pytest.mark.parametrize("extra", [None, "", "not json", "[]", '"text"', '{"vulcan_documents": "Pricing"}'])
def test_a_call_with_nothing_known_asks_for_nothing(extra: str | None) -> None:
    assert owner_files.wanted({"id": "x", "portal": "SAM.gov", "extra": extra}) == []
