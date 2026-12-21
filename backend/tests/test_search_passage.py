"""A ranked DB hit must carry the matching passage all the way to synthesis."""

from pathlib import Path

import pytest

from curator import config as cfg
from curator import db, search
from curator.context_service import _item_payload
from curator.retrieval.evidence import _search_hits
from curator.retrieval.orchestrator import _context_evidence_block


@pytest.fixture()
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cfg.WikiPaths:
    # Exercise the real FTS, hydration and evidence paths without invoking a model.
    paths = cfg.WikiPaths(tmp_path)
    paths.internal.mkdir(parents=True, exist_ok=True)
    db.init_db(paths.state_db)
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    return paths


def _insert(paths: cfg.WikiPaths, body: str) -> None:
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", record_id="KNU-274",
        title="Research", projection_path="Notes/research.md", body=body,
        content_hash="hash", dependency_hash="dep",
        provenance={"source_span_ids": ["SPN-274"], "support_status": "uncertain"},
    )


@pytest.mark.parametrize("hydrate", [True, False], ids=["full", "preview-only"])
@pytest.mark.parametrize(("query", "body", "passage"), [
    ("방사휘도", "본문 " * 850 + "방사휘도\n  정답 274", "방사휘도\n  정답 274"),
    # Lowercasing İ expands its length. Match offsets must address the original text.
    ('"gaussian splatting"', "İ " * 950 + "Gaussian\n  Splatting UNIQUE_274" + " end" * 500,
     "Gaussian\n  Splatting UNIQUE_274"),
    ('"' + "phrase " * 46 + 'UNIQUE_274"', "intro " * 350 + "phrase " * 46 + "UNIQUE_274",
     "phrase UNIQUE_274"),
    ("baseline " + " ".join(f"unrelated{i}" for i in range(20)) + " UNIQUE_274",
     "baseline " * 350 + "UNIQUE_274: final answer",
     "UNIQUE_274: final answer"),
], ids=["korean-tail", "quoted-middle", "long-quote", "specific-term-after-long-hint"])
def test_ranked_hit_retains_verbatim_match(
    paths: cfg.WikiPaths, query: str, body: str, passage: str, hydrate: bool
) -> None:
    _insert(paths, body)
    hit, = search.query(paths, query, mode="lex", hydrate=hydrate, persist=False).hits
    assert hit.full_content == (body if hydrate else "")
    assert hit.docid == "KNU-274"
    assert hit.source_span_ids == ["SPN-274"]
    assert hit.support_status == "uncertain"
    assert len(hit.snippet) <= 280
    assert passage in hit.snippet


def test_matching_tail_survives_pack_and_answer(paths: cfg.WikiPaths) -> None:
    _insert(paths, "filler " * 400 + "Gaussian Splatting UNIQUE_274")
    items, _ = _search_hits(paths, "Gaussian Splatting", 8, [])
    item, = items
    payload = _item_payload(item, {})
    assert payload["record_id"] == "Notes/research.md"
    assert payload["source_span_ids"] == ["SPN-274"]
    assert payload["support_state"] == "uncertain"
    assert len(payload["detail"]) <= 1200
    assert "Gaussian Splatting UNIQUE_274" in _context_evidence_block([payload])


@pytest.mark.parametrize("body", ["  Open\n  sentence.  ", "  body only" * 130], ids=["short", "long"])
def test_title_only_match_preserves_original_prefix(paths: cfg.WikiPaths, body: str) -> None:
    _insert(paths, body)
    hit, = search.query(paths, "Research", mode="lex", persist=False).hits
    items, _ = _search_hits(paths, "Research", 8, [])
    assert hit.snippet == body[:280]
    assert items[0].text == body[:1200]
