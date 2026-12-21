# Critique on the backend equation proposal
Date: 2026-12-21 | Agent Persona: LLM Wiki consumer reviewer

## 1. Vulnerabilities & Flaws

The actual plugin request begins with up to 600 UTF-16 units of selection,
then a blank line and the question. Taking the first two expressions can
miss the only formula explicitly requested, and a clipped delimiter can
combine unrelated expressions across the boundary.

Short indexed source bodies collapse whitespace in materializer.py. A
preview of a longer unavailable span may also contain a complete-looking
equation. Record identity alone proves neither verbatim text nor freshness.
A literal hit in multiple notes establishes no preferred source. Selecting
one under a policy filter must not hide the existence of another eligible
definition or expose an excluded source.

The plugin renders only twelve pack items. Budgeting or interleaving before
filtering can still lose the first allowed direct hit. A top generic entity
alone can also crowd out the source if its hydrated span is very long.

## 2. Suggested Alternatives

Prioritize complete expressions from the question end while retaining the
selection for “이건 왜?”. Never pair inline delimiters across paragraphs.
Test a 600-character clipped prefix and trailing Korean question containing
a third expression. Treat matching as a structural check against indexed
evidence. Confirm the span hash or hydrate a bounded candidate via existing
span logic before claiming original text. Preserve loss and stale status.
When attribution remains ambiguous, include separate scoped matches where
possible or disclose ambiguity without naming blocked records.

Filter all candidates first, then order exact source evidence, ranked native
hits and graph context before the existing budget. Keep stable IDs and test
the final rendered evidence with more than twelve candidates.
