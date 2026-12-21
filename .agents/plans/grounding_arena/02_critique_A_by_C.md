# Critique on A's PDF hydration cache
Date: 2026-12-21 | Agent Persona: Provider grounding reviewer

## 1. Vulnerabilities & Flaws

The publish loop can amortize parsing across jobs in `run_queued_jobs`. A cache keyed on the registered file alone would mix different PDF targets behind unchanged Markdown references. More subtly, `_section_dicts` resolves the path itself. Fingerprinting one target and calling this helper to resolve it again can associate a second PDF's text with the first target's digest. An unchanged original PDF passes the second digest check even after its reference moves. A cached hit can also bypass the parser's cloud-only or permission checks. Either case compromises the provenance of the exact material sent to the model.

## 2. Suggested Alternatives

Resolve each reference using the existing resolver and check the active target's accessibility before hashing it. Parse the exact path hashed on a miss. Verify both the selected path and content fingerprint again before returning a result. Preserve normal reference fallback, explicitly denied access, absent files and content-hash drift behavior. Test a reference moving during the cold parse with its old target still present, access loss after warming the cache and isolation across vault roots. Keep cached span indexes private and unmodified by consumers. The eight-entry bound limits entry count only. Measure retained text for large PDFs and document the cold-start and eviction cost for larger scans. Avoid an extra persistent index or any change to the evidence lookup contract.
