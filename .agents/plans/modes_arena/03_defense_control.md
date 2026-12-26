# Control defense after backend and project critiques
2026-12-27 · Obsidian integration

## Agreed changes
Keep an effective enabled mode plus the existing boolean required by
prompt and document APIs. Pin both on Send before the initial storage
wait, including workspace lookup and the client. A refetch owns the mode
of the trace, even after the footer changes. Keep the popup's pending
promise tied to a mode so a superseded response cannot overwrite another
mode. Off still receives explicit document context and no automatic
fetch. Preserve explicit citations and active page navigation.

The sidebar client can have a version check in flight. A mode-bearing
call needs valid proof for its captured launcher before invocation.
Recheck after any wait, keep abort and never issue an unqualified heavy
call in response to a mismatch. Disclose reduced Search coverage and
keep Research directly selectable. Verify a launcher switch in flight,
manual changes between turns, PDF access, explicit workspace names and
source pairing. Do not couple profile selection to project filenames.
