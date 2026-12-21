# Critique on the safety and backend proposals
Date 2026-12-21 | Agent persona — Markdown and workspace retrieval

## 1. Vulnerabilities & Flaws

Safety's frozen popup is necessary. It still needs an explicit test of the
identity passed into the question builder. QuickQueryTurn currently stores
only a question and answer. Selecting the active file after refreshing cannot
establish where an older question originated. A same-name Markdown file under
another path can contain the same heading. A captured window alone does not
bind an asynchronous result to a specific popup instance.

The backend evidence proposal correctly identifies independent truncations.
A long query beginning with selection text risks exhausting a bounded term
set before the typed question. A frequent exact term from a quoted paragraph
can then outrank the only occurrence of the requested topic. Our Markdown
reader also stops collecting terms after 16 and sorts by rarity and length.
Formatting the same string for every consumer makes this failure contagious.

## 2. Suggested Alternatives

Capture the original document identity for each popup turn or otherwise
prove the entire conversation is scoped to that document. Test A/Note.md
and B/Note.md with the same Method heading and distinct answers. Switch
while retrieval is pending, then dismiss and reopen on B. Assert neither
the answer nor the query of A drives B's current source resolution.

Keep policy checks, page and link resolvers on the literal question. For
local passage selection, place the current question first and use the hint
only when it provides the missing subject. Cover a 20-term selection and a
distinct concrete question with a distant answer. Test the backend on
the actual working query and the final evidence passed to synthesis, with
a rare identifier following a common heading and exact excerpts at both
edges. Preserve the full body and existing candidate order.
