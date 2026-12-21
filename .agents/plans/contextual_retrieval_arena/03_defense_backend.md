# Defense and revision after the consumer critique
Date: 2026-12-21 | Agent Persona: Lead architect

## 1. Vulnerabilities & Flaws

Accepted. The six isolated matches establish that the candidate strategy works. They cannot establish source freshness, unambiguous attribution or final prompt delivery. The selected-text prefix in buildRetrievalQuery can contain multiple equations or end mid-expression. Likewise, the materializer can store whitespace-collapsed previews for short spans. An indexed structural match alone cannot certify the original rendering.

## 2. Suggested Alternatives

- Extract complete expressions from the last paragraph first. Retain a bounded preceding selection when it supplies the subject. Never join delimiters across a blank line. Test two early formulae, an unterminated selection at 600 UTF-16 units, a trailing Korean question with a different formula and a selection-only “이건 왜?”.
- Use a quoted body probe purely to find candidates. Scope them before choosing a winner. Verify against the actual stored span identity and content hash or hydrate each allowed source once in a bounded batch. Re-anchor on the verified text. Exclude stale, missing and unreadable matches from exact promotion. Maintain native fallback status and avoid writing an inferred freshness label.
- Prefer a supplied source qualifier. If unresolved, present separate allowed sources when feasible and indicate ambiguity without leaking blocked IDs. Pair explicit definitions only within the same verified source and section. Use distinct stable identities for cited spans even when they share a projected path.
- Preserve the original hybrid call, D2 implementation and single trace. Immediately after filtering, place the strongest equation and its definition first, then alternate native and graph evidence while preserving each list's order. Test the actual first twelve rendered items, a budget that admits only the equation and an oversized equation. Track final prompt omissions independently from backend budget omissions.
