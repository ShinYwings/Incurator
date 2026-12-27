"""Measure what survives a real indexed lookup, including provenance and trace."""
import hashlib
from dataclasses import replace
from pathlib import Path

import pytest

from curator import config as cfg
from curator import curate_yml, db, search
from curator.context_service import ContextService
from curator.retrieval.models import QueryRequest

NOTE = "03_Notes/기하/Camera.md"
OTHER = "02_Wiki/Camera.md"
EXPR = r"x^T F y = 0"
FORMULA = "$$ x^T F y = 0 $$"


@pytest.fixture()
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cfg.WikiPaths:
    paths = cfg.WikiPaths(tmp_path)
    paths.internal.mkdir(parents=True, exist_ok=True)
    db.init_db(paths.state_db)
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    return paths


def add(paths, path=NOTE, heading="투영", body=FORMULA, *, stale=False):
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO sources (relpath, content_hash, file_type, bytes, added_at) "
            "VALUES (?, 'h', 'md', 1, datetime('now'))", (path,),
        )
        source = conn.execute("SELECT id FROM sources WHERE relpath=?", (path,)).fetchone()[0]
    digest = hashlib.sha256(body.encode()).hexdigest()[:16]
    sid = db.upsert_source_span(
        paths.state_db, source_id=source, relpath=path, span_type="paragraph",
        content_hash=digest, section_title=heading, text_preview=body[:200], toc_id=heading,
    )
    db.upsert_search_document(
        paths.state_db, record_type="source_span", record_id=sid, source_id=source,
        title=heading, projection_path=f"01_Contexts/CTX-{source}.md",
        body=body[:200] if stale else body, content_hash="hash", dependency_hash="dep",
        provenance={"source_span_ids": [sid], "relpath": path, "span_type": "paragraph"},
    )
    return sid


def test_translated_link_resolves_only_the_requested_heading_and_records_one_trace(paths):
    add(paths, OTHER, body="wrong note")
    add(paths, NOTE, "Intro", body="wrong heading")
    target = add(paths, body="사용자 정의 영점")
    query = "[[03_Notes/기하/Camera#투영|카메라]]의 정의는?"
    result = search.query(paths, "unrelated", literal_question=query, mode="lex", limit=1)
    assert [(h.docid, h.anchor) for h in result] == [(target, "note")]
    traces = db.list_query_traces(paths.state_db)
    assert len(traces) == 1
    assert traces[0]["trace_id"] == result.trace_id
    assert traces[0]["source_span_ids"] == [target]
    assert traces[0]["evidence"][0]["record_id"] == target
    assert "카메라" not in str(result.retrieval_trace)


def test_does_not_claim_a_note_for_ambiguous_missing_or_wrong_heading(paths):
    add(paths)
    add(paths, OTHER)
    for query in ["[[Camera]]", "[[not-present/Camera]]", "[[03_Notes/기하/Camera#absent]]"]:
        result = search.query(paths, "unrelated", literal_question=query, mode="lex", persist=False)
        assert not result.hits
        assert result.warnings
    assert not db.list_query_traces(paths.state_db)


def test_structural_match_and_both_preview_sizes_follow_the_exact_span(paths):
    add(paths, OTHER)
    add(paths, NOTE, "Wrong", body="$$x^T F y > 0$$")
    target = add(paths, body="distant material " * 250 + FORMULA + " EXPLANATION")
    raw = "[[03_Notes/기하/Camera.md#투영]] 내 $" + EXPR + "$의 유도 과정"
    result = search.query(paths, "distant", literal_question=raw, mode="lex", hydrate=False, persist=False)
    hit = result.hits[0]
    assert hit.docid == target and hit.anchor == "formula"
    assert not hit.full_content and not hit.passage
    assert FORMULA in hit.snippet and len(hit.snippet) <= 280
    assert sum(h.docid == target for h in result) == 1
    request = QueryRequest(question=raw, english_query="distant", mode="local")
    pack = ContextService(paths, None, config={}).context_fetch(request, limit_tokens=1600)
    assert pack["items"][0]["source_span_ids"] == [target]
    assert pack["items"][0]["locator"]["relpath"] == NOTE
    assert FORMULA + " EXPLANATION" in pack["items"][0]["detail"]
    assert len(db.list_query_traces(paths.state_db)) == 1


def test_scope_before_limit_and_no_literal_search_on_other_families(paths):
    add(paths, OTHER)
    target = add(paths)
    policy, _ = curate_yml.resolve_curate_policy("")
    policy = replace(policy, source_exclude=("02_Wiki/**",))
    q = "$" + EXPR + "$"
    result = search.query(paths, q, mode="lex", policy=policy, limit=1, persist=False)
    assert result.hits[0].docid == target
    assert not search.query(paths, q, mode="lex", families={"knowledge_unit"}, persist=False).hits
    assert not search.query(paths, q, mode="vec", persist=False).hits
    request = QueryRequest(question=q, is_knowledge_question=False)
    assert not ContextService(paths, None, config={}).context_fetch(request)["items"]


def test_does_not_promote_a_preview_of_a_missing_full_span(paths):
    add(paths, body=FORMULA + " incomplete" * 40, stale=True)
    result = search.query(paths, "nomatch", literal_question=f"${EXPR}$", mode="lex", persist=False)
    assert not result.hits


def test_formula_labels_survive_only_for_the_matching_ranked_unit(paths):
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", record_id="KNU-1", body="radiance",
        content_hash="hash", dependency_hash="dep", provenance={
            "source_span_ids": ["SPAN-1"], "support_status": "unchecked", "formula_status": "uncertain",
        },
    )
    hit, = search.query(paths, "radiance", mode="lex", persist=False)
    assert hit.formula_status == "uncertain"
    assert hit.support_status == "unchecked"


def test_macos_decomposed_span_path_and_inline_code_in_heading(paths):
    import unicodedata

    title = "The `camera` convention"
    target = add(paths, heading=title)
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE source_spans SET relpath=?", (unicodedata.normalize("NFD", NOTE),))
    for question in [f"[[{NOTE}#{title}]]", f"${EXPR}$"]:
        hits = search.query(paths, question, mode="lex", persist=False).hits
        assert hits[0].docid == target and hits[0].anchor
    example = search.query(paths, "other", literal_question=f"`[[{NOTE}]]`", mode="lex", persist=False)
    assert not example.hits


def test_mcp_keeps_literal_note_through_translation_and_honors_the_lens(paths, monkeypatch):
    from unittest.mock import MagicMock

    from curator import llm, mcp_server, query

    (paths.internal / "settings.yml").write_text("{}")
    target = add(paths, heading="Own", body="user explanation")
    add(paths, path=OTHER, body="private unrelated")
    workspace = paths.root / "01_Workspaces/Test"
    workspace.mkdir(parents=True)
    (workspace / "curate.yml").write_text(
        'project: Test\nsources:\n  include: ["03_Notes/**"]\n  exclude: ["02_Wiki/**"]\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("VAULT_ROOT", str(paths.root))
    monkeypatch.setenv("CURATOR_DISABLE_INGEST_WORKER", "1")
    monkeypatch.setattr(llm, "build_client", lambda _: MagicMock())
    monkeypatch.setattr(query, "translate_to_english", lambda *_: "private unrelated")
    fn = mcp_server.build_server()._tool_manager._tools["search_curator"].fn
    result = fn(query=f"[[{NOTE}#Own]]의 설명", mode="lex", workspace_path=str(workspace), min_score=0)
    assert [h["docid"] for h in result["hits"]] == [target]
    # A translation can find only excluded material. The final attempt
    # (including an empty one) owns the single durable workspace trace.
    for original, expected in [("user explanation", [target]), ("nohits", [])]:
        result = fn(query=original, mode="lex", workspace_path=str(workspace), min_score=0)
        assert [h["docid"] for h in result["hits"]] == expected
    traces = db.list_query_traces(paths.state_db)
    assert len(traces) == 3
    assert {t["workspace_id"] for t in traces} == {"Test"}
    assert sorted(t["source_span_ids"] for t in traces) == [[], [target], [target]]


def test_prose_excerpt_keeps_a_nearby_equation_intact():
    from curator.retrieval.lexical import parse_query

    intro = "Radiance " + "a" * 1181 + "\n"
    expression = r"$$L(x)=\frac{I(x)}{\pi}$$"
    body = intro + expression + "tail" * 100
    actual = search._matched_passage(body, parse_query("radiance"), 1200)
    assert actual in body and len(actual) <= 1200
    assert actual.count("$$") in {0, 2}
    assert "Radiance" in actual


def test_direct_formula_has_an_explicit_marker_when_too_long_for_the_preview(paths):
    body = "$$" + "x+" * 170 + "y = 0$$"
    target = add(paths, body=body)
    hit = search.query(paths, body, mode="lex", persist=False).hits[0]
    assert hit.docid == target and hit.passage == body
    assert "excerpt" in hit.snippet and "$$" not in hit.snippet


def test_scoped_native_search_omits_private_ids_even_in_context_diagnostics(paths):
    from curator.retrieval import evidence

    target = add(paths, body="openallowed")
    other = add(paths, OTHER, body="privateblocked")
    policy, _ = curate_yml.resolve_curate_policy("")
    policy = replace(policy, source_exclude=("02_Wiki/**",))
    request = QueryRequest(question=f"[[{NOTE}]]", english_query="privateblocked")
    hits = search.query(paths, request.working_query, mode="lex", persist=False,
                        literal_question=request.question, policy=policy)
    assert [h.docid for h in hits] == [target]
    assert "fused" not in hits.retrieval_trace
    pack = evidence.build_evidence(paths, request, "local", policy=policy)
    assert other not in str(pack.retrieval_trace)
    assert pack.omitted_counts["policy_excluded"] == 1
    assert not db.list_query_traces(paths.state_db)


def test_canonically_equivalent_policy_patterns_on_link_and_native_search(paths):
    import unicodedata

    target = add(paths, body="projection")
    nfd = unicodedata.normalize("NFD", "03_Notes/기하/**")
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE source_spans SET relpath=?", (unicodedata.normalize("NFD", NOTE),))
    policy, _ = curate_yml.resolve_curate_policy("")
    exclude = replace(policy, source_exclude=(nfd,))
    include = replace(policy, source_include=(nfd,))
    for raw in [f"[[{NOTE}]]", "projection"]:
        assert not search.query(paths, raw, mode="lex", policy=exclude).hits
        assert search.query(paths, raw, mode="lex", policy=include).hits[0].docid == target


@pytest.mark.parametrize("skeleton", [False, True])
def test_global_fallback_preserves_scope_and_raw_link(paths, skeleton):
    from curator.retrieval import evidence

    target = add(paths, body="openallowed")
    other = add(paths, OTHER, body="privateblocked")
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", record_id="KNU-unknown",
        body="privateblocked orphan", content_hash="h", dependency_hash="d",
    )
    if skeleton:
        db.upsert_community_report(paths.state_db, community_key="pending")
    policy, _ = curate_yml.resolve_curate_policy("")
    request = QueryRequest(question=f"[[{NOTE}]]", english_query="privateblocked")
    pack = evidence.build_evidence(
        paths, request, "global", policy=replace(policy, source_exclude=("02_Wiki/**",)),
    )
    assert [hit.id for hit in pack.items] == [target]
    assert pack.source_span_ids == [target]
    assert pack.omitted_counts["policy_excluded"] == 2
    assert other not in str(pack.retrieval_trace)
    assert "KNU-unknown" not in str(pack.retrieval_trace)


@pytest.mark.parametrize(("mode", "rerank", "calls"), [
    ("lex", True, []), ("vec", True, ["embed"]),
    ("hybrid", False, ["embed"]), ("hybrid", True, ["unload", "embed", "rank"]),
])
def test_only_requested_providers_affect_local_models(paths, monkeypatch, mode, rerank, calls):
    from curator import model_setup
    from curator.retrieval import providers

    seen = []
    config = {"search": {"embedding": "ollama::test", "reranker": "llama-cpp::test",
                         "query_expansion": False}}
    monkeypatch.setattr(cfg, "load_config", lambda _: config)
    monkeypatch.setattr(model_setup, "unload_configured_ollama_models", lambda *_: seen.append("unload"))
    monkeypatch.setattr(providers, "build_embedder", lambda *a, **kw: seen.append("embed"))
    monkeypatch.setattr(providers, "build_reranker", lambda *_: seen.append("rank"))
    search.query(paths, "residual", mode=mode, rerank=rerank, persist=False)
    assert seen == calls


def test_stamped_synthesis_cannot_survive_changed_grounding(paths):
    from curator.pipeline.synthesis import corpus_dependency_hash, layer_dependency_hash
    from curator.retrieval import evidence, materializer

    rep = db.upsert_community_report(paths.state_db, community_key="ready", full_content="before")
    digest = corpus_dependency_hash(db.list_community_reports(paths.state_db))
    syn = db.upsert_synthesis_node(
        paths.state_db, title="topic", statement="old statement", community_report_ids=[rep],
        dependency_hash=layer_dependency_hash(digest, 1),
    )
    assert [item.id for item in evidence.build_evidence(paths, QueryRequest(question="topic"), "global").items
            if item.kind == "synthesis"] == [syn]
    materializer.materialize_search_documents(paths.state_db)
    assert db.fts_search(paths.state_db, "statement")
    db.upsert_community_report(paths.state_db, community_key="ready", full_content="changed")
    materializer.materialize_search_documents(paths.state_db)
    assert [item.id for item in evidence.build_evidence(paths, QueryRequest(question="topic"), "global").items
            if item.kind == "synthesis"] == []
    assert not db.fts_search(paths.state_db, "statement")
    assert db.get_synthesis_node(paths.state_db, syn)


def test_rebuild_window_rejects_indexed_old_prose_and_stale_trace_ids(paths):
    from curator.pipeline import synthesis
    from curator.retrieval import evidence, materializer

    rep = db.upsert_community_report(paths.state_db, community_key="ready", full_content="oldreporttoken")
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(paths.state_db))
    syn = db.upsert_synthesis_node(
        paths.state_db, title="topic", statement="oldsyntoken", community_report_ids=[rep],
        dependency_hash=synthesis.layer_dependency_hash(digest, 1),
    )
    materializer.materialize_search_documents(paths.state_db)
    query = "oldreporttoken oldsyntoken"
    assert {h.docid for h in search.query(paths, query, mode="lex", persist=False)} == {rep, syn}
    # Emulate a failed L3 refresh before materialization, leaving the previous
    # full-text and vector index in place. Both layers must disappear at once.
    db.upsert_community_report(paths.state_db, community_key="ready", full_content="", dependency_hash="new")
    result = search.query(paths, query, mode="lex", hydrate=False)
    assert not result.hits
    traces = db.list_query_traces(paths.state_db)
    assert len(traces) == 1 and traces[0]["trace_id"] == result.trace_id
    for stale in (rep, syn):
        assert stale not in str(traces)
    assert not evidence.build_evidence(paths, QueryRequest(question=query), "global").items
    assert synthesis.reemit_synthesis(paths) == 0

    # Even restoring identical text cannot prove the indexed dependencies.
    db.upsert_community_report(paths.state_db, community_key="ready", full_content="oldreporttoken")
    assert not search.query(paths, query, mode="lex", persist_empty=False).hits
    assert len(db.list_query_traces(paths.state_db)) == 1


@pytest.mark.parametrize("route", ["global", "explore"])
def test_scoped_graph_admission_precedes_both_limits(paths, route):
    from curator.retrieval import evidence

    visible = add(paths, body="visible")
    hidden = add(paths, OTHER, body="hidden")
    # Occupy every slot with higher-ranked mixed reports and syntheses.
    # The one allowed L4 shares generation inputs but only cites the open span.
    reports = [
        db.upsert_community_report(
            paths.state_db, community_key=f"mixed-{i}", summary="camera model",
            source_span_ids=[visible, hidden], rank=1.0,
        )
        for i in range(10)
    ]
    allowed = db.upsert_community_report(
        paths.state_db, community_key="eligible", summary="camera model", source_span_ids=[visible],
    )
    for i in range(6):
        db.upsert_synthesis_node(
            paths.state_db, title=f"hidden-{i}", statement="hidden", source_span_ids=[hidden],
            confidence=1.0, dependency_hash="legacy",
        )
    node = db.upsert_synthesis_node(
        paths.state_db, title="eligible", statement="visible", source_span_ids=[visible],
        community_report_ids=[allowed, *reports], dependency_hash="legacy",
    )
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("03_Notes/**",))
    pack = evidence.build_evidence(paths, QueryRequest(question="camera model"), route, policy=policy)
    assert [item.id for item in pack.items] == [node, allowed]
    assert pack.source_span_ids == [visible]
    assert pack.omitted_counts == {"policy_excluded": 16}


def test_scoped_empty_graph_falls_back_once_without_recounting_indexed_graph(paths):
    from curator.retrieval import evidence, materializer

    target = add(paths, body="visible")
    hidden = add(paths, OTHER, body="blocked")
    report = db.upsert_community_report(
        paths.state_db, community_key="private", summary="blocked", source_span_ids=[hidden],
    )
    orphan = db.upsert_community_report(paths.state_db, community_key="unknown", summary="blocked")
    node = db.upsert_synthesis_node(paths.state_db, title="blocked", statement="blocked", dependency_hash="legacy")
    materializer.materialize_search_documents(paths.state_db)
    request = QueryRequest(question=f"[[{NOTE}]]", english_query="blocked")
    unrestricted = evidence.build_evidence(paths, request, "global")
    assert {it.id for it in unrestricted.items} == {report, orphan, node}
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("02_Wiki/**",))
    pack = evidence.build_evidence(paths, request, "global", policy=policy)
    assert [it.id for it in pack.items] == [target]
    # Three excluded graph records plus one native source, counted once.
    assert pack.omitted_counts == {"policy_excluded": 4}
    assert pack.source_span_ids == [target]
    assert not pack.community_report_ids and not pack.synthesis_node_ids
    assert all(key not in str(pack.retrieval_trace) for key in (hidden, report, orphan, node))


@pytest.mark.parametrize("keep_one", [False, True])
def test_explore_records_only_admitted_memory_paths(paths, monkeypatch, keep_one):
    from curator.pipeline import memory_paths as mp
    from curator.retrieval import evidence

    visible, hidden = add(paths), add(paths, OTHER)
    candidates = [mp.MemoryPath("ENT-1", source_span_ids=[visible, hidden]), mp.MemoryPath("ENT-2")]
    if keep_one:
        candidates.append(mp.MemoryPath("ENT-3", source_span_ids=[visible]))
    monkeypatch.setattr(mp, "build_memory_paths", lambda *args, **kwargs: candidates)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("03_Notes/**",))
    request = QueryRequest(question="camera")
    pack = evidence.build_evidence(paths, request, "explore", policy=policy)
    stored = db.list_memory_paths(paths.state_db, mp.query_hash(request.question))
    assert [row["source_span_ids"] for row in stored] == ([[visible]] if keep_one else [])
    assert pack.memory_path_ids == [row["id"] for row in stored]
    assert pack.omitted_counts == {"policy_excluded": 2}


@pytest.mark.parametrize("ungrounded", [False, True])
def test_scoped_explore_rejects_seed_before_walking_an_allowed_edge(paths, ungrounded):
    from curator.pipeline import memory_paths as mp
    from curator.retrieval import evidence

    visible, hidden = add(paths), add(paths, OTHER)
    seed = db.upsert_graph_entity(
        paths.state_db, canonical_name="camera", entity_type="concept",
        source_span_ids=[] if ungrounded else [hidden],
    )
    dest = db.upsert_graph_entity(
        paths.state_db, canonical_name="projection", entity_type="concept", source_span_ids=[visible],
    )
    db.upsert_graph_relation(
        paths.state_db, source_entity_id=seed, target_entity_id=dest, relation_type="related",
        source_span_ids=[visible], assertion_source="system_infers", lifecycle_status="active",
    )
    request = QueryRequest(question="camera")
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("03_Notes/**",))
    pack = evidence.build_evidence(paths, request, "explore", policy=policy)
    assert not db.list_memory_paths(paths.state_db, mp.query_hash(request.question))
    assert not pack.items and not pack.memory_path_ids
    assert pack.omitted_counts == {"policy_excluded": 1}


def test_scoped_large_report_resolves_all_locators_with_sqlite_legacy_limit(paths, monkeypatch):
    from contextlib import contextmanager
    from unittest.mock import Mock

    from curator import context_service
    from curator.db import _entities
    from curator.retrieval import evidence

    # Keep one source and many citations, as in a large technical document.
    add(paths)
    ids = [f"SPAN-{i:08d}" for i in range(1001)]
    with db.connect(paths.state_db) as conn:
        conn.executemany(
            "INSERT INTO source_spans(id, source_id, relpath, span_type, content_hash, created_at) "
            "VALUES (?, 1, ?, 'paragraph', ?, datetime('now'))",
            [(sid, NOTE, sid) for sid in ids],
        )
    db.upsert_community_report(paths.state_db, community_key="large", summary="camera", source_span_ids=ids)
    connect = db.connect

    @contextmanager
    def limited_connect(path):
        with connect(path) as conn:
            # Python 3.10 lacks Connection.setlimit. Exercise the actual SQL
            # and check every parameter list on all supported runtimes.
            def execute(sql, args=()):
                assert len(args) <= 999
                return conn.execute(sql, args)

            yield Mock(wraps=conn, execute=execute)

    monkeypatch.setattr(db, "connect", limited_connect)
    monkeypatch.setattr(_entities, "connect", limited_connect)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("03_Notes/**",))
    pack = evidence.build_evidence(paths, QueryRequest(question="camera"), "global", policy=policy)
    assert pack.source_span_ids == ids
    assert set(context_service._locator_map(paths.state_db, pack.items)) == set(ids)
    assert len(db.get_source_spans_by_ids(paths.state_db, [*ids, ids[0]])) == len(ids)


@pytest.mark.parametrize("route", ["global", "explore"])
def test_synthesis_and_reports_share_one_supported_snapshot(paths, monkeypatch, route):
    from curator.pipeline import synthesis
    from curator.retrieval import evidence

    rep = db.upsert_community_report(paths.state_db, community_key="ready", full_content="graph")
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(paths.state_db))
    syn = db.upsert_synthesis_node(
        paths.state_db, title="overview", statement="graph summary", community_report_ids=[rep],
        dependency_hash=synthesis.layer_dependency_hash(digest, 1),
    )
    reads = []
    original = db.list_community_reports

    def observed(path, *, conn=None):
        reads.append(bool(conn and conn.in_transaction))
        return original(path, conn=conn)

    monkeypatch.setattr(db, "list_community_reports", observed)
    monkeypatch.setattr(evidence, "_search_hits", lambda *a, **kw: ([], {}))
    pack = evidence.build_evidence(paths, QueryRequest(question="graph"), route)
    assert reads == [True]
    assert {rep, syn} <= {item.id for item in pack.items}
