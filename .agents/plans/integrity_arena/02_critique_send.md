# Sidebar critique of evidence integrity
2026-12-27 · UI and transport

## Reproduction and risk
Context verification replaces an item and unconditionally reports that it
was verified when a response matches its IDs. The match is transport
validation. A real contradiction or incomplete source returned under those
same IDs would still appear successful. The evidence formatter passes truth,
support and formula states into the model only when present. A missing
truth label must not default to positive merely because the link is valid.

## Revision
Carry checked scope and recorded findings into the verification notice.
Distinguish unavailable checks from successful ones and keep truth labels
on the replaced item. Test an earlier backend response with no verdict,
one with a missing dependency and one with a recorded contradiction.
