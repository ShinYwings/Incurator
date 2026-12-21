# Defense of A's PDF hydration proposal
Date: 2026-12-21 | Agent Persona: Compiler reviewer

## 1. Vulnerabilities & Flaws

C identified a real race. The resolver can select a different PDF between a digest check and a call to `_section_dicts`. Rechecking the old PDF alone misses retargeting when both files exist. An LRU bound limits count only, and each process starts cold.

## 2. Suggested Alternatives

Use the existing resolver and reachability probe on every lookup. Key by the registered absolute source path, actual resolved PDF and streamed content digest. On a miss, dispatch directly to the parser for the exact PDF hashed. Verify its digest again before caching. Recheck the reference binding before returning an index. Omit unavailable or changed evidence through the existing hydration error path. Keep the map private. Cache neither text previews nor failures.

Test distinct vaults, a mid-parse reference switch with the original PDF intact, mutation preserving size and mtime, post-warm access denial, deletion and eviction. Report the retained synthetic index size alongside cold and warm parser counts. Preserve ordinary Markdown and compilation behavior.
