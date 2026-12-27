"""Verify Korean section recovery against independent synthetic source records."""

from dataclasses import replace

import pytest

from curator import curate_yml, db
from curator.retrieval import QueryRequest, evidence
from curator.retrieval.natural import native_sections

from .test_natural_evidence import paths as paths, span


def test_compound_particle_recovers_a_three_term_native_section(paths):
    span(paths, "빛깔 무늬 질감", kind="paragraph")
    display = span(paths, "$$t=a+b$$")
    req = QueryRequest(question="빛깔과 무늬를 질감만으로 구별하려면?", knowledge_mode="search")
    items = native_sections(paths.state_db, req, None, {}, [], {},
                            resolve_moves=lambda _: pytest.fail("unchanged path should not trigger verification"))
    assert display in {i.id for i in items}


@pytest.mark.parametrize("fault", [
    "", "mixed", "duplicate", "tie", "stale", "excluded", "code", "phrase", "exclude", "link", "formula", "long",
])
def test_search_needs_three_independent_concepts_and_a_unique_verified_section(paths, fault):
    # The heading supplies the third concept. Repeating a bilingual label
    # or echoing the heading in the body cannot substitute for a missing term.
    prose = "A vector under rotation."
    if fault == "mixed":
        prose = "회전 uses a vector and a matrix."
    if fault == "duplicate":
        prose = "A vector (벡터) in the model."
    span(paths, prose, kind="code" if fault == "code" else "paragraph")
    display = span(paths, "$$u=Rx$$")
    if fault == "long":
        for n in range(3):
            span(paths, f"$$u={n}x$$")
    if fault == "tie":
        span(paths, prose + " Another note.", source=2, kind="paragraph")
        span(paths, "$$y=Rv$$", source=2)
    if fault == "stale":
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE source_spans SET content_hash='old', text_preview='' WHERE id=?", (display,))
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",)) if fault == "excluded" else None
    suffix = {"phrase": ' "빛깔"', "exclude": " -빛깔", "link": " [[B]]", "formula": " $z+p$"}.get(fault, "")
    subject = "행렬" if fault == "mixed" else "모델"
    req = QueryRequest(question=f"벡터를 회전하면 {subject}은 어떻게 바뀌나?" + suffix, knowledge_mode="search")
    pack = evidence.build_evidence(paths, req, "local", policy=policy)
    assert (display in {i.id for i in pack.items}) == (fault in ("", "mixed"))
    if fault in ("", "mixed"):
        assert pack.retrieval_trace["translated_section_items"] == 2
        assert "original_language_items" not in pack.retrieval_trace
        assert req.english_query_status == "unset"


def test_search_keeps_the_native_derivation_over_a_glossary_candidate(paths):
    span(paths, "벡터 회전 행렬", kind="paragraph")
    native = span(paths, "$$u=Rv$$")
    span(paths, "Rotation matrix and vector", kind="paragraph", source=2)
    other = span(paths, "$$v=Rx$$", source=2)
    req = QueryRequest(question="벡터 회전 행렬", knowledge_mode="search")
    pack = evidence.build_evidence(paths, req, "local")
    assert native in pack.source_span_ids and other not in pack.source_span_ids


@pytest.mark.parametrize("prose, expected", [
    ("Identifiers vector_count rotation2 from an unrelated program.", False),
    ("The vector_count changes under rotation.", False),
    ("A vector under rotation2.", False),
    ("rotation을 적용하면 vector를 얻습니다.", True),
])
def test_glossary_checks_whole_words_after_a_heading_hit(paths, prose, expected):
    # A matching heading can nominate the row in FTS even when neither
    # identifier in the paragraph matches a whole glossary word.
    span(paths, prose, kind="paragraph")
    display = span(paths, "$$u=Rx$$")
    req = QueryRequest(question="벡터를 회전하면 모델은 어떻게 바뀌나?", knowledge_mode="search")
    items = native_sections(paths.state_db, req, None, {}, [], {}, translated=True)
    assert (display in {it.id for it in items}) == expected


@pytest.mark.parametrize("fault", [
    "", "missing", "stale", "changed_body", "old_denied", "new_denied", "old_exists", "heading",
])
def test_scoped_search_verifies_both_sides_of_a_moved_section(paths, monkeypatch, fault):
    from curator import ingest_raw, parsers
    from curator.pipeline import source_spans

    # The registry has followed the move while the indexed spans still
    # name the old note. Neither location alone grants permission to read.
    note = paths.root / "A.md"
    note.write_text("# Model\n\n빛깔 무늬 질감\n\n$$t=a+b$$")
    parsed = parsers.parse(note)
    records = source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    ids = source_spans.store_source_spans(paths.state_db, 1, "Old.md", records)
    for sid, rec in zip(ids, records):
        db.upsert_search_document(
            paths.state_db, record_type="source_span", source_id=1, record_id=sid, title="Model",
            body="$$t=x-y$$" if fault == "changed_body" and sid == ids[-1] else rec.text,
            content_hash="h", dependency_hash="d", provenance={"source_span_ids": [sid]},
        )
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE sources SET content_hash=? WHERE id=1", (parsed.content_hash,))
        if fault == "heading":
            conn.execute("UPDATE source_spans SET section_title='Other' WHERE source_id=1")
    if fault == "missing":
        note.unlink()
    if fault == "stale":
        note.write_text(note.read_text() + "Changed")
    if fault == "old_exists":
        (paths.root / "Old.md").write_text(note.read_text())
    denied = {"old_denied": ("Old.md",), "new_denied": ("A.md",)}.get(fault, ())
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("*.md",), source_exclude=denied)
    if denied:
        monkeypatch.setattr(parsers, "parse", lambda *_: pytest.fail("read outside workspace"))
    req = QueryRequest(question="빛깔과 무늬를 질감만으로 구별하려면?", knowledge_mode="search")
    pack = evidence.build_evidence(paths, req, "local", policy=policy)
    if fault:
        assert not set(ids).intersection(pack.source_span_ids)
    else:
        assert {item.id for item in pack.items} == set(ids)
        assert all(item.locator.relpath == "A.md" for item in pack.items)
        assert all(r["relpath"] == "Old.md" for r in db.get_source_spans_by_ids(paths.state_db, ids))


def test_dense_section_verification_receives_workspace_policy(paths, monkeypatch):
    from curator import config, search
    from curator.retrieval import providers
    from curator.retrieval.engine import EngineResult, HybridEngine

    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",))

    def inspect(engine, *args, **kwargs):
        assert getattr(engine, "policy", None) is policy
        return EngineResult()

    monkeypatch.setattr(config, "load_config", lambda _: {"search": {}})
    monkeypatch.setattr(providers, "build_embedder", lambda *args, **kwargs: None)
    monkeypatch.setattr(HybridEngine, "search", inspect)
    search.query(paths, "빛깔과 무늬를 질감만으로 구별하려면?", mode="vec", persist=False, policy=policy)
