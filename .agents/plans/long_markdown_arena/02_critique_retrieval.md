# Critique on Safety Proposal
Date: 2026-12-21 | Agent Persona: Source and retrieval specialist

## 1. Vulnerabilities & Flaws

- Pre-saving a question-windowed pin changes the frozen evidence for a follow-up, including repeated same-path revisions whose first excerpt matches but whose distant passages differ. A pointer to a clipped live tab is unsafe even if the clipped pin includes exactly that excerpt. The existing test for a small model guard explicitly requires both complete pins and their distinct file paths to be visible. Overwriting old pinned text or storing a huge raw file to fix a single request violates replay or session-size guarantees.
- A single best text window cannot serve two geographically separate purposes when a short selection is present and the question names a distant section. In the popup, the selection is already delivered separately. Always prioritizing a local selection as the only background can discard the very answer requested.
- Returning the exact source including whitespace is incompatible with the existing `windowAt(...).trim()`. The former section fitter also permits every omission tag to grow beyond its allowance. A 6,000-character budget emitted 34,532 characters on one repeated-heading fixture. A final head clip can remove closing tags and distant evidence.

## 2. Suggested Alternatives

Separate complete source identity from excerpt rendering. Resolve active tabs by the captured key, choose full-body owners before any lossy projection, project copies at final Send and Continue, and keep the existing cap on newly stored file content. Exclude owner substitution for clipped live bodies. For explicit selected lines keep the genuine selection authoritative for applying edits.

When an explicit primary block already contains a short selection, use the spare body window for concrete question evidence and retain local context on a no-match fallback. In the sidebar preserve a short active selection first and reserve a local context window. If the question and selection are distant, send a second marked excerpt only when there is space. Search within a giant selection using the question. Charge all gap markers before emitting a window and never trim raw editor lines. Check this at the final assembly, including an oversize heading and a same-path pin with differing tail.
