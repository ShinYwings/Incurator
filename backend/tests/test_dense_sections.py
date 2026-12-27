"""Vector support must come from the ranked index and the same current source."""

from dataclasses import replace

import pytest

from curator import curate_yml, db
from curator.retrieval import dense_sections, embedding, evidence, lexical
from curator.retrieval.engine import HybridEngine

from .test_natural_evidence import paths as paths, span

_QUERY = "회전 변환에서 벡터의 투영은 어떻게 구하나요?"
_BODY = "The rotation transform changes the projected vector."
_DISPLAY = "$$p'=Rv$$"


class Encoder:
    provider = "local"
    model = "two"
    fingerprint = "local::two::2"

    def __init__(self):
        self.queries = []

    def embed_query(self, texts):
        self.queries.extend(texts)
        return [[1.0, 0.0]]  # [1, 2]

    def embed(self, texts):
        # The formula has poor cosine even though its passage is relevant.
        # Put both below the ordinary cap for a corpus with many distractors.
        vectors = {"leader": [1, 0], "runner": [8, 1], _BODY: [2, 1], _DISPLAY: [0, 1]}
        return [vectors.get(t.splitlines()[-1], [3, 1]) for t in texts]  # [B, 2]


def corpus(paths, *, distractors=2):
    path = paths.state_db
    for text in ("leader", "runner", *(f"other-{i}" for i in range(distractors))):
        db.upsert_search_document(
            path, record_type="knowledge_unit", record_id=text, body=text, content_hash="x", dependency_hash="d",
        )
    paragraph = span(paths, _BODY, kind="paragraph")
    display = span(paths, _DISPLAY)
    encoder = Encoder()
    embedding.materialize_chunks(path)
    embedding.embed_corpus(path, encoder)
    return encoder, paragraph, display


@pytest.mark.parametrize("mode", ["vec", "hybrid"])
def test_dense_section_keeps_leader_and_scores_every_candidate(paths, monkeypatch, mode):
    encoder, paragraph, display = corpus(paths, distractors=101)
    scored = []

    class Ranker:
        def score(self, query, passages):
            scored.extend(passages)
            return [float(text == "runner") for text in passages]

    if mode == "vec":
        monkeypatch.setattr(lexical, "lexical_search", lambda *a, **k: pytest.fail("unexpected FTS"))
    engine = HybridEngine(paths.state_db, embedder=encoder, reranker=Ranker())
    result = engine.search(_QUERY, mode=mode, limit=3, persist=False)
    assert not result.fallback_mode and not result.warnings
    assert encoder.queries == [_QUERY]
    assert result.retrieval_trace["lists"]["vec_raw"]["count"] == 100
    assert result.retrieval_trace["expansion"]["top_vector_score"] == pytest.approx(1)
    leader = "leader" if mode == "vec" else "runner"
    assert [hit.record_id for hit in result.hits] == [leader, paragraph, display]
    assert all(hit.chunk_id and hit.contributions for hit in result.hits)
    weight = result.retrieval_trace["weights"]["vec_section"]
    assert result.retrieval_trace["lists"]["vec_section"] == {"weight": weight, "count": 2}
    assert result.hits[1].rrf_score == pytest.approx(weight / 61)
    if mode == "hybrid":
        assert len(scored) == 40
        assert all(any(text.endswith(body) for text in scored) for body in (_BODY, _DISPLAY))
    else:
        assert not scored


@pytest.mark.parametrize("fault", [
    "missing", "invalid", "stale", "different page", "stale preview", "family", "moved", "denied",
    "quote", "exclude", "link", "notation", "small budget", "weak",
])
def test_dense_section_cannot_bypass_constraints(paths, monkeypatch, fault):
    encoder, _, display = corpus(paths)
    policy = None
    if fault == "denied":
        policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",))
        monkeypatch.setattr(evidence, "_moved_passages", lambda *a, **k: pytest.fail("out-of-scope file read"))
    with db.connect(paths.state_db) as conn:
        chunks = "(SELECT chunk_id FROM search_chunks WHERE record_id=?)"
        if fault == "missing":
            conn.execute(f"DELETE FROM search_embeddings WHERE chunk_id IN {chunks}", (display,))
        elif fault == "invalid":
            conn.execute(f"UPDATE search_embeddings SET vector=zeroblob(8) WHERE chunk_id IN {chunks}", (display,))
        elif fault == "stale":
            conn.execute("UPDATE search_documents SET dependency_hash='changed' WHERE record_id=?", (display,))
        elif fault == "different page":
            conn.execute("UPDATE source_spans SET page_number=2 WHERE id=?", (display,))
        elif fault == "stale preview":
            conn.execute("UPDATE source_spans SET text_preview='obsolete', content_hash='old' WHERE id=?", (display,))
        elif fault in ("moved", "denied"):
            conn.execute("UPDATE sources SET relpath='New.md' WHERE id=1")
    suffix = {"quote": ' "value"', "exclude": " -ignore", "link": " [[Page]]", "notation": " $x_i$"}
    question = "회전 변환의 크기는?" if fault == "weak" else _QUERY + suffix.get(fault, "")
    engine = HybridEngine(paths.state_db, embedder=encoder, policy=policy)
    result = engine.search(
        question, mode="vec", families={"knowledge_unit"} if fault == "family" else None,
        limit=2 if fault == "small budget" else 3, persist=False,
    )
    assert all(hit.family == "knowledge_unit" for hit in result.hits)
    assert result.hits[0].record_id == "leader"


@pytest.mark.parametrize("fault", ["limit", "cap", "floor", "missing", "failed"])
def test_ineligible_section_or_failed_rerank_preserves_original_fusion(paths, monkeypatch, fault):
    # Both section members fall below the ordinary candidate cut. An extra
    # rank-one bonus would even displace the support-adjusted raw winner.
    monkeypatch.setattr("curator.retrieval.engine._CANDIDATE_CAP", 4)
    encoder, _, _ = corpus(paths)
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "UPDATE search_documents SET provenance_json=? WHERE record_id='leader'",
            ('{"support_status":"failed"}',),
        )
    attempts = []

    class Ranker:
        def score(self, query, passages):
            attempts.append(passages)
            raise RuntimeError("failed")

    engine = HybridEngine(
        paths.state_db, {"fuse_cap": 2 if fault == "cap" else 4}, embedder=encoder,
        reranker=Ranker() if fault == "failed" else None,
    )

    def query():
        return engine.search(
            _QUERY, mode="hybrid" if fault in ("missing", "failed") else "vec",
            limit=2 if fault == "limit" else 3, min_score=0.001 if fault == "floor" else 0, persist=False,
        )

    result = query()
    if fault == "failed":
        assert len(attempts) == 1 and any(text.endswith(_DISPLAY) for text in attempts[0])
    # Compare with the identical raw ranking and no section nominations.
    monkeypatch.setattr(dense_sections, "sections", lambda *a: [])
    baseline = query()
    assert result.hits == baseline.hits
    assert result.fallback_mode == baseline.fallback_mode
    assert result.warnings == baseline.warnings
    for trace in (result.retrieval_trace, baseline.retrieval_trace):
        trace.pop("latency_ms")
    assert result.retrieval_trace == baseline.retrieval_trace


def test_second_group_cannot_spend_the_leader_slot(paths, monkeypatch):
    monkeypatch.setattr("curator.retrieval.engine._CANDIDATE_CAP", 4)
    sibling = [span(paths, _BODY, kind="paragraph", source=2), span(paths, _DISPLAY, source=2)]
    encoder, paragraph, display = corpus(paths)
    engine = HybridEngine(paths.state_db, {"fuse_cap": 4}, embedder=encoder)
    result = engine.search(_QUERY, mode="vec", limit=4, persist=False)
    assert result.retrieval_trace["lists"]["vec_section"]["count"] == 2
    assert [hit.record_id for hit in result.hits[1:3]] in (sibling, [paragraph, display])
    assert result.hits[-1].record_id == "runner"


@pytest.mark.parametrize("oversized", [False, True])
def test_private_equation_page_keeps_primary_rank_and_never_splits_a_section(paths, monkeypatch, oversized):
    from curator import search
    from curator.retrieval import model_startup

    # Seven equations plus their paragraph would fit only by spending
    # the private page. Even a smaller group must leave a primary display
    # ahead of the fallback candidates selected later by evidence.py.
    if oversized:
        for j in range(6):
            span(paths, f"$$q_{j}=u$$")
    primary = span(paths, "$$b=e+f$$", source=2)
    encoder, paragraph, display = corpus(paths, distractors=12)
    calls = []

    class Ranker:
        def score(self, query, passages):
            calls.append(len(passages))
            return [2.0 if t == "runner" else float(t.endswith("$$b=e+f$$")) for t in passages]

    monkeypatch.setattr(model_startup, "take", lambda cfg: (encoder, Ranker()))
    reserve = []
    hits = search.query(paths, _QUERY, limit=8, persist=False, _equation_reserve=reserve).hits
    assert len(calls) == 1 and calls[0] > 8
    assert [h.docid for h in hits[:2]] == ["runner", primary]
    assert all(h.docid not in (paragraph, display) for h in hits)
    assert not reserve


@pytest.mark.parametrize("restricted", [False, True])
def test_moved_paragraph_cannot_reserve_a_slot_it_will_lose(paths, monkeypatch, restricted):
    from curator.pipeline import compile as compiler

    encoder, _, _ = corpus(paths)
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE sources SET relpath='New.md' WHERE id=1")
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("Private.md",) if restricted else ())
    looked_up = []

    def resolve(*args):
        looked_up.append(True)
        return {}

    # Both paths pass the pattern. A scoped span still needs the same
    # registered path, unlike a report with separately checked membership.
    monkeypatch.setattr(compiler, "_paths_from_state_db", lambda _: paths)
    monkeypatch.setattr(evidence, "_moved_passages", resolve)
    engine = HybridEngine(paths.state_db, embedder=encoder, policy=policy)
    result = engine.search(_QUERY, mode="vec", limit=3, persist=False)
    assert bool(looked_up) is not restricted
    assert [h.record_id for h in result.hits][:2] == ["leader", "runner"]
