"""v0.3.2 Phase 5: chunking + embedding lifecycle (embedder mocked, no model)."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import pytest

from curator import db
from curator.retrieval import chunking, embedding, materializer, providers, vector


@pytest.fixture()
def db_path():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.sqlite"
        db.init_db(path)
        yield path


class _FakeEmbedder:
    """Deterministic stand-in: vector = char-class histogram, no network."""

    provider = "ollama"
    model = "bge-m3"
    dim = 4

    @property
    def fingerprint(self) -> str:
        return f"{self.provider}::{self.model}::{self.dim}"

    def embed(self, texts):
        out = []
        for t in texts:
            v = [
                sum(c.isalpha() for c in t),
                sum(c.isdigit() for c in t),
                sum(c.isspace() for c in t),
                float(len(t)),
            ]
            out.append([float(x) for x in v])
        return out


def _doc(db_path, record_id, title, body, record_type="knowledge_unit"):
    return db.upsert_search_document(
        db_path, record_type=record_type, record_id=record_id,
        title=title, body=body, content_hash=record_id, dependency_hash=record_id,
        provenance={"source_span_ids": ["SPAN-1"]},
    )


# --- chunking ---------------------------------------------------------------


def test_chunk_text_is_deterministic_and_bounded():
    text = ("Sentence one is short. " * 40).strip()
    a = chunking.chunk_text(text, target_tokens=40, max_tokens=60, overlap_tokens=8, min_tokens=8)
    b = chunking.chunk_text(text, target_tokens=40, max_tokens=60, overlap_tokens=8, min_tokens=8)
    assert [c.text for c in a] == [c.text for c in b]  # deterministic
    assert len(a) > 1  # long text splits
    # offsets are valid slices of the source
    assert all(text[c.char_start:c.char_end].strip() == c.text for c in a)


def test_chunk_text_empty_and_single():
    assert chunking.chunk_text("") == []
    one = chunking.chunk_text("Just one sentence.")
    assert len(one) == 1 and one[0].text == "Just one sentence."


# --- pack / unpack ----------------------------------------------------------


def test_pack_vector_normalizes():
    blob, dim = embedding.pack_vector([3.0, 4.0])
    assert dim == 2
    vec = embedding.unpack_vector(blob, dim)
    assert np.isclose(np.linalg.norm(vec), 1.0)


# --- lifecycle --------------------------------------------------------------


def test_materialize_chunks_and_embed_roundtrip(db_path: Path):
    doc = _doc(db_path, "ATM-1", "Residual learning",
               "Residual connections ease optimization. They stabilize deep network training.")
    result = embedding.materialize_chunks(db_path)
    assert result.documents == 1 and result.chunks >= 1
    chunks = db.list_search_chunks_for_doc(db_path, doc)
    assert chunks and chunks[0]["source_span_ids"] == ["SPAN-1"]

    emb = embedding.embed_corpus(db_path, _FakeEmbedder())
    assert emb.embedded == len(chunks) and emb.degraded is False
    stored = db.get_search_embeddings(db_path, "ollama", "bge-m3")
    assert len(stored) == len(chunks)
    assert db.get_index_meta(db_path, "search_embed_fingerprint") == "ollama::bge-m3::4"


def test_embed_corpus_skips_unchanged(db_path: Path):
    _doc(db_path, "ATM-1", "t", "alpha beta gamma delta.")
    embedding.materialize_chunks(db_path)
    first = embedding.embed_corpus(db_path, _FakeEmbedder())
    assert first.embedded >= 1
    second = embedding.embed_corpus(db_path, _FakeEmbedder())
    assert second.embedded == 0 and second.skipped == first.embedded
    assert embedding.current_embedding_coverage(db_path, "ollama", "bge-m3") == (
        first.embedded,
        first.embedded,
    )


def test_current_embedding_coverage_rejects_stale_input_hash(db_path: Path):
    doc = _doc(db_path, "ATM-1", "t", "alpha beta gamma delta.")
    embedding.materialize_chunks(db_path)
    chunks = db.list_search_chunks_for_doc(db_path, doc)
    assert chunks
    db.upsert_search_embedding(
        db_path,
        chunk_id=chunks[0]["chunk_id"],
        provider="ollama",
        model="bge-m3",
        dim=4,
        vector=b"0000",
        input_hash="stale",
        dependency_hash="",
    )

    total, ready = embedding.current_embedding_coverage(db_path, "ollama", "bge-m3")

    assert total == len(chunks)
    assert ready == 0


def test_index_and_vector_lifecycle_without_sqlite_json1(db_path: Path, monkeypatch):
    # Exercise the actual connections, including the preserved-vector count
    # on a purely lexical rebuild, on hosts that cannot call SQL JSON functions.
    connect = sqlite3.connect

    def authorize(action, arg1, arg2, database, trigger):
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower().startswith("json"):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def without_json(*args, **kwargs):
        conn = connect(*args, **kwargs)
        conn.set_authorizer(authorize)
        return conn

    monkeypatch.setattr(sqlite3, "connect", without_json)
    db.upsert_community_report(db_path, community_key="example", title="Topic", full_content="example")
    assert materializer.materialize_search_documents(db_path).embeddings == 0
    assert db.fts_search(db_path, "example")
    model = _FakeEmbedder()
    assert embedding.embed_corpus(db_path, model).embedded == 1
    assert materializer.materialize_search_documents(db_path).embeddings == 1
    assert embedding.embed_corpus(db_path, model).skipped == 1
    assert db.has_search_embeddings(db_path, model.provider, model.model)
    assert embedding.current_embedding_coverage(db_path, model.provider, model.model) == (1, 1)
    assert vector.vector_search(db_path, [1, 0, 0, 0], provider=model.provider, model=model.model)


@pytest.mark.parametrize("change", ["input", "dependency", "provenance", "invalid", "null", "array", "number"])
def test_only_current_vectors_serve_and_count(db_path: Path, change: str):
    _doc(db_path, "ATM-1", "t", "alpha beta gamma delta.")
    embedding.materialize_chunks(db_path)
    model = _FakeEmbedder()
    assert embedding.embed_corpus(db_path, model).embedded == 1
    with db.connect(db_path) as conn:
        if change == "input":
            conn.execute("UPDATE search_embeddings SET input_hash = 'old'")
        elif change == "dependency":
            conn.execute("UPDATE search_documents SET dependency_hash = 'new'")
        else:
            value = {"invalid": "{", "null": '{"dependency_hash":null}',
                     "array": "[]", "number": '{"dependency_hash":123}',
                     "provenance": '{"dependency_hash":"old"}'}[change]
            conn.execute("UPDATE search_chunks SET provenance_json = ?", (value,))

    def check(ready: int) -> None:
        assert embedding.current_embedding_coverage(db_path, model.provider, model.model) == (1, ready)
        assert db.has_search_embeddings(db_path, model.provider, model.model) is bool(ready)
        assert materializer._current_embedding_count(db_path) == ready
        hits = vector.vector_search(db_path, [1, 0, 0, 0], provider=model.provider, model=model.model)
        assert len(hits) == ready

    check(0)
    if change != "input":
        # Rematerializing the document and its chunks are separate commits.
        # Never label an old chunk with a new document's dependency.
        blocked = embedding.embed_corpus(db_path, model)
        assert blocked.embedded == blocked.skipped == 0
        assert blocked.failures == 1 and blocked.warning
        embedding.materialize_chunks(db_path)
        if change == "dependency":
            # Unchanged chunk text alone cannot validate old dependencies.
            check(0)
        else:
            check(1)
            return
    assert embedding.embed_corpus(db_path, model).embedded == 1
    check(1)


@pytest.mark.parametrize("change", ["input", "dependency", "deleted", "newer"])
def test_batch_publish_rechecks_chunks_after_inference(db_path: Path, change: str):
    target = _doc(db_path, "ATM-1", "t", "older text.")
    _doc(db_path, "ATM-2", "t", "still current.")
    embedding.materialize_chunks(db_path)

    class _Writer(_FakeEmbedder):
        def embed(self, texts):
            assert len(texts) == 2
            # A second writer must be able to commit during inference.
            with db.connect(db_path) as conn:
                if change == "input":
                    conn.execute("UPDATE search_chunks SET input_hash='new' WHERE doc_id=?", (target,))
                elif change == "dependency":
                    conn.execute("UPDATE search_documents SET dependency_hash='new' WHERE doc_id=?", (target,))
                elif change == "newer":
                    conn.execute("UPDATE search_documents SET dependency_hash='new' WHERE doc_id=?", (target,))
                    conn.execute(
                        """UPDATE search_chunks SET provenance_json='{"dependency_hash":"new"}'
                           WHERE doc_id=?""", (target,),
                    )
                    # A second indexer already published this revision. An
                    # older result must not displace its same-id vector.
                    conn.execute(
                        """INSERT INTO search_embeddings
                           (chunk_id, provider, model, dim, vector, input_hash, dependency_hash, updated_at)
                           SELECT chunk_id, ?, ?, 4, ?, input_hash, 'new', 'now'
                           FROM search_chunks WHERE doc_id=?""",
                        (self.provider, self.model, embedding.pack_vector([1, 0, 0, 0])[0], target),
                    )
                else:
                    conn.execute("DELETE FROM search_documents WHERE doc_id=?", (target,))
            return super().embed(texts)

    result = embedding.embed_corpus(db_path, _Writer())
    assert result.embedded == 1 and result.failures == 1 and result.warning
    stored = db.get_search_embeddings(db_path, "ollama", "bge-m3")
    expected = ["ATM-2", "new"] if change == "newer" else ["ATM-2"]
    assert sorted(r["dependency_hash"] for r in stored) == expected


def test_provider_batch_rolls_back_on_database_error(db_path: Path):
    _doc(db_path, "ATM-1", "t", "first.")
    _doc(db_path, "ATM-2", "t", "second.")
    embedding.materialize_chunks(db_path)
    with db.connect(db_path) as conn:
        conn.execute("""
            CREATE TRIGGER fail_second BEFORE INSERT ON search_embeddings
            WHEN NEW.dependency_hash='ATM-2' BEGIN SELECT RAISE(ABORT, 'batch failed'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="batch failed"):
        embedding.embed_corpus(db_path, _FakeEmbedder())
    assert not db.get_search_embeddings(db_path, "ollama", "bge-m3")


def test_materialize_chunks_removes_stale_chunk_embeddings(db_path: Path):
    doc = _doc(db_path, "ATM-1", "t", "alpha beta gamma delta.")
    embedding.materialize_chunks(db_path)
    first_chunks = db.list_search_chunks_for_doc(db_path, doc)
    assert first_chunks
    first = embedding.embed_corpus(db_path, _FakeEmbedder())
    assert first.embedded == len(first_chunks)

    with db.connect(db_path) as conn:
        conn.execute(
            "UPDATE search_documents SET body = ?, content_hash = ? WHERE doc_id = ?",
            ("changed epsilon zeta eta theta iota kappa.", "changed", doc),
        )

    embedding.materialize_chunks(db_path)
    second_chunks = db.list_search_chunks_for_doc(db_path, doc)

    assert second_chunks
    assert {row["chunk_id"] for row in second_chunks} != {
        row["chunk_id"] for row in first_chunks
    }
    assert db.get_search_embeddings(db_path, "ollama", "bge-m3") == []


def test_embed_corpus_degrades_without_embedder(db_path: Path):
    _doc(db_path, "ATM-1", "t", "some body text here.")
    embedding.materialize_chunks(db_path)
    emb = embedding.embed_corpus(db_path, None)
    assert emb.degraded is True and "FTS5-only" in emb.warning
    assert db.get_search_embeddings(db_path, "ollama", "bge-m3") == []


def test_embed_corpus_records_failures(db_path: Path):
    _doc(db_path, "ATM-1", "t", "body one. body two.")
    embedding.materialize_chunks(db_path)

    class _Broken(_FakeEmbedder):
        def embed(self, texts):
            raise RuntimeError("ollama down")

    emb = embedding.embed_corpus(db_path, _Broken())
    assert emb.embedded == 0 and emb.failures >= 1 and "ollama down" in emb.warning


@pytest.mark.parametrize("kind", ["short", "long", "non-finite", "zero", "underflow"])
def test_embed_corpus_rejects_invalid_batch_atomically(
    db_path: Path, kind: str
) -> None:
    first_doc = _doc(db_path, "ATM-1", "first", "alpha beta gamma delta.")
    second_doc = _doc(db_path, "ATM-2", "second", "epsilon zeta eta theta.")
    embedding.materialize_chunks(db_path)
    total = len(db.list_search_chunks_for_doc(db_path, first_doc))
    total += len(db.list_search_chunks_for_doc(db_path, second_doc))
    assert total >= 2

    class _Invalid(_FakeEmbedder):
        def embed(self, texts):
            vectors = super().embed(texts)
            if kind == "short":
                return vectors[:-1]
            if kind == "long":
                return [*vectors, [1.0, 0.0, 0.0, 0.0]]
            if kind in ("zero", "underflow"):
                vectors[-1] = [0.0] * self.dim  # [D]
                if kind == "underflow":
                    vectors[-1][0] = 1e-22
                return vectors
            vectors[0][0] = float("nan")
            return vectors

    result = embedding.embed_corpus(db_path, _Invalid(), batch_size=total)

    assert result.embedded == 0
    assert result.failures == total
    assert result.degraded is True
    assert "embedding failed:" in result.warning
    assert db.get_search_embeddings(db_path, "ollama", "bge-m3") == []


def test_invalid_first_batch_cannot_set_expected_dimension(db_path: Path) -> None:
    for rid in ["ATM-1", "ATM-2"]:
        _doc(db_path, rid, "title", "short document")
    assert embedding.materialize_chunks(db_path).chunks == 2

    class _BadFirst(_FakeEmbedder):
        # The failed batch has no valid direction or dimension to reuse.
        batches = iter([[[0.0]], [[1.0, 0.0, 0.0, 0.0]]])

        def embed(self, texts):
            return next(self.batches)

    result = embedding.embed_corpus(db_path, _BadFirst(), batch_size=1)
    assert (result.failures, result.embedded) == (1, 1)


def test_embed_corpus_rejects_mixed_dimensions_atomically(db_path: Path) -> None:
    first_doc = _doc(db_path, "ATM-1", "first", "alpha beta gamma delta.")
    second_doc = _doc(db_path, "ATM-2", "second", "epsilon zeta eta theta.")
    embedding.materialize_chunks(db_path)
    total = len(db.list_search_chunks_for_doc(db_path, first_doc))
    total += len(db.list_search_chunks_for_doc(db_path, second_doc))
    assert total >= 2

    class _MixedDim(_FakeEmbedder):
        def embed(self, texts):
            vectors = super().embed(texts)
            vectors[-1] = [*vectors[-1], 1.0]
            return vectors

    result = embedding.embed_corpus(db_path, _MixedDim(), batch_size=total)

    assert result.embedded == 0
    assert result.failures == total
    assert "dimension" in result.warning
    assert db.get_search_embeddings(db_path, "ollama", "bge-m3") == []


def test_embed_corpus_rejects_dimension_mismatch_with_existing_rows(
    db_path: Path,
) -> None:
    doc = _doc(db_path, "ATM-1", "first", "alpha beta gamma delta.")
    embedding.materialize_chunks(db_path)
    first = embedding.embed_corpus(db_path, _FakeEmbedder())
    assert first.embedded >= 1

    with db.connect(db_path) as conn:
        conn.execute(
            "UPDATE search_chunks SET input_hash = ? WHERE doc_id = ?",
            ("changed-input", doc),
        )

    class _WrongDim(_FakeEmbedder):
        def embed(self, texts):
            return [[1.0, 0.0, 0.0, 0.0, 0.0] for _ in texts]

    result = embedding.embed_corpus(db_path, _WrongDim())

    assert result.embedded == 0
    assert result.failures >= 1
    assert "dimension" in result.warning
    assert {row["dim"] for row in db.get_search_embeddings(db_path, "ollama", "bge-m3")} == {4}


def test_build_embedder_factory():
    cfg = {"embedding": "ollama::bge-m3", "embedding_dim": 1024}
    em = providers.build_embedder(cfg, ollama_host="http://localhost:11434")
    assert isinstance(em, providers.OllamaEmbedder)
    assert em.fingerprint == "ollama::bge-m3::1024"
    assert providers.embedding_identity(cfg) == ("ollama", "bge-m3")
    assert providers.embedding_identity({"embedding": "llama-cpp::"}) == (
        "llama-cpp",
        "qwen3-embedding-0.6b",
    )
    assert providers.build_embedder({"embedding": ""}) is None
    assert providers.embedding_identity({"embedding": ""}) is None


def test_build_reranker_degrades_safely(tmp_path, monkeypatch):
    # Isolate the host model cache so the "no path" assertions are deterministic
    # even when a real GGUF has been downloaded by `wiki models ensure`.
    monkeypatch.setattr("curator.model_setup.models_cache_dir", lambda: tmp_path)
    # rerank disabled
    assert providers.build_reranker({"rerank": False}) is None
    # llama-cpp reranker configured but no model path + empty cache → degrade
    assert providers.build_reranker(
        {"rerank": True, "reranker": "llama-cpp::qwen3-reranker-0.6b", "reranker_model_path": ""}
    ) is None
    # model path set but file missing → degrade, never raise
    assert providers.build_reranker(
        {"rerank": True, "reranker": "llama-cpp::qwen3-reranker-0.6b",
         "reranker_model_path": "/nonexistent/model.gguf"}
    ) is None
