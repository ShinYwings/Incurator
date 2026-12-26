# Independent proposals
Retrieval proposed per-call exact token deduplication, limiting KV resets
and testing the page cache on the vector connection. Grouped rank pooling
has observed near-tie drift. Preserve every candidate and one sequence.

Interface proposed sharing a connection within each read phase. A 96-read
synthetic workload took 33.67 ms with per-item schema setup and 1.80 ms
with three connections. The CLI already overlaps local workspace assembly
with Knowledge and has only one classification per fresh fetch.

Graph review identified F6, missing per-report span provenance, early
file removal and a raw report eligibility check. Use verified report
sets for global questions, single-request snapshots and the existing
atomic replacement only after checking the model's declared citations.
