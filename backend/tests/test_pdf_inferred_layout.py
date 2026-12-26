"""Verify physical PDF coverage and exact hydration across layout revisions."""

import hashlib
import json
from types import SimpleNamespace

from curator import ingest_raw
from curator.pipeline import compile as compiler, source_spans


def paper(*texts, toc=None):
    pages = [{"page": i, "text": text} for i, text in enumerate(texts, 1)]
    return SimpleNamespace(file_type="pdf", metadata={"pdf_pages": pages, "pdf_toc": toc or []})


def test_layout_keeps_preamble_continuation_and_multiple_same_page_headings():
    parsed = paper("Opening text", "  ", "Before\n1. Method\nBody\n2. Evaluation\nResult", "Later")
    sections = ingest_raw._extract_pdf_sections(parsed)
    assert [(s["page"], s["text"]) for s in sections] == [
        (1, "Opening text"), (3, "Before"), (3, "1. Method\nBody"),
        (3, "2. Evaluation\nResult"), (4, "Later"),
    ]
    assert [s["title"] for s in sections[2:4]] == ["1. Method", "2. Evaluation"]
    assert len({s["id"] for s in sections}) == len(sections)
    records = source_spans.spans_from_sections(sections)
    assert [(s.page_number, s.text) for s in records] == [(s["page"], s["text"]) for s in sections]


def test_bibliography_does_not_replace_pages_or_an_explicit_outline():
    texts = ("Opening", "2024. An article.\n2025. Other work.", "Closing")
    sections = ingest_raw._extract_pdf_sections(paper(*texts))
    assert [(s["page"], s["title"], s["text"]) for s in sections] == [
        (i, f"Page {i}", text) for i, text in enumerate(texts, 1)
    ]
    toc = [{"page": 1, "level": 1, "title": "Title"}, {"page": 3, "level": 2, "title": "End"}]
    explicit = ingest_raw._extract_pdf_sections(paper(*texts, toc=toc))
    assert [(s["title"], s["text"]) for s in explicit] == [
        ("Title", texts[0] + "\n\n" + texts[1]), ("End", "Closing"),
    ]


def test_old_and_new_same_page_span_hashes_survive_without_a_second_parse(tmp_path, monkeypatch):
    text = "1. Method\nTest one.\n2. Evaluation\nTest two."
    parsed = paper("Opening", text)
    calls = []
    target = tmp_path / "paper.pdf"
    monkeypatch.setattr(compiler.parsers, "parse", lambda path: calls.append(path) or parsed)
    index = compiler._span_text_index(target)
    assert calls == [target]
    for old_or_new in (text, "Opening", "1. Method\nTest one.", "2. Evaluation\nTest two."):
        assert index[source_spans._hash(old_or_new)] == old_or_new
    assert source_spans._hash("Other source") not in index


def test_new_parser_does_not_reuse_an_incomplete_old_map(tmp_path, monkeypatch):
    target = tmp_path / "paper.pdf"
    digest = b"revision"
    old = json.dumps(["pdf-spans-v1", "1.0", "1.0", str(target), digest.hex()])
    monkeypatch.setattr(compiler.metadata, "version", lambda name: "1.0")
    key = compiler._pdf_cache_identity(target, digest)
    assert key and key != hashlib.sha256(old.encode()).hexdigest()


def test_apparent_headings_inside_pdf_code_preserve_fence_and_example_math():
    for block in ("~~~text\nRESULTS\n$$x=y$$\n~~~", "````txt\n```\n1. Results\n$$x=y$$\n````"):
        parsed = paper(f"Introduction\n{block}\nMethods\nBody")
        sections = ingest_raw._extract_pdf_sections(parsed)
        assert [part["title"] for part in sections] == ["Introduction", "Methods"]
        spans = source_spans.spans_from_sections(sections)
        assert [(s.span_type, s.text) for s in spans if s.span_type in ("code", "equation")] == [("code", block)]
        # Legacy headings count even when they were in code. The old page
        # hash map still needs exactly the same structural partition.
        old = ingest_raw._infer_sections_from_layout(parsed.metadata["pdf_pages"], legacy=True)
        assert len(old) == 3 and old[-1]["text"] == parsed.metadata["pdf_pages"][0]["text"]


def test_apparent_headings_inside_pdf_displays_do_not_break_the_equation():
    for block in ("$$\nABC\n$$", "$$\r\n\r\n1. Expression\r\n$$"):
        parsed = paper(f"Introduction\n{block}\nMethods\nBody")
        sections = ingest_raw._extract_pdf_sections(parsed)
        assert [part["title"] for part in sections] == ["Introduction", "Methods"]
        assert [s.text for s in source_spans.spans_from_sections(sections) if s.span_type == "equation"] == [block]
