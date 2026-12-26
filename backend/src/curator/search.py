"""Search backend — DB-native hybrid search.

Search runs entirely inside `state.sqlite`: FTS5 (BM25) lexical retrieval +
chunk-level vector cosine KNN, fused with RRF and optionally reranked. The
heavy lifting lives in `curator.retrieval` (engine/lexical/vector/fusion/
expansion/providers); this module keeps the stable public surface
(`SearchHit`/`SearchResults`/`query`/`update_index`) that callers depend on.

There is no external binary: lexical search always works (FTS5 is bundled in
Python's SQLite); vector and rerank degrade gracefully when their models are
unavailable. `search_source_pages` is a separate lexical helper over raw
tracked files for provenance lookups.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from itertools import islice
from typing import TYPE_CHECKING, Iterable

from . import config as cfg
from . import db

if TYPE_CHECKING:
    from .curate_yml import CurationPolicy
    from .retrieval.engine import EngineHit
    from .retrieval.lexical import LexicalQuery


def _uses_llama_cpp_search_model(search_config: dict, *, include_reranker: bool = True) -> bool:
    embed_provider = str((search_config or {}).get("embedding") or "").split("::", 1)[0].strip()
    rerank_provider = str((search_config or {}).get("reranker") or "").split("::", 1)[0].strip()
    return embed_provider == "llama-cpp" or (
        include_reranker and (search_config or {}).get("rerank", True) and rerank_provider == "llama-cpp"
    )


def _free_ollama_vram_before_llama_cpp(config: dict, search_config: dict, *, include_reranker: bool = True) -> None:
    """Best-effort VRAM guard before loading llama-cpp search GGUFs."""
    if not _uses_llama_cpp_search_model(search_config, include_reranker=include_reranker):
        return
    try:
        from . import model_setup

        model_setup.unload_configured_ollama_models(config)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------


@dataclass
class SearchHit:
    """One ranked search result."""

    full_path: str           # relpath inside `.curator/Collections/`, e.g. '02_Atoms/ATM-abc12345.md'
    title: str = ""
    score: float = 0.0
    snippet: str = ""
    full_content: str = ""   # populated when hydrate=True
    docid: str = ""          # legacy content-hash short id (#abc123)
    source_span_ids: list[str] = field(default_factory=list)
    # The engine knows both of these; dropping them here is what made real L4
    # content arrive with an empty `synthesis_node_id`, invisible to the pack's
    # own counters (knowledge-value audit, 2026-08-07).
    record_type: str = ""
    support_status: str = ""
    formula_status: str = ""
    anchor: str = ""
    passage: str = ""


@dataclass
class SearchResults:
    """Ranked list of hits returned from one query call."""

    hits: list[SearchHit] = field(default_factory=list)
    fallback_mode: str = ""  # set when hybrid degraded (e.g. "lex"/"no_rerank")
    warnings: list[str] = field(default_factory=list)
    trace_id: str = ""
    retrieval_trace: dict = field(default_factory=dict)

    def __len__(self) -> int:
        return len(self.hits)

    def __iter__(self) -> Iterable[SearchHit]:
        return iter(self.hits)


@dataclass
class SourcePageHit:
    """One lexical hit inside a tracked source file."""

    source_id: int
    relpath: str
    file_type: str
    page_number: int | None = None
    score: float = 0.0
    title: str = ""
    snippet: str = ""


@dataclass
class IndexUpdateResult:
    """Outcome of a DB-native search index refresh."""

    updated: bool = False
    embedded: bool = False
    embed_requested: bool = False
    degraded: bool = False
    warning: str = ""


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class SearchBackendError(Exception):
    """The DB-native search engine failed (e.g. malformed FTS5 query, DB error)."""


# ---------------------------------------------------------------------------
# Engine capability probes
# ---------------------------------------------------------------------------


def is_available() -> bool:
    """True — the DB-native search engine (FTS5, bundled in SQLite) is always available.

    Kept for caller/status compatibility after the DB-native search migration.
    Vector/rerank availability is a separate, gracefully-degrading concern.
    """
    return True


def get_version() -> str | None:
    """Return the DB-native search engine version string."""
    from . import __version__

    return f"native-{__version__}"


# ---------------------------------------------------------------------------
# Index management
# ---------------------------------------------------------------------------


def update_index(paths: cfg.WikiPaths, *, embed: bool = False) -> IndexUpdateResult:
    """Rebuild the DB-native search index.

    Materializes `search_documents`/FTS/`search_chunks` from the authoritative
    `state.sqlite` rows and, when `embed=True`, generates chunk embeddings via the
    configured embedder. Embedding degrades gracefully (FTS5-only) when no
    embedder is configured or the model is unreachable.
    """
    from .retrieval import embedding, materializer, providers

    config = cfg.load_config(paths)
    search_config = config.get("search", {})
    result = materializer.materialize_search_documents(paths.state_db, search_config)
    outcome = IndexUpdateResult(updated=True, embed_requested=embed)
    if embed:
        ollama_host = (config.get("llm", {}).get("ollama", {}) or {}).get("host")
        identity = providers.embedding_identity(search_config)
        if identity is not None:
            provider, model = identity
            total, ready = embedding.current_embedding_coverage(
                paths.state_db, provider, model
            )
            if total == ready and providers.embedding_identity_available(
                search_config,
                ollama_host=ollama_host,
            ):
                outcome.embedded = ready > 0
                return outcome
        _free_ollama_vram_before_llama_cpp(config, search_config, include_reranker=False)
        embedder = providers.build_embedder(search_config, ollama_host=ollama_host, for_corpus=True)
        emb = embedding.embed_corpus(paths.state_db, embedder)
        outcome.embedded = (emb.embedded + emb.skipped) > 0
        if emb.degraded or emb.warning:
            outcome.degraded = True
            outcome.warning = emb.warning or "vector embeddings unavailable (FTS5-only)"
    else:
        outcome.warning = f"indexed {result.documents} documents, {result.chunks} chunks"
    return outcome


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------


def query(
    paths: cfg.WikiPaths,
    question: str,
    *,
    mode: str = "hybrid",
    limit: int = 8,
    min_score: float = 0.0,
    collections: list[str] | None = None,
    hydrate: bool = True,
    rerank: bool = True,
    families: set[str] | None = None,
    workspace_id: str = "default",
    persist: bool = True,
    persist_empty: bool = True,
    literal_question: str | None = None,
    policy: CurationPolicy | None = None,
    _equation_reserve: list[SearchHit] | None = None,
) -> SearchResults:
    """Run a DB-native hybrid search and return ranked, hydrated hits (v0.3.2).

    Searches `state.sqlite` directly (FTS5 + chunked vector + RRF + optional
    rerank). The `SearchHit`/`SearchResults`
    field shapes are preserved so callers (`query.py`, `evidence.py`, MCP, plugin)
    are unchanged.

    Args:
        paths:        Wiki project paths.
        question:     User query string.
        mode:         'hybrid' (lexical+vector+rerank), 'lex' (FTS5 only),
                      'vec' (vector only).
        limit:        Max number of hits returned.
        min_score:    Advisory filter on the blended score. Native scores are not
                      on a fixed 0–1 scale; defaults to 0 (no hard filter) so RRF-only
                      results are not discarded. The engine never returns empty on
                      a borderline single hit.
        collections:  Legacy collection names — ignored (single corpus now).
        hydrate:      Populate `full_content` from the authoritative DB row.
        rerank:       Apply rerank in hybrid mode when a reranker is configured.
        families:     Optional record-type filter (route-scoped retrieval).
        workspace_id: KRS/workspace id recorded on the persisted query trace.
        persist:      Persist a durable `QTR-` query trace.
        persist_empty: Disable on an intermediate query that will retry an empty result.
        literal_question: Original notation and links before translation.
        policy:       Restrict return values and diagnostics to this workspace.
    """
    from .retrieval import lexical, providers
    from .retrieval.engine import HybridEngine

    config = cfg.load_config(paths)
    search_config = config.get("search", {})
    # Lexical lookups must leave other local workloads alone. Only an
    # actual hybrid rank pass needs the second GGUF and its VRAM reservation.
    want_hyde = mode == "hybrid" and rerank
    if mode in ("hybrid", "vec"):
        _free_ollama_vram_before_llama_cpp(config, search_config, include_reranker=want_hyde)
    ollama_host = (config.get("llm", {}).get("ollama", {}) or {}).get("host")
    embedder = (
        providers.build_embedder(search_config, ollama_host=ollama_host)
        if mode in ("hybrid", "vec") else None
    )
    reranker = providers.build_reranker(search_config) if want_hyde else None

    # Tier-2 LLM query expansion (lex/vec/hyde) only on the answer path, where one
    # extra LLM call is acceptable alongside synthesis. Fail-safe → Tier-1 only.
    expander = None
    if want_hyde:
        from .retrieval.query_expander import build_query_expander
        expander = build_query_expander(config, want_hyde=True)

    engine = HybridEngine(
        paths.state_db, search_config, embedder=embedder, reranker=reranker,
        expander=expander,
    )
    # Direct references are independent of translated query expansion. The
    # semantic ranker still runs once, even when a symbol has an exact match.
    from .retrieval.literal import source_matches

    started = time.monotonic()
    raw = literal_question if literal_question is not None else question
    warnings: list[str] = []
    direct = []
    if mode in ("lex", "hybrid") and limit > 0 and (not families or "source_span" in families):
        direct = source_matches(paths.state_db, raw, question, policy, warnings)[:limit]
    # An indexed report can become stale while ranking. Only the final,
    # checked result can be persisted. ContextService owns its own root.
    scoped = bool(policy and (policy.source_include or policy.source_exclude))
    composite = bool(direct or warnings or scoped or not persist_empty)
    # The existing reranker scores the whole fused list. A non-persisting
    # local evidence request can inspect a second page without scoring twice.
    extra = min(limit, 8) if _equation_reserve is not None and not persist and not direct else 0
    result = engine.search(
        question,
        families=families,
        mode=mode,
        limit=limit + extra,
        min_score=min_score,
        rerank=rerank,
        want_hyde=want_hyde,
        workspace_id=workspace_id,
        persist=False,
    )
    warnings.extend(result.warnings)
    native = result.hits
    tail = []
    if extra:
        # Partition *before* filtering. Denied or retired primary hits
        # must never admit a lower-ranked ordinary candidate in their place.
        boundary = sum((h.ranked_position or i) <= limit for i, h in enumerate(native, 1))
        if not result.fallback_mode:
            # A damaged provenance payload must not enter the scope lookup.
            tail = [
                h for h in native[boundary:] if h.record_type == "knowledge_unit"
                and isinstance(h.source_span_ids, list) and 0 < len(h.source_span_ids) <= 16
                and all(isinstance(sid, str) and sid for sid in h.source_span_ids)
            ]
        native = native[:boundary]
        if "fused" in result.retrieval_trace:
            result.retrieval_trace["fused"] = result.retrieval_trace["fused"][:limit]
    # A parent can reuse this trace even on a non-persisting read. Remove
    # excluded document identities and keep only their count for budgeting.
    # Never discard individual backing spans from mixed-source claims.
    if scoped and policy is not None:
        from .retrieval.evidence import _scope_filter_spans

        permitted = set(_scope_filter_spans(
            paths.state_db, list({sid for h in native + tail for sid in h.source_span_ids}), policy,
        ))
        primary_count = len(native)
        native = [h for h in native if h.source_span_ids and permitted.issuperset(h.source_span_ids)]
        tail = [h for h in tail if h.source_span_ids and permitted.issuperset(h.source_span_ids)]
        result.retrieval_trace.pop("fused", None)
        if len(native) < primary_count:
            result.retrieval_trace["policy_excluded"] = primary_count - len(native)

    current = _current_graph_hits(paths, native)
    if len(current) != len(native):
        warnings.append("stale graph evidence omitted during index refresh")
        native = current
    if "fused" in result.retrieval_trace:
        # Pre-rerank diagnostics can name documents that never made the final
        # cut. Do not expose an unchecked graph identity through this path.
        checked = {hit.doc_id for hit in native}
        result.retrieval_trace["fused"] = [
            row for row in result.retrieval_trace["fused"]
            if row["doc_id"] in checked
            or not row["doc_id"].startswith(("DOC-community_report-", "DOC-synthesis_node-"))
        ]

    # Two distinct spans can share a CTX page. Only an identical typed
    # record is a duplicate. Keep all remaining native alternatives in order.
    promoted = {m.span_id for m in direct}
    native = [h for h in native if not (h.record_type == "source_span" and h.record_id in promoted)]
    if direct:
        native = native[:limit - len(direct)]
    parsed = lexical.parse_query(question)
    hits = [
        SearchHit(
            full_path=m.path, title=m.title, score=1.0,
            snippet=_matched_passage(m.body, parsed, 280, m.focus),
            full_content=m.body if hydrate else "", docid=m.span_id,
            source_span_ids=[m.span_id], record_type="source_span",
            anchor="formula" if m.focus else "note",
            passage=_matched_passage(m.body, parsed, 1200, m.focus) if hydrate else "",
        ) for m in direct
    ]
    labels = _formula_labels(paths, native + tail)
    for index, h in enumerate(native + tail):
        target = hits if index < len(native) else _equation_reserve
        assert target is not None
        target.append(SearchHit(
            full_path=h.full_path, title=h.title, score=h.score,
            snippet=_matched_passage(h.full_content or h.snippet, parsed, 280),
            full_content=h.full_content if hydrate else "", docid=h.record_id,
            source_span_ids=h.source_span_ids, record_type=h.record_type,
            support_status=h.support_status, formula_status=labels.get(h.doc_id, ""),
        ))
    trace = result.retrieval_trace
    if composite:
        trace["literal"] = {"formula": sum(bool(m.focus) for m in direct),
                            "note": sum(not m.focus for m in direct)}
        trace["latency_ms"] = int((time.monotonic() - started) * 1000)
    if persist and (hits or persist_empty):
        ids = [m.doc_id for m in direct] + [h.doc_id for h in native]
        spans = list(dict.fromkeys(s for h in hits for s in h.source_span_ids))
        result.trace_id = db.insert_query_trace(
            paths.state_db, route="local",
            route_reason="scoped_hybrid_search" if composite else "hybrid_engine",
            workspace_id=workspace_id, question_hash=hashlib.sha256(question.encode()).hexdigest(),
            evidence=[{"doc_id": key, "record_id": h.docid, "score": h.score}
                      for key, h in zip(ids, hits)],
            source_span_ids=spans if composite else sorted(spans),
            retrieval_trace=trace, warnings=warnings, latency_ms=trace.get("latency_ms"),
        )
    return SearchResults(
        hits=hits, fallback_mode=result.fallback_mode, warnings=warnings,
        trace_id=result.trace_id, retrieval_trace=result.retrieval_trace,
    )


def _current_graph_hits(paths: cfg.WikiPaths, hits: list[EngineHit]) -> list[EngineHit]:
    """Reject obsolete report and synthesis rows even before FTS is rebuilt."""
    from .db._entities import _graph_supports, _report_supported
    from .pipeline.synthesis import current_synthesis_nodes
    from .retrieval.materializer import report_document, synthesis_document

    graph = [h for h in hits if h.record_type in ("community_report", "synthesis_node")]
    if not graph:
        return hits
    # Reuse the writer's projection for identical dependency serialization.
    # Check the actual ranked body and references too, since a new document
    # with the same id could have replaced the indexed row during ranking.
    path = paths.state_db
    accepted = set()
    with db.connect(path) as conn:
        conn.execute("BEGIN")
        # A peer can invalidate a claim without changing the report or its
        # projection. Recheck the ranked reports' distinct relations together
        # in this post-ranking snapshot, including links on older reports.
        reports = {}
        for report_id in {h.record_id for h in graph if h.record_type == "community_report"}:
            report = db.get_community_report(path, report_id, conn=conn)
            if not report or report["retired_at"] is not None:
                continue
            # Malformed peer IDs cannot enter the shared lookup or support sets.
            if not all(isinstance(key, str) and key for key in report["relation_ids"] + report["source_span_ids"]):
                continue
            reports[report_id] = report
        relation_ids = sorted({rid for r in reports.values() for rid in r["relation_ids"]})
        supports, _ = _graph_supports(conn, relation_ids, serving=True)
        nodes = (
            {n["id"]: n for n in current_synthesis_nodes(path, conn=conn)}
            if any(h.record_type == "synthesis_node" for h in graph) else {}
        )
        for hit in graph:
            if hit.record_type == "community_report":
                row = reports.get(hit.record_id)
                if not row:
                    continue
                # Only standalone legacy reports predate the proof contract.
                if (row["support_hash"] or row["relation_ids"]) and not _report_supported(
                    row["relation_ids"], row["source_span_ids"], supports,
                ):
                    continue
                doc = report_document(row, {})
            else:
                row = nodes.get(hit.record_id)
                if not row:
                    continue
                doc = synthesis_document(row, {})
            if (doc["doc_id"] == hit.doc_id and doc["body"] == hit.full_content
                    and (doc["title"] or hit.record_id) == hit.title
                    and row["source_span_ids"] == hit.source_span_ids
                    and conn.execute(
                        "SELECT 1 FROM search_documents WHERE doc_id=? AND dependency_hash=?",
                        (hit.doc_id, doc["dependency_hash"]),
                    ).fetchone()):
                accepted.add(hit.doc_id)
    return [h for h in hits if h.record_type not in ("community_report", "synthesis_node")
            or h.doc_id in accepted]


def _formula_labels(paths: cfg.WikiPaths, hits: list[EngineHit]) -> dict[str, str]:
    """Attach only metadata belonging to the ranked revision of each unit."""
    units = {h.doc_id: h for h in hits if h.record_type == "knowledge_unit"}
    if not units:
        return {}
    # The index may be refreshed between ranking and projection. Reject a
    # replacement row even when it shares an atom's path or record id.
    labels: dict[str, str] = {}
    with db.connect(paths.state_db) as conn:
        marks = ",".join("?" for _ in units)
        for row in conn.execute(
            f"SELECT doc_id, record_id, body, provenance_json FROM search_documents "
            f"WHERE record_type='knowledge_unit' AND doc_id IN ({marks})", tuple(units)
        ):
            hit = units[row["doc_id"]]
            try:
                prov = json.loads(row["provenance_json"])
            except (ValueError, TypeError):
                continue
            if (isinstance(prov, dict) and row["record_id"] == hit.record_id
                    and row["body"] == hit.full_content
                    and prov.get("source_span_ids", []) == hit.source_span_ids
                    and (prov.get("support_status") or "") == hit.support_status):
                labels[hit.doc_id] = str(prov.get("formula_status") or "")
    return labels


def _matched_passage(
    body: str, parsed: LexicalQuery, width: int, focus: tuple[int, int] | None = None,
) -> str:
    """Project an already ranked hit without changing the authoritative text."""
    if len(body) <= width:
        return body

    # Anchor the slice on the matched delimiters, not whichever question
    # word happened to survive English derivation. Never imply a clipped
    # display is a complete equation.
    if focus is not None:
        return _passage_window(body, width, *focus)

    # Lowercase once for fast literal scans. If Unicode casing expands the
    # source (e.g. İ), match on the original so offsets remain valid.
    text = body.lower()
    flags = 0
    if len(text) != len(body):
        text, flags = body, re.IGNORECASE

    # Favor exact phrases while allowing different spacing in the source.
    phrases = parsed.phrases[:4]
    if not phrases and not parsed.excludes and len(parsed.terms) > 1:
        phrases = (parsed.raw,)
    for phrase in phrases:
        if len(phrase) > 280:
            continue
        words = (phrase if flags else phrase.lower()).split()
        pattern = r"\s+".join(map(re.escape, words))
        match = re.search(pattern, text, flags)
        if match and len(match[0]) <= width:
            break
    else:
        # Sample both ends so a pasted selection cannot crowd out a trailing
        # subject. Prefer a distinctive term over a repeated heading. Cap
        # term scans and occurrence counts independently of document size.
        terms = parsed.terms
        if not terms and parsed.phrases:
            # A quote may be longer than the preview. Recover its words at
            # the edges without splitting the entire pasted quotation.
            phrase = parsed.phrases[0]
            terms = tuple(phrase.split(None, 8)[:8] + phrase.rsplit(None, 8)[-8:])
        if len(terms) > 16:
            terms = terms[:8] + terms[-8:]
        candidates = []
        for term in dict.fromkeys(terms):
            if len(term) > 280:
                continue
            hits = re.finditer(re.escape(term if flags else term.lower()), text, flags)
            first = next(hits, None)
            if first:
                repeats = sum(1 for _ in islice(hits, 7))
                candidates.append((repeats, -len(term), first))
        if not candidates:
            return _passage_window(body, width, 0, 0)
        match = min(candidates, key=lambda candidate: candidate[:2])[2]

    # Leave more space for the explanation following a heading, shifting
    # unused room at either edge back onto the source. Return a verbatim slice.
    return _passage_window(body, width, *match.span())


def _passage_window(body: str, width: int, left: int, right: int) -> str:
    # Preserve an expression containing the match as a unit. If a *different*
    # expression straddles an edge, omit that fragment instead of leaving a
    # dangling delimiter that changes how the rest of the prompt is read.
    from .retrieval.notation import _REGIONS

    math = [m.span() for m in _REGIONS.finditer(body) if m["math"]] if "$" in body else []
    for a, b in math:
        if a <= left < b or a < right <= b:
            left, right = min(a, left), max(b, right)
    if right - left > width and math:
        return "[Expression exceeds this excerpt. Open the cited source.]"[:width]
    start = max(0, min(left - (width - (right - left)) // 3, len(body) - width))
    end = start + width
    for a, b in math:
        if a < start < b:
            start = b
        if a < end < b:
            end = a
    return body[start:end]


def _snippet(text: str, query: str, *, width: int = 320) -> str:
    lowered = text.lower()
    idx = lowered.find(query.lower())
    if idx < 0:
        for token in _query_tokens(query):
            idx = lowered.find(token)
            if idx >= 0:
                break
    if idx < 0:
        idx = 0
    start = max(0, idx - width // 3)
    end = min(len(text), start + width)
    snippet = text[start:end].strip()
    if start > 0:
        snippet = "..." + snippet
    if end < len(text):
        snippet += "..."
    return snippet


def _query_tokens(query: str) -> list[str]:
    return [tok for tok in re.findall(r"[\w가-힣]+", query.lower()) if len(tok) > 1]


def lexical_score(text: str, query: str) -> float:
    if not text:
        return 0.0
    lowered = text.lower()
    exact = lowered.count(query.lower()) if query.strip() else 0
    token_hits = sum(lowered.count(tok) for tok in _query_tokens(query))
    return float(exact * 5 + token_hits)


def search_source_pages(
    paths: cfg.WikiPaths,
    query: str,
    *,
    limit: int = 8,
    source_id: int | None = None,
) -> list[SourcePageHit]:
    """Lexically search tracked raw sources, preserving PDF page numbers.

    This is intentionally simple and local. Curator DAG search still goes
    through the DB-native index; this helper is for provenance lookups against
    original files.
    """
    from . import db, parsers

    if not query.strip() or not paths.state_db.exists():
        return []

    sql = "SELECT id, relpath, file_type FROM sources"
    params: tuple = ()
    if source_id is not None:
        sql += " WHERE id = ?"
        params = (source_id,)
    sql += " ORDER BY id ASC"

    with db.connect(paths.state_db) as conn:
        rows = conn.execute(sql, params).fetchall()

    hits: list[SourcePageHit] = []
    for row in rows:
        sid = int(row["id"])
        relpath = str(row["relpath"])
        file_path = paths.root / relpath
        if not file_path.exists() or not parsers.is_supported(file_path):
            continue
        try:
            parsed = parsers.parse(file_path)
        except Exception:
            continue

        if parsed.file_type == "pdf":
            pages = parsed.metadata.get("pdf_pages") or []
            for idx, page_meta in enumerate(pages):
                page_number = int(page_meta.get("page") or idx + 1)
                text = str(page_meta.get("text") or "")
                score = lexical_score(text, query)
                if score <= 0:
                    continue
                hits.append(
                    SourcePageHit(
                        source_id=sid,
                        relpath=relpath,
                        file_type=parsed.file_type,
                        page_number=page_number,
                        score=score,
                        title=parsed.title,
                        snippet=_snippet(text, query),
                    )
                )
        else:
            score = lexical_score(parsed.text, query)
            if score <= 0:
                continue
            hits.append(
                SourcePageHit(
                    source_id=sid,
                    relpath=relpath,
                    file_type=parsed.file_type,
                    score=score,
                    title=parsed.title,
                    snippet=_snippet(parsed.text, query),
                )
            )

    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[:limit]
