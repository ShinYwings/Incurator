"""Follow verified Markdown spellings from Search and indirect citations."""

import unicodedata

import pytest

from curator import config, context_service, db, ingest_raw, parsers
from curator.pipeline import source_spans
from curator.retrieval import evidence, materializer
from curator.retrieval.models import EvidenceItem, QueryRequest


@pytest.fixture
def synced_note(tmp_path, monkeypatch):
    # Keep historical spelling in source_spans. A displayed link must use
    # the path verified against the file, including for short equations.
    monkeypatch.setattr(config, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    monkeypatch.setattr(config, "load_config", lambda _: {"search": {"query_expansion": False}})
    paths = config.WikiPaths(tmp_path)
    config.prepare_machine_state(paths)
    path = paths.state_db
    db.init_db(path)
    note = tmp_path / "투영.md"
    stored = unicodedata.normalize("NFD", note.name)
    assert stored != note.name
    note.write_text("# Model\n\nCalibrated displacement.\n\n$$ x = y $$", encoding="utf-8")
    parsed = parsers.parse(note)
    with db.connect(path) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES (?, ?, 'md', 1, 'now')",
            (note.name, parsed.content_hash),
        )
    rows = source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    assert [row.span_type for row in rows] == ["paragraph", "equation"]
    ids = source_spans.store_source_spans(path, 1, stored, rows)
    materializer.materialize_search_documents(path)
    return paths, ids, stored, note.name


def test_verified_unicode_path_reaches_search_and_report_citations(synced_note):
    paths, ids, stored, current = synced_note
    path = paths.state_db
    # Lexical Search constructs its locator from a span ID. A report has
    # only supporting IDs, while a direct span comes with its own locator.
    request = QueryRequest(question="displacement", knowledge_mode="search")
    pack = evidence.build_evidence(paths, request, "local")
    hit = next(item for item in pack.items if item.id == ids[0])
    report = EvidenceItem("REP", "community_report", "Report", "Summary", source_span_ids=ids)
    indirect = context_service._locator_map(path, [report])
    payload = context_service._item_payload(hit, context_service._locator_map(path, [hit]))
    assert payload["locator"]["relpath"] == current
    direct = evidence._span_items(path, ids)
    assert [item.id for item in direct] == ids
    for item in direct:
        assert item.locator.relpath == indirect[item.id].relpath == current
        assert item.locator.heading == indirect[item.id].heading == "Model"
    assert all(s["relpath"] == stored for s in db.get_source_spans_by_ids(path, ids))


@pytest.mark.parametrize("reference", [False, True])
def test_unicode_equivalence_alone_never_authorizes_a_different_locator(
    synced_note, monkeypatch, reference
):
    paths, ids, stored, _ = synced_note
    if reference:
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE sources SET is_reference=1")

    checked = []

    def unverified(_path, requested, _locations):
        # Only ordinary notes should be reparsed for a spelling difference.
        # A failed verification must leave the historical spelling unchanged.
        checked.extend(requested)
        return {}

    monkeypatch.setattr(evidence, "_hydrate_full_texts", unverified)
    report = EvidenceItem("REP", "community_report", "Report", "Summary", source_span_ids=ids)
    locators = context_service._locator_map(paths.state_db, [report])
    assert sorted(checked) == ([] if reference else sorted(ids))
    assert [locators[sid].relpath for sid in ids] == [stored, stored]
