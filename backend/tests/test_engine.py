"""v0.3.2 Phase 7: hybrid engine answer path, rerank blend, trace persistence.

Embedder and reranker are mocks — no live model. Verifies fusion wiring,
rerank reordering, graceful degradation, and durable QTR- trace rows.
"""

from __future__ import annotations

import math
import sqlite3
import tempfile
import threading
from pathlib import Path

import pytest

from curator import constants, db
from curator.retrieval import embedding, providers
from curator.retrieval.engine import HybridEngine


@pytest.fixture()
def db_path():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.sqlite"
        db.init_db(path)
        yield path


class _FakeEmbedder:
    provider = "ollama"
    model = "bge-m3"
    dim = 3

    @property
    def fingerprint(self):
        return "ollama::bge-m3::3"

    def embed(self, texts):
        # crude bag-of-keyword vector so "residual" queries lean toward the
        # residual doc; deterministic, no network.
        out = []
        for t in texts:
            low = t.lower()
            out.append([
                float("residual" in low or "잔차" in low),
                float("attention" in low),
                float(len(low) % 3),
            ])
        return out


def _seed(db_path):
    for rid, title, body, vec in [
        ("ATM-1", "Residual learning", "Residual connections ease optimization in deep nets.", None),
        ("ATM-2", "Attention", "Attention weights tokens by relevance across the sequence.", None),
    ]:
        db.upsert_search_document(
            db_path, record_type="knowledge_unit", record_id=rid, title=title,
            body=body, content_hash=rid, dependency_hash=rid,
            provenance={"source_span_ids": [f"SPAN-{rid}"]},
        )
    embedding.materialize_chunks(db_path)
    embedding.embed_corpus(db_path, _FakeEmbedder())


@pytest.mark.parametrize("change", [
    "none", "commit", "replaced", "failure", "custom", "small", "no thread",
    "custom repo", "early lock", "persistent lock", "lock and failure", "empty",
])
def test_query_embedding_overlaps_only_fresh_bundled_vectors(db_path, monkeypatch, change):
    # Keep the native model out of the fixture. Detect overlap by ordering
    # events, not by assuming how long either the CPU or SQLite will take.
    _seed(db_path)
    encoder = object.__new__(providers.LlamaCppEmbedder)
    encoder.provider = "llama-cpp"
    encoder.model = constants.DEFAULT_EMBED_MODEL
    monkeypatch.setattr("curator.model_setup.models_cache_dir", lambda: db_path.parent)
    model_dir = db_path.parent / "other" if change == "custom" else db_path.parent
    encoder.model_path = str(model_dir / constants.DEFAULT_EMBED_GGUF_FILE)
    encoder.dim = constants.DEFAULT_EMBED_DIM
    encoder._metal = encoder._default_corpus = False
    with db.connect(db_path) as conn:
        conn.execute("UPDATE search_embeddings SET provider=?, model=?", (encoder.provider, encoder.model))
    monkeypatch.setattr("platform.system", lambda: "Darwin")
    monkeypatch.setattr("platform.machine", lambda: "arm64")
    if change != "small":
        monkeypatch.setattr("curator.retrieval.engine._OVERLAP_MIN_BYTES", 0)
    if change == "no thread":
        def unavailable(*args):
            raise RuntimeError("can't start new thread")
        monkeypatch.setattr(threading.Thread, "start", unavailable)

    caller = threading.get_ident()
    fetched = threading.Event()
    readers = []
    encodes = []

    class ObservedCursor(sqlite3.Cursor):
        def fetchall(self):
            rows = super().fetchall()
            readers.append(threading.get_ident())
            fetched.set()
            return rows

    class ObservedConnection(sqlite3.Connection):
        def execute(self, sql, *args):
            if sql.startswith("SELECT e.chunk_id, e.dim, e.vector"):
                # A speculative read can encounter a writer that is gone
                # by the time the ordinary post-encoding read would start.
                if change == "persistent lock" or (change in ("early lock", "lock and failure") and not readers):
                    readers.append(threading.get_ident())
                    fetched.set()
                    raise sqlite3.OperationalError(f"database is locked on read {len(readers)}")
                if change == "empty":
                    sql += " AND 0"
                return self.cursor(factory=ObservedCursor).execute(sql, *args)
            return super().execute(sql, *args)

    connect = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda path: connect(path, factory=ObservedConnection))

    serial = change in ("custom", "small", "no thread", "custom repo")

    def encode(texts):
        assert threading.get_ident() == caller
        encodes.append(texts)
        if not serial:
            assert fetched.wait(2), "vector scan did not overlap embedding"
        if change == "commit":
            # No snapshot may be held while waiting for the query. Retire
            # one document's vector after the first scan has completed.
            with db.connect(db_path) as writer:
                writer.execute("UPDATE search_documents SET dependency_hash='new' WHERE record_id='ATM-1'")
                writer.commit()
                assert writer.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0] == 0
        if change in ("failure", "lock and failure"):
            raise ValueError("test encode failure")
        return _FakeEmbedder().embed(texts)

    monkeypatch.setattr(encoder, "embed_query", encode)
    config = {"embedding_gguf_repo": "other/weights"} if change == "custom repo" else {}
    engine = HybridEngine(db_path, config, embedder=encoder)
    if change == "persistent lock":
        with pytest.raises(sqlite3.OperationalError, match="locked on read 2"):
            engine.search("residual", mode="vec", rerank=False, persist=False)
        assert len(encodes) == 1 and len(readers) == 2 and readers[1] == caller
        return
    with monkeypatch.context() as identity:
        if change == "replaced":
            identity.setattr("os.path.samestat", lambda *_: False)
        result = engine.search("residual", mode="vec", rerank=False, persist=False)
    assert len(encodes) == 1
    assert (readers[0] == caller) == serial
    assert readers[1:] == ([caller] if change in ("commit", "replaced", "early lock") else [])
    if change in ("failure", "lock and failure"):
        assert result.fallback_mode == "lex"
        assert "vector_failed: ValueError: test encode failure" in result.warnings
        return
    assert not result.fallback_mode
    if change == "commit":
        assert [hit.record_id for hit in result.hits] == ["ATM-2"]
    # Force the same request through ordinary sequential search. Include
    # scores, citations, contribution order and row positions in the oracle.
    encoder.model_path = "custom.gguf"
    monkeypatch.setattr(encoder, "embed_query", _FakeEmbedder().embed)
    assert engine.search("residual", mode="vec", rerank=False, persist=False).hits == result.hits


def test_engine_hybrid_returns_hits_and_persists_trace(db_path: Path):
    _seed(db_path)
    engine = HybridEngine(db_path, embedder=_FakeEmbedder())
    result = engine.search("residual optimization", limit=5)
    assert result.hits
    assert result.hits[0].record_id == "ATM-1"
    assert result.fallback_mode == "no_rerank"  # no reranker configured
    # durable trace
    assert result.trace_id.startswith("QTR-")
    trace = db.get_query_trace(db_path, result.trace_id)
    assert trace is not None
    assert trace["retrieval_trace"]["intent"] in {"default", "definition", "procedure", "comparison"}
    assert "lex_raw" in trace["retrieval_trace"]["lists"]


def test_engine_degrades_to_fts_only_without_embedder(db_path: Path):
    _seed(db_path)
    engine = HybridEngine(db_path, embedder=None)
    result = engine.search("residual", limit=5)
    assert result.fallback_mode == "lex"
    assert any("vector_unavailable" in w for w in result.warnings)
    assert result.hits and result.hits[0].record_id == "ATM-1"


@pytest.mark.parametrize("mode", ["hybrid", "vec"])
def test_engine_traces_runtime_query_embedding_failure(
    db_path: Path, mode: str
) -> None:
    _seed(db_path)

    class _BrokenQueryEmbedder(_FakeEmbedder):
        def __init__(self) -> None:
            self.calls = 0

        def embed_query(self, texts):
            self.calls += 1
            raise RuntimeError("query embedder unavailable")

    embedder = _BrokenQueryEmbedder()
    engine = HybridEngine(db_path, embedder=embedder)
    result = engine.search("residual", mode=mode, rerank=False, persist=False)

    assert result.fallback_mode == "lex"
    assert any(w.startswith("vector_failed:") for w in result.warnings)
    assert result.retrieval_trace["fallback_mode"] == "lex"
    assert "vec_raw" not in result.retrieval_trace["lists"]
    assert embedder.calls == 1
    if mode == "hybrid":
        assert result.hits and result.hits[0].record_id == "ATM-1"
    else:
        assert result.hits == []


@pytest.mark.parametrize("mode", ["hybrid", "vec"])
def test_engine_traces_query_index_dimension_mismatch(
    db_path: Path, mode: str
) -> None:
    _seed(db_path)

    class _WrongDimQueryEmbedder(_FakeEmbedder):
        def embed_query(self, texts):
            return [[1.0, 0.0] for _ in texts]

    engine = HybridEngine(db_path, embedder=_WrongDimQueryEmbedder())
    result = engine.search("residual", mode=mode, rerank=False, persist=False)

    assert result.fallback_mode == "lex"
    assert any(w.startswith("vector_failed:") for w in result.warnings)
    assert "vec_raw" not in result.retrieval_trace["lists"]
    if mode == "hybrid":
        assert result.hits and result.hits[0].record_id == "ATM-1"
    else:
        assert result.hits == []


def test_engine_reranker_reorders_and_clears_fallback(db_path: Path):
    _seed(db_path)

    class _Reranker:
        provider = "ollama"
        model = "bge-reranker"

        @property
        def fingerprint(self):
            return "ollama::bge-reranker"

        def score(self, query, passages):
            # force the attention passage to the top regardless of RRF
            return [1.0 if "attention" in p.lower() else 0.0 for p in passages]

    engine = HybridEngine(db_path, embedder=_FakeEmbedder(), reranker=_Reranker())
    result = engine.search("deep learning", limit=5)
    assert result.fallback_mode == ""  # reranker engaged
    assert result.hits[0].record_id == "ATM-2"
    assert result.hits[0].rerank_score >= result.hits[-1].rerank_score


@pytest.mark.parametrize("with_vectors", [False, True])
def test_candidate_connections_are_phase_local(db_path: Path, monkeypatch, with_vectors: bool):
    _seed(db_path)
    # Count actual handles used for candidate lookups, not unrelated FTS,
    # vector or trace queries. A per-row open also repeats schema setup.
    reads = []
    connect = sqlite3.connect

    def observe(*args, **kwargs):
        conn = connect(*args, **kwargs)

        def record(sql):
            if sql.startswith(("SELECT * FROM search_documents WHERE doc_id",
                               "SELECT * FROM search_chunks WHERE")):
                reads.append(conn)

        conn.set_trace_callback(record)
        return conn

    monkeypatch.setattr(sqlite3, "connect", observe)

    class _PublishingReranker:
        def score(self, query, passages):
            # No reader may outlive the passage phase. A refreshed projection
            # during scoring must supply the final text and citation together.
            for reader in set(reads):
                with pytest.raises(sqlite3.ProgrammingError, match="closed"):
                    reader.execute("SELECT 1")
            db.upsert_search_document(
                db_path, record_type="knowledge_unit", record_id="ATM-2",
                body="Updated projection.", content_hash="new", dependency_hash="new",
                provenance={"source_span_ids": ["SPAN-new"]},
            )
            return [float("attention" in text.lower()) for text in passages]

    engine = HybridEngine(
        db_path, embedder=_FakeEmbedder() if with_vectors else None, reranker=_PublishingReranker(),
    )
    result = engine.search("residual attention", persist=False)
    assert [hit.record_id for hit in result.hits] == ["ATM-2", "ATM-1"]
    assert result.hits[0].full_content == "Updated projection."
    assert result.hits[0].source_span_ids == ["SPAN-new"]
    # Two support reads, two best passages and two fresh document reads.
    assert len(reads) == 6
    assert len(set(reads)) == 3
    assert reads[::2] == reads[1::2]


def test_engine_reranker_failure_degrades(db_path: Path):
    _seed(db_path)

    class _BrokenReranker:
        provider = "x"
        model = "y"
        fingerprint = "x::y"

        def score(self, query, passages):
            raise RuntimeError("rerank model crashed")

    engine = HybridEngine(db_path, embedder=_FakeEmbedder(), reranker=_BrokenReranker())
    result = engine.search("residual", limit=5)
    assert result.fallback_mode == "no_rerank"
    assert any("reranker_failed" in w for w in result.warnings)
    assert result.hits


@pytest.mark.parametrize(
    "scores",
    [
        [0.1],
        [0.1, 0.2, 0.3],
        [0.1, float("nan")],
    ],
    ids=["short", "long", "non-finite"],
)
def test_engine_rejects_invalid_reranker_output(
    db_path: Path, scores: list[float]
) -> None:
    _seed(db_path)

    class _InvalidReranker:
        provider = "test"
        model = "invalid"
        fingerprint = "test::invalid"

        def score(self, query, passages):
            return scores

    engine = HybridEngine(
        db_path, embedder=_FakeEmbedder(), reranker=_InvalidReranker()
    )
    result = engine.search("deep learning", limit=5, persist=False)

    assert result.fallback_mode == "no_rerank"
    assert any(w.startswith("reranker_failed:") for w in result.warnings)
    assert len(result.hits) == 2
    assert all(math.isfinite(hit.score) for hit in result.hits)
    assert all(hit.rerank_score == 0.0 for hit in result.hits)


def test_engine_no_persist(db_path: Path):
    _seed(db_path)
    engine = HybridEngine(db_path, embedder=_FakeEmbedder())
    result = engine.search("residual", persist=False)
    assert result.trace_id == ""
    assert db.list_query_traces(db_path) == []


def test_engine_skips_expander_when_recovery_only_confidence_is_high(db_path: Path):
    _seed(db_path)
    calls = []

    def _expander(raw):
        calls.append(raw)
        return {"lex_terms": ["attention"], "vec_texts": ["attention"], "hyde_text": "attention"}

    engine = HybridEngine(
        db_path,
        {
            "query_expansion": True,
            "expansion_recovery_only": True,
            "expansion_min_lex_hits": 1,
            "expansion_vector_confidence_floor": 0.0,
        },
        embedder=_FakeEmbedder(),
        expander=_expander,
    )
    result = engine.search("residual optimization", rerank=False, want_hyde=True, persist=False)
    assert calls == []
    assert result.retrieval_trace["expansion"]["used"] is False
    assert "vec_hyde" not in result.retrieval_trace["lists"]


def test_engine_uses_expander_when_recovery_is_needed(db_path: Path):
    _seed(db_path)
    calls = []

    def _expander(raw):
        calls.append(raw)
        return {"lex_terms": ["attention"], "vec_texts": ["attention"], "hyde_text": "attention"}

    engine = HybridEngine(
        db_path,
        {
            "query_expansion": True,
            "expansion_recovery_only": True,
            "expansion_min_lex_hits": 5,
            "expansion_vector_confidence_floor": 0.0,
        },
        embedder=_FakeEmbedder(),
        expander=_expander,
    )
    result = engine.search("residual optimization", rerank=False, want_hyde=True, persist=False)
    assert calls == ["residual optimization"]
    assert result.retrieval_trace["expansion"]["used"] is True
    assert result.retrieval_trace["expansion"]["hyde_used"] is True
    assert "lex_exp" in result.retrieval_trace["lists"]
    assert "vec_hyde" in result.retrieval_trace["lists"]
