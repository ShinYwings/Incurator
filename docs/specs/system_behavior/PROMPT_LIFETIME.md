# Prompt ownership during execution and publication

An operation opens a local owner lazily on its first prompt. Each prompt
reservation commits together with the pending trace. Prompt rendering and
provider calls hold no database write transaction. Completion validates the
same owner, database and reservation. Successful and failed calls stay pinned
until the outer operation publishes or unwinds.

The ownership boundaries are the full L2 source compile, standalone L2 and
graph extraction, community report and synthesis publication, query
orchestration including failure traces, feedback classification through any
candidate insert, and search-term derivation. Nested helpers borrow the outer
owner. A direct call to the prompt runner owns its call through result delivery.
An idle operation that reuses stored artifacts creates no token. A publisher
must verify that each nonempty diagnostic ID still exists in the transaction
which writes the new reference, including a reference reused from staging.
A fresh ID must not collide with an existing run or a retention or deletion
marker. Reusing those IDs could make a new run inherit an old eviction.

When a launch belongs to a saved chat, receipt publication happens before
pin removal. A receipt or cleanup error leaves the reservation recoverable.
The operating system releases the owner's file lock at process death. Garbage
collection can recover a reservation only after taking that lock and checking
the token path and the stored file identities of both database and token.
A missing or replaced token or moved database
preserves the reservation and emits a warning. No timeout expires a live call.

With a positive unreferenced history limit, the session guard is acquired
before the SQLite writer transaction. Preview rolls back mirror reconciliation
and conservatively counts all pins as live. Apply reconciles sessions, reaps
provably abandoned operations, scans every scalar owner and every strict
query-trace list, then keeps the newest N **unowned** rows by creation time
and trace ID. A missing owner table or malformed trace list aborts the scan.
A retention mark is a record of eviction, never an owner. Eviction and the
mark commit together. An ordinary deletion record is a separate authority.

Context feedback submitted as a new insight bypasses model inference. The
candidate records the feedback event ID in `source_event_id` and leaves
`prompt_run_id` null. During schema 14 adoption, clear the mistaken diagnostic
link only for a derived insight with the same `FBK-` plus twelve lowercase
hexadecimal digits in both fields and no corresponding prompt run. This keeps
the feedback event, decision history, and timestamps intact. All other links
remain subject to the usual evidence checks, including during peer exchange.

When a standalone prompt initializes an absent database, it performs the
same source path canonicalization as the CLI and MCP initialization paths.

A failed first reservation has no pin or receipt to release. Cleanup closes
the token without reopening an incompatible database, preserving its original
migration error. Publication accepts decoded lists of diagnostic IDs for
query traces and optional strings for scalar links. A pre-encoded array or
numeric ID would produce invalid ownership after SQLite serialization.
