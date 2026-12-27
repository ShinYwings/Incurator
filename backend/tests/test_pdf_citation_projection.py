"""A historical section start does not identify the physical page of a passage."""

import json

import pytest

from curator import config as cfg
from curator import context_service, db
from curator.pipeline import compile as compiler
from curator.pipeline import source_spans
from curator.retrieval import evidence, materializer
from curator.retrieval.models import EvidenceItem


@pytest.fixture
def paper(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    path = cfg.WikiPaths(tmp_path).state_db
    db.init_db(path)
    with db.connect(path) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES ('Paper.pdf','revision','pdf',1,'now')"
        )
    # The same old section covers a short and a truncated paragraph, but
    # only the first paragraph actually belongs on the section's first page.
    rows = source_spans.spans_from_sections([{
        "id": "s1", "page": 2, "title": "Original heading",
        "text": "A short opening.\n\nA brief\ncontinuation.\n\n" + "Longer passage. " * 28,
    }])
    ids = source_spans.store_source_spans(path, 1, "Paper.pdf", rows)
    pages = dict(zip(ids, (2, 3, 4)))
    bodies = {sid: row.text for sid, row in zip(ids, rows)}

    def hydrate(_path, selected, locations, *, file_only_paths=None):
        for sid in selected:
            locations[sid] = {"page_number": pages[sid]}
        return {sid: bodies[sid] for sid in selected if sid in bodies}

    monkeypatch.setattr(compiler, "hydrate_spans", hydrate)
    return path, ids, pages, bodies


def test_direct_and_indirect_pages_agree_without_reopening_indexed_pdfs(paper, monkeypatch):
    path, ids, pages, bodies = paper
    assert not materializer.materialize_search_documents(path).preview_fallbacks
    direct = evidence._span_items(path, ids)
    monkeypatch.setattr(compiler, "hydrate_spans", lambda *_: pytest.fail("reopened PDF"))
    report = EvidenceItem("REP", "community_report", "Report", "Summary", source_span_ids=ids)
    indirect = context_service._locator_map(path, [report])
    for item in direct:
        sid = item.id
        doc = db.get_search_document(path, f"DOC-source_span-{sid}")
        assert doc["provenance"]["page_number"] == pages[sid]
        assert doc["body"] == (bodies[sid] if len(bodies[sid]) >= 200 else " ".join(bodies[sid].split()))
        assert item.locator == indirect[sid]
        assert item.locator.page_number == pages[sid] and item.locator.locator_status == "exact"
        assert item.locator.heading == ("Original heading" if sid == ids[0] else None)
        assert item.locator.toc_id == ("s1" if sid == ids[0] else None)
    assert {row["page_number"] for row in db.get_source_spans_by_ids(path, ids)} == {2}
    # The provider sees the summary as a heading. Never send the section
    # title used by the ranker when it conflicts with the physical location.
    hit = EvidenceItem(ids[1], "search_hit", "Original heading", "Excerpt", source_span_ids=ids[1:2])
    payload = context_service._item_payload(hit, indirect)
    assert payload["title"] == payload["summary"] == "Paper.pdf"
    assert context_service._item_payload(report, indirect)["title"] == "Report"


@pytest.mark.parametrize("uncertain", [0, 1])
def test_same_page_ambiguity_clears_only_section_proof(paper, monkeypatch, uncertain):
    from curator.retrieval.natural import interrupted_column

    path, _, pages, bodies = paper
    prefix = "During the last stage of the calibration process, we re"
    rows = source_spans.spans_from_sections([{
        "id": "s2", "page": 5, "title": "Methods",
        "text": prefix + "-\nFigure 1. " + "Caption. " * 25 + "\n\n" + prefix + "quire observations.",
    }])
    ids = source_spans.store_source_spans(path, 1, "Paper.pdf", rows)
    pages.update(dict.fromkeys(ids, 5))
    bodies.update({sid: row.text for sid, row in zip(ids, rows)})
    materializer.materialize_search_documents(path)
    anchor, _ = evidence._span_items(path, ids)
    assert interrupted_column(path, anchor, None).id == ids[1]
    with db.connect(path) as conn:
        chunks = list(map(tuple, conn.execute("SELECT * FROM search_chunks ORDER BY chunk_id")))

    sid = ids[uncertain]
    hydrate = compiler.hydrate_spans

    def ambiguous(db_path, selected, locations, *, file_only_paths=None):
        result = hydrate(db_path, selected, locations, file_only_paths=file_only_paths)
        locations[sid]["file_only"] = True
        return result

    monkeypatch.setattr(compiler, "hydrate_spans", ambiguous)
    materializer.materialize_search_documents(path)
    direct = evidence._span_items(path, ids)
    indirect = context_service._locator_map(path, direct)
    locator = direct[uncertain].locator
    assert locator == indirect[sid]
    assert locator.page_number == 5 and locator.locator_status == "exact"
    assert locator.heading is None and locator.toc_id is None
    assert indirect[ids[1-uncertain]].heading == "Methods"
    assert interrupted_column(path, direct[0], None) is None
    doc = db.get_search_document(path, f"DOC-source_span-{sid}")
    assert doc["title"] == "Methods" and doc["provenance"]["file_only"]
    with db.connect(path) as conn:
        assert list(map(tuple, conn.execute("SELECT * FROM search_chunks ORDER BY chunk_id"))) == chunks
        damaged = {**doc["provenance"], "file_only": False}
        conn.execute("UPDATE search_documents SET provenance_json=? WHERE record_id=?", (json.dumps(damaged), sid))
    assert context_service._locator_map(path, direct)[sid].heading is None


@pytest.mark.parametrize("current", ["New.pdf", "../Private.pdf", "/Other.pdf", ""])
def test_reassigned_old_path_is_never_a_pdf_fallback(paper, current):
    path, ids, _, _ = paper
    sid = ids[0]
    materializer.materialize_search_documents(path)
    before, = evidence._span_items(path, [sid])
    with db.connect(path) as conn:
        conn.execute("UPDATE sources SET relpath=?, sync_key=? WHERE id=1", (current, "vault:" + current))
        conn.execute("INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
                     "VALUES ('Paper.pdf','other','pdf',1,'now')")
    item, = evidence._span_items(path, [sid])
    indirect = context_service._locator_map(path, [item])
    assert item.locator == indirect.get(sid)
    if current == "New.pdf":
        assert item.locator.relpath == current
        assert item.locator.locator_status == "fallback_file"
        assert context_service._item_locator(before, indirect) == item.locator
    else:
        assert item.locator is None
        assert context_service._item_locator(before, indirect).locator_status == "unavailable"


@pytest.mark.parametrize("page", [4, None])
def test_long_verified_pdf_slice_keeps_its_fresh_locator(paper, page):
    path, ids, pages, bodies = paper
    sid = ids[0]
    bodies[sid] = "Detailed paragraph. " * 80
    stale, = evidence._span_items(path, [sid])
    pages[sid] = page
    fresh, = evidence._span_items(path, [sid])
    hit = EvidenceItem(sid, "search_hit", "Old heading", fresh.text[:1200],
                       source_span_ids=[sid], locator=stale.locator)
    focused = evidence._prefer_passage(hit, {sid: fresh})
    assert focused.text == hit.text and focused.locator == fresh.locator
    assert focused.locator.page_number == page and focused.locator.heading is None


@pytest.mark.parametrize("missing", [False, True])
def test_unverified_page_opens_only_the_file_and_keeps_chunk_identity(paper, missing):
    path, ids, pages, bodies = paper
    sid = ids[1]
    materializer.materialize_search_documents(path)
    with db.connect(path) as conn:
        chunks = [tuple(r) for r in conn.execute("SELECT * FROM search_chunks ORDER BY chunk_id")]
    pages[sid] = None
    if missing:
        del bodies[sid]
    assert not materializer.materialize_search_documents(path).preview_fallbacks
    item, = evidence._span_items(path, [sid])
    indirect = context_service._locator_map(path, [item])[sid]
    assert item.locator == indirect
    assert indirect.locator_status == "fallback_file" and indirect.page_number is None
    assert indirect.heading is None and indirect.toc_id is None
    assert item.evidence_status == ("stale" if missing else "ok")
    with db.connect(path) as conn:
        assert [tuple(r) for r in conn.execute("SELECT * FROM search_chunks ORDER BY chunk_id")] == chunks


@pytest.mark.parametrize("fault", ["old_index", "damaged", "wrong_page", "source", "span", "path"])
def test_unbound_projection_never_authorizes_a_page(paper, fault):
    path, ids, _, _ = paper
    sid = ids[1]
    materializer.materialize_search_documents(path)
    with db.connect(path) as conn:
        if fault == "source":
            conn.execute("UPDATE sources SET content_hash='changed'")
        elif fault == "span":
            conn.execute("UPDATE source_spans SET content_hash='changed' WHERE id=?", (sid,))
        elif fault == "path":
            conn.execute("UPDATE sources SET relpath='Another.pdf'")
        else:
            raw = conn.execute("SELECT provenance_json FROM search_documents WHERE record_id=?", (sid,)).fetchone()[0]
            invalid = {"old_index": '{"page_number": 2}', "damaged": "[]",
                       "wrong_page": json.dumps({**json.loads(raw), "page_number": 12})}
            conn.execute("UPDATE search_documents SET provenance_json=? WHERE record_id=?", (invalid[fault], sid))
    item = EvidenceItem("REP", "community_report", "Report", "Summary", source_span_ids=[sid])
    locator = context_service._locator_map(path, [item])[sid]
    assert locator.page_number is None and locator.locator_status == "fallback_file"
