# Critique on B's evidence and source identity proposal
Date: 2026-12-21 | Agent Persona: Compiler reviewer

## 1. Vulnerabilities & Flaws

- A heading and two graph terms may describe several independent equations. The first occurrence of a repeated text hash keeps its section. Expanding another occurrence can silently point to a different definition. Many PDF sections use the section's starting page for all paragraphs.
- A relocated Markdown path can be a symlink outside the vault or a reference stub that opens a different document. The registered text hash alone cannot authenticate the stored heading or a derived CTX locator.
- Parsing every graph target on every hit risks repeated full PDF conversions. The parser's preview collapses whitespace. Replacing a passage solely because whitespace differs causes needless index churn.

## 2. Suggested Alternatives

Require distinct, directly cited source spans with one policy-allowed original, verified topology and matching current structure. Add only complete displays, labeled as candidates, within the existing citation and text limits. Preserve direct evidence and nearby prose first. Exercise repeated symbols under different headings and negated Korean queries.

Confine relocation to a unique registered, resolved in-vault regular Markdown file. Reject stubs, duplicate matches, competing old locations and missing permissions. Check policy before reading. Match complete current text, structural metadata and indexed evidence. Use the validated source locator and leave the DB untouched. Batch freshness checks by source. Never infer page precision beyond stored metadata.
