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
    assert display in {i.id for i in native_sections(paths.state_db, req, None, {}, [], {})}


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
