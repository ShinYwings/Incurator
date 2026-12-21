"""Only a verified Markdown move may supply replacement text and a live link."""

import unicodedata
from pathlib import Path

import pytest

from curator import config as cfg
from curator import db, ingest_raw, parsers
from curator.context_service import ContextService
from curator.pipeline import source_spans
from curator.retrieval import evidence
from curator.retrieval.materializer import materialize_search_documents
from curator.retrieval.models import EvidenceItem, QueryRequest

OLD = unicodedata.normalize("NFD", "이전.md")
NEW = "현재.md"
QUESTION = QueryRequest(question="방향이 있는 변위는?", english_query="signed displacement", mode="local")
PROSE = "Signed displacement for a straight line."


@pytest.fixture
def moved(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    paths = cfg.WikiPaths(tmp_path)
    cfg.prepare_machine_state(paths)
    db.init_db(paths.state_db)

    def register(body=PROSE, *, old=OLD, new=NEW, other=None):
        note = paths.root / NEW
        note.write_text("# Model\n\n" + body)
        parsed = parsers.parse(note)
        records = source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
        with db.connect(paths.state_db) as conn:
            conn.execute(
                "INSERT INTO sources(relpath,content_hash,file_type,bytes,added_at) VALUES (?,?,'md',1,'now')",
                (new, parsed.content_hash),
            )
            if other:
                conn.execute(
                    "INSERT INTO sources(relpath,content_hash,file_type,bytes,added_at) VALUES (?,'h','md',1,'now')",
                    (other,),
                )
        ids = source_spans.store_source_spans(paths.state_db, 1, old, records)
        # Use real projection. Short displays lose whitespace in the index,
        # and a missing former file leaves long paragraphs at preview length.
        materialize_search_documents(paths.state_db)
        return paths, ids

    return register


@pytest.mark.parametrize("fault", ["old_owner", "new_owner", "old_absolute", "new_absolute"])
def test_moved_proof_rejects_ambiguous_or_absolute_paths_before_parsing(moved, tmp_path, monkeypatch, fault):
    paths, ids = moved(
        old=str(tmp_path.resolve() / OLD) if fault == "old_absolute" else OLD,
        new=str(tmp_path.resolve() / NEW) if fault == "new_absolute" else NEW,
        other={"old_owner": unicodedata.normalize("NFC", OLD), "new_owner": unicodedata.normalize("NFD", NEW)}.get(fault),
    )
    monkeypatch.setattr(parsers, "parse", lambda _: pytest.fail("ambiguous source read"))
    item = EvidenceItem(id=ids[0], kind="source_span", title="Model", text=PROSE, source_span_ids=ids)
    assert not evidence._moved_passages(paths, [item], None)


@pytest.mark.parametrize("fault", ["body", "foreign_source", "duplicate", "no_index"])
def test_moved_graph_text_cannot_validate_an_inconsistent_search_record(moved, fault):
    body = PROSE + " example" * 50
    paths, ids = moved(body)
    with db.connect(paths.state_db) as conn:
        if fault == "body":
            # A matching preview alone cannot make a different full body current.
            conn.execute("UPDATE search_documents SET body=?", (body + " changed",))
        elif fault == "foreign_source":
            conn.execute("UPDATE search_documents SET source_id=42")
        elif fault == "duplicate":
            conn.execute(
                "INSERT INTO search_documents(doc_id,record_type,record_id,source_id,body,content_hash,"
                "dependency_hash,updated_at) SELECT 'second',record_type,record_id,source_id,body,"
                "content_hash,dependency_hash,updated_at FROM search_documents"
            )
        else:
            conn.execute("DELETE FROM search_documents")
    item = EvidenceItem(id=ids[0], kind="source_span", title="Model", text=body[:200], source_span_ids=ids)
    proof = evidence._moved_passages(paths, [item], None)
    if fault == "no_index":
        assert proof[ids[0]].text == body
    else:
        assert not proof


def test_moved_short_multiline_display_preserves_original_and_verified_locator(moved):
    display = "$$\nd = x - y\n$$"
    paths, ids = moved(PROSE + "\n\n" + display)
    service = ContextService(paths, None, config={})
    pack = service.context_fetch(QUESTION, limit_tokens=1600)
    assert ids[-1] in [it["record_id"] for it in pack["items"]]
    item = next(it for it in pack["items"] if it["record_id"] == ids[-1])
    assert item["detail"] == display
    verified = service.context_verify(
        pack_id=pack["pack_id"], verification_handle=item["verification_handle"],
        expected_snapshot_id=pack["snapshot"]["snapshot_id"],
    )
    assert item["locator"]["relpath"] == verified["locator"]["relpath"] == NEW


def test_graph_only_moved_span_supplies_fresh_text_and_path_together(moved, monkeypatch):
    body = "Other evidence. " * 45 + "End."
    paths, ids = moved(PROSE + "\n\n" + body)
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [ids[-1]]))
    pack = evidence.build_evidence(paths, QUESTION, "local")
    item = next(it for it in pack.items if it.id == ids[-1])
    assert item.text == body
    assert item.evidence_status == "ok" and item.locator.relpath == NEW


def test_moved_long_answering_passage_stays_within_the_normal_request(moved):
    paths, ids = moved(PROSE + " filler" * 15_000)
    pack = ContextService(paths, None, config={}).context_fetch(QUESTION, limit_tokens=16_000)
    assert [it["record_id"] for it in pack["items"]] == ids
    item = pack["items"][0]
    assert PROSE in item["detail"] and 200 < len(item["detail"]) <= 1200
    assert item["locator"]["relpath"] == NEW


@pytest.mark.parametrize('long', [True, False])
def test_supported_display_uses_original_unclipped_proof(moved, long):
    equation = "$$\nd = x - y\n$$"
    paths, ids = moved(PROSE + " filler" * 600 + " $d=x-y$" if long else PROSE + "\n\n" + equation)
    statement = PROSE + " $d=x-y$."
    gen = db.create_compiler_generation(paths.state_db, source_id=1, prompt_contract_version="1")
    uid = db.upsert_knowledge_unit(
        paths.state_db, unit_type="equation", canonical_name="Signed displacement", statement=statement,
        source_id=1, source_span_ids=[ids[-1]],
    )
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE knowledge_units SET generation_id=?,support_status='verified',"
                     "formula_status='preserved_in_text' WHERE id=?", (gen, uid))
    db.upsert_claim_support(paths.state_db, knowledge_unit_id=uid, source_span_id=ids[-1],
                            support_role="primary", support_status="verified",
                            evidence_hash=db.get_source_spans_by_ids(paths.state_db, [ids[-1]])[0]["content_hash"])
    db.publish_compiler_generation(paths.state_db, gen)
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", source_id=1, record_id=uid,
        title="Signed displacement", body=statement, content_hash="h", dependency_hash="d",
        projection_path="02_Atoms/ATM.md",
        provenance={"source_span_ids": [ids[-1]], "support_status": "verified", "formula_status": "preserved_in_text"},
    )
    pack = evidence.build_evidence(paths, QUESTION, "local")
    assert pack.retrieval_trace.get("natural_equations") == {"supported": 1}
    assert any(i.id == ids[-1] and ("$d=x-y$" if long else equation) in i.text for i in pack.items)


def test_graph_citations_keep_the_verified_multiline_display(moved):
    from curator.retrieval import natural
    from curator.search import SearchHit

    formula = "$$\na+b=c\n$$"
    paths, ids = moved(formula)
    eid = db.upsert_graph_entity(
        paths.state_db, canonical_name="Sum", entity_type="concept", description="Addition", source_span_ids=ids,
    )
    hit = SearchHit(full_path="graph/" + eid, docid=eid, record_type="graph_entity",
                    title="Sum", full_content="Addition", source_span_ids=ids)
    item = EvidenceItem(id=eid, kind="search_hit", title="Sum", text="Addition", source_span_ids=ids)
    proof = evidence._moved_passages(paths, [item], None)
    with db.connect(paths.state_db) as conn:
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        assert [it.text for it in natural._graph(conn, hit, None, proof)] == [formula]
