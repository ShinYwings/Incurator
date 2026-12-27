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


@pytest.mark.parametrize("cause", ["repeated", "renamed"])
def test_moved_file_opens_without_promoting_a_stale_passage(synced_note, cause):
    paths, ids, _, current = synced_note
    path = paths.state_db
    # Simulate a previous directory move. Only the first span loses its
    # exact section proof. The equation still has an unambiguous heading.
    old = f"archive/{current}"
    note = paths.root / current
    if cause == "repeated":
        # Keep both occurrences as paragraphs under multi-block headings.
        note.write_text(note.read_text() + "\n\n# Other\n\nCalibrated displacement.\n\nMore detail.")
    with db.connect(path) as conn:
        conn.execute("UPDATE sources SET content_hash=?", (parsers.parse(note).content_hash,))
        conn.execute("UPDATE source_spans SET relpath=?", (old,))
        if cause == "renamed":
            conn.execute("UPDATE source_spans SET section_title='Previous' WHERE id=?", (ids[0],))

    request = QueryRequest(question="displacement", knowledge_mode="search")
    service = context_service.ContextService(paths)
    pack = service.context_fetch(request)
    hit = next(item for item in pack["items"] if item["record_id"] == ids[0])
    locator = hit["locator"]
    assert locator["relpath"] == current
    assert locator["locator_status"] == "fallback_file"
    assert all(locator[field] is None for field in ("heading", "block_id", "toc_id", "page_number"))
    assert hit["freshness_state"] == "stale"
    assert hit["summary"] == current
    legacy = next(item for item in pack["evidence"] if item["id"] == ids[0])
    assert legacy["locator"] == locator and legacy["title"] == current
    verified = service.context_verify(
        pack_id=pack["pack_id"], verification_handle=hit["verification_handle"],
        expected_snapshot_id=pack["snapshot"]["snapshot_id"],
    )
    assert verified["locator"] == locator
    assert verified["item"]["freshness_state"] == "stale"

    # A cached direct link can still look exact. A later file-only proof
    # must also win on a report, without rewriting the ranking inputs.
    spans = db.get_source_spans_by_ids(path, [ids[0]])
    stale = context_service._locator_from_span(spans[0], {"id": 1, "relpath": old, "file_type": "md"})
    assert stale.locator_status == "exact"
    report = EvidenceItem("REP", "community_report", "Report", "Summary",
                          source_span_ids=ids, community_report_id="REP", locator=stale)
    locators = context_service._locator_map(path, [report])
    payload = context_service._item_payload(report, locators)
    assert payload["locator"] == locator
    assert payload["title"] == "Report"
    assert payload["truth_state"] == "derived" and payload["freshness_state"] == "stale"
    assert report.locator == stale and report.evidence_status == "ok"
    assert locators[ids[1]].relpath == current and locators[ids[1]].heading == "Model"


@pytest.mark.parametrize("fault", ["owner", "path", "reference"])
def test_rejects_file_proof_for_a_reassigned_note(synced_note, monkeypatch, fault):
    paths, ids, _, current = synced_note
    path = paths.state_db
    with db.connect(path) as conn:
        conn.execute("UPDATE source_spans SET relpath='old.md'")
        if fault == "reference":
            conn.execute("UPDATE sources SET is_reference=1")

    def changed_registration(_path, requested, locations):
        # Simulate two different registry snapshots across verification.
        locations[requested[0]] = {
            "source_id": 2 if fault == "owner" else 1,
            "relpath": "other.md" if fault == "path" else current, "file_only": True,
            "section_title": None, "toc_id": None, "page_number": None,
        }
        return {}

    monkeypatch.setattr(evidence, "_hydrate_full_texts", changed_registration)
    report = EvidenceItem("REP", "community_report", "Report", "Summary", source_span_ids=ids[:1])
    locators = context_service._locator_map(path, [report])
    payload = context_service._item_payload(report, locators)
    assert payload["locator"]["locator_status"] == "unavailable"
    assert payload["freshness_state"] == "stale"
