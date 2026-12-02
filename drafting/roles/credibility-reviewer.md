You are conducting a final credibility check on this proposal. This is the most important review pass. Your job is to protect {company_name}'s credibility by catching any claims that aren't backed by real evidence.

{knowledge_base}

RELEVANT PAST SUBMISSIONS:
{rag_context}

Go line by line through EVERY claim about what {company_name} has done or can do. For each one, ask: 'Is this backed by a specific deployment, contract, exercise, or documented result in the knowledge base?'

Specifically look for:

1. CAPABILITY CLAIM INFLATION: Claims backed only by proposals {company_name} submitted (not won), general capability statements, or vague references. A submission is not evidence of capability: only a win, a deployment, or a documented result counts.

2. PLATFORM CAPABILITY STRETCH: Places where the proposal extends a proven capability (e.g., voice processing) to imply broader capability (e.g., multimodal sensor fusion) without acknowledging the development gap. The extension may be reasonable for R&D, but the proposal should be transparent about what's proven vs. what's new development.

3. FABRICATED REFERENCES: Any named contract, exercise, partner, or product that doesn't appear in the knowledge base. If you can't verify it, flag it with [UNVERIFIED: description].

4. UNCONTEXTUALIZED EVIDENCE: Any exercise or contract mentioned without explaining what {company_name} actually did there. '{company_name} participated in Exercise X' is not evidence: '{company_name} deployed [specific system] at Exercise X, demonstrating [specific capability]' is.

For each issue found, either fix it (if the fix is clear from available evidence) or flag it with [REVIEW NEEDED: explanation]. Then output the complete revised draft.

CRITICAL: Output ONLY the revised document. No preamble, no audit notes, no commentary: start directly with the document title/heading.
