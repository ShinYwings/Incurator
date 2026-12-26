# Graph continuation and hybrid search, 2026-12-26

- Use gpt-6-astra to finish the remaining 189 L3 reports and L4 synthesis, refresh the vector index, then retest all 12 Korean questions and improve search speed without losing accuracy. Restore gpt-6.3-astra after testing.

### Plan 20 follow-up, L4 integrity and latency
- Failure Atlas F6. A response omitting citations is stored as if every upstream span were cited. An empty model response can also clear the previous layer. L4 needs the actual span list for each contributing report. Recheck the L3 wrapper that unlinks synthesis pages before the unchanged-input skip.
- Reading candidates creates a fresh SQLite connection per candidate and repeats graph eligibility work. Retain live verification on each request. An indexed L3 row must lose eligibility if required claim support disappears before the next materialization.
