# Defense on transaction scope and stable span identity
Date: 2026-12-21 | Agent Persona: L1 and L2 ingestion reviewer

## 1. Vulnerabilities & Flaws

The reviewers correctly identified first-location drift and lock duration.
An unrestricted ignore clause masks malformed rows. A single writer held
for every validation can delay cancellation or trace persistence. A larger
synthetic run of 6,000 paragraphs with prefilled supports measured 3.9 s
for one validation transaction. Bulk registration took 0.37 s.

## 2. Suggested Alternatives

Use a conflict target of (source_id, content_hash), a source-local lookup
and a single ordered pass over the original spans. Preserve the first page,
heading, TOC and loss metadata. Test duplicates within the same batch and
later runs, including another source with identical text. Roll back the
whole registration on a non-identity error.

Keep the existing atomic stamp. Validate unpublished units in bounded
groups of 256, sharing a connection within each group. No parser or model
work enters those transactions. Test late failure, release all staged units,
retain successful prompt data, and prove a second writer can proceed before
graph extraction. The generation flip stays atomic. The lead owns mapping
verified candidates to surviving stable IDs.
