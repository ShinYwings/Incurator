# PR 221 verification, 2026-12-26

The actual /code-review:code-review 221 invocation was attempted on the
open PR and repeated at 3e39b859. The CLI required login and produced no
review. Apply the standing alternate review authorization in RELAY.md.
Independent reviewers inspected the following areas before release CI.

1. Project contract. Review manifest parity, paired documentation, scope
   permissions, release order and source preservation. No new DB contract,
   model family or prompt. Explicit changes to the D2 fingerprints cover
   graph-only accessors and an internal post-rerank ordinal. No new holdout
   runs. The native binding and typing stub agree on all used positional
   arguments.
2. Bug scan. Reproduce and fix stale graph supports, partial imports,
   pre-limit exclusions, path ambiguity, code fences, CPU rollback and
   non-finite vectors. Keep unverified headings out of navigation. Reject
   malformed reserve references before computing scope. Preserve the
   original page boundary even when hydration drops a document.
3. History. Protect deferred synchronization on incomplete peers and
   eligibility on later complete import. Preserve independent siblings,
   authored edges and repeated rebuilds. Keep compatibility with stores
   without SQLite JSON functions.
4. Prior PR guidance. Recheck original note, exact source display, user
   prompt and heading resolution separately. Retain opportunity for every
   existing candidate. No eligibility by preview similarity or filename.
5. Comment and implementation consistency. Keep fallback status visible.
   Use original display text when snippets clip. Use single-sequence rank
   pooling and classifier output width with explicit failure semantics.
   A real native crash motivated the buffer audit. Its individual call
   site cannot be established solely from the crash stack.

After these changes 24 independent boundary fixtures, eight display ordering
checks and 13 reranker tests passed. A ctypes null in a later passage failed
the full rank call and a fresh request recovered. No unresolved high-confidence
findings in the changed paths. The final local backend suite passed 2,478,
six skipped and four expected failures. Ruff and mypy passed. Plugin tests
passed 1,744 with three skips. TypeScript, build, testbed CLI, MCP retrieval,
expansion and verification passed.

Private audit results remain outside Git. All twelve fresh Korean questions
retrieved the target equation in the serialized prompt and cited the expected
note on the translation fallback. All links and heading anchors resolved.
All current vectors verified. The graph provider rejected further prose work
on quota. The remaining reports, complete L4 publication, subsequent index
refresh and a translated-query comparison are operational follow-up.
