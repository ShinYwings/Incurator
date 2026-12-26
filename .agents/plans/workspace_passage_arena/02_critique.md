# Critique and defense
Retrieval and interface reviewers agree on masking only resolved identifiers
with offsets measured on the same normalized string as the resolver. Links
and URL elision can change string lengths. Preserve offsets while scanning.
A question can contain selected context or multiple files. Never strip that
context by replacing a substring globally.

The exact identifier and an unchecked row measure distinct properties.
A section containing the actual review and a checklist linking to that
review are both useful. Task state inference needs separate acceptance
criteria. Do not assume every unchecked row outranks the review itself.
Keep this patch focused on identifier loss, preserving non-path evidence.

The performance reviewer considered a second public ranking API or a union
of requested and top K pages. Stable priority among positive scores preserves
the existing K and retains all required fillers. The workspace already
handles unreadable and zero-match cases. Synthetic comparison preserved all
14 file and 80 PDF probes. A separate index would duplicate work.
