"""Physical page boundaries must not turn code examples into equations."""

from types import SimpleNamespace

import pytest

from curator import ingest_raw
from curator.pipeline import source_spans


def _records(*texts):
    pages = [{"page": i, "text": text} for i, text in enumerate(texts, 1)]
    outline = [{"page": 1, "title": "Methods"}]
    parsed = SimpleNamespace(file_type="pdf", metadata={"pdf_pages": pages, "pdf_toc": outline})
    sections = ingest_raw._extract_structural_sections(parsed)
    return source_spans.spans_from_parsed(parsed, sections)


@pytest.mark.parametrize("marker", ["~~~", "````"])
def test_cross_page_fence_protects_code_and_releases_prose(marker):
    head = f"{marker}tex\nexample"
    tail = f"$$x=y$$\n{marker}{marker[0]}"
    rows = _records("Intro.\n\n" + head, "$$x=z$$", tail + "\n\nActual result.\n\n$$x=w$$")
    assert [(row.page_number, row.span_type, row.text) for row in rows] == [
        (1, "paragraph", "Intro."), (1, "code", head),
        (2, "code", "$$x=z$$"), (3, "code", tail),
        (3, "paragraph", "Actual result."), (3, "equation", "$$x=w$$"),
    ]
    assert all(row.content_hash == source_spans._hash(row.text) for row in rows)


def test_partial_displays_remain_verbatim_without_claiming_a_complete_equation():
    rows = _records("Intro.\n$$\nx", "=y\n$$\nResult.\n\n$$a=b$$")
    assert [(row.page_number, row.span_type, row.text) for row in rows] == [
        (1, "paragraph", "Intro."), (1, "paragraph", "$$\nx"),
        (2, "paragraph", "=y\n$$"), (2, "paragraph", "Result."),
        (2, "equation", "$$a=b$$"),
    ]


@pytest.mark.parametrize("opening", ["~~~tex\nexample", "$$\nx"])
def test_unclosed_opener_cannot_consume_the_next_pages_display(opening):
    rows = _records(opening, "$$a=b$$\n\nValid prose.")
    assert [(row.span_type, row.text) for row in rows if row.page_number == 2] == [
        ("equation", "$$a=b$$"), ("paragraph", "Valid prose."),
    ]


@pytest.mark.parametrize("opening,block,kind", [
    ("~~~tex\nexample", "~~~\n$$a=b$$\n~~~", "code"),
    ("$$\nx", "$$a=b$$", "equation"),
])
def test_unclosed_opener_cannot_take_a_complete_block_after_prose(opening, block, kind):
    rows = _records(opening, f"Intro.\n\n{block}\n\nValid prose.")
    assert [(s.span_type, s.text) for s in rows if s.page_number == 2] == [
        ("paragraph", "Intro."), (kind, block), ("paragraph", "Valid prose."),
    ]


def test_separate_example_after_a_cross_page_close_stays_intact():
    rows = _records("~~~tex\ninput", "$$x=y$$\n~~~\nResult.\n~~~tex\nnext example\n~~~")
    assert [(s.span_type, s.text) for s in rows if s.page_number == 2] == [
        ("code", "$$x=y$$\n~~~"), ("paragraph", "Result."), ("code", "~~~tex\nnext example\n~~~"),
    ]
