# Native retrieval proposal
2026-12-27 · Performance and source-pair review

## 1. Core logic
Expose optional --knowledge-mode search, research or discovery on
wiki plugin context fetch. Reject unknown values. Keep omitted mode and
all other CLI/MCP/API calls as v0.86.0. Use the existing ContextService
route admission, source scope, budget, expansion handles and verification.
Record the requested profile separately from the actual route.

Search requests local verbatim FTS over source_span only. Keep literal
math, heading and native section matching. Bypass the derivation client,
GGUF startup, vectors, reranking, graph seeding and HyDE completely.
Do not claim an English translation or hide a forced deep fallback. If
local retrieval is unavailable fail visibly, never expand via another
route. A weak native hit can be retried by explicitly choosing Research.

Research preserves the previous translated hybrid lookup and global
synthesis capabilities. Discovery requests exploration where policy
permits and otherwise degrades visibly. In deeper graph paths, include
actual relevant source passages in the same pack instead of supplying
only L3/L4 paraphrases and opaque span IDs. Reserve room before the
initial item cap and retain policy filtering. Keep project material
out of the shared graph and pair it in the provider prompt.

## 2. Pros and cons
No background ingestion, schema, index refresh or extra generation call.
Native-language lexical search can miss an English paper. Assess Korean
coverage separately from speed and surface the limitation. Deep routes
can take longer and their sources still need validation. Preserve the
existing triggered provider gate for non-knowledge operations in deep
modes. Scope model-free Search to eligible lookup requests in the plugin.
