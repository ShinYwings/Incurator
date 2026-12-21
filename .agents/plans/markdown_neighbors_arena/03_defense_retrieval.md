# Critique on Retrieval Proposal, revised after cross-review
Date: 2026-12-21 | Agent Persona: Source and retrieval specialist

## 1. Vulnerabilities & Flaws

The safety reviewer's deletion example changes my recommendation. A now-unique occurrence at a distant bibliography entry does not establish that an earlier section moved. The originally proposed unrestricted match broadens the evidence beyond what a stale position supports. Even an adjacent match is only background evidence and must never change the stored position. A naive uniqueness check can stall on repetitive input.

## 2. Suggested Alternatives

Use the existing exact path and live-highlight gates. Preserve the original-line match first, then allow only a nonblank exact selection with one unique start on a directly neighboring line of this buffer. Restrict the fallback to selections fitting the current reading allowance. A linear matcher avoids a new fixed length policy. If using indexOf for simplicity, cap only the new stale-reference search and document that large references retain the original fallback. Keep the ordinary question search and literal primary block unchanged when the location cannot be recovered.

The assembly test must inspect the neighboring body text in the correct background part. The heading outline and primary block already contain the subject, so a whole-prompt substring check would miss the incident. Include a second file with the same text, a distant duplicate in the same file, overlapping matches, and an edit turn asserting unchanged original content and endpoints.
