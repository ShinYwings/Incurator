"""A plain-language local search can bring its actual source equation to the answer."""

from dataclasses import replace
from pathlib import Path

import pytest

from curator import config as cfg
from curator import curate_yml, db
from curator.context_service import ContextService
from curator.pipeline.source_spans import _hash
from curator.retrieval import evidence
from curator.retrieval.models import QueryRequest
from curator.retrieval.orchestrator import _context_evidence_block

from .graph_support import support_existing


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cfg.WikiPaths:
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    paths = cfg.WikiPaths(tmp_path)
    db.init_db(paths.state_db)
    with db.connect(paths.state_db) as conn:
        conn.executemany(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) VALUES (?, 'h', 'md', 1, 'now')",
            [("A.md",), ("B.md",)],
        )
    return paths


def span(paths, body, *, source=1, section="s", page=1, kind="equation"):
    sid = db.upsert_source_span(
        paths.state_db, source_id=source, relpath="A.md" if source == 1 else "B.md",
        content_hash=_hash(body), text_preview=body[:200], span_type=kind,
        section_title="Model", toc_id=section, page_number=page,
    )
    db.upsert_search_document(
        paths.state_db, record_type="source_span", source_id=source, record_id=sid,
        title="Model", body=body, content_hash="h", dependency_hash="d",
        provenance={"source_span_ids": [sid]},
    )
    return sid


def claim(paths, *, equation="$$d = x - y$$", role="primary", extra=None, display_only=False, kind="equation"):
    sid = span(paths, equation, kind=kind)
    refs = [sid, *([extra] if extra else [])]
    name = "Signed displacement"
    statement = "$$d=x-y$$" if display_only else "Signed displacement along a line equals $d=x-y$."
    gen = db.create_compiler_generation(paths.state_db, source_id=1, prompt_contract_version="1")
    uid = db.upsert_knowledge_unit(
        paths.state_db, unit_type="equation", canonical_name=name, statement=statement,
        source_id=1, source_span_ids=refs,
    )
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "UPDATE knowledge_units SET generation_id=?,support_status='verified',"
            "formula_status='preserved_in_text' WHERE id=?", (gen, uid),
        )
    db.upsert_claim_support(
        paths.state_db, knowledge_unit_id=uid, source_span_id=sid, support_role=role,
        support_status="verified", evidence_hash=_hash(equation),
    )
    db.publish_compiler_generation(paths.state_db, gen)
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", record_id=uid, source_id=1, title=name,
        body=statement, content_hash="h", dependency_hash="d", projection_path="02_Atoms/ATM.md",
        provenance={"source_span_ids": refs, "support_status": "verified", "formula_status": "preserved_in_text"},
    )
    return sid


QUERY = QueryRequest(question="방향이 있는 변위는 어떻게 구해?", english_query="signed displacement", mode="local")


def graph_hit(paths, refs, *, relation=False, supported=True, description="Signed displacement along an axis."):
    # Neither graph endpoint is a query seed. Only the ranked description
    # connects this English question to the original mathematical evidence.
    name = "Offset"
    owner = db.upsert_graph_entity(
        paths.state_db, canonical_name=name, entity_type="concept",
        description="" if relation else description, source_span_ids=[] if relation else refs,
    )
    if relation:
        other = db.upsert_graph_entity(paths.state_db, canonical_name="Distance", entity_type="concept")
        owner = db.upsert_graph_relation(
            paths.state_db, source_entity_id=owner, target_entity_id=other, relation_type="defines",
            description=description, source_span_ids=refs, lifecycle_status="active",
        )
        if supported:
            support_existing(paths.state_db, owner, refs)
        name = "Offset defines Distance"
    db.upsert_search_document(
        paths.state_db, record_type="graph_relation" if relation else "graph_entity", record_id=owner,
        source_id=1, title=name, body=description, content_hash="h", dependency_hash="d",
        projection_path="graph/" + owner, provenance={"source_span_ids": refs},
    )


@pytest.mark.parametrize("relation", [False, True])
def test_graph_hit_promotes_only_explicitly_cited_displays(paths, relation):
    prose = span(paths, "좌표축에서 두 점의 차이.", kind="paragraph")
    displays = [span(paths, "$$d=x-y$$"), span(paths, "$$x=y+d$$")]
    span(paths, "$$z=x+y$$")
    graph_hit(paths, [prose, *displays], relation=relation)
    pack = evidence.build_evidence(paths, QUERY, "local")
    assert pack.items[0].id.startswith("graph/")
    assert {it.id for it in pack.items[1:]} == set(displays)
    assert all("candidate" in it.title.lower() for it in pack.items[1:])
    assert pack.retrieval_trace["natural_equations"] == {"graph": 2}


def test_relation_promotes_only_the_current_proposition_evidence(paths):
    from curator.retrieval import natural
    from curator.search import SearchHit

    good = claim(paths)
    bad = span(paths, "$$z=x+y$$")
    graph_hit(paths, [bad], relation=True, supported=False)
    with db.connect(paths.state_db) as conn:
        rid = conn.execute("SELECT id FROM graph_relations").fetchone()[0]
        uid = conn.execute("SELECT id FROM knowledge_units").fetchone()[0]
        db.upsert_graph_relation_support(
            paths.state_db, relation_id=rid, knowledge_unit_id=uid, source_span_ids=[good],
            source_lineage_hash="h", conn=conn,
        )
        natural._register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join(text.split()))
        hit = SearchHit(
            "graph/" + rid, title="Offset defines Distance", record_type="graph_relation",
            full_content="Signed displacement along an axis.", docid=rid, source_span_ids=[bad],
        )
        assert natural._graph(conn, hit, None, {}) == []
        current = replace(hit, full_content=hit.title, source_span_ids=[good])
        assert [row.id for row in natural._graph(conn, current, None, {})] == [good]


@pytest.mark.parametrize("relation", [False, True])
def test_duplicate_index_row_cannot_stand_in_for_a_filtered_graph_citation(paths, relation):
    code = span(paths, "~~~text\nexample\n~~~", kind="code")
    display = span(paths, "$$d=x-y$$")
    graph_hit(paths, [code, display], relation=relation)
    # Filtering the code span still leaves two rows in the joined result.
    db.upsert_search_document(
        paths.state_db, doc_id="extra", record_type="source_span", record_id=display,
        source_id=1, body="$$d=x-y$$", content_hash="h", dependency_hash="d",
        provenance={"source_span_ids": [display]},
    )
    pack = evidence.build_evidence(paths, QUERY, "local")
    assert pack.items[0].id.startswith("graph/")
    assert display not in [item.id for item in pack.items]
    assert "natural_equations" not in pack.retrieval_trace


@pytest.mark.parametrize("fault", [
    "inactive", "redirected", "changed", "membership", "weak", "missing", "stale", "section",
    "source", "policy", "code", "oversized", "unsupported format",
])
def test_graph_equations_require_a_current_scoped_citation_group(paths, fault):
    prose = span(paths, "A short observation.", kind="paragraph")
    formula = "$$d=x-y$$" if fault != "oversized" else "$$d=" + "x" * 901 + "$$"
    target = span(paths, formula, source=2 if fault == "source" else 1, section="t" if fault == "section" else "s")
    graph_hit(paths, [prose, target], relation=fault == "inactive",
              description="Signed distance." if fault == "weak" else "Signed displacement.")
    changes = {
        "inactive": "UPDATE graph_relations SET lifecycle_status='retired'",
        "redirected": "UPDATE graph_entities SET resolution_state='redirected'",
        "changed": "UPDATE graph_entities SET description='Unrelated subject'",
        "membership": "UPDATE graph_entities SET source_span_ids='[]'",
        "stale": "UPDATE source_spans SET text_preview='other',content_hash='stale' WHERE span_type='paragraph'",
        "missing": "DELETE FROM source_spans WHERE span_type='paragraph'",
        "unsupported format": "UPDATE sources SET file_type='pdf'",
    }
    if fault in changes:
        with db.connect(paths.state_db) as conn:
            conn.execute(changes[fault])
    if fault == "code":
        span(paths, "~~~md\n" + formula + "\n~~~", kind="code")
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",)) if fault == "policy" else None
    pack = evidence.build_evidence(paths, QUERY, "local", policy=policy)
    assert target not in [it.id for it in pack.items]


def test_graph_suggestion_cannot_displace_verified_exact_claim(paths):
    preferred = claim(paths)
    other = span(paths, "$$z=3$$")
    graph_hit(paths, [other])
    pack = evidence.build_evidence(paths, QUERY, "local")
    assert preferred in [it.id for it in pack.items]
    assert other not in [it.id for it in pack.items]


@pytest.mark.parametrize(("role", "display_only"), [("primary", False), ("formula", False), ("primary", True)])
def test_verified_unit_and_exact_source_reach_the_same_budgeted_answer(paths, role, display_only):
    sid = claim(paths, role=role, display_only=display_only)
    pack = ContextService(paths, None, config={}).context_fetch(QUERY, limit_tokens=1600)
    assert [i["record_id"] for i in pack["items"]] == ["02_Atoms/ATM.md", sid]
    assert pack["items"][0]["support_state"] == "verified"
    assert pack["items"][1]["locator"]["relpath"] == "A.md"
    assert "$$d = x - y$$" in _context_evidence_block(pack["items"])
    trace, = db.list_query_traces(paths.state_db)
    assert trace["retrieval_trace"]["natural_equations"]["supported"] == 1


@pytest.mark.parametrize(
    "fault", ["contextual", "sign", "hash", "path", "discarded", "replaced", "retired", "literal"],
)
def test_no_support_inferred_from_a_pointer_alone(paths, fault):
    sid = claim(paths, equation="$$d=x+y$$" if fault == "sign" else "$$d=x-y$$",
                role="contextual" if fault == "contextual" else "primary")
    changes = {
        "hash": "UPDATE claim_supports SET evidence_hash='stale'",
        "path": "UPDATE source_spans SET relpath='Other/A.md'",
        "discarded": "UPDATE compiler_generations SET status='discarded'",
        "replaced": "UPDATE knowledge_units SET statement='other'",
        "retired": "UPDATE knowledge_units SET retired_at='now'",
    }
    if fault in changes:
        with db.connect(paths.state_db) as conn:
            conn.execute(changes[fault])
    request = replace(QUERY, question="[[Missing]]") if fault == "literal" else QUERY
    pack = evidence.build_evidence(paths, request, "local")
    assert sid not in [it.id for it in pack.items]


def test_mixed_scope_unit_cannot_introduce_a_second_source(paths):
    claim(paths, extra=span(paths, "$$b=z$$", source=2))
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("B.md",))
    assert not evidence.build_evidence(paths, QUERY, "local", policy=policy).items


@pytest.mark.parametrize("graph", [False, True])
def test_equation_supplement_preserves_original_answering_passage(paths, monkeypatch, graph):
    body = "Signed displacement $d=x-y$. Negative values indicate a leftward movement."
    sid = claim(paths, equation=body, kind="paragraph")
    if graph:
        monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [sid]))
        monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {sid: body})
    pack = evidence.build_evidence(paths, QUERY, "local", limit=1 if graph else 2)
    assert [it.id for it in pack.items] == ["02_Atoms/ATM.md", sid]
    assert pack.items[1].text == body
    assert pack.items[1].kind == ("source_span" if graph else "search_hit")


@pytest.mark.parametrize("source_first", [False, True])
def test_recovered_equation_outside_ranked_window_keeps_both_excerpts(paths, monkeypatch, source_first):
    from curator import search

    passage = "Signed displacement. Negative values indicate a leftward movement."
    body = passage + " filler" * 800 + " $d=x-y$"
    sid = claim(paths, equation=body, kind="paragraph")
    ranked = search.query(paths, QUERY.working_query, mode="hybrid", persist=False, hydrate=True)
    ranked.hits.sort(key=lambda h: (h.docid == sid) != source_first)
    monkeypatch.setattr(search, "query", lambda *_args, **_kwargs: ranked)
    pack = evidence.build_evidence(paths, QUERY, "local")
    item, = [it for it in pack.items if it.id == sid]
    assert passage in item.text and "$d=x-y$" in item.text
    assert len(item.text) < 1300
    assert pack.retrieval_trace["natural_equations"]["supported"] == 1


@pytest.mark.parametrize("supported", [True, False])
@pytest.mark.parametrize("display", ["$$d = x - y$$", "$$d =\n x - y$$"])
def test_legacy_duplicate_display_inside_code_is_not_supplemental_evidence(paths, supported, display):
    # Old indexes contain both the fence and a separate equation with the same locator.
    # A longer code block can retain newlines the short display preview collapsed.
    span(paths, "```md\n" + "example " * 30 + "\n" + display + "\n```", kind="code")
    if supported:
        sid = claim(paths)
    else:
        span(paths, "Signed displacement along a line.", kind="paragraph")
        sid = span(paths, "$$d = x - y$$")
    pack = evidence.build_evidence(paths, QUERY, "local")
    assert sid not in [it.id for it in pack.items]


def test_skip_an_overview_without_equations_for_a_strong_independent_paragraph(paths):
    overview = span(paths, "Gaussian radius", kind="heading_section", section="intro")
    span(paths, "Gaussian radius decay depends on width.", kind="paragraph")
    target = span(paths, "$$r=x^2$$")
    span(paths, "```md\n$$r=x^2$$\n```", section="other", kind="code")
    pack = evidence.build_evidence(paths, QueryRequest(question="Gaussian radius"), "local")
    assert pack.items[0].id == overview
    assert target in [it.id for it in pack.items]


def test_korean_prose_leads_a_small_cited_section_group(paths):
    prose = span(paths, "잔차의 크기와 거리의 제곱에 따라 가중치를 줄인다.", kind="paragraph")
    targets = {span(paths, "$$r=x-y$$"), span(paths, "$$w=1/r^2$$")}
    span(paths, "$$x=0$$", source=2)
    span(paths, "$$q=0$$", section="other")
    span(paths, "$$y=0$$", page=2)
    request = QueryRequest(question="잔차 크기 거리 가중치 어떻게 줄여?", mode="local")
    pack = ContextService(paths, None, config={}).context_fetch(request, limit_tokens=1600)
    assert pack["items"][0]["record_id"] == prose
    assert {it["record_id"] for it in pack["items"][1:]} == targets
    assert all("candidate" in it["summary"].lower() for it in pack["items"][1:])
    assert set(pack["source_span_ids"]) == {prose, *targets}


@pytest.mark.parametrize("size", [5, 8])
def test_compact_derivation_uses_both_original_and_translated_terms(paths, size):
    # The first hit explains the English terms but misses the question's subject.
    overview = span(paths, "Weighted residual", section="intro", kind="paragraph")
    decoy = span(paths, "$$s=0$$", section="intro")
    prose = span(paths, "거리와 편차를 이용한 residual model.", kind="paragraph")
    targets = {span(paths, f"$$r_{i}=d_{i}-m$$") for i in range(size)}
    request = QueryRequest(question="거리의 편차가 가중치에 미치는 영향은?", english_query="weighted residual")
    pack = evidence.build_evidence(paths, request, "local")
    assert pack.items[0].id == overview
    assert prose in [it.id for it in pack.items]
    assert {it.id for it in pack.items if "candidate" in it.title.lower()} == targets
    assert decoy not in [it.id for it in pack.items]
    assert pack.retrieval_trace["natural_equations"] == {"section": size}


@pytest.mark.parametrize("fault", ["weak", "negated", "count", "length", "stale", "policy", "pdf"])
def test_compact_derivation_declines_weak_or_incomplete_sections(paths, fault):
    span(paths, "Distance weighted residual model.", kind="paragraph")
    padding = "x" * 180 if fault == "length" else "m"
    for i in range(9 if fault == "count" else 5):
        sid = span(paths, f"$$r_{i}=d_{i}-{padding}$$")
    with db.connect(paths.state_db) as conn:
        if fault == "stale":
            conn.execute("UPDATE search_documents SET body='$$stale$$' WHERE record_id=?", (sid,))
        elif fault == "pdf":
            conn.execute("UPDATE sources SET file_type='pdf'")
    policy = None
    if fault == "policy":
        policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",))
    question = {"weak": "weighted residual", "negated": "-distance weighted residual"}.get(
        fault, "distance weighted residual",
    )
    request = QueryRequest(question=question, english_query="weighted residual")
    pack = evidence.build_evidence(paths, request, "local", policy=policy)
    assert all("candidate" not in it.title.lower() for it in pack.items)


@pytest.mark.parametrize("ambiguous", [False, True])
def test_unique_prose_symbol_disambiguates_a_large_section(paths, ambiguous):
    prose = span(paths, "Gaussian radius depends on the local scale $r_i$.", kind="paragraph")
    target = span(paths, "$$r_{i}=A+B$$")
    for i in range(6):
        span(paths, f"$$z_{i}=x-y$$")
    if ambiguous:
        span(paths, "$$r_i=C+D$$")
    pack = evidence.build_evidence(paths, QueryRequest(question="What determines the Gaussian radius?"), "local")
    assert [it.id for it in pack.items] == ([prose] if ambiguous else [prose, target])


@pytest.mark.parametrize(("symbol", "expression"), [
    ("r_i", r"z_i=x^2\label{r_i}"),
    ("color_i", r"\text{color_i}=x^2"),
    (r"\text{color_i}", r"\text{color_i}=x^2"),
])
def test_tex_annotations_are_not_symbol_selectors(paths, symbol, expression):
    prose = span(paths, "Gaussian radius decay $" + symbol + "$.", kind="paragraph")
    for equation in ("y=0", "z=0", "w=0", expression):
        span(paths, "$$" + equation + "$$")
    pack = evidence.build_evidence(paths, QueryRequest(question="Gaussian radius"), "local")
    assert [it.id for it in pack.items] == [prose]


@pytest.mark.parametrize("fault", ["weak", "oversized", "stale", "too many", "code", "explicit"])
def test_section_association_requires_relevant_unambiguous_complete_evidence(paths, fault):
    span(paths, "Gaussian radius decay", kind="code" if fault == "code" else "paragraph")
    eq = span(paths, "$$x=" + ("y" * 1000 if fault == "oversized" else "z") + "$$")
    if fault == "stale":
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE search_documents SET body='$$z=q$$' WHERE record_id=?", (eq,))
    if fault == "too many":
        for i in range(10):
            span(paths, f"$$u={i}$$")
    q = "radius" if fault == "weak" else "Gaussian radius"
    if fault == "explicit":
        q = "[[A#Model]] Gaussian radius"
    pack = evidence.build_evidence(paths, QueryRequest(question=q), "local")
    assert all("candidate" not in it.title.lower() for it in pack.items)


@pytest.mark.parametrize("fault", ["", "changed", "old", "symlink", "scope", "heading", "duplicate", "stub"])
def test_moved_source_requires_current_unique_structural_proof(paths, fault):
    from curator import ingest_raw, parsers
    from curator.pipeline import source_spans

    text = "# Model\n\nSigned displacement for a straight line.\n\n$$d = x - y$$"
    if fault == "duplicate":
        text += "\n\n$$d = x - y$$"
    note = paths.root / "A.md"
    note.write_text(text)
    parsed = parsers.parse(note)
    records = source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    ids = source_spans.store_source_spans(paths.state_db, 1, "Old.md", records)
    for sid, rec in zip(ids, records):
        db.upsert_search_document(
            paths.state_db, record_type="source_span", source_id=1, record_id=sid,
            title="Model", body=rec.text, content_hash="h", dependency_hash="d",
            provenance={"source_span_ids": [sid]},
        )
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE sources SET content_hash=?, is_reference=? WHERE id=1",
                     (parsed.content_hash, int(fault == "stub")))
        if fault == "heading":
            conn.execute("UPDATE source_spans SET section_title='Different'")
    if fault == "old":
        (paths.root / "Old.md").write_text(text)
    if fault == "changed":
        note.write_text(text + "Changed.")
    if fault == "symlink":
        target = paths.root / "Other.md"
        note.rename(target)
        note.symlink_to(target)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("Old.md",)) if fault == "scope" else None
    pack = evidence.build_evidence(paths, QUERY, "local", policy=policy)
    if fault:
        assert not pack.retrieval_trace.get("natural_equations")
    else:
        assert ids[-1] in [item.id for item in pack.items]
        assert all(item.locator.relpath == "A.md" for item in pack.items if item.id in ids)
        assert db.get_source_spans_by_ids(paths.state_db, ids)[0]["relpath"] == "Old.md"


NATIVE = replace(QUERY, question="공간에서 직선과 평면의 관계를 알려줘")


def test_translated_question_keeps_supported_match_and_native_section(paths):
    # A correct atomic identity may only be a special case of the note's derivation.
    exact = claim(paths)
    prose = span(paths, "공간 직선과 평면의 관계", source=2, kind="paragraph")
    display = span(paths, "$$a x+b y+c z+d=0$$", source=2)
    pack = evidence.build_evidence(paths, NATIVE, "local")
    ids = [it.id for it in pack.items]
    assert ids[1:4] == [exact, prose, display]
    assert set([exact, prose, display]) <= set(pack.source_span_ids)


@pytest.mark.parametrize("fault", ["weak", "stale", "policy", "literal", "excluded", "phrase", "fence"])
def test_native_lookup_does_not_reinterpret_restricted_queries_or_leak(paths, fault):
    claim(paths)
    body = "공간의 평면" if fault == "weak" else "공간 직선과 평면의 관계"
    span(paths, body, source=2, kind="paragraph")
    display = span(paths, "$$z=xy$$", source=2)
    if fault == "stale":
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE source_spans SET text_preview='',content_hash='old' WHERE source_id=2 AND span_type='paragraph'")
    if fault == "fence":
        span(paths, "```text\n" + body + "\n```", source=2, kind="code")
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("B.md",)) if fault == "policy" else None
    suffix = {"literal": " $r=t+2$", "excluded": " -평면", "phrase": ' "다른 내용"'}.get(fault, "")
    pack = evidence.build_evidence(paths, replace(NATIVE, question=NATIVE.question + suffix), "local", policy=policy)
    assert display not in pack.source_span_ids


def test_prose_only_overview_does_not_consume_a_native_equation_slot(paths):
    claim(paths)
    span(paths, "관계 공간 평면 직선 그림", source=2, section="overview", kind="paragraph")
    targets = []
    for i in range(2):
        span(paths, f"공간 평면 직선 {i}", source=2, section=str(i), kind="paragraph")
        targets.append(span(paths, f"$$x={i}$$", source=2, section=str(i)))
    pack = evidence.build_evidence(paths, NATIVE, "local")
    assert set(targets) <= set(pack.source_span_ids)


def test_empty_translation_still_allows_native_evidence(paths):
    prose = span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    display = span(paths, "$$a+b=0$$")
    pack = evidence.build_evidence(paths, NATIVE, "local")
    assert [it.id for it in pack.items] == [prose, display]


@pytest.mark.parametrize("unavailable", ["paragraph", "display"])
def test_native_lookup_cannot_supersede_stale_graph_evidence(paths, monkeypatch, unavailable):
    claim(paths)
    text = "공간 직선과 평면의 관계"
    prose = span(paths, text, source=2, kind="paragraph")
    display = span(paths, "$$a+b=0$$", source=2)
    db.upsert_graph_entity(
        paths.state_db, canonical_name="Signed", entity_type="concept", source_span_ids=[prose, display],
    )
    stale = prose if unavailable == "paragraph" else display
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {
        sid: body for sid, body in [(prose, text), (display, "$$a+b=0$$")] if sid != stale
    })
    pack = evidence.build_evidence(paths, NATIVE, "local")
    assert [it.evidence_status for it in pack.items if it.id == stale] == ["stale"]
    assert "original_language_items" not in pack.retrieval_trace


def test_native_expansion_does_not_fill_the_pack_with_weaker_unrelated_equations(paths):
    claim(paths)
    span(paths, "공간 평면 직선 관계", source=2, section="answer", kind="paragraph")
    answer = span(paths, "$$x=5$$", source=2, section="answer")
    span(paths, "공간 평면 직선", source=2, section="incidental", kind="paragraph")
    extra = span(paths, "$$y=7$$", source=2, section="incidental")
    pack = evidence.build_evidence(paths, NATIVE, "local")
    assert answer in pack.source_span_ids
    assert extra not in pack.source_span_ids


def test_long_native_input_cannot_overflow_sqlite_expression_depth(paths, monkeypatch):
    from curator.retrieval import lexical

    preferred = claim(paths)
    original = lexical.lexical_search

    def bounded(path, raw, **kwargs):
        assert len(raw.split()) <= 64
        return original(path, raw, **kwargs)

    monkeypatch.setattr(lexical, "lexical_search", bounded)
    question = " ".join(chr(0xAC00 + i) + "글" for i in range(502))
    pack = evidence.build_evidence(paths, replace(NATIVE, question=question), "local")
    assert preferred in pack.source_span_ids


@pytest.mark.parametrize("unlocated", ["formula", "definition", "neither"])
def test_file_only_evidence_cannot_supply_a_section_or_title(paths, unlocated):
    import json

    formula = claim(paths, kind="heading_section")
    definition = span(paths, "$d$ denotes the displacement.", kind="heading_section")
    if unlocated != "neither":
        sid = formula if unlocated == "formula" else definition
        with db.connect(paths.state_db) as conn:
            conn.execute(
                "UPDATE search_documents SET title='A.md',provenance_json=? WHERE record_id=?",
                (json.dumps({"file_only": True, "source_span_ids": [sid]}), sid),
            )
    pack = evidence.build_evidence(paths, QUERY, "local")
    item = next(it for it in pack.items if it.id == formula)
    assert item.title == ("Source equation — A.md" if unlocated == "formula" else "Source equation — Model")
    assert bool(evidence._definition(paths.state_db, item)) == (unlocated == "neither")


def _fallback_request():
    return QueryRequest(
        question="두 물체의 상대적인 변위는 어떻게 정하나요?",
        english_query="두 물체의 상대적인 변위는 어떻게 정하나요",
        english_query_status="fallback", mode="local",
    )


@pytest.mark.parametrize("fault", ["", "conflict", "multiple", "drift", "negated", "quoted", "translated"])
def test_cross_language_graph_nomination_requires_one_current_display(paths, monkeypatch, fault):
    from curator import search

    request = _fallback_request()
    sid = span(paths, "$$d=x-y$$")
    other = span(paths, "$$a=x+y$$")
    graph_hit(paths, [sid, other] if fault == "multiple" else [sid])
    ranked = search.query(paths, QUERY.working_query, mode="hybrid", persist=False, hydrate=True)
    lead = next(h for h in ranked if h.record_type == "graph_entity")
    if fault == "conflict":
        second = db.upsert_graph_entity(
            paths.state_db, canonical_name="Second", entity_type="concept",
            description="Another relation.", source_span_ids=[other],
        )
        ranked.hits = [lead, replace(lead, title="Second", docid=second, full_path="graph/" + second,
                                     full_content="Another relation.", source_span_ids=[other])]
    else:
        ranked.hits = [lead]
    if fault == "drift":
        lead.full_content += " old"
    if fault in ("negated", "quoted"):
        request = replace(request, question=request.question + (' "거리"' if fault == "quoted" else " -거리"))
    if fault == "translated":
        request = replace(request, english_query_status="derived")
    monkeypatch.setattr(search, "query", lambda *a, **kw: ranked)
    pack = evidence.build_evidence(paths, request, "local")
    assert (sid in [item.id for item in pack.items]) == (not fault)


@pytest.mark.parametrize("fault", ["", "different", "mixed", "replaced", "inline", "stale", "code", "lex", "broken", "primary", "blank", "null", "dict"])
def test_second_page_only_supplies_proven_same_note_formulas(paths, monkeypatch, fault):
    from curator import search

    body = "A paragraph on signed displacement."
    first = span(paths, body, kind="code" if fault == "code" else "paragraph",
                 source=2 if fault == "different" else 1)
    extra = span(paths, "A different owner.", kind="paragraph", source=2) if fault == "mixed" else None
    sid = claim(paths, extra=extra)
    ranked = search.query(paths, QUERY.working_query, mode="hybrid", persist=False, hydrate=True)
    ku = next(h for h in ranked if h.record_type == "knowledge_unit")
    with db.connect(paths.state_db) as conn:
        if fault == "broken":
            conn.execute("UPDATE knowledge_units SET source_span_ids='not-json'")
        if fault == "inline":
            conn.execute("UPDATE knowledge_units SET unit_type='claim'")
        if fault == "replaced":
            conn.execute("UPDATE knowledge_units SET statement='another claim'")
        if fault == "stale":
            conn.execute("UPDATE source_spans SET content_hash='stale', text_preview='new' WHERE id=?", (first,))
    first_hit = search.SearchHit("L1", docid=first, title="Model", record_type="source_span",
                                 full_content=body, source_span_ids=[first])
    # The tail also shares a path with a visible hit. It must not rename
    # that hit, take a primary slot or escape into trace diagnostics.
    filler = [search.SearchHit("page" + str(i), docid="id" + str(i), full_content="Other.") for i in range(7)]
    if fault in {"null", "dict"}:
        ku.source_span_ids = None if fault == "null" else [{}]
    if fault in {"primary", "blank"}:
        body2 = "$$a=b+c$$" if fault == "primary" else "$$a=b\n\n+c$$"
        primary = span(paths, body2)
        filler[-1] = search.SearchHit("L1", docid=primary, record_type="source_span",
                                      full_content=body2, source_span_ids=[primary])
    ku.full_path = filler[0].full_path
    from curator.retrieval.engine import EngineHit, EngineResult, HybridEngine

    limits = []

    def once(*args, **kwargs):
        limits.append(kwargs["limit"])
        hits = [
            EngineHit(
                f"DOC-{h.record_type}-{h.docid}", h.record_type, h.docid, full_path=h.full_path,
                title=h.title, full_content=h.full_content, source_span_ids=h.source_span_ids,
                support_status=h.support_status, formula_status=h.formula_status, truth_status=h.truth_status,
            ) for h in [first_hit, *filler, ku]
        ]
        return EngineResult(
            hits=hits[:limits[-1]],
            fallback_mode="lex" if fault == "lex" else "",
            retrieval_trace={"fused": [{"doc_id": "id" + str(i)} for i in range(limits[-1])]},
        )

    monkeypatch.setattr(HybridEngine, "search", once)
    pack = evidence.build_evidence(paths, _fallback_request(), "local")
    items = [i.id for i in pack.items]
    assert (sid in items) == (not fault)
    assert items[0] == first and "page0" in items and ku.docid not in items
    assert len(items) == (8 if fault else 9)
    assert limits == [16] and len(pack.retrieval_trace["fused"]) == 8


def test_native_fallback_is_independent_of_question_mark(paths):
    from curator.retrieval.natural import native_sections

    span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    display = span(paths, "$$d=x+y$$")
    for ending in ("", "?"):
        req = replace(NATIVE, question=NATIVE.question + ending, english_query=NATIVE.question,
                      english_query_status="fallback")
        assert display in {i.id for i in native_sections(paths.state_db, req, None, {}, [], {})}


@pytest.mark.parametrize("reason", ["policy", "stale", "tail_policy"])
def test_hidden_page_cannot_fill_a_filtered_primary_slot(paths, monkeypatch, reason):
    from curator.retrieval.engine import EngineHit, EngineResult, HybridEngine

    allowed = span(paths, "Local paragraph.", kind="paragraph")
    denied = span(paths, "Other workspace.", kind="paragraph", source=2)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("B.md",))
    first = EngineHit("first", "source_span", denied, full_path="B", source_span_ids=[denied])
    tail = EngineHit("tail", "source_span", allowed, full_path="A", source_span_ids=[allowed])
    if reason == "stale":
        first = replace(first, record_type="community_report", record_id="REP-obsolete", source_span_ids=[allowed])
    if reason == "tail_policy":
        first, tail = tail, first

    monkeypatch.setattr(HybridEngine, "search", lambda *a, **kw: EngineResult(hits=[first, tail][:kw["limit"]]))
    pack = evidence.build_evidence(paths, _fallback_request(), "local", policy=policy, limit=1)
    assert [it.id for it in pack.items] == ([allowed] if reason == "tail_policy" else [])
    assert pack.omitted_counts.get("policy_excluded", 0) == int(reason == "policy")


@pytest.mark.parametrize("with_claim", [False, True])
@pytest.mark.parametrize("display", ["$$b=e+f$$", "$$b=" + "e+" * 800 + "f$$"], ids=["short", "clipped"])
def test_native_fallback_keeps_the_primary_display_ahead_of_secondary_sections(paths, monkeypatch, with_claim, display):
    from curator import search

    first = span(paths, "First paragraph.", kind="paragraph")
    primary = span(paths, display)
    other = span(paths, "공간 직선과 평면의 관계", source=2, kind="paragraph")
    secondary = span(paths, "$$a=b+c$$", source=2)
    req = replace(NATIVE, english_query=NATIVE.question, english_query_status="fallback")
    hits = [
        search.SearchHit("L1", docid=sid, record_type="source_span", full_content=body, source_span_ids=[sid])
        for sid, body in [(first, "First paragraph."), (primary, display)]
    ]
    prefix = [first]
    if with_claim:
        prefix.append(claim(paths))
        ranked = search.query(paths, QUERY.working_query, mode="hybrid", persist=False, hydrate=True)
        hits.append(next(h for h in ranked if h.record_type == "knowledge_unit"))
    monkeypatch.setattr(search, "query", lambda *a, **kw: search.SearchResults(hits=hits))
    pack = evidence.build_evidence(paths, req, "local")
    expected = prefix + [primary, other, secondary]
    assert [it.id for it in pack.items[:len(expected)]] == expected


def test_missing_ranked_document_cannot_shift_a_later_hit_onto_the_first_page(paths, monkeypatch):
    from curator.retrieval import fusion, providers

    # The leading document vanishes between fusion and hydration. Even
    # when ranking falls back to RRF its empty slot belongs to page one.
    monkeypatch.setattr(providers, "build_embedder", lambda *a, **kw: None)
    monkeypatch.setattr(providers, "build_reranker", lambda *a, **kw: None)
    tail = span(paths, "ordinary second-page note", kind="paragraph")
    with db.connect(paths.state_db) as conn:
        doc = conn.execute("SELECT doc_id FROM search_documents WHERE record_id=?", (tail,)).fetchone()[0]
    monkeypatch.setattr(fusion, "rrf_fuse", lambda *a, **kw: [
        fusion.FusedHit("removed-by-reindex", 0.8, 1), fusion.FusedHit(doc, 0.6, 2),
    ])
    pack = evidence.build_evidence(paths, _fallback_request(), "local", limit=1)
    assert not pack.items


@pytest.mark.parametrize("fault", ["", "tie", "other", "repeated", "file", "stale", "excluded", "phrase"])
def test_derived_section_needs_distinct_heading_and_body_proof(paths, fault):
    from curator.retrieval.models import EvidenceItem
    from curator.retrieval.natural import native_sections

    # Only the heading contains the third independent subject term.
    source = span(paths, "Kernel overview", section="intro", kind="paragraph")
    first = EvidenceItem("hit", "search_hit", "", "Overview", source_span_ids=[source])
    prose = "Kernel shift in this example" + (" model" if fault == "repeated" else "")
    span(paths, prose, kind="paragraph", source=2 if fault == "other" else 1)
    sid = span(paths, "$$u=x+y$$", source=2 if fault == "other" else 1)
    if fault == "tie":
        span(paths, prose + " elsewhere", section="r", kind="paragraph")
        span(paths, "$$v=x-y$$", section="r")
    if fault in ("file", "stale"):
        with db.connect(paths.state_db) as conn:
            if fault == "file":
                conn.execute("""UPDATE search_documents SET provenance_json='{"file_only":true}'
                                WHERE record_id=?""", (sid,))
            else:
                conn.execute("UPDATE source_spans SET text_preview='',content_hash='old' WHERE id=?", (sid,))
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("A.md",)) if fault == "excluded" else None
    req = replace(NATIVE, english_query='kernel shift model' + (' "test"' if fault == "phrase" else ""),
                  english_query_status="derived")
    items = native_sections(paths.state_db, req, policy, {}, [first], {}, translated=True)
    assert (sid in {item.id for item in items}) == (not fault)


@pytest.mark.parametrize("fault", ["", "unquoted", "uncited"])
def test_complete_native_group_can_confirm_a_primary_quote(paths, fault):
    from curator.retrieval.models import EvidenceItem
    from curator.retrieval.natural import native_sections

    span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    displays = [span(paths, f"$$d = x + {i}$$") for i in range(8)]
    first = EvidenceItem("hit", "search_hit", "", "text" if fault == "unquoted" else "see $$d = x + 3$$",
                         source_span_ids=[] if fault == "uncited" else [displays[3]])
    primary = [first, EvidenceItem("extra", "search_hit", "", "$$a=b$$")]
    items = native_sections(paths.state_db, replace(NATIVE, english_query_status="derived"), None, {}, primary, {})
    assert len(items) == (0 if fault else 9)


@pytest.mark.parametrize("formula", ["$$z=q+r$$", "$$z=" + "q+" * 800 + "r$$"], ids=["short", "clipped"])
def test_extra_slot_cannot_hide_an_independent_ranked_display(paths, monkeypatch, formula):
    from curator import search

    span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    displays = [span(paths, f"$$d = x + {i}$$") for i in range(8)]
    other = span(paths, "$$x=2y$$", section="unrelated")
    graph_hit(paths, [other])
    with db.connect(paths.state_db) as conn:
        ent = conn.execute("SELECT * FROM graph_entities").fetchone()
    ranked = span(paths, formula, section="ranked")
    hits = [
        search.SearchHit("01", docid="KNU-ranked", record_type="knowledge_unit", source_span_ids=[displays[3]],
                         full_content="see $$d = x + 3$$", support_status="unchecked"),
        search.SearchHit("02", docid=ent["id"], record_type="graph_entity", source_span_ids=[other],
                         title=ent["canonical_name"], full_content=ent["description"]),
        search.SearchHit("03", docid=ranked, record_type="source_span", source_span_ids=[ranked],
                         full_content=formula),
    ]
    monkeypatch.setattr(search, "query", lambda *a, **kw: search.SearchResults(hits=hits))
    pack = evidence.build_evidence(paths, replace(NATIVE, english_query_status="derived"), "local")
    assert ranked in [it.id for it in pack.items[:12]]


def test_translated_section_trace_does_not_credit_original_language(paths, monkeypatch):
    from curator import search

    top = span(paths, "Kernel overview", section="intro", kind="paragraph")
    span(paths, "Kernel shift in this example", kind="paragraph")
    display = span(paths, "$$u=x+y$$")
    hit = search.SearchHit("01", docid=top, record_type="source_span", full_content="Kernel overview",
                           source_span_ids=[top])
    monkeypatch.setattr(search, "query", lambda *a, **kw: search.SearchResults(hits=[hit]))
    req = replace(NATIVE, english_query="kernel shift model", english_query_status="derived")
    pack = evidence.build_evidence(paths, req, "local")
    assert display in pack.source_span_ids
    assert "original_language_items" not in pack.retrieval_trace
    assert pack.retrieval_trace["translated_section_items"] == 2


def test_search_cli_no_startup_even_for_empty_invalid_or_forbidden(paths, monkeypatch):
    import json
    from unittest.mock import Mock

    from typer.testing import CliRunner

    from curator import cli, llm, query
    from curator.retrieval import model_startup, providers

    # Even a rejected or empty call cannot silently trigger a hybrid retry.
    forbidden = Mock(side_effect=AssertionError("unexpected expensive operation"))
    for mod, name in (
        (llm, "build_client"), (model_startup, "begin"), (query, "derive_search_query"),
        (providers, "build_embedder"), (providers, "build_reranker"), (evidence, "_entity_evidence"),
    ):
        monkeypatch.setattr(mod, name, forbidden)
    monkeypatch.setattr(cli, "_plugin_paths", lambda _: paths)
    runner = CliRunner()

    def fetch(question, mode="search"):
        result = runner.invoke(cli.app, [
            "plugin", "context", "fetch", "--query", question, "--knowledge-mode", mode,
        ])
        assert result.stdout, result.output
        forbidden.assert_not_called()
        return json.loads(result.stdout)

    policy, digest = curate_yml.resolve_curate_policy(None)
    policy = replace(policy, source_exclude=("B.md",))
    monkeypatch.setattr(curate_yml, "resolve_curate_policy", lambda _: (policy, digest))
    sid = span(paths, "Residual learning skips layers.", kind="paragraph")
    denied = span(paths, "Residual learning.", source=2, kind="paragraph")
    graph_hit(paths, [sid], description="Residual learning.")
    pack = fetch("residual learning")
    assert pack["ok"] and pack["route"] == "local"
    assert [i["record_id"] for i in pack["items"]] == [sid]
    assert denied not in str(pack)
    trace = db.get_query_trace(paths.state_db, pack["trace_id"])["retrieval_trace"]["context_service"]
    assert trace["knowledge_mode"] == "search" and trace["derivation"]["status"] == "unset"
    assert fetch("xyzzy")["items"] == []
    assert not fetch("residual", "off")["ok"]
    policy = replace(policy, allowed_routes=frozenset({"global"}))
    rejected = fetch("residual")
    assert not rejected["ok"] and "local" in rejected["error"]


def test_search_recovers_korean_section_without_faking_translation(paths):
    from curator.retrieval.natural import native_sections

    span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    display = span(paths, "$$d=x+y$$")
    req = QueryRequest(question=NATIVE.question, knowledge_mode="search")
    assert display in {i.id for i in native_sections(paths.state_db, req, None, {}, [], {})}
    pack = ContextService(paths).context_fetch(req)
    assert display in pack["source_span_ids"]
    assert not any("entity seeding" in w for w in pack["warnings"])


def test_native_nomination_does_not_scan_every_span(paths, monkeypatch):
    from contextlib import contextmanager

    from curator.retrieval.natural import native_sections

    span(paths, "공간 직선과 평면의 관계", kind="paragraph")
    span(paths, "직선과 평면의 관계", kind="paragraph")
    display = span(paths, "$$d=x+y$$")
    connect = db.connect
    queries = []

    @contextmanager
    def traced(path):
        with connect(path) as conn:
            conn.set_trace_callback(queries.append)
            yield conn

    monkeypatch.setattr(db, "connect", traced)
    assert display in {i.id for i in native_sections(paths.state_db, NATIVE, None, {}, [], {})}
    nomination, = [sql for sql in queries if "WHERE d.doc_id IN" in sql]
    with connect(paths.state_db) as conn:
        from curator.retrieval.notation import _register_code_guard

        _register_code_guard(conn)
        conn.create_function("collapsed", 1, str)
        plan = [row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + nomination)]
    assert "SCAN s" not in plan


@pytest.mark.parametrize("mode, intent, route", [
    ("research", "lookup", "local"), ("research", "synthesis", "global"),
    ("discovery", "lookup", "explore"),
])
def test_deep_mode_reserves_ranked_originals_and_keeps_derived_evidence(paths, monkeypatch, mode, intent, route):
    from contextlib import nullcontext

    from curator import llm, plugin_api, query
    from curator.retrieval.models import DerivedQuery

    # The report cites a distracting source first. A graph citation alone
    # is insufficient. The ranked passage must contain the original text.
    first = span(paths, "A separate observation.", kind="paragraph")
    text = "Signed displacement retains direction."
    sid = span(paths, text, kind="paragraph", source=2, page=17)
    graph_hit(paths, [first, sid], relation=True)
    report = db.upsert_community_report(
        paths.state_db, community_key="group", title="Signed displacement", full_content="Interpretation.",
        source_span_ids=[first, sid],
    )
    monkeypatch.setattr(llm, "build_client", lambda _: nullcontext(object()))
    monkeypatch.setattr(query, "derive_search_query", lambda *args: DerivedQuery("signed displacement", True, intent))
    pack = plugin_api.fetch_context(paths, query_text=QUERY.question, knowledge_mode=mode, max_items=2)
    assert pack["ok"] and pack["route"] == route
    original, derived = pack["items"]
    assert original["record_id"] == sid and original["text"] == text
    assert original["source_span_ids"] == [sid] and original["locator"]["relpath"] == "B.md"
    assert original["locator"]["page_number"] == 17
    assert original["record_id"] != derived["record_id"]
    if route != "local":
        assert report in pack["community_report_ids"]


def test_discovery_honors_policy_and_discloses_missing_support(paths, monkeypatch):
    secret = span(paths, "Signed displacement.", source=2, kind="paragraph")
    graph_hit(paths, [secret], relation=True)
    policy, digest = curate_yml.resolve_curate_policy(None)
    policy = replace(policy, source_exclude=("B.md",), exploration_enabled=False)
    monkeypatch.setattr(curate_yml, "resolve_curate_policy", lambda _: (policy, digest))
    req = replace(QUERY, mode="auto", intent="discovery", knowledge_mode="discovery")
    pack = ContextService(paths).context_fetch(req)
    assert pack["route"] == "local" and secret not in str(pack)
    assert any("explor" in w for w in pack["warnings"])
    assert any("primary" in w for w in pack["warnings"])
    policy = replace(policy, allowed_routes=frozenset({"explore"}))
    assert not ContextService(paths).context_fetch(req)["ok"]


def test_discovery_two_slots_pair_a_passage_with_a_relevant_report(paths):
    from curator.pipeline import synthesis

    unrelated = span(paths, "Unrelated note.", kind="paragraph")
    sid = span(paths, "Signed displacement retains direction.", kind="paragraph", source=2, page=17)
    second = span(paths, "Signed displacement measures an offset.", kind="paragraph", source=2, page=18)
    graph_hit(paths, [unrelated], relation=True)
    report = db.upsert_community_report(
        paths.state_db, community_key="group", title="Signed displacement", full_content="Interpretation.",
        source_span_ids=[sid, second],
    )
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(paths.state_db))
    generic = db.upsert_synthesis_node(
        paths.state_db, title="Unrelated", statement="Other topic",
        dependency_hash=synthesis.layer_dependency_hash(digest, 1),
        community_report_ids=[report], source_span_ids=[unrelated],
    )
    req = replace(QUERY, mode="auto", knowledge_mode="discovery")
    pack = ContextService(paths).context_fetch(req, max_items=2)
    first, connection = pack["items"]
    assert first["record_id"] in {sid, second}
    assert connection["record_id"] == report
    assert {generic, sid, second} - {first["record_id"]} <= {it["item_id"] for it in pack["next"]}


@pytest.mark.parametrize("trigram", [True, False])
@pytest.mark.parametrize("word", ["RANSAC에서", "RANSAC란?", "3DGS의"])
def test_search_particle_preserves_raw_query_under_either_tokenizer(paths, monkeypatch, trigram, word):
    identifier = "3DGS" if word.startswith("3DGS") else "RANSAC"
    sid = span(paths, f"The {identifier} algorithm.", kind="paragraph")
    fts = db.fts_search
    seen = []

    def one_table(path, match, **kw):
        if kw["trigram"] != trigram:
            return []
        seen.append(match)
        return fts(path, match, **kw)

    monkeypatch.setattr(db, "fts_search", one_table)
    pack = evidence.build_evidence(paths, QueryRequest(question=word, knowledge_mode="search"), "local")
    # Check actual MATCH terms, since an unbounded substring scan on a miss
    # could otherwise conceal a failure on one of the two tokenizers.
    assert len(seen) == 1 and word.strip("?") in seen[0] and seen[0].count(identifier) == 2
    assert pack.source_span_ids == [sid]


@pytest.mark.parametrize("question", [
    '"RANSAC란"', "RANSAC에서 -bias", "-RANSAC란", "[[Note]] RANSAC에서", "$x+y$ RANSAC에서",
    "RANSAC그래프", "공간에서", "X는",
])
def test_search_identifier_guard_keeps_constraint_and_unknown_suffixes(paths, monkeypatch, question):
    from curator import search

    calls = []

    def lookup(paths, q, **kw):
        calls.append((q, kw["literal_question"]))
        return search.SearchResults(hits=[])

    monkeypatch.setattr(search, "query", lookup)
    evidence.build_evidence(paths, QueryRequest(question=question, knowledge_mode="search"), "local")
    assert calls == [(question, question)]


@pytest.mark.parametrize("question,prefer_body", [
    ("어떤 가설을 실험할 수 있나?", True),
    ("How does the method work?", True),
    ("Which references describe this method?", False),
    ("비교 실험의 참고문헌은?", False),
    ("How does [[A]] explain the method?", False),
    ("What was published in 2020?", False),
    ("이 방법을 소개한 논문 제목과 출판 연도는?", False),
    ("이 기법의 발표 학회는?", False),
    ("알고리즘 논문의 게재 연도는?", False),
    ("What is the paper title for this algorithm?", False),
    ("What year was this method published?", False),
    ("Which venue introduced this method?", False),
    ("Which method is described in [12, 13–15]?", False),
    ("[ 12 - 14 ]의 기법을 비교해 줘", False),
    ("Compare this year's experiments with last year's results.", True),
])
def test_deep_methods_prefer_body_and_keep_reference_queries(paths, question, prefer_body):
    from curator.retrieval.models import EvidenceItem, EvidencePack

    texts = [
        "- [2] A. Miller, K. Yu, and G. Chen, “Alignment,” in _Proceedings_, 2020, pp. 1–9.",
        "- Lee Diaz, May Hu, and Anil Grey. 2021. Correspondences. _Journal of Methods_ (2021).",
        "- [7] We compare 2020 measurements with a baseline from the same year.",
        "We recover the translation by aligning the observations.",
    ]
    items = []
    for i, text in enumerate(texts):
        sid = span(paths, text, kind="paragraph", source=2 if i == 0 else 1)
        items.append(EvidenceItem(sid, "search_hit", "References", text, score=1-i/10, source_span_ids=[sid]))
    req = QueryRequest(question=question, knowledge_mode="research")
    for candidates in [items, items[:2]]:
        pack = EvidencePack("local", items=list(candidates))
        evidence._reserve_originals(paths, req, pack, None, ranked=candidates)
        expected = items[2:] + items[:2] if prefer_body and len(candidates) == 4 else candidates
        assert pack.items == expected


@pytest.mark.parametrize("related", [True, False])
def test_discovery_twelve_slots_reserve_only_relevant_layers(paths, monkeypatch, related):
    from curator.retrieval.models import EvidenceItem, EvidencePack

    ids = [span(paths, f"Signed displacement {i}.", kind="paragraph") for i in range(3)]
    sources = [EvidenceItem(s, "search_hit", "Measurement", "Direct passage", source_span_ids=[s]) for s in ids]
    walks = [EvidenceItem(f"path{i}", "memory_path", "associative path", "defines") for i in range(12)]
    unrelated = EvidenceItem("generic", "community_report", "Weather", "Forecast")
    report = EvidenceItem("report", "community_report", "Signed displacement" if related else "Other", "Report")
    synthesis = EvidenceItem("node", "synthesis", "Observation", "Synthesis", source_span_ids=ids[:1] if related else [])
    pack = EvidencePack("explore", items=[*walks, synthesis, unrelated, report])
    monkeypatch.setattr(evidence, "_search_hits", lambda *a, **kw: (sources, {}))
    evidence._reserve_originals(paths, replace(QUERY, knowledge_mode="discovery"), pack, None)
    visible = [item.id for item in pack.items[:12]]
    assert visible[0] == ids[0] and set(ids).issubset(visible)
    assert "generic" not in visible
    assert ("report" in visible) == ("node" in visible) == related
    assert len(pack.items) == len({item.id for item in pack.items}) == 18


@pytest.mark.parametrize("mode", ["research", "discovery"])
def test_image_only_hit_explains_the_gap_without_claiming_primary_text(paths, mode):
    image = span(paths, "**==> picture [185 x 12] intentionally omitted <==**", kind="paragraph")
    graph_hit(paths, [image], relation=True)
    req = QueryRequest(question="Model", english_query="Model", intent="lookup", knowledge_mode=mode)
    pack = ContextService(paths).context_fetch(req, max_items=2)
    gap, = pack["items"]
    assert gap["record_id"] == image
    assert gap["truth_state"] == "derived"
    assert "unreadable region" in gap["text"] and "185x12" in gap["text"] and "Do not guess" in gap["text"]
    assert "intentionally omitted" not in gap["text"]
    assert "no primary source passage in selected evidence" in pack["warnings"]


def test_rendered_image_gap_still_requests_and_prefers_a_readable_supplement(paths, monkeypatch):
    from curator.retrieval.models import EvidenceItem, EvidencePack

    body = "**==> picture intentionally omitted <==**"
    image = span(paths, body, kind="paragraph")
    original = span(paths, "Signed displacement", source=2, kind="paragraph")
    # A successful hydration of parser output is no proof of readable text.
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {image: body})
    gap, = evidence._span_items(paths.state_db, [image])
    assert gap.evidence_status == "ok" and "unreadable region" in gap.text
    source = EvidenceItem(original, "search_hit", "Measurement", "Signed displacement", source_span_ids=[original])
    calls = []

    def lookup(*args, **kwargs):
        calls.append(kwargs["lexical"])
        return [gap, source], {}

    monkeypatch.setattr(evidence, "_search_hits", lookup)
    req = replace(QUERY, knowledge_mode="research")
    pack = EvidencePack("local", items=[gap])
    evidence._reserve_originals(paths, req, pack, None, ranked=[gap])
    assert calls == [True]
    assert [item.id for item in pack.items] == [original, image]


def test_search_keeps_readable_prose_around_unreadable_images(paths):
    body = "Signed displacement **==> picture intentionally omitted <==** remains negative."
    span(paths, body, kind="paragraph")
    pack = ContextService(paths).context_fetch(replace(QUERY, knowledge_mode="research"))
    item, = pack["items"]
    assert item["text"].startswith("Signed displacement ") and item["text"].endswith(" remains negative.")
    assert "unreadable region" in item["text"] and "intentionally omitted" not in item["text"]
    assert "no primary source passage in selected evidence" not in pack["warnings"]


@pytest.mark.parametrize("fault", [
    "", "ordinary_wrap", "compound", "duplicate", "stale", "anchor_stale",
    "other_page", "other_section", "other_source", "excluded", "code", "not_pdf", "cutoff",
])
def test_interrupted_pdf_column_uses_a_separate_verbatim_span(paths, fault):
    # The next capitalized line belongs to another column. A separate
    # registered paragraph can supply the condition without joining prose.
    start = "During the final phase of our calibration procedure we re"
    body = start + "-\nFigure 8 shows the effect of noise."
    if fault == "ordinary_wrap":
        body = start + "-\nquire simultaneous observations."
    complete = start + ("-enter the loop." if fault == "compound" else "quire simultaneous observations.")
    with db.connect(paths.state_db) as conn:
        if fault != "not_pdf":
            conn.execute("UPDATE sources SET file_type='pdf' WHERE id=1")
    anchor = span(paths, body, kind="paragraph")
    match = span(paths, complete + ("." * 1201 if fault == "cutoff" else ""),
                 page=2 if fault == "other_page" else 1,
                 section="other" if fault == "other_section" else "s",
                 source=2 if fault == "other_source" else 1, kind="code" if fault == "code" else "paragraph")
    if fault == "duplicate":
        span(paths, start + "quire no observations.", kind="paragraph")
    if fault in {"stale", "anchor_stale"}:
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE source_spans SET content_hash='old',text_preview='old' WHERE id=?",
                         (match if fault == "stale" else anchor,))
    policy, _ = curate_yml.resolve_curate_policy(None)
    if fault == "excluded":
        policy = replace(policy, source_exclude=("A.md",))
    hit = evidence.EvidenceItem(id=anchor, kind="search_hit", title="Model", text=body, source_span_ids=[anchor])
    pack = evidence.EvidencePack(route="local", items=[hit])
    req = QueryRequest(question="What is the condition on calibration?", knowledge_mode="research")
    evidence._reserve_originals(paths, req, pack, policy, ranked=[hit])
    assert pack.items[0] is hit and hit.text == body
    if fault:
        assert len(pack.items) == 1
    else:
        assert [item.id for item in pack.items] == [anchor, match]
        assert pack.items[1].text == complete
        assert pack.items[1].source_span_ids == [match] and match in pack.source_span_ids


@pytest.mark.parametrize("method", [True, False])
def test_discovery_leads_preserve_originals_scope_and_expansion(paths, monkeypatch, method):
    from curator.retrieval.models import EvidenceItem, EvidencePack

    # Authorship paths and an entity from another work use the same
    # keyword. Only a supported, distinct method has explanatory value.
    original = span(paths, "Signed displacement and sensor noise.", kind="paragraph")
    backup = span(paths, "An independent trial.", source=2, kind="paragraph")
    source = EvidenceItem(original, "source_span", "Model", "Signed displacement and sensor noise.",
                          source_span_ids=[original])
    paths_only = [EvidenceItem(f"path{i}", "memory_path", "Path", "authored") for i in range(12)]
    lead = EvidenceItem("lead", "entity", "Sensor (method)", "Displacement measures a sensor residual.",
                        source_span_ids=[original])
    other = replace(lead, id="independent", title="Test", text="Signed displacement reverses at zero.",
                    source_span_ids=[backup])
    weak = [
        replace(lead, id="title", title="Signed displacement", text="An article on the subject."),
        replace(lead, id="duplicate", title="Another name"),
        replace(lead, id="empty", source_span_ids=[]),
        replace(lead, id="lost", source_span_ids=[original, "missing"]),
        replace(lead, id="stale", evidence_status="stale"),
        replace(lead, id="identical", text=source.text),
    ]
    initial = [*paths_only, lead, other, *weak]
    pack = EvidencePack("explore", items=initial.copy())
    req = replace(QUERY, knowledge_mode="discovery", question="How does displacement work?" if method else "Who authored it?")
    monkeypatch.setattr(evidence, "_search_hits", lambda *a, **kw: ([source], {}))
    evidence._reserve_originals(paths, req, pack, None)
    assert pack.items[0] == source
    if method:
        assert [i.id for i in pack.items[1:3]] == ["lead", "independent"]
        assert all(i.truth_status == "derived" for i in pack.items[1:3])
        assert pack.items[3:] == paths_only + weak
    else:
        assert pack.items[1:] == initial


@pytest.mark.parametrize("unsafe", ["", "other", "mixed", "missing", "redirect", "wrong_path", "page", "stale"])
def test_named_discovery_uses_complete_current_entity_support(paths, monkeypatch, unsafe):
    from curator.retrieval.models import EvidenceItem, EvidencePack

    # An indexed owner can survive a move, merge, or broadened support.
    # A shared paper ID alone must never authorize the generated description.
    s = span(paths, "A sensor estimates signed displacement by comparing amplitudes.", kind="paragraph")
    extra = span(paths, "The differential method compares amplitudes.", kind="paragraph")
    other = span(paths, "A different paper.", source=2, kind="paragraph")
    refs = {"other": [other], "mixed": [extra, other], "missing": [extra, "lost"]}.get(unsafe, [extra])
    graph_hit(paths, refs, description="The differential method estimates displacement from amplitudes.")
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE sources SET file_type='pdf' WHERE id=1")
        if unsafe == "wrong_path":
            conn.execute("UPDATE source_spans SET relpath='B.md' WHERE id=?", (extra,))
        if unsafe == "redirect":
            conn.execute("UPDATE graph_entities SET resolution_state='redirected'")
        entity_id = conn.execute("SELECT id FROM graph_entities").fetchone()[0]
    source = EvidenceItem(s, "source_span", "Model", "A sensor estimates signed displacement by comparing amplitudes.",
                          source_span_ids=[s])
    paths_only = [EvidenceItem(f"path{i}", "memory_path", "Path", "authored") for i in range(12)]
    if unsafe == "stale":
        paths_only.append(EvidenceItem(entity_id, "entity", "Offset", "Stale", evidence_status="stale"))
    pack = EvidencePack("explore", items=paths_only.copy())
    req = replace(QUERY, knowledge_mode="discovery",
                  question="Explain displacement." + (" Page 1 only." if unsafe == "page" else ""))
    monkeypatch.setattr(evidence, "named_passages", lambda *a: [source])
    evidence._reserve_originals(paths, req, pack, None)
    assert pack.items[0] == source
    if unsafe:
        assert pack.items[1:] == paths_only
    else:
        assert pack.items[1].id == entity_id
        assert pack.items[1].title == "Offset (concept)"
        assert pack.items[1].truth_status == "derived"
        assert pack.items[1].source_span_ids == [extra]
        assert set(pack.source_span_ids) == {s, extra}
        assert pack.items[2:] == paths_only


def test_discovery_prefers_explained_primary_mechanism_over_repeated_title_words(paths):
    from curator.retrieval.models import EvidenceItem

    sid = span(paths, "Sensor drift under variable pressure.", kind="paragraph")
    origin = EvidenceItem(sid, "source_span", "Model", "Sensor drift under variable pressure.", source_span_ids=[sid])
    method = EvidenceItem("method", "entity", "Sensor drift (method)",
                          "A pressure drop causes a signed displacement.", source_span_ids=[sid])
    broad = replace(method, id="general", title="Survey (concept)", text="The study covers pressure, drift, displacement and sensor noise.")
    metadata = replace(broad, id="reference", title="Sensor drift (other)")
    alias = replace(method, id="alias", title="Drift of sensors (method)", text="Pressure changes cause displacement.")
    leads = evidence._discovery_leads(
        paths.state_db, [broad, metadata, method, alias], [origin], QUERY, None, named=False,
    )
    assert [it.id for it in leads] == ["method", "general"]
