"""Local LLM Wiki evidence uses one scoped retrieval and distinct citations."""

import unicodedata
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

from curator import config as cfg
from curator import curate_yml, db, search
from curator.context_service import ContextService, _apply_budget, _item_payload
from curator.pipeline.source_spans import _hash
from curator.retrieval import evidence
from curator.retrieval.models import EvidenceItem, QueryRequest


@pytest.fixture()
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cfg.WikiPaths:
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    paths = cfg.WikiPaths(tmp_path)
    db.init_db(paths.state_db)
    with db.connect(paths.state_db) as conn:
        for name in ("Method.md", "Other.md"):
            conn.execute(
                "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at, status)"
                " VALUES (?, ?, 'md', 100, '2026-12-21', 'curated')", (name, name),
            )
    return paths


def _span(paths, body, *, source=1, section="projection", page=1, kind="paragraph"):
    span = db.upsert_source_span(
        paths.state_db, source_id=source, relpath=("Method.md" if source == 1 else "Other.md"),
        span_type=kind, section_title="Method", toc_id=section, page_number=page,
        content_hash=_hash(body), text_preview=body[:200],
    )
    db.upsert_search_document(
        paths.state_db, record_type="source_span", record_id=span, source_id=source,
        title="Method", body=body, content_hash="indexed", dependency_hash="dep",
        provenance={"source_span_ids": [span]},
    )
    hit = search.SearchHit(
        full_path="01_Contexts/CTX-shared.md", docid=span, record_type="source_span",
        source_span_ids=[span], title="Method", full_content=body,
    )
    hit.anchor = "formula" if kind == "equation" else ""
    hit.passage = body
    return hit


def _local(paths, monkeypatch, hits, policy=None):
    request = QueryRequest(question="식 (29)의 정의는?", english_query="projection Jacobian")
    query = Mock(return_value=search.SearchResults(hits=hits, retrieval_trace={"mode": "hybrid"}))
    monkeypatch.setattr(search, "query", query)
    pack = evidence.build_evidence(paths, request, "local", policy=policy)
    query.assert_called_once()
    assert query.call_args.args[1] == request.working_query
    assert query.call_args.kwargs["literal_question"] == request.question
    assert query.call_args.kwargs["policy"] is policy
    assert query.call_args.kwargs["persist"] is False
    assert pack.retrieval_trace["mode"] == "hybrid"
    return pack


@pytest.mark.parametrize("definition", ["Here $J$ denotes the Jacobian.", "$J$는 투영 야코비안이다."])
def test_equation_and_only_its_definition_lead_the_pack(paths, monkeypatch, definition):
    equation = _span(paths, r"$$J W \Sigma W^T J^T \tag{29}$$", kind="equation")
    equation.full_content = "intro " * 400 + equation.passage
    _span(paths, "$J$ is unrelated.", source=2)
    _span(paths, "$J$ is from another section.", section="loss")
    _span(paths, "$J$ is on another page.", page=2)
    _span(paths, "$j$ denotes a different variable.")
    _span(paths, "We use $J$ in the procedure.")
    _span(paths, "$J$ is an example.", kind="code")
    explanation = _span(paths, definition)
    pack = _local(paths, monkeypatch, [equation])
    assert [item.text for item in pack.items] == [equation.passage, definition]
    assert sorted(pack.source_span_ids) == sorted([equation.docid, explanation.docid])
    assert [item.id for item in pack.items] == [equation.docid, explanation.docid]
    assert [item.source_span_ids for item in pack.items] == [[equation.docid], [explanation.docid]]


def test_ambiguous_definition_is_not_attached(paths, monkeypatch):
    equation = _span(paths, "$$J = A B$$", kind="equation")
    _span(paths, "$J$ means a Jacobian.")
    _span(paths, "$J$ means a cost.")
    pack = _local(paths, monkeypatch, [equation])
    assert [item.id for item in pack.items] == [equation.docid]


@pytest.mark.parametrize(("formula", "example"), [
    (r"$$L=\text{camera}$$", "$a$ denotes an unrelated coefficient."),
    (r"$$J=\operatorname{diag}(A)$$", "$i$ denotes the index."),
    (r"$$J=A\tag{a}$$", "$a$ denotes the coefficient."),
    ("$$J=AB$$", "\x60$J$ means an example.\x60"),
    ("$$J=AB$$", "~~~\n$J$ means an example.\n~~~"),
])
def test_definitions_ignore_code_and_annotation_characters(paths, monkeypatch, formula, example):
    hit = _span(paths, formula, kind="equation")
    _span(paths, example)
    assert [it.id for it in _local(paths, monkeypatch, [hit]).items] == [hit.docid]


def test_semantically_ranked_display_equation_keeps_definition_without_a_literal_hint(paths, monkeypatch):
    equation = _span(paths, "$$J = A B$$", kind="equation")
    equation.anchor = ""
    definition = _span(paths, "$J$ denotes the Jacobian.")
    monkeypatch.setattr(search, "query", Mock(return_value=search.SearchResults(hits=[equation])))
    pack = evidence.build_evidence(paths, QueryRequest(question="What is the projection Jacobian?"), "local")
    assert [it.id for it in pack.items] == [equation.docid, definition.docid]


@pytest.mark.parametrize("hydrated", [True, False])
def test_graph_span_keeps_richer_body_or_stale_label(paths, monkeypatch, hydrated):
    hit = _span(paths, "preview " * 45 + "FINAL_DETAIL")
    original = hit.full_content
    hit.full_content = hit.passage = original[:200]
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [hit.docid]))
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {hit.docid: original} if hydrated else {})
    item, = _local(paths, monkeypatch, [hit]).items
    assert item.text == (original if hydrated else original[:200])
    assert item.evidence_status == ("ok" if hydrated else "stale")


def test_long_duplicate_keeps_the_exact_passage_within_budget(paths, monkeypatch):
    body = "intro " * 1400 + "$J=A+B$ exact result"
    hit = _span(paths, body)
    hit.anchor, hit.passage = "formula", body[-1200:]
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [hit.docid]))
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {hit.docid: body})
    pack = _local(paths, monkeypatch, [hit])
    selected, omitted, _ = _apply_budget(pack.items, limit_tokens=1600)
    assert not omitted
    assert [(it.id, it.text) for it in selected] == [(hit.docid, hit.passage)]


def test_search_and_graph_scope_omissions_are_counted_once(paths, monkeypatch):
    excluded = _span(paths, "out of scope", source=2)
    entity = EvidenceItem("ENT-1", "entity", "hidden", "secret", source_span_ids=[excluded.docid])
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([entity], []))
    monkeypatch.setattr(search, "query", Mock(return_value=search.SearchResults(
        retrieval_trace={"policy_excluded": 2},
    )))
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("Other.md",))
    pack = evidence.build_evidence(paths, QueryRequest(question="topic"), "local", policy=policy)
    assert pack.omitted_counts == {"policy_excluded": 3}
    assert not pack.items


def test_real_fetch_retains_separate_equation_and_definition_citations(paths, monkeypatch):
    eq = _span(paths, r"$$J = A B \tag{29}$$", kind="equation")
    desc = _span(paths, "$J$ is the projection Jacobian.")
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    pack = ContextService(paths, None, config={}).context_fetch(
        QueryRequest(question="식 (29)의 정의는?", english_query="camera", mode="local")
    )
    assert [it["source_span_ids"] for it in pack["items"][:2]] == [[eq.docid], [desc.docid]]
    assert len(db.list_query_traces(paths.state_db)) == 1


def test_duplicate_graph_equation_and_stale_definition(paths, monkeypatch):
    eq = _span(paths, "$$J = A B$$", kind="equation")
    stale = _span(paths, "$J$ means an outdated value.")
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE search_documents SET body = '$J$ means a replacement.' WHERE record_id = ?", (stale.docid,))
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [eq.docid]))
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {eq.docid: eq.full_content})
    pack = _local(paths, monkeypatch, [eq])
    assert [item.id for item in pack.items] == [eq.docid]


def test_lens_uses_canonical_registered_paths_and_rejects_stale_mismatches(paths, monkeypatch):
    note = "연구/기하.md"
    item = _span(paths, "native")
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE sources SET relpath = ? WHERE id=1", (note,))
        conn.execute("UPDATE source_spans SET relpath = ?", (unicodedata.normalize("NFD", note),))
    base = curate_yml.resolve_curate_policy(None)[0]
    allowed = replace(base, source_include=("연구/**",))
    blocked = replace(base, source_exclude=("연구/**",))
    assert _local(paths, monkeypatch, [item], allowed).source_span_ids == [item.docid]
    assert not _local(paths, monkeypatch, [item], blocked).items
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE source_spans SET relpath = 'Method.md'")
    assert not _local(paths, monkeypatch, [item], blocked).items
    assert not _local(paths, monkeypatch, [item], allowed).items


def test_scope_and_shared_span_duplicates_precede_budgeting(paths, monkeypatch):
    excluded = _span(paths, "$$P = A$$", source=2, kind="equation")
    first = _span(paths, "native result")
    second = _span(paths, "another result")
    graph = [EvidenceItem(f"entity-{i}", "entity", "topic", "irrelevant " * 20) for i in range(15)]
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: (graph, [first.docid]))
    monkeypatch.setattr(evidence, "_hydrate_full_texts", lambda *_: {first.docid: first.full_content})
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("Other.md",))
    pack = _local(paths, monkeypatch, [excluded, first, second], policy)
    assert pack.omitted_counts["policy_excluded"] == 1
    assert excluded.docid not in pack.source_span_ids
    assert len(pack.items) == len(graph) + 2
    selected, _, _ = _apply_budget(pack.items, limit_tokens=180)
    assert [it.id for it in selected] == [first.docid, "entity-0", second.docid]


def test_shared_atom_path_keeps_distinct_unit_handles_and_formula_status(paths, monkeypatch):
    unit = search.SearchHit(
        full_path="02_Atoms/ATM-shared.md", docid="KNU-a", record_type="knowledge_unit",
        source_span_ids=["SPAN-same"], full_content="claim", support_status="verified",
    )
    other = replace(unit, docid="KNU-b", support_status="uncertain")
    unit.formula_status = "preserved_in_text"
    other.formula_status = "uncertain"
    pack = _local(paths, monkeypatch, [unit, other])
    assert [it.formula_status for it in pack.items] == ["preserved_in_text", "uncertain"]
    payloads = [_item_payload(it, {}) for it in pack.items]
    for key in ("verification_handle", "expansion_handle"):
        assert len({item[key] for item in payloads}) == 2
