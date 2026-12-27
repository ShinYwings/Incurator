# Plan 31b. Validate device, path and result boundaries

1. Objective. Resolve PR 235 review recorded in USER_REPORT.md at 84249835,
   d048d6ba and the following private-page intake.
2. Non-goals. No rewriting paths, widening policy or changing existing
   custom model behavior. Do not alter private reserve semantics.
3. Evidence. A single decomposed file on Linux can look absent under NFC.
   An invalid old name can throw in path resolution. A shared basename
   does not establish GGUF provenance. A second page can split a display.
4. Arena. Scope and the independent reviewer both rejected the original
   report-only spelling fix. Navigation must open the same physical file.
   Discard any duplicate, symbolic or occupied historical path. The rank
   reviewer proposed full factory identity matching. Reuse startup's
   identity criteria. The dense reviewer reproduced an eight-slot split.
   Preserve a private page but bound dense promotion by the public limit.
5. Quality gates. TDD with both spellings, old aliases and malformed names,
   custom repository and path collisions, and the original public cutoff.
6. Stop if scope, schema or externally visible API changes are necessary.
7. Implement on the same branch after docs. Verify independent review
   findings with focused tests and run full gates and private replay.
