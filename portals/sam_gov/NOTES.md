# SAM.gov

What the scanner knows about SAM.gov (PRO-525). The assistant reads this file when people ask
about the portal.

## How it is read

- The public Get Opportunities API (v2) at api.sam.gov, with one key, `BD_SAM_API_KEY`, from
  David's SAM.gov account. No browser and no login.
- One search per NAICS code in `search.yaml`, for open notices: a response deadline today or
  later, posted in the last year. Notices without a response deadline are not returned.
- Then one search per office listed there, by SAM.gov's organization name, whatever the
  notices' NAICS codes; a notice both searches find is kept once. The one office is IARPA
  ("INTELLIGENCE ADVANCED RESEARCH PROJECTS ACTIVITY"): its own site, iarpa.gov, answers 403 to
  the scanner on every page, robots.txt included, and it posts its BAAs, RFIs, proposers' days
  and Solutions Marketplace on SAM.gov. On 23 Oct 2026 it had one open notice, the Solutions
  Marketplace (IARPA-OT-26-001, a special notice under 541715, open until 31 Jul 2027) (PRO-537).
- Then one search per title word listed there, whatever the notices' NAICS codes. The one word
  is TRMC, the Test Resource Management Center, which runs JMETC: JMETC's own site has no public
  listings, and TRMC posts through ACC-Orlando, sometimes with no NAICS code. On 24 Oct 2026 it
  found the T&E/S&T Broad Agency Announcement (W900KK-22-R-0012), a special notice with no NAICS
  code, open until 14 Mar 2030 (PRO-548).
- Every request counts against the key's daily limit, and each notice's description is a
  request of its own. SAM.gov's published limits: 1,000 requests a day for an account with a
  role in an entity registration or a non-federal system account, 10 for an account with no
  role. A run spends at most 900 and stops cleanly when SAM.gov answers 429; the notices it
  could not read are read on the next run. The seven searches take seven requests, so a key held
  to 10 a day reads at most three descriptions a run.
- Requests go over IPv4 only. api.sam.gov also publishes an IPv6 address that hangs from the
  scan PC: a request took over a minute that way, and about a second over IPv4.
- Personal SAM.gov keys expire every 90 days. A run that fails with HTTP 401 or 403 needs a new
  key from the SAM.gov account profile, put in `.env`.

## What is kept

- Types: solicitations, combined synopses, presolicitations, sources sought and special
  notices. Award notices, justifications, surplus sales and intent-to-bundle notices are dropped.
- Set-asides: none (full and open), total or partial small business, and WOSB. Velocity is a
  WOSB small business; 8(a), HUBZone, SDVOSB, VOSB and the rest are dropped.
- A title on the blocklist in `keywords.yaml` is dropped before its description is read.
- The keyword filter and the review then run as for every portal.

## Fields

- `id` is `samgov-<noticeId>`; `url` is the notice on sam.gov.
- `type`: Solicitation (also combined synopses), Presolicitation, Sources sought, Special notice.
- `department` is the agency path, for example "DEPT OF DEFENSE / DEPT OF THE ARMY / AMC".
- `due_date` is SAM.gov's response deadline as it gives it, ISO 8601 with its UTC offset.
- `description` is the notice's whole text (PRO-961). Until 11 Dec 2026 it was cut at 4,000 characters; the
  scan reads each stored notice cut there once more, after the new ones, one request each. The scan does not download attachments;
  their links are in `extra.samgov_attachments`. Once a call has a draft, the worker fetches them into
  the draft's Drive folder: each link answers a plain GET with the file and its name, no key needed
  (drafting/attachments.py; docs/RUNBOOK.md, The call's files in drafts).
- `extra` keys start with `samgov_`: notice id, solicitation number, SAM.gov's own type and
  set-aside code, classification (PSC) code, NAICS codes, place of performance, contacts,
  attachments, additional info link, and `samgov_closed` (deadline passed or no longer active).

## Front Door reposts

SSC Front Door reposts some SAM.gov notices (`extra.sscfd_sam_notice_id`). Whichever copy
reaches the ledger first stays: SAM.gov skips a notice Front Door already carries, and Front
Door skips a repost of a notice already stored here, so nobody decides the same notice twice.

## How to respond

Each notice says how: usually by email to the contracting officer it names, sometimes through a
system such as PIEE. Velocity's UEI and CAGE code are in drafting/company.yaml.
