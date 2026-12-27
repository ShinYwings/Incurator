"""Physical PDF evidence must survive navigation and parser revisions."""

from curator import config, db, ingest_raw, parsers
from curator.pipeline import compile as compiler, source_spans


def document(target, texts, outline):
    pages = [{"page": number, "text": text} for number, text in enumerate(texts, 1)]
    return parsers.ParsedDocument(
        target, "pdf", "Article", "\n\n".join(texts), "hash", 1,
        metadata={"pdf_pages": pages, "pdf_toc": outline},
    )


def test_physical_registration_covers_front_matter_and_continuations_once(tmp_path, monkeypatch):
    path = tmp_path / "article.pdf"
    parsed = document(path, ["Abstract", "Opening", "", "Actual proof", "End"], [
        {"page": 2, "title": "Methods"}, {"page": 2, "title": "Setup"},
        {"page": 5, "title": "Results"},
    ])
    sections = ingest_raw._extract_structural_sections(parsed)
    records = source_spans.spans_from_parsed(parsed, sections)
    assert [(r.text, r.page_number) for r in records] == [
        ("Abstract", 1), ("Opening", 2), ("Actual proof", 4), ("End", 5),
    ]
    assert records[0].toc_id is None
    assert all(r.section_title is None and r.toc_id is None for r in records[1:3])
    assert records[3].section_title == "Results"
    monkeypatch.setattr(compiler.parsers, "parse", lambda _: parsed)
    _, compiled = compiler._source_records(config.WikiPaths(tmp_path), path.name)
    assert compiled == records


def test_inferred_heading_cannot_split_a_physical_paragraph(tmp_path):
    whole = "First line\n1. Method\nExample.\n2. Results\nMore."
    parsed = document(tmp_path / "article.pdf", [whole], [])
    sections = ingest_raw._extract_structural_sections(parsed)
    assert len(sections) > 1
    records = source_spans.spans_from_parsed(parsed, sections)
    assert [(r.text, r.page_number) for r in records] == [(whole, 1)]


def test_cached_hydration_verifies_physical_page_or_clears_old_locator(tmp_path, monkeypatch):
    paths = config.WikiPaths(tmp_path)
    paths.config_file.parent.mkdir(parents=True, exist_ok=True)
    paths.config_file.write_text("version: 2")
    path = tmp_path / "article.pdf"
    path.write_bytes(b"revision")
    parsed = document(path, ["Abstract", "~~~", "end\n~~~", "Proof", "Proof"], [
        {"page": 2, "title": "Chapter"},
    ])
    calls = []
    monkeypatch.setattr(compiler.parsers, "parse", lambda _: calls.append(path) or parsed)
    db.init_db(paths.state_db)
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
            "VALUES ('article.pdf', 'hash', 'pdf', 1, datetime('now'))"
        )
    old = source_spans.spans_from_sections(ingest_raw._extract_pdf_sections(parsed))
    assert old[0].text == "~~~\n\nend\n~~~"
    ids = source_spans.store_source_spans(paths.state_db, 1, path.name, old)
    assert old[1].text == "Proof" and old[1].page_number == 2
    for _ in range(2):
        compiler._pdf_span_index.cache_clear()
        locations = {}
        texts = compiler.hydrate_spans(paths.state_db, ids, locations)
        assert texts == {ids[0]: old[0].text, ids[1]: "Proof"}
        assert locations == {ids[0]: {"page_number": None}, ids[1]: {"page_number": 4}}
    assert calls == [path]
    path.unlink()
    missing = {}
    assert compiler.hydrate_spans(paths.state_db, ids, missing) == {}
    assert missing == {span_id: {"page_number": None} for span_id in ids}


def test_inferred_headings_must_identify_the_same_physical_paragraph(tmp_path, monkeypatch):
    path = tmp_path / "article.pdf"
    path.write_bytes(b"pdf")
    parsed = document(path, [
        "Introduction.\n\n1. Methods\n\nFirst.\n\nCommon.\n\n2. Results\n\nFinal.\n\nCommon.",
    ], [])
    sections = ingest_raw._extract_structural_sections(parsed)
    records = source_spans.spans_from_parsed(parsed, sections)
    spans = {r.text: r for r in records}
    assert spans["First."].section_title == "1. Methods"
    assert spans["Final."].section_title == "2. Results"
    assert spans["Common."].section_title is None
    assert spans["Common."].toc_id is None
    paths = config.WikiPaths(tmp_path)
    paths.config_file.parent.mkdir(parents=True, exist_ok=True)
    paths.config_file.write_text("version: 2")
    db.init_db(paths.state_db)
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
            "VALUES ('article.pdf', 'hash', 'pdf', 1, datetime('now'))"
        )
    # Recreate a stale historical title with the correct page and hash.
    spans["Final."].section_title = "1. Methods"
    ids = source_spans.store_source_spans(paths.state_db, 1, path.name, [spans["First."], spans["Final."]])
    monkeypatch.setattr(compiler.parsers, "parse", lambda _: parsed)
    for _ in range(2):
        compiler._pdf_span_index.cache_clear()
        locations = {}
        compiler.hydrate_spans(paths.state_db, ids, locations)
        assert locations[ids[0]] == {"page_number": 1}
        assert locations[ids[1]] == {"page_number": 1, "file_only": True}
