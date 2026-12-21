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
