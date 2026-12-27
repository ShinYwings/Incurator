"""P7: the DB-native hybrid search engine.

Ties the P4–P6 stages into one answer path:

    expand → lexical (FTS5 ×2) + vector (cosine KNN) → RRF fuse → rerank (answer
    path only) → hydrate from the authoritative DB row → persist a ``QTR-`` trace.

Every stage degrades explicitly: no embedder → FTS5-only (``lex``); no reranker →
RRF order (``no_rerank``). The reranker is duck-typed (``Reranker.score``) so the
engine is fully testable with a mock; the concrete GGUF reranker plugs into
``providers.build_reranker`` without touching the engine.
"""

from __future__ import annotations

import hashlib
import math
import platform
import sqlite3
import time
from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from pathlib import Path

from .. import constants, db
from ..curate_yml import CurationPolicy
from . import embedding as embedding_mod
from . import expansion as expansion_mod
from . import fusion, lexical, vector
from .providers import Embedder, LlamaCppEmbedder, Reranker

__all__ = ["EngineHit", "EngineResult", "HybridEngine"]

_CANDIDATE_CAP = 100
_OVERLAP_MIN_BYTES = 64 * 1024 * 1024
_RERANK_ALPHA = 0.7  # cross-encoder-led blend; RRF retained as a stabilizer


# Ranking multipliers for claim-support state. Only `verified` is unpenalised.
# Non-unit records (spans, entities, reports, synthesis) carry no
# `support_status` and therefore default to 1.0 — this gate only ever applied
# to knowledge units.
_SUPPORT_RANK_FACTORS = {
    "verified": 1.0,
    "unchecked": 0.85,
    "uncertain": 0.80,
    "failed": 0.70,
}


@dataclass
class EngineHit:
    doc_id: str
    record_type: str
    record_id: str
    title: str = ""
    score: float = 0.0
    snippet: str = ""
    full_content: str = ""
    full_path: str = ""
    family: str = ""
    chunk_id: str = ""
    rrf_score: float = 0.0
    rerank_score: float = 0.0
    source_span_ids: list[str] = field(default_factory=list)
    contributions: list[dict] = field(default_factory=list)
    support_status: str = ""
    # Internal post-rerank position, including holes left by a concurrent
    # refresh. Neither this field nor a reserve page goes into a trace.
    ranked_position: int = 0
    # The meaning and formula status must describe the same revision as
    # the body. An index refresh after hydration can reuse the record ID.
    truth_status: str = ""
    formula_status: str = ""


@dataclass
class EngineResult:
    hits: list[EngineHit] = field(default_factory=list)
    fallback_mode: str = ""
    trace_id: str = ""
    warnings: list[str] = field(default_factory=list)
    retrieval_trace: dict = field(default_factory=dict)


@dataclass(frozen=True)
class _VectorOutcome:
    doc_ids: list[str] = field(default_factory=list)
    chunk_by_doc: dict[str, str] = field(default_factory=dict)
    top_score: float | None = None
    warning: str = ""


def _section_pool(
    raw: list[fusion.FusedHit], base: list[fusion.FusedHit], sections: dict[str, str], cap: int,
) -> tuple[list[fusion.FusedHit], list[str]]:
    # Preserve every real contribution, including ranks outside the normal
    # cut. A document admitted only via its section did not win a probe.
    members = {h.doc_id: h for h in raw if h.doc_id in sections}
    missing = [doc for doc in sections if doc not in members]
    if missing:
        extra = fusion.rrf_fuse(
            {"vec_section": (fusion.DEFAULT_WEIGHTS["vec_exp"], missing)}, top_rank_bonus=0,
        )
        members.update((h.doc_id, h) for h in extra)
    # Only replace the lowest nonmembers. Preserve the support-adjusted
    # winner and the original stable ordering for equal scores.
    members.update((h.doc_id, h) for h in base if h.doc_id in sections)
    others = [h for h in base if h.doc_id not in sections][:cap - len(members)]
    pool = [*members.values(), *others]
    pool.sort(key=lambda h: (h.doc_id != base[0].doc_id, -h.score, h.rank))
    return pool, missing


def _minmax(values: list[float]) -> list[float]:
    if not values:
        return []
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    return [(v - lo) / span for v in values]


def _can_overlap(path: Path, encoder: Embedder, config: dict) -> bool:
    # The measured cold-read cost is specific to large local indexes.
    # Never speculate on remote providers, custom models or a corpus pass.
    if type(encoder) is not LlamaCppEmbedder:
        return False
    from ..model_setup import models_cache_dir

    # A different repository can install weights under the bundled name.
    # Resolve an absent or empty override exactly as model_setup does.
    repo = config.get("embedding_gguf_repo") or constants.DEFAULT_EMBED_GGUF_REPO
    return (
        encoder.model == constants.DEFAULT_EMBED_MODEL
        and repo == constants.DEFAULT_EMBED_GGUF_REPO
        and encoder.dim == constants.DEFAULT_EMBED_DIM
        and Path(encoder.model_path) == models_cache_dir() / constants.DEFAULT_EMBED_GGUF_FILE
        and not encoder._metal and not encoder._default_corpus
        and platform.system() == "Darwin" and platform.machine() == "arm64"
        and path.stat().st_size >= _OVERLAP_MIN_BYTES
    )


class HybridEngine:
    def __init__(
        self,
        db_path: Path,
        search_config: dict | None = None,
        *,
        embedder: Embedder | None = None,
        reranker: Reranker | None = None,
        expander=None,
        policy: CurationPolicy | None = None,
        allow_dense_sections: bool = True,
    ) -> None:
        self.db_path = db_path
        self.config = search_config or {}
        self.embedder = embedder
        self.reranker = reranker
        self.expander = expander
        self.policy = policy
        self.allow_dense_sections = allow_dense_sections

    @property
    def has_embedder(self) -> bool:
        return self.embedder is not None

    def _vectors_available(self) -> bool:
        """True only if an embedder is configured AND the corpus has vectors.

        Distinguishes "no embedder" from "embedder configured but corpus not yet
        embedded / Ollama unreachable" — both degrade to FTS5-only, but the trace
        warning differs.
        """
        if not self.embedder:
            return False
        return db.has_search_embeddings(self.db_path, self.embedder.provider, self.embedder.model)

    @property
    def has_reranker(self) -> bool:
        return self.reranker is not None

    # ------------------------------------------------------------------
    # candidate lists
    # ------------------------------------------------------------------

    def _vector_list(
        self, text: str, families: set[str] | None, diagnostics: list[str] | None = None,
        *, sources: dict[str, str] | None = None,
    ) -> _VectorOutcome:
        """Return vector candidates or an explicit provider-failure warning."""
        from . import model_startup

        # Consume the permission even on a serial first probe. A growing
        # database must not trigger a first warm-up during query expansion.
        read_ahead = model_startup.claim_read_ahead()
        if not self.embedder:
            return _VectorOutcome(warning="vector_failed: no embedder configured")
        scan = (
            vector._overlap_read(self.db_path, self.embedder.provider, self.embedder.model, read_ahead)
            if _can_overlap(self.db_path, self.embedder, self.config) else nullcontext()
        )
        with scan as pending:
            try:
                embed_query = getattr(self.embedder, "embed_query", None)
                raw = embed_query([text]) if callable(embed_query) else self.embedder.embed([text])
                vecs, _ = embedding_mod._validate_embedding_output(raw, expected=1)  # [1, D]
            except Exception as exc:
                return _VectorOutcome(
                    warning=f"vector_failed: {type(exc).__name__}: {exc}"
                )
        try:
            # Only a successful encode can require a fresh SQL read. An
            # empty projection is valid and must not trigger a second scan.
            rows = pending.result() if pending is not None else None
            if rows is None:
                with db.connect(self.db_path) as conn:
                    rows = vector._read_rows(conn, self.embedder.provider, self.embedder.model)
            # Both scans contribute nonfatal diagnostics to the same trace.
            # _VectorOutcome.warning is reserved for failures that drop hits.
            hits = vector._rank_rows(
                rows, vecs[0], families, _CANDIDATE_CAP, diagnostics=diagnostics, sources=sources,
            )
        except vector.VectorCompatibilityError as exc:
            return _VectorOutcome(warning=f"vector_failed: {exc}")
        top_score = hits[0].score if hits else None
        return _VectorOutcome(
            doc_ids=[h.doc_id for h in hits],
            chunk_by_doc={h.doc_id: h.chunk_id for h in hits},
            top_score=top_score,
        )

    # ------------------------------------------------------------------
    # rerank
    # ------------------------------------------------------------------

    def _best_chunk_text(self, doc_id: str, vec_chunk: str | None, conn: sqlite3.Connection) -> str:
        if vec_chunk:
            chunk = db.get_search_chunk(self.db_path, vec_chunk, conn=conn)
            if chunk:
                return chunk["text"]
        chunks = db.list_search_chunks_for_doc(self.db_path, doc_id, conn=conn)
        if chunks:
            return chunks[0]["text"]
        doc = db.get_search_document(self.db_path, doc_id, conn=conn)
        return (doc or {}).get("body", "") if doc else ""

    def _rerank(
        self,
        question: str,
        fused: list[fusion.FusedHit],
        chunk_by_doc: dict[str, str],
        limit: int,
    ) -> tuple[list[tuple[fusion.FusedHit, float]], str]:
        """Blend reranker scores with RRF; return [(fused_hit, final_score)]."""
        if not self.reranker:
            ordered = [(h, h.score) for h in fused][:limit]
            return ordered, "no_rerank"
        # Finish every passage read before handing control to the reranker.
        passages = []
        if fused:
            with db.connect(self.db_path) as conn:
                passages = [self._best_chunk_text(h.doc_id, chunk_by_doc.get(h.doc_id), conn) for h in fused]
        try:
            raw = self.reranker.score(question, passages)
            if len(raw) != len(passages):
                raise ValueError(
                    f"reranker returned {len(raw)} scores for {len(passages)} passages"
                )
            scores = [float(score) for score in raw]
            if not all(math.isfinite(score) for score in scores):
                raise ValueError("reranker returned non-finite scores")
        except Exception:
            ordered = [(h, h.score) for h in fused][:limit]
            return ordered, "no_rerank"
        rrf_norm = _minmax([h.score for h in fused])
        blended = []
        for hit, ce, rn in zip(fused, scores, rrf_norm):
            final = _RERANK_ALPHA * ce + (1 - _RERANK_ALPHA) * rn
            blended.append((hit, final, ce))
        blended.sort(key=lambda x: x[1], reverse=True)
        return [(h, s) for h, s, _ in blended][:limit], ""

    # ------------------------------------------------------------------
    # hydrate
    # ------------------------------------------------------------------

    def _demote_unsupported(self, fused: list) -> list:
        """Rank verified claims above unverified ones, without excluding either.

        `support_status` used to be an admission gate on the search index
        (`materializer.py`: ``AND ku.support_status = 'verified'``). On a real
        36-source vault that hid 1,701 of 2,799 live units — 61% — and only
        1,149 of those were even formula-related; the rest were simply never
        checked, because validating an `uncertain` claim needs a calibrated
        validator and none was configured. A missing config silently deleted
        most of the knowledge base from every route.

        Same fix as the v0.43.0 corroboration gate: the signal becomes ranking
        and labelling instead of admission. Verified keeps its score; anything
        else is multiplied down so it sorts below comparable verified evidence
        but remains reachable. The factors are deliberately gentle — a strongly
        matching unverified claim should still beat a weakly matching verified
        one, because the alternative is the user getting nothing.
        """
        if not fused:
            return fused
        # Connection setup checks the schema. Pay that cost once per phase,
        # without retaining any document for later presentation.
        rescored = []
        with db.connect(self.db_path) as conn:
            for hit in fused:
                doc = db.get_search_document(self.db_path, hit.doc_id, conn=conn)
                status = str(((doc or {}).get("provenance") or {}).get("support_status") or "")
                factor = _SUPPORT_RANK_FACTORS.get(status, 1.0)
                if factor != 1.0:
                    hit = replace(hit, score=hit.score * factor)
                rescored.append(hit)
        rescored.sort(key=lambda h: h.score, reverse=True)
        return rescored

    def _hydrate(self, doc_id: str, conn: sqlite3.Connection) -> dict | None:
        doc = db.get_search_document(self.db_path, doc_id, conn=conn)
        if not doc:
            return None
        body = doc.get("body", "") or ""
        prov = doc.get("provenance") or {}
        locator = doc.get("projection_path") or f"{doc['record_type']}/{doc['record_id']}"
        # A cited document does not automatically make the resulting
        # interpretation a source assertion. Preserve explicit labels.
        truth = ""
        formula = ""
        if doc["record_type"] == "knowledge_unit":
            truth = str(prov.get("truth_status") or "derived")
            formula = str(prov.get("formula_status") or "")
        elif doc["record_type"] == "graph_relation":
            if prov.get("relation_type") == "contradicts":
                truth = "contradiction"
            elif prov.get("assertion_source") != "source_states":
                truth = "derived"
        return {
            "record_type": doc["record_type"],
            "record_id": doc["record_id"],
            "title": doc.get("title", "") or doc["record_id"],
            "body": body,
            "snippet": body[:280],
            "full_path": locator,
            "source_span_ids": prov.get("source_span_ids", []),
            "support_status": str(prov.get("support_status") or ""),
            "truth_status": truth,
            "formula_status": formula,
        }

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    def search(
        self,
        question: str,
        *,
        families: set[str] | None = None,
        mode: str = "hybrid",
        limit: int = 8,
        min_score: float = 0.0,
        rerank: bool = True,
        want_hyde: bool = False,
        boosts: list[str] | None = None,
        route: str = "local",
        workspace_id: str = "default",
        persist: bool = True,
    ) -> EngineResult:
        started = time.monotonic()
        warnings: list[str] = []
        expanded = expansion_mod.expand(question, boosts=boosts)

        ranked_lists: dict[str, tuple[float, list[str]]] = {}
        chunk_by_doc: dict[str, str] = {}
        lex_hit_count = 0
        top_vector_score: float | None = None
        vector_failed = False
        do_rerank = rerank and mode == "hybrid"
        fuse_cap = int(self.config.get("fuse_cap", 40))
        budget = min(limit, fuse_cap) - 1
        section_chunks: dict[str, str] = {}

        if mode in ("hybrid", "lex"):
            lex_raw = lexical.lexical_search(self.db_path, question, families=families, limit=_CANDIDATE_CAP)
            lex_hit_count = len(lex_raw)
            ranked_lists["lex_raw"] = (fusion.DEFAULT_WEIGHTS["lex_raw"], [h.doc_id for h in lex_raw])

        vectors_available = self._vectors_available()
        if mode in ("hybrid", "vec") and vectors_available:
            from . import dense_sections

            # Only the original query can sponsor a section. Expansion and
            # hypothetical answers must not authorize new source lookups.
            terms = set()
            if (self.allow_dense_sections and budget >= 2 and min_score <= 0
                    and (not do_rerank or self.has_reranker) and (not families or "source_span" in families)):
                terms = dense_sections.concepts(question, expanded.parsed)
            sources: dict[str, str] = {}
            outcome = self._vector_list(
                expanded.vec_texts[0], families, warnings, sources=sources if terms else None,
            )
            if outcome.warning:
                vector_failed = True
                warnings.append(outcome.warning)
            else:
                top_vector_score = outcome.top_score
                ranked_lists["vec_raw"] = (
                    fusion.DEFAULT_WEIGHTS["vec_raw"], outcome.doc_ids
                )
                chunk_by_doc.update(outcome.chunk_by_doc)
                if sources:
                    # Always leave a slot for the winner, even if the raw
                    # leader belongs to a group. Reranking can change it.
                    for group in dense_sections.sections(self.db_path, sources, terms, self.policy):
                        if len(section_chunks.keys() | set(group)) <= budget:
                            section_chunks.update((doc, sources[doc]) for doc in group)
                    sources.clear()

        expansion_recovery_only = bool(self.config.get("expansion_recovery_only", True))
        vector_floor = float(self.config.get("expansion_vector_confidence_floor", 0.35))
        min_lex_hits = int(self.config.get("expansion_min_lex_hits", 5))
        lex_recovery = mode in ("hybrid", "lex") and lex_hit_count < min_lex_hits
        vector_recovery = (
            mode in ("hybrid", "vec")
            and vectors_available
            and top_vector_score is not None
            and top_vector_score < vector_floor
        )
        recovery_needed = lex_recovery or vector_recovery
        use_expander = self.expander is not None and (
            not expansion_recovery_only or recovery_needed
        )
        if self.config.get("query_expansion", True) and self.expander is None and want_hyde:
            warnings.append("query_expander_unavailable: using deterministic expansion only")

        if use_expander:
            expanded = expansion_mod.expand(
                question,
                boosts=boosts,
                expander=self.expander,
                want_hyde=want_hyde and (recovery_needed or not expansion_recovery_only),
            )

        if mode in ("hybrid", "lex") and expanded.lex_terms_expanded:
            exp_q = " ".join(expanded.lex_terms_expanded)
            lex_exp = lexical.lexical_search(self.db_path, exp_q, families=families, limit=_CANDIDATE_CAP)
            ranked_lists["lex_exp"] = (fusion.DEFAULT_WEIGHTS["lex_exp"], [h.doc_id for h in lex_exp])

        if mode in ("hybrid", "vec") and vectors_available and not vector_failed:
            for i, text in enumerate(expanded.vec_texts[1:], 1):
                outcome = self._vector_list(text, families, warnings)
                if outcome.warning:
                    vector_failed = True
                    warnings.append(outcome.warning)
                    break
                ranked_lists[f"vec_exp{i}"] = (
                    fusion.DEFAULT_WEIGHTS["vec_exp"], outcome.doc_ids
                )
                chunk_by_doc.update(outcome.chunk_by_doc)
            if expanded.hyde_text and not vector_failed:
                outcome = self._vector_list(expanded.hyde_text, families, warnings)
                if outcome.warning:
                    vector_failed = True
                    warnings.append(outcome.warning)
                else:
                    ranked_lists["vec_hyde"] = (
                        fusion.DEFAULT_WEIGHTS["vec_hyde"], outcome.doc_ids
                    )
                    chunk_by_doc.update(outcome.chunk_by_doc)

        fallback_mode = "" if (vectors_available and not vector_failed and mode != "lex") else "lex"
        if fallback_mode == "lex" and mode != "lex" and not vector_failed:
            if self.has_embedder:
                warnings.append("vector_unavailable: no embeddings indexed; run `wiki reindex --embed`")
            else:
                warnings.append("vector_unavailable: no embedder configured (FTS5-only)")

        # Keep the original capped and support-adjusted ranking intact for
        # fallback. The extended raw ranks only supply section contributions.
        if vector_failed:
            section_chunks.clear()
        raw = fusion.rrf_fuse(
            ranked_lists, candidate_cap=_CANDIDATE_CAP,
            fuse_cap=len(ranked_lists) * _CANDIDATE_CAP if section_chunks else fuse_cap,
        )
        base = self._demote_unsupported(raw[:fuse_cap] if section_chunks else raw)
        fused = base
        missing: list[str] = []
        if section_chunks:
            fused, missing = _section_pool(raw, base, section_chunks, fuse_cap)

        rerank_failed = False
        if do_rerank:
            ranked, rr_mode = self._rerank(question, fused, chunk_by_doc | section_chunks, len(fused))
            if rr_mode == "no_rerank":
                rerank_failed = True
                fused = base
                ranked = [(h, h.score) for h in base]
                fallback_mode = fallback_mode or "no_rerank"
                if self.has_reranker:
                    warnings.append("reranker_failed: returned RRF order")
                else:
                    warnings.append("no reranker configured: returned RRF order")
        else:
            ranked = [(h, h.score) for h in fused]
        # Publish section hints and diagnostics only for a successful pass.
        # Keep actual scores and deduplicate when the leader is a member.
        weights = fusion.DEFAULT_WEIGHTS
        if section_chunks and not rerank_failed:
            chunk_by_doc.update(section_chunks)
            if missing:
                weights = {**weights, "vec_section": weights["vec_exp"]}
                ranked_lists["vec_section"] = (weights["vec_section"], missing)
            by_id = {hit.doc_id: (hit, score) for hit, score in ranked}
            order = dict.fromkeys([ranked[0][0].doc_id, *section_chunks, *by_id])
            ranked = [by_id[doc] for doc in order]
        ranked = ranked[:limit]

        # Re-read after inference, including missing rows so that a concurrent
        # deletion cannot shift the reserve-page boundary.
        hydrated = []
        if ranked:
            with db.connect(self.db_path) as conn:
                hydrated = [(hit, score, self._hydrate(hit.doc_id, conn)) for hit, score in ranked]
        hits: list[EngineHit] = []
        for position, (fused_hit, final, data) in enumerate(hydrated, 1):
            # Claim support demotes, it no longer excludes. Until v0.47.0 an
            # unvalidated unit was absent from the index entirely, so a missing
            # validator silently hid 61% of a real vault's knowledge. Serving it
            # ranked below verified knowledge — and labelled, see
            # `context_service._item_payload` — keeps the quality signal while
            # letting the reader actually reach the claim.
            if not data:
                continue
            hits.append(
                EngineHit(
                    doc_id=fused_hit.doc_id,
                    record_type=data["record_type"],
                    record_id=data["record_id"],
                    title=data["title"],
                    score=final,
                    snippet=data["snippet"],
                    full_content=data["body"],
                    full_path=data["full_path"],
                    family=data["record_type"],
                    chunk_id=chunk_by_doc.get(fused_hit.doc_id, ""),
                    rrf_score=fused_hit.score,
                    rerank_score=final if do_rerank and not rerank_failed else 0.0,
                    source_span_ids=data["source_span_ids"],
                    contributions=fused_hit.contributions,
                    support_status=data["support_status"],
                    truth_status=data["truth_status"],
                    formula_status=data["formula_status"],
                    ranked_position=position,
                )
            )

        if min_score > 0:
            kept = [h for h in hits if h.score >= min_score]
            hits = kept or hits[:1]

        latency_ms = int((time.monotonic() - started) * 1000)
        retrieval_trace = {
            "mode": mode,
            "intent": expanded.intent,
            "is_cjk": expanded.is_cjk,
            "expansion": {
                "recovery_only": expansion_recovery_only,
                "recovery_needed": recovery_needed,
                "used": use_expander,
                "lex_hit_count": lex_hit_count,
                "min_lex_hits": min_lex_hits,
                "top_vector_score": top_vector_score,
                "vector_confidence_floor": vector_floor,
                "hyde_used": bool(expanded.hyde_text),
            },
            "lists": {name: {"weight": w, "count": len(docs)} for name, (w, docs) in ranked_lists.items()},
            "fused": [{"doc_id": h.doc_id, "rrf_score": h.score, "contributions": h.contributions} for h in fused[:limit]],
            "fallback_mode": fallback_mode,
            "weights": weights,
            "fuse_cap": fuse_cap,
            "latency_ms": latency_ms,
        }

        trace_id = ""
        if persist:
            trace_id = db.insert_query_trace(
                self.db_path,
                route=route,
                question_hash=hashlib.sha256(question.encode("utf-8")).hexdigest(),
                workspace_id=workspace_id,
                route_reason="hybrid_engine",
                evidence=[{"doc_id": h.doc_id, "record_id": h.record_id, "score": h.score} for h in hits],
                source_span_ids=sorted({s for h in hits for s in h.source_span_ids}),
                retrieval_trace=retrieval_trace,
                warnings=warnings,
                latency_ms=latency_ms,
            )

        return EngineResult(
            hits=hits,
            fallback_mode=fallback_mode,
            trace_id=trace_id,
            warnings=warnings,
            retrieval_trace=retrieval_trace,
        )
