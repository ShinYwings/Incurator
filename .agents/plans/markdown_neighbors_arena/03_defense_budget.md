# Critique on recovery width after safety and retrieval review
Date: 2026-12-21 | Agent Persona: Performance reviewer

## 1. Vulnerabilities & Flaws

Restricting the stale fallback can decline genuine large selections that
shift by one line. An unlimited search would retain those nearby details
while adding full-buffer scans for selections that can already exceed their
allocated excerpt. Proximity and uniqueness remain necessary even if no
size restriction is used. The reference's original text stays primary
regardless of whether supporting text can be placed.

## 2. Suggested Alternatives

Adopt the safety proposal's one-line bound, last-line deletion case and
exact buffer-wide uniqueness including overlaps. Adopt the lead's allowance
check and apply the small extra scan ceiling only for stale recovery, so
ordinary same-line matches and edit behavior remain intact. Even at the
largest allowance, a 19-character heading comfortably fits. A wider policy
would need evidence of acceptable worst-case performance on repeated text.
Avoid additional reads, context labels or schema changes. Verify the provider
copy and the unchanged stored reference separately.
