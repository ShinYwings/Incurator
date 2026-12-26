# Critique on Graph and indexing
Date: 2026-12-26 | Agent Persona: System synthesizer

## 1. Vulnerabilities & Flaws
A provider callback can retire a report, after which upsert revives it. A changed dependency can keep old prose. Stale vector rows pass cosine search.

## 2. Suggested Alternatives
Recheck prompt inputs and prior run, preserve identity on same-key rebuild. Publish L4 together with its dependencies. Keep the provider outside write locks. Avoid historic identity merges.
