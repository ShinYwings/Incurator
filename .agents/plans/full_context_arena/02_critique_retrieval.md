# Critique of the budget and safety proposals
Date 2026-12-21 | Agent persona — Markdown and source selection

## 1. Vulnerabilities & Flaws

- Coverage of fitted messages alone cannot prove whole-note coverage. The
  saved attachment may already have been clipped at 50,000 characters and
  a popup selection at 8,000. An omission marker can be authored text.
  A full source can also appear in an unrelated historical copy.
- An automatic preference for a unique attachment can override “this open
  note”. An active tab can override “the pinned file”. Identical basenames
  in two folders can produce plausible but unrelated evidence.
- H2 disallows recent-only replay. An older user correction can be lost
  across a reduction boundary. Repeated replies and attachments already
  have pointers in the normal prompt, which may point outside a read group.
  A summary of those pointers alone is meaningless.
- Safety proposes complete(), which hides terminal truncation. Budget's
  streamChat check can catch a partial result before it is counted.

## 2. Suggested Alternatives

Select only from captured included candidates. Apply the requested scope
before any fallback, reject ambiguous singular targets, and identify each
by its source and exact revision. Verify raw slices against that snapshot.
Inject complete content or findings where the final fitter cannot clip
them. Resolve history pointers from the active turn prefix before splitting
or carry their original turn numbers through the merge. Test a correction
straddling groups, duplicate references, two Note.md paths, a disabled
active tab and terminal truncation with apparently complete prose.
