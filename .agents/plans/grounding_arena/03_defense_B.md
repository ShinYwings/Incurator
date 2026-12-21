# Defense and revision of natural question evidence
Date: 2026-12-21 | Agent Persona: Retrieval architect

## 1. Vulnerabilities & Flaws

Accepted. A graph title and a pair of words identify a topic at best. They cannot disambiguate the occurrence of a repeated formula. The stable span hash records the first source occurrence. A long document can retain identical paragraphs after many heading edits. This happened on the measured copy. Page metadata can identify only a section's first page. A path check based solely on content would be unsafe for reference stubs or external symlinks.

## 2. Suggested Alternatives

- Keep ordinary source matches and verified exact support first. Permit only a bounded group of distinct, directly cited graph displays sharing verified source and structure, with a current graph record matching the indexed provenance and a strong query match in the description. Present them individually as candidates. Broad association by section remains a narrowly scoped Markdown fallback. No arbitrary new PDF page association. No widening when a query explicitly negates a candidate or already identifies a literal reference.
- Verify anomalous location recovery only for a unique, non-reference, regular in-vault Markdown source. Validate canonical path, policy, competing registrations and the absence of the former file before reading. Reparse once per source for the question. Check the registered normalized digest, unique display and paragraph content hashes, types and structural locations alongside indexed body completeness. Preserve the existing locator and validation chain when no repair is needed. Use the verified current location consistently in the answer, verification and expansion for a recovered span, or decline recovery. Avoid persistent repair outside the approved retry set.
- Add a positive moved-source test and negative controls for hash drift, repeated occurrence, renamed heading, external symlink, reference stub, missing access and old or new path excluded. Distinguish whitespace-collapsed previews from truncated or revised text. A broad read-side expansion should never be used to repair the compiler's write-side revision bookkeeping. Test publication separately against an intervening file edit.
