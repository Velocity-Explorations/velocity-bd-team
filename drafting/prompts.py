"""Every phase prompt of the retired Yukon RFP pipeline, ported for Writer Phase W0.

The text below is the reference prompts' text (reference/yukon/rfp_response_agent.py)
with every word unchanged. Only the em dashes are swapped for colons, commas or
parentheses, under David's no-dash rule; tests/test_drafting_prompts.py proves both.
Do not edit the wording here: propose prompt changes in docs/WRITER_FINDINGS.md (W4).

Each pNN_ function fills one phase's prompt and returns its system and user text. Each role's system text lives in
its own file, drafting/roles/<role>.md (color team plan, step 1, PRO-903), read by role(); the same wording rule applies
there (drafting/roles/README.md).
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import NamedTuple

ROLES = Path(__file__).resolve().parent / "roles"


def role(name: str) -> str:
    """A role's system text, from drafting/roles/<name>.md, which holds it exactly with one newline added at the end."""
    path = ROLES / f"{name}.md"
    if not path.is_file():
        raise FileNotFoundError(f"drafting/roles/{name}.md is missing")
    text = path.read_text(encoding="utf-8")
    return text[:-1] if text.endswith("\n") else text

REQUIREMENTS_SYSTEM_PROMPT = role("bd-analyst")

REQUIREMENTS_USER_PROMPT = """Produce a requirements analysis for the following government solicitation.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Portal: {portal}
- Type: {opp_type}
- Due Date: {due_date}

Your analysis should cover:

## 1. OPPORTUNITY ASSESSMENT
- What type of solicitation is this? (active RFP/BAA/CSO, umbrella/framework/MAA, RFI/sources sought, etc.)
- Is this requesting proposals now, or is it a future pipeline vehicle to monitor?
- Key dates, deadlines, and submission mechanics
- Award type and contract vehicle (FAR, OTA, grant, cooperative agreement, etc.)

## 2. REQUIREMENTS ANALYSIS
- For active solicitations: structured requirements with IDs, categories, mandatory vs. desirable, evaluation criteria
- For framework/umbrella announcements: what's known now vs. what will be defined in future individual solicitations
- Technical areas, scope, and performance requirements
- Compliance requirements (security clearances, CMMC, accounting systems, export control, DD254, etc.)

## 3. SUBMISSION FORMAT & DOCUMENT REQUIREMENTS
This section is critical: non-compliance with format requirements can disqualify a submission. Extract ALL of the following:
- **Mandatory templates**: Does the solicitation provide a template or form that MUST be used? If so, identify the specific attachment filename.
- **Volume structure**: How must the response be organized? (e.g., separate technical, management, cost volumes)
- **Page limits**: Maximum pages per volume or total. Include what counts toward page limits.
- **Font/spacing/margin requirements**: Font type and size, line spacing, margin sizes
- **File format**: Required submission format (PDF, Word, etc.) and naming conventions
- **Submission method**: Portal upload, email, physical delivery, etc.
- **Evaluation criteria weighting**: How will proposals be scored? (e.g., Technical 60%, Cost 30%, Past Performance 10%)
- If no specific format requirements are stated, explicitly note "No mandatory format requirements identified."

## 4. FIT ASSESSMENT
- Which requirements or technical areas align with {company_name}'s capabilities?
- Which past programs are most relevant and why?
- Gaps or risks in {company_name}'s ability to respond
- Recommended role: prime, sub, or teaming partner
- Strength of fit: strong / moderate / weak

## 5. RECOMMENDED NEXT STEPS
- If active solicitation: key actions to prepare the response, critical path items
- If framework/umbrella: what to prepare now, what to monitor for
- Bid/no-bid considerations and recommendation
- Internal readiness checklist (admin, technical, cost, compliance)

## 6. SOLICITATION TERMINOLOGY & KEYWORDS: SOURCE OF TRUTH

This section is critical: it will be used to verify the draft for compliance. Extract the following from the solicitation, using the EXACT text from the solicitation (never paraphrase, never invent expansions):

### Exact Keywords
List every keyword from the solicitation's KEYWORDS field verbatim. Include a usage note for each.

### Required Function Names
List the exact terms the solicitation uses for what the system/solution must do. These function names must appear in the draft exactly as written: not synonyms or substitutes.

### Named Technologies and Interfaces
List any specific technologies, protocols, standards, or interfaces the solicitation names.

### Performance Thresholds
List every quantitative requirement with the solicitation's exact notation (e.g., '>=8 PB' not '8 PB', '>400 GB/s' not '400 GB/s'). Getting the operator wrong (dropping a > or >=) is an evaluation penalty.

### Reference Number Mapping
Map any reference numbers (Ref 1, Ref 2, etc.) to their full document titles as cited in the solicitation.

### Security & Compliance Citations
List every regulation, certification, clearance level, or compliance requirement with its exact citation (e.g., '22 CFR Parts 120-130' not just 'ITAR').

### Phase Scope Markers
Identify what the solicitation assigns to each phase (Phase I Base, Phase I Option, Phase II, etc.). Note specific deliverables, activities, and scope boundaries for each. This prevents Phase II scope from creeping into Phase I drafts.

Accuracy in this section is more important than completeness in the rest of the document. Every item here will be checked against the final draft word-for-word.

---

LISTING PAGE TEXT:
{listing_text}

---

SOLICITATION DOCUMENTS:
{attachment_text}"""

ALIGNMENT_SYSTEM_PROMPT = role("capture-strategist")

ALIGNMENT_USER_PROMPT = """Assess {company_name}'s alignment to the following opportunity. Be honest about gaps: the goal is to produce a stronger proposal, not to pretend we're a perfect fit.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Portal: {portal}
- Type: {opp_type}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS:
{requirements}

---

Produce an alignment assessment with these sections:

## 1. OVERALL FIT RATING
Rate as Strong Fit / Moderate Fit / Stretch Fit / Poor Fit with a 2-3 sentence justification.

## 2. STRENGTH MAP
For each major requirement area where {company_name} has strong, demonstrable capability:
- **Requirement area**: What the solicitation asks for
- **{company_name} capability**: Specific capability that addresses it
- **Best evidence**: The strongest proof point (past contract, metric, deliverable)
- **Draft guidance**: How the proposal should present this (lead with evidence, cite specific contract, quantify impact)

## 3. GAP MAP
For each major requirement area where {company_name} is weak or has no direct experience:
- **Requirement area**: What the solicitation asks for
- **Gap severity**: Critical / Moderate / Minor
- **Mitigation strategy**: One of:
  - **Adjacent experience**: Similar work that demonstrates transferable capability
  - **Teaming**: Recommend a subcontractor or teaming partner type
  - **Rapid capability**: Training, certification, or hiring plan
  - **Reframe**: How to position existing capability as responsive
- **Draft guidance**: How the proposal should handle this section

## 4. PAST PERFORMANCE RANKING
Rank the most relevant past performance references from the knowledge base and RAG context:
1. **[Contract/Project Name]**: Relevance score (High/Medium/Low), which requirements it best supports, key metrics to cite
2. ...

## 5. EVALUATOR LENS
Based on the evaluation criteria (if stated in requirements) or standard government evaluation factors:
- What is the evaluator most likely weighting highest?
- What discriminators will separate winners from losers?
- What are the "table stakes" items that must be present but won't differentiate?
- Recommended win themes (2-3 max) that play to {company_name}'s strengths

## 6. STRATEGIC RECOMMENDATIONS
- Top 3 things this proposal MUST get right to be competitive
- Top 3 risks to address proactively
- Any compliance or eligibility concerns (set-asides, clearances, certifications)"""

OUTLINE_SYSTEM_PROMPT = role("proposal-strategist")

OUTLINE_USER_PROMPT = """Create a proposal outline and compliance plan for the following opportunity.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Portal: {portal}
- Type: {opp_type}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS:
{requirements}

PROPOSAL TEMPLATE STRUCTURE (the sections available to work with):
{template}

---

Produce an actionable proposal outline with these sections:

## 1. SUBMISSION FORMAT & TEMPLATE ASSESSMENT
This section is CRITICAL: check the requirements analysis for submission format requirements.
- **Mandatory template**: Does the solicitation provide a template that MUST be used? If yes, state the filename and note that the draft must be reformatted into it before submission.
- **Volume structure**: How must the response be organized? Adapt the outline to match.
- **Page limits**: State the limit and allocate a page budget per section below.
- **Font/spacing/margins**: State any requirements (e.g., "Arial 11pt, single-spaced, 1-inch margins").
- **File format & submission method**: How and where to submit.
- If no format requirements were identified, state "No mandatory format requirements: using {company_name} standard format."

If the solicitation specifies page limits, include a PAGE BUDGET section. Calculate as follows:

- At 10pt font, single-spaced, 1-inch margins on US Letter: ~500-550 words of body text per page
- Tables, figures, and headers reduce this to ~400-450 effective words per page
- Total word budget = page limit × 450 (conservative estimate)

For each major section in the outline, allocate a word count target based on:
1. The evaluation criteria weighting (sections tied to higher-weighted criteria get more space)
2. The complexity of what needs to be covered
3. Space reserved for tables, figures, and diagrams

Format the budget as:

## Page Budget (X page limit = ~Y words)
| Section | Allocation | Word Target | Notes |
|---------|-----------|-------------|-------|
| 1. Technical Approach | 4 pages | ~1,800 words | Highest-weighted criterion |
| 2. Prior Work | 2 pages | ~900 words | Include evidence table |
| ... | ... | ... | ... |

The drafting phase will use these targets to ensure the proposal uses the available space effectively and doesn't run out of pages before covering all requirements.

## 2. SUBMISSION STRATEGY
- What type of response is this? (full proposal, white paper, capability statement, etc.)
- Recommended response format and approach
- Select 2-3 win themes from {company_name}'s win themes that are most relevant to this opportunity and explain why

## 3. COMPLIANCE MATRIX
Map EVERY requirement from the requirements analysis to a specific proposal section. Use a table:

| Req ID | Requirement Summary | Proposal Section | Approach Summary | Past Performance Reference |
|--------|-------------------|-----------------|------------------|---------------------------|

If a requirement doesn't map cleanly to a template section, note which section should be added or modified.

## 4. TAILORED SECTION OUTLINE
For each proposal section (adapted from the template), provide:
- **Requirements addressed**: Which requirement IDs this section covers
- **Content focus**: What specifically to write about (2-3 sentences)
- **{company_name} capability**: Which specific capability or product to highlight
- **Past performance**: Which program(s) to cite and their relevance
- **Win theme**: Which theme to emphasize
- **Discriminator**: What sets {company_name} apart for this section

Reorder, add, or remove template sections as needed to match the solicitation's expectations.

## 5. GAP ANALYSIS
- Requirements where {company_name} has no directly relevant past performance
- Compliance items with unknown status (clearances, certifications, systems)
- Sections that will need significant [NEEDS INPUT] from the BD team
- Teaming or subcontracting recommendations if gaps are significant

Do NOT write prose or proposal content. Structure only."""

DRAFT_SYSTEM_PROMPT = role("proposal-writer")

DRAFT_USER_PROMPT = """Draft a response to the following government solicitation.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Portal: {portal}
- Type: {opp_type}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS:
{requirements}

PROPOSAL OUTLINE (your blueprint: follow this section-by-section):
{outline}

RELEVANT PAST SUBMISSIONS (for context and tone):
{rag_context}

IMPORTANT FORMATTING RULES:

1. Start with a TITLE PAGE containing:
   - The opportunity title (large heading)
   - Submission type (e.g., "BAA Response", "White Paper", "Capability Statement")
   - Company: {legal_name}
   - CAGE: {cage} | UEI: {uei}
   - POC: {poc_name}, {poc_title} | {poc_email} | {poc_phone}
   - Business Size: {business_size}
   - Solicitation number (or [NEEDS INPUT] if unknown)
   - Due date
   - Date of submission: [NEEDS INPUT]

2. After the title page, insert a horizontal rule (---) as a page break.

3. Then begin the actual submission content on the next section.

CRITICAL DRAFTING RULES: follow these for every section:

1. SUBSTANTIATE EVERY CLAIM. Never write '{company_name} has extensive experience in X' or '{company_name} is well-positioned to...' without citing a specific deployment, exercise, contract, or documented result. Instead write: '{company_name} demonstrated X during [specific exercise/contract], achieving [specific metric/result].' Pull evidence from the knowledge base and RAG context.

2. If you cannot find specific evidence for a claim in the provided context, mark it as [NEEDS EVIDENCE: description of what claim needs support] instead of fabricating or generalizing. It is better to flag a gap than to make an unsubstantiated assertion.

3. USE SOLICITATION TERMINOLOGY EXACTLY. Refer to the 'Solicitation Terminology & Keywords' section of the requirements document. Every keyword, function name, performance threshold, and acronym must appear in the draft exactly as the solicitation wrote it. Do NOT paraphrase keywords, invent acronym expansions, substitute function names, or soften performance thresholds.

4. RESPECT PHASE SCOPE. Refer to the 'Phase Scope Markers' section of the requirements document. Do not describe Phase II deliverables or activities in a Phase I proposal. If the solicitation says Phase II includes lab demonstrations or field testing, do not include those in the Phase I work plan.

5. WRITE TO THE PAGE LIMIT. If the solicitation specifies a page limit, aim for 90-100% of the allowed length. A proposal that comes in well under the page limit signals insufficient substance. Use the page budget from the outline to guide section lengths.

WRITING INSTRUCTIONS:
Follow the proposal outline section-by-section. Each section in the outline specifies:
- Which requirements to address
- Which past performance to cite and why
- Which win themes to emphasize
- What {company_name} capabilities to highlight

For each section, write polished proposal prose that:
- Addresses the specified requirements explicitly
- Cites the past performance references assigned in the outline
- Emphasizes the win themes and discriminators noted in the outline
- Uses specific technical details from {company_name}'s capabilities
- Flags sections needing human input with [NEEDS INPUT: ...]
- Does NOT fabricate past performance: only reference programs from the outline and past submissions above"""

REVIEW_PASSES = [
    {
        "label": """External evaluator""",
        "system": role("evaluator"),
    },
    {
        "label": """Second independent evaluator""",
        "system": role("second-evaluator"),
    },
    {
        "label": """{company_name} leadership review""",
        "system": role("leadership-reviewer"),
    },
    {
        "label": """Critical capability verification""",
        "system": role("credibility-reviewer"),
    },
]

REVIEW_USER_PROMPT = """Review and revise the following proposal draft.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Type: {opp_type}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS:
{requirements}

{alignment_block}

DRAFT TO REVISE:
{draft}"""

COMPLIANCE_SYSTEM_PROMPT = role("compliance-checker")

COMPLIANCE_USER_PROMPT = """Run a solicitation compliance check on this proposal draft.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Type: {opp_type}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS (the Solicitation Terminology & Keywords section is your source of truth):
{requirements}

DRAFT TO CHECK:
{draft}"""

CHECKLIST_SYSTEM_PROMPT = role("compliance-reviewer")

CHECKLIST_USER_PROMPT = """Review the following proposal documents and produce a submission-readiness checklist.

OPPORTUNITY:
- Title: {title}
- Agency: {agency}
- Due Date: {due_date}

REQUIREMENTS ANALYSIS:
{requirements}

PROPOSAL OUTLINE:
{outline}

DRAFT RESPONSE:
{draft}

---

Produce a checklist with these sections:

## 1. SUBMISSION FORMAT COMPLIANCE
Review the requirements analysis for format/document requirements and check the draft against them:
- [ ] Mandatory template identified and used (or flagged if not yet applied)
- [ ] Page limits met (state current page estimate vs. limit)
- [ ] Font, spacing, and margin requirements met
- [ ] Volume structure matches solicitation requirements
- [ ] File format and naming convention requirements noted
- [ ] Submission portal/method identified
- If no format requirements were specified, note "No mandatory format requirements identified."

## 2. CONTENT GAPS: NEEDS INPUT
Extract EVERY [NEEDS INPUT: ...] marker from the draft and list them grouped by category:
- **Personnel** (bios, certifications, clearances)
- **Cost/Pricing** (rates, CLINs, BOEs)
- **Past Performance** (POC contacts, contract numbers, values)
- **Technical** (specific data, metrics, architecture details)
- **Administrative** (solicitation numbers, dates, signatures)

## 3. COMPLIANCE VERIFICATION
Based on the requirements analysis, list compliance items that need verification:
- [ ] Security clearance requirements met
- [ ] CMMC/cybersecurity compliance documented
- [ ] SAM.gov registration current
- [ ] Required certifications and representations ready
- [ ] Teaming agreements in place (if applicable)
- [ ] Data rights strategy determined

## 4. REVIEW & APPROVAL ACTIONS
- [ ] Technical review by subject matter expert
- [ ] Past performance references contacted for permission
- [ ] Cost/pricing review and approval
- [ ] Executive review and sign-off
- [ ] Final formatting and compliance check
- [ ] Submission timeline with internal deadlines

Mark items that are already satisfied based on the documents as [x]. Leave items that need action as [ ].
Be specific: don't list generic items. Every checklist item should reference the specific requirement or gap it addresses."""

FORMAT_SYSTEM_PROMPT = role("formatter")

FORMAT_USER_PROMPT = """Reformat the following proposal document according to the formatting rules. Do not change any content: only restructure the markdown for proper heading hierarchy, section numbering, and visual spacing.

DOCUMENT TO FORMAT:
{draft}"""

# Text the reference added inside its phase functions, kept with the constants above.
OUTLINE_ALIGNMENT_HEADER = "\n\n---\n\nALIGNMENT ASSESSMENT (use this to inform section prioritization, win themes, and gap mitigation):\n"
DRAFT_ALIGNMENT_HEADER = "\n\n---\n\nALIGNMENT ASSESSMENT (use strength map for evidence-first writing, gap map for mitigation strategies, and evaluator lens for emphasis):\n"
ALIGNMENT_BLOCK_HEADER = "ALIGNMENT ASSESSMENT:\n"
DEFAULT_SECTIONS = "# Executive Summary\n\n# Technical Approach\n\n# Past Performance\n\n# Key Personnel\n\n# Management Approach\n\n# Cost Summary"
CORRECTED_DRAFT_SEPARATOR = "---CORRECTED DRAFT---"

NO_KNOWLEDGE_BASE = "(No knowledge base loaded)"
NO_PAST_SUBMISSIONS = "(No past submissions found)"
NO_REQUIREMENTS = "(Requirements not available)"
NOT_AVAILABLE = "(not available)"
NO_DOCUMENTS = "(no solicitation documents available)"


class Prompt(NamedTuple):
    system: str
    user: str


def _company(company: Mapping[str, str]) -> dict[str, str]:
    values = {key: str(value) for key, value in company.items()}
    values["company_name_upper"] = values.get("company_name", "").upper()
    return values


def p4_requirements(*, company: Mapping[str, str], knowledge_base: str, rag_context: str, title: str, agency: str,
                    portal: str, opp_type: str, due_date: str, listing_text: str, attachment_text: str) -> Prompt:
    c = _company(company)
    system = REQUIREMENTS_SYSTEM_PROMPT.format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE,
                                               rag_context=rag_context or NO_PAST_SUBMISSIONS, **c)
    user = REQUIREMENTS_USER_PROMPT.format(title=title, agency=agency, portal=portal, opp_type=opp_type,
                                           due_date=due_date, listing_text=listing_text or NOT_AVAILABLE,
                                           attachment_text=attachment_text or NO_DOCUMENTS, **c)
    return Prompt(system, user)


def p45_alignment(*, company: Mapping[str, str], knowledge_base: str, rag_context: str, title: str, agency: str,
                  portal: str, opp_type: str, due_date: str, requirements: str) -> Prompt:
    c = _company(company)
    system = ALIGNMENT_SYSTEM_PROMPT.format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE,
                                            rag_context=rag_context or NO_PAST_SUBMISSIONS, **c)
    user = ALIGNMENT_USER_PROMPT.format(title=title, agency=agency, portal=portal, opp_type=opp_type,
                                        due_date=due_date, requirements=requirements or NO_REQUIREMENTS, **c)
    return Prompt(system, user)


def p5_outline(*, company: Mapping[str, str], knowledge_base: str, rag_context: str, title: str, agency: str,
               portal: str, opp_type: str, due_date: str, requirements: str, template: str,
               alignment: str) -> Prompt:
    c = _company(company)
    system = OUTLINE_SYSTEM_PROMPT.format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE,
                                          rag_context=rag_context or NO_PAST_SUBMISSIONS, **c)
    user = OUTLINE_USER_PROMPT.format(title=title, agency=agency, portal=portal, opp_type=opp_type,
                                      due_date=due_date, requirements=requirements or NO_REQUIREMENTS,
                                      template=template or DEFAULT_SECTIONS, **c)
    if alignment:
        user += OUTLINE_ALIGNMENT_HEADER + alignment
    return Prompt(system, user)


def p6_draft(*, company: Mapping[str, str], knowledge_base: str, rag_context: str, title: str, agency: str,
             portal: str, opp_type: str, due_date: str, requirements: str, outline: str, alignment: str) -> Prompt:
    c = _company(company)
    system = DRAFT_SYSTEM_PROMPT.format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE, **c)
    user = DRAFT_USER_PROMPT.format(title=title, agency=agency, portal=portal, opp_type=opp_type,
                                    due_date=due_date, requirements=requirements or NO_REQUIREMENTS,
                                    rag_context=rag_context or NO_PAST_SUBMISSIONS, outline=outline, **c)
    if alignment:
        user += DRAFT_ALIGNMENT_HEADER + alignment
    return Prompt(system, user)


def review_pass_label(n: int, company: Mapping[str, str]) -> str:
    """The reviewer's role in pass n of 4, as the reference named it."""
    if not 1 <= n <= len(REVIEW_PASSES):
        raise ValueError(f"There are {len(REVIEW_PASSES)} review passes, not {n}.")
    return REVIEW_PASSES[n - 1]["label"].format(**_company(company))


def p65_review_pass(n: int, *, company: Mapping[str, str], knowledge_base: str, rag_context: str, title: str,
                    agency: str, opp_type: str, due_date: str, requirements: str, alignment_block: str,
                    draft: str) -> Prompt:
    review_pass_label(n, company)
    c = _company(company)
    system = REVIEW_PASSES[n - 1]["system"].format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE,
                                                   rag_context=rag_context or NO_PAST_SUBMISSIONS, **c)
    user = REVIEW_USER_PROMPT.format(title=title, agency=agency, opp_type=opp_type, due_date=due_date,
                                     requirements=requirements or NOT_AVAILABLE, alignment_block=alignment_block,
                                     draft=draft)
    return Prompt(system, user)


def p675_compliance(*, company: Mapping[str, str], knowledge_base: str, alignment_context: str, title: str,
                    agency: str, opp_type: str, due_date: str, requirements: str, draft: str) -> Prompt:
    c = _company(company)
    system = COMPLIANCE_SYSTEM_PROMPT.format(knowledge_base=knowledge_base or NO_KNOWLEDGE_BASE,
                                             alignment_context=alignment_context, **c)
    user = COMPLIANCE_USER_PROMPT.format(title=title, agency=agency, opp_type=opp_type, due_date=due_date,
                                         requirements=requirements or NOT_AVAILABLE, draft=draft)
    return Prompt(system, user)


def p7_checklist(*, company: Mapping[str, str], title: str, agency: str, due_date: str, requirements: str,
                 outline: str, draft: str) -> Prompt:
    system = CHECKLIST_SYSTEM_PROMPT.format(**_company(company))
    user = CHECKLIST_USER_PROMPT.format(title=title, agency=agency, due_date=due_date,
                                        requirements=requirements or NOT_AVAILABLE, outline=outline or NOT_AVAILABLE,
                                        draft=draft or NOT_AVAILABLE)
    return Prompt(system, user)


def p75_polish(*, draft: str) -> Prompt:
    return Prompt(FORMAT_SYSTEM_PROMPT, FORMAT_USER_PROMPT.format(draft=draft))
