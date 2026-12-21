# Critique of the workspace retrieval and PDF source proposals

2026-12-21 | Retrieval and evidence specialist

## 1. Vulnerabilities & Flaws

Using the same selection-first query everywhere can drop a match that was
already found. On a 5,600-character body with a central `## 손실` and
`DETAIL` below, my workspace search matched the heading with either order of
20 unrelated selection words and `손실`. Passing the combined query to
`selectNoteWindow` recovered `DETAIL` only with the question first. It scans
16 unique terms. A 600-character hint can easily exceed that count. A page
ranked by NFKD-normalized token equality can also lack an exact literal hit.
For example, a bare `손실` heading did not match `손실은 얼마야?` until I
appended the stem. The resulting raw snippet was just the heading.

The initial Send can be perfectly scoped and refetch can still go astray.
`handleContextTraceRefetch` takes the visible user question and resolves
the workspace from the current editor, and installs results into the
then-current trace after an await. Selection context is lost and tab B can
take a pack for tab A. A literal page or heading token in the selection
must also never enter an unrelated PDF resolver because the retrieval query
was enriched. A historical page chip sharing a display name proves nothing.

## 2. Suggested Alternatives

Prefer the typed question first for local ranking, and give a deliberate
selection a bounded share when the question is deictic. Preserve the old
BM25 snippet when a replacement loses the only known literal evidence.
Use `getPage` on winners including page zero, retain the four-hit and
1,200-character limits, and keep the existing workspace-only cache.
Append stem variants to the local query only. Do not rewrite the user's
text, policy gates, locator requests or global index.

Bind a transient effective search query and workspace to the trace that
produced the pack, while preserving the displayed question. Reuse that
binding on refetch and discard a late result if the active trace changed.
Use explicit source identity for the current PDF and respect deliberate
pins. If no document identity can be proved, preserve the selected text
and available matching local window. Never infer the source from a shared
tab title or the current provider's viewer.
