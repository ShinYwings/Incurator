"""Phase 4 (v0.3.1): deterministic markdown source-span extraction."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from curator import db
from curator.pipeline import source_spans as ss


def _sections_from_markdown(text: str):
    # Mirror ingest_raw._extract_markdown_sections shape without importing the
    # heavy module: one section here, exercising the within-section splitter.
    return [{"id": "s1", "title": "Body", "page": 1, "text": text}]


def test_paragraphs_become_separate_spans() -> None:
    text = "First paragraph.\n\nSecond paragraph."
    spans = ss.spans_from_sections(_sections_from_markdown(text))
    types = [s.span_type for s in spans]
    assert types == ["paragraph", "paragraph"]
    assert spans[0].text == "First paragraph."
    assert spans[1].text == "Second paragraph."


def test_equation_block_is_its_own_span() -> None:
    text = "Intro text.\n\n$$E = mc^2$$\n\nAfter."
    spans = ss.spans_from_sections(_sections_from_markdown(text))
    kinds = [s.span_type for s in spans]
    assert "equation" in kinds
    eq = next(s for s in spans if s.span_type == "equation")
    assert eq.text == "$$E = mc^2$$"  # delimiters preserved exactly


def test_code_block_is_its_own_span() -> None:
    text = "Use this:\n\n```python\nprint('hi')\n```\n\nDone."
    spans = ss.spans_from_sections(_sections_from_markdown(text))
    code = [s for s in spans if s.span_type == "code"]
    assert len(code) == 1
    assert "print('hi')" in code[0].text


@pytest.mark.parametrize("fence", ["```", "~~~"])
@pytest.mark.parametrize("example", ["$$x=0$$", "$$unclosed"])
def test_code_examples_leave_only_the_real_display(fence: str, example: str) -> None:
    code = f"{fence}md\n{example}\n{fence}"
    text = f"Before\n\n{code}\n\n$$x=1$$\n\nAfter"
    spans = ss.spans_from_sections(_sections_from_markdown(text))
    assert [(s.span_type, s.text) for s in spans] == [
        ("paragraph", "Before"), ("code", code), ("equation", "$$x=1$$"), ("paragraph", "After"),
    ]


def test_inline_examples_remain_part_of_the_paragraph() -> None:
    paragraph = "Examples `$$x=0$$` and ``a ` $$``."
    spans = ss.spans_from_sections(_sections_from_markdown(paragraph + "\n\n$$x=1$$"))
    assert [(s.span_type, s.text) for s in spans] == [
        ("paragraph", paragraph), ("equation", "$$x=1$$"),
    ]


def test_code_fence_inside_section_owns_its_heading_and_dollars() -> None:
    from curator.ingest_raw import _extract_markdown_sections

    code = "~~~~md\n# Example\n~~~\n$$x=0$$\n~~~~"
    text = f"# Start\n{code}\n## Real\n$$x=1$$\n~~~\n$$unclosed=2$$"
    sections = _extract_markdown_sections(text, default_title="Book")
    assert [s["title"] for s in sections] == ["Start", "Real"]
    spans = ss.spans_from_sections(sections)
    assert [(s.section_title, s.span_type, s.text) for s in spans] == [
        ("Start", "code", code), ("Real", "equation", "$$x=1$$"),
        ("Real", "code", "~~~\n$$unclosed=2$$"),
    ]


def test_fenced_example_before_first_heading_survives() -> None:
    from curator.ingest_raw import _extract_markdown_sections

    code = "```md\n# Example\n$$x=0$$\n```"
    sections = _extract_markdown_sections(f"{code}\n# Actual\n$$x=1$$", default_title="Book")
    assert [(s.section_title, s.span_type, s.text) for s in ss.spans_from_sections(sections)] == [
        ("Book", "code", code), ("Actual", "equation", "$$x=1$$"),
    ]


def test_single_chunk_section_is_heading_section() -> None:
    spans = ss.spans_from_sections([{"id": "s1", "title": "T", "page": 1, "text": "Just one line."}])
    assert len(spans) == 1
    assert spans[0].span_type == "heading_section"
    assert spans[0].toc_id == "s1"
    assert spans[0].section_title == "T"


def test_empty_section_skipped() -> None:
    spans = ss.spans_from_sections([{"id": "s1", "title": "T", "page": 1, "text": "   "}])
    assert spans == []


def test_content_hash_is_stable_and_text_sensitive() -> None:
    a = ss.spans_from_sections(_sections_from_markdown("X.\n\nY."))
    b = ss.spans_from_sections(_sections_from_markdown("X.\n\nY."))
    assert [s.content_hash for s in a] == [s.content_hash for s in b]
    assert a[0].content_hash != a[1].content_hash


def test_store_source_spans_roundtrip_and_idempotent() -> None:
    with tempfile.TemporaryDirectory() as t:
        dbp = Path(t) / "state.sqlite"
        db.init_db(dbp)
        with db.connect(dbp) as conn:
            conn.execute(
                "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
                "VALUES (?, ?, ?, ?, datetime('now'))",
                ("03_Notes/x.md", "h", "md", 1),
            )
        spans = ss.spans_from_sections(_sections_from_markdown("A.\n\nB."))
        ids = ss.store_source_spans(dbp, 1, "03_Notes/x.md", spans)
        assert len(ids) == 2 and all(i.startswith("SPAN-") for i in ids)
        # Idempotent: same content reuses ids.
        ids2 = ss.store_source_spans(dbp, 1, "03_Notes/x.md", spans)
        assert ids2 == ids
        rows = db.list_source_spans(dbp, 1)
        assert {r["span_type"] for r in rows} == {"paragraph"}
        assert all(r["text_preview"] for r in rows)
