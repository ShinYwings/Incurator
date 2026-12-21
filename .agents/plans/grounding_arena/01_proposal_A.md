# Performance proposal for repeated PDF hydration
Date: 2026-12-21 | Agent Persona: Compiler reviewer

## 1. Core Logic & Implementation

After each L2 publish, `_finalize_published_source` rematerializes the search corpus. The materializer hydrates every span whose preview reached 200 characters. In memory, 26 sweeps through the real `_reparse_hash_index` over seven synthetic PDF inputs called the stub parser 182 times. An equal-length edit removed the old span from the index. Preserve that property.

Cache only successful PDF hydration indexes in a process-local LRU of eight entries. Resolve the registered path and reference target each time. Check reachability and stream SHA-256 over the current target bytes before reuse. Key by absolute source, resolved target and digest. On a miss, parse that target once, check its fingerprint again and discard an unstable result. Keep Markdown uncached. Retain only derived span text keyed by content hash. Leave the materializer, normal compile, previews and DB schema intact.

## 2. Pros & Cons

Seven unchanged PDFs should require seven parses over 26 sequential sweeps in one worker. Reading bytes still costs I/O. Fresh processes start cold and a larger working set can evict entries. Red tests should prove reuse, eviction, equal-size edits with preserved mtime, a retargeted reference, deletion, access loss and mutation during parsing. No cached answer may survive a failed read. Avoid storing raw PDF bytes, embedded images or failed parses.
