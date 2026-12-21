# Defense and revisions for source pairing
Date: 2026-12-21 | Agent Persona: Source-pair analyst

## 1. Vulnerabilities & Flaws

The backend critique is correct. Numbers repeat across papers and section
titles repeat within a note. A symbol on the same page cannot establish
its definition. A post-persistence reorder also breaks trace fidelity.

## 2. Suggested Alternatives

Require case-sensitive structural agreement, any explicit source constraint
and intact delimiters. A label alone cannot select between papers. Keep
ambiguous matches separate. For a definition require the same source,
nonempty matching section id or proven unique heading, compatible page,
literal symbol and explicit definition cue. Omit ambiguous companions.
Avoid inferred adjacency or a broad reparse.

Apply policy before choosing the pair. Put the equation first and its
definition immediately after it with distinct span ids and locators.
Account for a missing member when budgeting. Preserve stable order for
the other candidates. Test a duplicate label in an excluded paper and
equal symbols with contradictory definitions.

For direct search defer persistence on augmented requests and save the
actual order once. Keep the original hybrid diagnostics separate from
the structural matches. ContextService already owns its trace and must
continue to call search with persist=False. Assert selected ids and order
against both final prompt renderers.
