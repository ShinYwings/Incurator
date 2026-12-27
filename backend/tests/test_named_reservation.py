"""Exercise the boundary between graph evidence and primary passage lookup."""

import pytest

from curator.retrieval import evidence
from curator.retrieval.models import EvidenceItem, EvidencePack, QueryRequest

from .test_natural_evidence import paths, span  # noqa: F401


def _item(paths, text, source=1):
    sid = span(paths, text, kind="paragraph", source=source)
    return EvidenceItem(sid, "search_hit", "Model", text, source_span_ids=[sid])


@pytest.mark.parametrize("mode,route", [("research", "global"), ("discovery", "explore")])
def test_verified_primary_avoids_redundant_search(paths, monkeypatch, mode, route):
    primary = _item(paths, "The paired loss couples two observations.")
    graph = EvidenceItem("graph", "community_report", "Loss", "Summary")
    req = QueryRequest(question="How is the paired loss computed in Dual Observations?", knowledge_mode=mode)
    monkeypatch.setattr(evidence, "named_passages", lambda *a: [primary])
    monkeypatch.setattr(evidence, "_search_hits", lambda *a, **kw: pytest.fail("redundant lookup"))
    pack = EvidencePack(route, items=[graph])
    evidence._reserve_originals(paths, req, pack, None)
    assert pack.items == [primary, graph]
    assert pack.source_span_ids == [primary.id]
    assert pack.retrieval_trace["named_pdf_items"] == 1


@pytest.mark.parametrize("has_graph,method", [(False, True), (True, True), (True, False)])
def test_ordinary_lookup_on_missing_proof_or_explicit_citation(paths, monkeypatch, has_graph, method):
    hit = _item(paths, "Complete source.")
    graph = EvidenceItem("graph", "community_report", "Loss", "Summary")
    question = "How is paired loss computed?" if method else "How is the method cited in [9]?"
    req = QueryRequest(question=question, knowledge_mode="research")
    pack = EvidencePack("explore", items=[graph] if has_graph else [])

    def lookup(*args):
        assert has_graph and method
        return []

    monkeypatch.setattr(evidence, "named_passages", lookup)
    monkeypatch.setattr(evidence, "_search_hits", lambda *a, **kw: ([hit], {"ordinary": True}))
    evidence._reserve_originals(paths, req, pack, None)
    assert pack.items[0] == hit
    assert pack.retrieval_trace == {"ordinary": True}


@pytest.mark.parametrize("question,prefer_body", [
    ("How does the paired loss work?", True),
    ("How does Fig. 2 illustrate the loss?", False),
    ("그림 2의 실험 내용을 설명해 줘.", False),
    ("How is the method cited in the references?", False),
])
def test_method_evidence_keeps_captions_and_preprints_as_fallback(paths, question, prefer_body):
    items = [
        _item(paths, "- [5] White, A., Blue, B.: Matching by pairs. arXiv preprint arXiv:2011.12345 (2020)"),
        _item(paths, "**----- Start of picture text -----**<br>Training"),
        _item(paths, "Fig. 2. Quantitative comparison of paired losses."),
        _item(paths, "Our paired loss is the distance between two observations."),
    ]
    pack = EvidencePack("local", items=list(items))
    req = QueryRequest(question=question, knowledge_mode="research")
    evidence._reserve_originals(paths, req, pack, None, ranked=items)
    assert pack.items == ([items[-1], *items[:-1]] if prefer_body else items)


def test_local_diversity_preserves_remaining_verified_paper_prose(paths, monkeypatch):
    # Unlike graph-only lookup, the local ranking contains another
    # source. Diversifying the prefix must not silently drop page three.
    named = [_item(paths, "A method passage on page " + str(page)) for page in (1, 2, 3)]
    ranked = [_item(paths, "A second related study.", source=2)]
    pack = EvidencePack("local", items=list(ranked))
    req = QueryRequest(question="How does the method work?", knowledge_mode="research")
    monkeypatch.setattr(evidence, "named_passages", lambda *a: named)
    evidence._reserve_originals(paths, req, pack, None, ranked=ranked)
    assert pack.items == [named[0], ranked[0], named[1], named[2]]
    assert named[2].id in pack.source_span_ids
    assert not pack.qualification


def test_keep_primary_link_ahead_of_other_named_limitations(paths, monkeypatch):
    named = [_item(paths, "Named paper " + str(page)) for page in (1, 2, 3)]
    ranked = [_item(paths, "Other study", source=2)]
    limit = _item(paths, "Supported condition.")
    pack = EvidencePack("local", items=list(ranked))
    req = QueryRequest(question="How does the method work?", knowledge_mode="research")
    monkeypatch.setattr(evidence, "named_passages", lambda *a: named)
    monkeypatch.setattr(evidence, "qualifying_passage", lambda *a: (named[0].id, limit))
    evidence._reserve_originals(paths, req, pack, None, ranked=ranked)
    assert pack.qualification == (named[0].id, limit.id)
    assert named[-1] not in pack.items
