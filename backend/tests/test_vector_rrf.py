"""v0.3.2 Phase 6: vector cosine KNN, typed expansion, and RRF fusion.

All deterministic — embeddings are written directly and the Tier-2 expander is a
local stub, so no live model is required.
"""

from __future__ import annotations

import tempfile
import warnings
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from curator import db
from curator.retrieval import expansion, fusion, vector
from curator.retrieval.embedding import pack_vector
from curator.retrieval.engine import HybridEngine


@pytest.fixture()
def db_path():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.sqlite"
        db.init_db(path)
        yield path


def _embed_doc(db_path, doc_id, record_id, vec, record_type="knowledge_unit"):
    db.upsert_search_document(
        db_path, doc_id=doc_id, record_type=record_type, record_id=record_id,
        title="t", body="b", content_hash=doc_id, dependency_hash=doc_id,
    )
    chunk_id = f"CHK-{doc_id}"
    db.upsert_search_chunk(
        db_path, chunk_id=chunk_id, doc_id=doc_id, record_type=record_type,
        record_id=record_id, chunk_index=0, char_start=0, char_end=1, text="b",
        input_hash="h",
    )
    blob, dim = pack_vector(vec)
    db.upsert_search_embedding(
        db_path, chunk_id=chunk_id, provider="ollama", model="bge-m3", dim=dim,
        vector=blob, input_hash="h", dependency_hash=doc_id,
    )
    return doc_id


# --- vector KNN -------------------------------------------------------------


def test_vector_search_orders_by_cosine(db_path: Path):
    near = _embed_doc(db_path, "DOC-1", "ATM-1", [1.0, 0.0, 0.0])
    mid = _embed_doc(db_path, "DOC-2", "ATM-2", [0.7, 0.7, 0.0])
    far = _embed_doc(db_path, "DOC-3", "ATM-3", [0.0, 0.0, 1.0])
    hits = vector.vector_search(db_path, [1.0, 0.0, 0.0], provider="ollama", model="bge-m3")
    assert [h.doc_id for h in hits] == [near, mid, far]
    assert hits[0].rank == 1 and hits[0].score > hits[-1].score


def test_vector_search_family_filter_and_empty(db_path: Path):
    _embed_doc(db_path, "DOC-1", "ATM-1", [1.0, 0.0], record_type="knowledge_unit")
    _embed_doc(db_path, "DOC-2", "SYN-1", [1.0, 0.0], record_type="synthesis_node")
    hits = vector.vector_search(
        db_path, [1.0, 0.0], provider="ollama", model="bge-m3", families={"synthesis_node"}
    )
    assert {h.record_type for h in hits} == {"synthesis_node"}
    # unknown model → no rows → empty (engine degrades to FTS5-only)
    assert vector.vector_search(db_path, [1.0, 0.0], provider="ollama", model="other") == []


def test_vector_search_dim_mismatch_returns_empty(db_path: Path):
    _embed_doc(db_path, "DOC-1", "ATM-1", [1.0, 0.0, 0.0])
    with pytest.raises(vector.VectorCompatibilityError):
        vector.vector_search(db_path, [1.0, 0.0], provider="ollama", model="bge-m3")


def test_vector_search_mixed_index_dimensions_raise(db_path: Path):
    _embed_doc(db_path, "DOC-1", "ATM-1", [1.0, 0.0])
    _embed_doc(db_path, "DOC-2", "ATM-2", [1.0, 0.0, 0.0])

    with pytest.raises(vector.VectorCompatibilityError):
        vector.vector_search(db_path, [1.0, 0.0], provider="ollama", model="bge-m3")


@pytest.mark.parametrize("query", [[0, 0], [1e-30, 0], [1e-22, 0], [float("nan"), 1], [1e30, 0]])
def test_degenerate_query_cannot_turn_into_arbitrary_ties(db_path, query):
    _embed_doc(db_path, "A", "a", [1, 0])
    with pytest.raises(vector.VectorCompatibilityError, match="norm"):
        vector.vector_search(db_path, query, provider="ollama", model="bge-m3")


@pytest.mark.parametrize("invalid", [0.0, float("nan"), float("inf"), 2.0])
def test_unusable_row_cannot_hide_valid_tied_neighbors(db_path, invalid):
    # The first row would win if NaN compared equal, or zero outranked
    # a negative cosine. The two remaining valid rows must keep SQL order.
    for doc in ("C", "B", "A"):
        _embed_doc(db_path, doc, doc.lower(), [-1, 0])
    blob = np.array([invalid, 0], dtype="<f4").tobytes()  # [D=2]
    with db.connect(db_path) as conn:
        conn.execute("UPDATE search_embeddings SET vector=? WHERE chunk_id='CHK-C'", (blob,))
    with pytest.warns(RuntimeWarning, match="1 invalid"):
        hits = vector.vector_search(db_path, [1, 0], provider="ollama", model="bge-m3", limit=1)
    assert [(hit.doc_id, hit.score) for hit in hits] == [("B", -1.0)]
    with db.connect(db_path) as conn:
        conn.execute("UPDATE search_embeddings SET vector=?", (blob,))
    with pytest.raises(vector.VectorCompatibilityError, match="invalid"):
        vector.vector_search(db_path, [1, 0], provider="ollama", model="bge-m3")


def test_invalid_vector_accounting_respects_family_and_retains_partial_matches(db_path):
    _embed_doc(db_path, "A", "ENT-good", [1, 0], "graph_entity")
    _embed_doc(db_path, "B", "KNU-bad", [1, 0], "knowledge_unit")
    with db.connect(db_path) as conn:
        conn.execute("UPDATE search_embeddings SET vector=zeroblob(8) WHERE chunk_id='CHK-B'")

    # The engine must report omitted rows in the JSON trace even when
    # stdout is the client's only channel. Keep the valid candidate.
    encoder = SimpleNamespace(provider="ollama", model="bge-m3", embed=lambda _: [[1, 0]])
    engine = HybridEngine(db_path, embedder=encoder)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        partial = engine.search("test", mode="vec")
        assert [hit.doc_id for hit in partial.hits] == ["A"]
        assert not partial.fallback_mode
        assert len(partial.warnings) == 1 and partial.warnings[0].startswith("vector_partial:")
        assert db.get_query_trace(db_path, partial.trace_id)["warnings"] == partial.warnings
        failed = engine.search("test", mode="vec", families={"knowledge_unit"})
        assert not failed.hits and failed.fallback_mode == "lex"
        assert failed.warnings[0].startswith("vector_failed:")
        for family, expected in [("graph_entity", ["A"]), ("synthesis_node", [])]:
            clean = engine.search("test", mode="vec", families={family})
            assert [hit.doc_id for hit in clean.hits] == expected
            assert not clean.warnings and not clean.fallback_mode


def test_raw_search_rejects_invalid_family_even_with_valid_out_of_scope_vector(db_path):
    _embed_doc(db_path, "A", "ENT-good", [1, 0], "graph_entity")
    _embed_doc(db_path, "B", "KNU-bad", [1, 0], "knowledge_unit")
    with db.connect(db_path) as conn:
        conn.execute("UPDATE search_embeddings SET vector=zeroblob(8) WHERE chunk_id='CHK-B'")
    with pytest.raises(vector.VectorCompatibilityError, match="invalid"):
        vector.vector_search(db_path, [1, 0], provider="ollama", model="bge-m3", families={"knowledge_unit"})


def test_projection_uses_one_buffer_and_preserves_exact_cosines(db_path):
    # A family restriction must not alter the layout of the original
    # float32 product. Keep even the skipped rows in the reference matrix.
    data = np.random.default_rng(71).normal(size=(17, 31))  # [N=17, D=31]
    for i, row in enumerate(data):
        _embed_doc(db_path, str(i), f"ATM-{i}", row, "knowledge_unit" if i % 2 else "entity")
    query = np.arange(data.shape[1], dtype=np.float32)  # [D]
    original = b"".join(pack_vector(row)[0] for row in data)
    mat = np.frombuffer(original, dtype="<f4").reshape(data.shape)  # [N, D]
    scores = mat @ (query / float(np.linalg.norm(query)))  # [N, D] @ [D] -> [N]
    with db.connect(db_path) as conn:
        snapshot = vector._read_rows(conn, "ollama", "bge-m3")
    # The BLAS kernel can select a different accumulation order on a
    # page-aligned bytearray than it used with the original bytes object.
    assert isinstance(snapshot.buffer, bytes)
    assert snapshot.buffer == original
    hits = vector._rank_rows(snapshot, query, {"knowledge_unit"}, 50)
    assert [(hit.doc_id, hit.score) for hit in hits] == sorted(
        [(str(i), float(scores[i])) for i in range(1, len(data), 2)],
        key=lambda hit: hit[1], reverse=True,
    )


@pytest.mark.parametrize("field,bad", [("dim", "oops"), ("vector", b""), ("vector", "12345678")])
def test_malformed_storage_with_valid_neighbor_reports_incompatibility(db_path, field, bad):
    for doc in ("a", "b"):
        _embed_doc(db_path, doc, doc, [1, 0])
    with db.connect(db_path) as conn:
        conn.execute(f"UPDATE search_embeddings SET {field}=? WHERE chunk_id='CHK-a'", (bad,))
    with pytest.raises(vector.VectorCompatibilityError):
        vector.vector_search(db_path, [1, 0], provider="ollama", model="bge-m3")


# --- typed expansion --------------------------------------------------------


def test_expand_tier1_intent_and_synonyms():
    exp = expansion.expand("what is RRF")
    assert exp.intent == "definition"
    assert "reciprocal rank fusion" in exp.lex_terms_expanded  # synonym map
    assert exp.vec_texts == ["what is RRF"]
    assert exp.hyde_text == ""


def test_expand_tier2_adds_paraphrases_and_hyde():
    def _stub(_raw):
        return {"lex_terms": ["fusion ranking"], "vec_texts": ["combine rankings"],
                "hyde_text": "RRF combines ranked lists by reciprocal rank."}

    exp = expansion.expand("rank fusion", expander=_stub, want_hyde=True)
    assert "fusion ranking" in exp.lex_terms_expanded
    assert "combine rankings" in exp.vec_texts
    assert exp.hyde_text.startswith("RRF combines")


def test_expand_tier2_failure_is_non_fatal():
    def _broken(_raw):
        raise RuntimeError("expander down")

    exp = expansion.expand("rank fusion", expander=_broken, want_hyde=True)
    assert exp.vec_texts == ["rank fusion"]  # falls back to Tier-1


# --- RRF fusion -------------------------------------------------------------


def test_rrf_fuse_weights_and_trace():
    lists = {
        "lex_raw": (1.0, ["A", "B", "C"]),
        "vec_raw": (0.9, ["B", "A", "D"]),
    }
    fused = fusion.rrf_fuse(lists)
    ids = [h.doc_id for h in fused]
    # A and B appear in both lists → outrank single-list C/D
    assert set(ids[:2]) == {"A", "B"}
    top = fused[0]
    assert top.rank == 1
    assert {c["list"] for c in top.contributions} == {"lex_raw", "vec_raw"}


def test_rrf_original_query_outweighs_expansion():
    # A leads only the expansion list; B leads the high-weight raw list.
    lists = {
        "lex_raw": (1.0, ["B"]),
        "lex_exp": (0.6, ["A", "B"]),
    }
    fused = fusion.rrf_fuse(lists)
    assert fused[0].doc_id == "B"  # original-query weighting wins


def test_rrf_caps_and_determinism():
    lists = {"lex_raw": (1.0, [f"D{i}" for i in range(200)])}
    a = fusion.rrf_fuse(lists, fuse_cap=10)
    b = fusion.rrf_fuse(lists, fuse_cap=10)
    assert len(a) == 10
    assert [h.doc_id for h in a] == [h.doc_id for h in b]
