# PDF source safety proposal for reading questions
Date: 2026-12-21 | Agent persona: Adversarial reviewer

## 1. Core Logic & Implementation

In a synthetic sidebar replay, an older crop from A saying “See p. 17”
caused a request for page 17 of excluded B when the latest question asked
about Korean grammar. The resulting text appeared under A. A persistent
popup for A's `[[#Method]]` similarly found B's heading after focus moved.
The trigger is source discovery after the question or selection has already
been captured. Knowledge disabled did not prevent either failure.

1. Freeze inclusion and PDF identity at Send. Only a current primary PDF
   reference may resolve its own references. Preserve previous content and
   exact duplicate pointers without rerunning the latest question against
   them. Only resolve a typed pointer for included, eligible PDF targets.
   A contradictory content hash rules out matching by weaker path or tab key.
2. Read from the captured PDF window and outline, then its own backend
   identity and exact page, then an identity-checked viewer if available.
   The viewer may be reused for another document during an await. Verify
   identity before and after fetching. Never borrow an arbitrary active
   viewer. Retain distant references for matching sources, including
   current explicit crops, and avoid stale native bibliography reuse.
3. Bind each popover to the selected document and workspace before focus
   changes. Refresh only the matching source. Keep the existing selection
   when a related document or heading cannot be found.
4. Local PDF tools must respect the same identity as prompt construction.
   Supply the allowed viewer document ID, or an explicit denial, to
   streaming requests. Check again after provider setup. Carry the binding
   through continuations. Keep the existing sidebar MCP policy and the
   popover's local-only policy. Neither CLI nor non-streaming generation
   needs new reader tools.

## 2. Pros & Cons

No persisted state or external service changes. The tests can use unique,
different page markers in two fake documents. Assert the originating
source appears, its neighbor never leaks and no request is made to the
excluded document. Switch tabs before Send work completes, before provider
launch and during a page read. Test historical captures, repeated pins,
unavailable backend, same viewer loading another document, two popovers
and explicit follow-ups on the same source.

When identity is missing, a same-name PDF cannot serve as a reliable
fallback. A locally held selection and its own window remain valid.
Document tools may become unavailable when the reader switches away.
This is preferable to presenting page 17 of B as evidence about A.
