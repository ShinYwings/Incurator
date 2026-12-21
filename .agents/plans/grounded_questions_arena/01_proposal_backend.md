# Backend proposal for keeping a ranked passage in the answer

2026-12-21 | Retrieval and evidence specialist

## 1. Core Logic & Implementation

I passed a synthetic DB row of 2,829 characters through the real hydration,
evidence conversion, pack formatting and synthesis block. I stubbed only the
row lookup and ranked search response. The text was 400 copies of `filler `
followed by `Gaussian Splatting UNIQUE_274`. With a query for Gaussian Splatting,
the 280-character search snippet and 1,200-character evidence detail both lost
`UNIQUE_274`. The synthesis block also lacked the answer.

The cuts are independent. `HybridEngine._hydrate` takes the opening of the DB
body. `retrieval.evidence._search_hits` discards the snippet and takes the
opening of the hydrated body again. Use one deterministic helper for both
cuts. Keep the complete DB body in `EngineHit.full_content` and preserve the
current fallback to the snippet if a provider supplies no body.

1. Leave short text exact, including leading spaces, line breaks and trailing
   whitespace. For long bodies, look for a bounded literal phrase, then
   a small bounded set of positive query terms. Reuse the lexical parser's
   stop words and identifier handling, skip exclusions, and prefer phrases
   over their components. Search on the original text with escaped,
   case-insensitive patterns. Preserve source offsets even when a preceding
   Unicode character expands under lowercasing. Try words when a phrase
   crosses differently spaced lines. Retain Hangul literals on lexical hits.
2. Shift the slice so the match and nearby answer fit. Clamp at either edge,
   count omission cues inside the original limits, and keep the literal source
   between them. Preserve the historical prefix when nothing anchors the hit.
   Bound input terms and scans, including for a pasted page as the question.
3. Do this only after ranking. Leave candidate generation, filtering, KRS,
   translation, reranking, chunk selection, row identity, provenance, support
   labels, locator handling and validation untouched. `_item_payload` hashes
   the served text, so a changed excerpt legitimately changes its record hash.
   Verify record and source IDs stay stable. Never transplant a hash from the
   old prefix or infer exact span offsets from a document-level hit.

## 2. Pros & Cons

This fixes CLI, MCP, plugin and synthesis consumers of DB-native search with
no new index, call, setting or schema change. A separate raw-source search
helper currently lowercases the whole source, strips whitespace and adds up
to six characters outside its width. Reusing that behavior unchanged would
violate all three constraints. Keep raw-source semantics independent.

A literal excerpt cannot recover a semantic-only paraphrase or guarantee the
most meaningful occurrence of a repeated term. English-only entity seeding
and route policy remain intact. Cover an answer at the tail and the middle,
quoted English, Korean, Unicode offset expansion, irregular whitespace,
fallback, exact short bodies, fixed widths, and the real evidence-to-synthesis
chain. Add no production data or external services to the tests.
