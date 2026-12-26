# Control proposal · One selection for automatic retrieval
2026-12-27 · Obsidian integration

## 1. Core logic and implementation

Replace the footer toggle with an accessible four-option native select.
Keep sidechatKnowledgeEnabled as the compatibility gate. Store the
enabled choice as sidechatKnowledgeMode, defaulting to search. Old
disabled vaults remain Off. Known values are search, research, discovery.
Capture the effective mode before the first Send await and pass it to
all automatic retrieval and instructions. Explicit references, pins and
open tabs remain available in Off. Keep previous retrieval ownership on
explicit Refetch. Search should avoid the secondary heavy automatic PDF
semantic call. Deep modes preserve that facility. Keep explicit PDF access
in every mode.

Quick Query uses the same frozen selection and short timeout. Partition
its pending and completed evidence by mode. A late Research response
must never populate a subsequent Search turn. Keep popover focus on the
selection. Use the sidebar for full project comparison and hypothesis work.

Client opts in via --knowledge-mode only for enabled lookups on a
verified matching backend and launcher identity. Wait for an in-flight
version check on cold start, retain abort semantics. Incompatible backends
must never silently perform a heavy default search when Search is requested.
Surface availability problems. Calls without a requested mode keep the
existing transport.

## 2. Pros and cons

One persisted selector is legible and prevents contradictory settings.
Explicit choice protects against surprise costs and fabricated discoveries.
Search cannot promise full semantic recall. Research and Discovery must
remain one click away. The selector changes UI test wiring. Exercise old
settings, launcher changes, cancellation, mode switches before a save
resolves, stale popup cache, PDF calls and narrow sidebar layout.
