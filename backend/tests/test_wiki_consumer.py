"""The answer prompt must distinguish a source link from claim validation."""

import pytest

from curator.context_service import _item_payload, _locator_from_span
from curator.retrieval.models import EvidenceItem
from curator.retrieval.orchestrator import _context_evidence_block


@pytest.mark.parametrize(("support", "formula"), [
    ("verified", "preserved_in_text"),
    ("uncertain", "uncertain"),
    ("unchecked", "uncertain"),
])
def test_linked_formula_retains_its_own_verdict(support: str, formula: str) -> None:
    item = EvidenceItem(
        id="KNU-274", kind="search_hit", title="방사휘도", text=r"$L(x)=I(x)/\pi$",
        support_status=support, formula_status=formula, source_span_ids=["SPAN-274"],
    )
    locator = _locator_from_span(
        {"source_id": 1, "relpath": "Notes/조명.md", "section_title": "방사휘도"}, {}
    )
    payload = _item_payload(item, {"SPAN-274": locator})
    assert payload["truth_state"] == "source_supported"
    assert payload["formula_state"] == formula
    block = _context_evidence_block([payload])
    assert block.startswith("[search_hit KNU-274] 방사휘도\n")
    assert f"support={support}" in block
    assert f"formula={formula}" in block
    assert "source_spans: SPAN-274" in block
    assert block.endswith(item.text)


def test_stale_nonclaim_and_legacy_pack_do_not_acquire_formula_verdicts() -> None:
    item = EvidenceItem(
        id="ENT-1", kind="entity", title="Projection", text="Preview",
        source_span_ids=[f"SPAN-{i}" for i in range(10)],
    )
    payload = _item_payload(item, {})
    assert "formula_state" not in payload
    block = _context_evidence_block([payload])
    assert "freshness=stale" in block
    assert "support=not_applicable" in block
    assert "formula=" not in block
    assert "SPAN-7 (+2 more)" in block
    legacy = {"kind": "source_span", "item_id": "SPAN-1", "summary": "Old", "detail": "Text"}
    assert _context_evidence_block([legacy]) == "[source_span SPAN-1] Old\nText"


def test_equal_section_titles_keep_their_distinct_formula_sources() -> None:
    items = []
    for sid, path, formula in [("1", "기하/A.md", "a=b"), ("2", "B.md", "a=-b")]:
        item = EvidenceItem(
            id=sid, kind="search_hit", title="Projection",
            text="$$" + formula + r"\tag{29}$$", source_span_ids=[sid],
        )
        locator = _locator_from_span(
            {"source_id": int(sid), "relpath": path, "section_title": "Projection"}, {}
        )
        items.append(_item_payload(item, {sid: locator}))
    first, second = _context_evidence_block(items).split("\n\n")
    assert "vault_source: 기하/A.md#Projection\n$$a=b" in first
    assert "vault_source: B.md#Projection\n$$a=-b" in second


@pytest.mark.parametrize(("kind", "path", "status", "expected"), [
    ("promoted_wiki", "02_Wiki/Note.md", "fallback_file", "02_Wiki/Note.md"),
    ("vault_pdf", "Paper.pdf", "exact", "Paper.pdf#page=7"),
])
def test_vault_location_obeys_source_kind_and_status(
    kind: str, path: str, status: str, expected: str,
) -> None:
    locator = {"source_kind": kind, "relpath": path, "locator_status": status,
               "heading": "Unconfirmed", "page_number": 7}
    block = _context_evidence_block([{"source_span_ids": ["SPAN-1"], "locator": locator}])
    assert block.endswith("vault_source: " + expected)


@pytest.mark.parametrize("heading", ["/Users/private", "file:///private", "Intro\nprivate"])
def test_unsafe_heading_degrades_to_file(heading: str) -> None:
    locator = {"source_kind": "vault_markdown", "relpath": "A.md", "locator_status": "exact",
               "heading": heading}
    block = _context_evidence_block([{"source_span_ids": ["SPAN-1"], "locator": locator}])
    assert block.endswith("vault_source: A.md")


@pytest.mark.parametrize("override", [
    {"relpath": "/Users/private/a.md"}, {"relpath": "C:/private/a.md"},
    {"relpath": "../private/a.md"}, {"relpath": r"\\server\private\a.md"},
    {"relpath": "file:///private/a.md"}, {"relpath": "https://private/a.md"},
    {"source_kind": "external_uri"}, {"external_uri": "zotero://private"},
    {"locator_status": "stale"}, {"relpath": "a\nprivate.md"},
])
def test_does_not_render_unsafe_or_ambiguous_locations(override: dict[str, str]) -> None:
    locator = {"source_kind": "vault_markdown", "relpath": "A.md", "locator_status": "exact"}
    items = [
        {"source_span_ids": ["SPAN-1"], "locator": {**locator, **override}},
        {"source_span_ids": ["SPAN-1", "SPAN-2"], "locator": locator},
    ]
    assert "vault_source:" not in _context_evidence_block(items)
