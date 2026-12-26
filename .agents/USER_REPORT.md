# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

PR #224 review → plans/21_knowledge_latency.md
Verified 94/100 `retrieval/model_startup.py:36–54`: `_identity()` treats a supported user-supplied GGUF as bundled when the custom repository retains the default filename. `model_setup.py:388–401` accepts `search.{embedding,reranker}_gguf_repo` and `download_gguf:260` writes it to exactly `models_cache_dir()/filename`. Synthetic default dimensions, model IDs and stamps + only `embedding_gguf_repo='my/custom'` or `reranker_gguf_repo='my/custom'` yielded the identical nonempty identity. A veto now starts those custom native constructors contrary to lines 25–26 and the bundled-only design. Compare configured repo (default if missing/empty) against each DEFAULT_*_GGUF_REPO; add both to unsupported-config coverage. `_can_overlap` likewise infers bundled from path alone; it only speculates SQL after admission.
PR #224 88/100 P2 retrieval/engine.py:173–180. A transient SQLITE_BUSY/LOCKED on the speculative connection aborts retrieval even when the DB is readable by the end of encoding. Reproduced in shared-memory SQLite with one VectorHit, writer holding UPDATE search_embeddings during the worker SELECT, commit from fake encoder when worker finishes. Overlap raises OperationalError('database table is locked: search_embeddings') from pending.result(), sequential path immediately returns src with score 1.0. Production WAL differs from this lock fixture, but a failed speculative open/read is terminal in all modes. Retry the exact synchronous vector_search once for transient SQLite busy/locked from pending.result only. Preserve original errors if still locked, no second embedding. Add delayed-release fixture or monkeypatch worker to fail once.
