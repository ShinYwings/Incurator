"""Keep a qualifier's own citation separate from the main method."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from curator import context_service
from curator.retrieval import evidence
from curator.retrieval.models import EvidenceItem, EvidencePack, QueryRequest

from .test_natural_evidence import paths as paths, span
from .test_paper_conditions import _EXCEPTION, _RULE, passage, path as path


def _hit(paths, body):
    sid = span(paths, body, kind="paragraph")
    return EvidenceItem(sid, "source_span", "Method", body, source_span_ids=[sid])


@pytest.mark.parametrize("mode", ["research", "discovery"])
@pytest.mark.parametrize("existing", ["missing", "duplicate", "stale"])
def test_condition_delivery_preserves_originals_and_graph(paths, monkeypatch, mode, existing):
    main, second, third, extra = [_hit(paths, s) for s in ("Flux tracking", "Step", "Scope", "If tracking fails")]
    report = EvidenceItem("rep", "community_report", "Flux tracking", "Flux")
    pack = EvidencePack("explore", items=[report])
    if existing != "missing":
        pack.items.append(extra if existing == "duplicate" else replace(extra, evidence_status="stale"))
    req = QueryRequest(question="How does flux tracking work?", knowledge_mode=mode, english_query="flux tracking")
    monkeypatch.setattr(evidence, "named_passages", lambda *a: [main, second, third])

    def check_query(path, anchors, policy, query, ranked):
        assert query == "flux tracking"
        return main.id, extra

    monkeypatch.setattr(evidence, "qualifying_passage", check_query)
    evidence._reserve_originals(paths, req, pack, None)
    assert [it.id for it in pack.items if it != report] == [main.id, second.id, third.id, extra.id]
    assert pack.items.index(report) == (1 if mode == "discovery" else 3 if existing == "stale" else 4)
    if existing == "stale":
        assert not pack.qualification
    else:
        assert pack.qualification == (main.id, extra.id)
        assert extra.id in pack.source_span_ids


@pytest.mark.parametrize("mode", ["research", "discovery"])
@pytest.mark.parametrize("preview", ["complete", "unverified", "missing clause"])
def test_qualifier_keeps_only_verified_longer_ranked_context(path, mode, preview):
    rule = passage(path, _RULE, 4)
    full = _EXCEPTION + " The detector records the residual delay to correct the following frame."
    extra = passage(path, full, 17)
    existing = {"complete": full, "unverified": full + " Fabricated.", "missing clause": full[len(_EXCEPTION):]}
    pack = EvidencePack("local", items=[rule, replace(extra, text=existing[preview])])
    req = QueryRequest(question="Explain the integrated signal threshold.", knowledge_mode=mode)
    evidence._reserve_originals(SimpleNamespace(state_db=path), req, pack, None, ranked=[rule])
    assert pack.qualification == (rule.id, extra.id)
    assert [it.id for it in pack.items] == [rule.id, extra.id]
    assert pack.items[1].text == (full if preview == "complete" else _EXCEPTION)


@pytest.mark.parametrize("mode,question", [
    ("search", "How does flux tracking work?"),
    ("research", "Which references explain flux tracking?"),
    ("discovery", "Explain Fig. 3."),
])
def test_qualification_does_not_expand_literal_lookups(paths, monkeypatch, mode, question):
    hit = _hit(paths, "Flux tracking")
    monkeypatch.setattr(evidence, "qualifying_passage", lambda *a: pytest.fail("unexpected supplement"))
    pack = EvidencePack("local", items=[hit])
    req = QueryRequest(question=question, knowledge_mode=mode)
    evidence._reserve_originals(paths, req, pack, None, ranked=[hit])
    assert pack.items == [hit]


@pytest.mark.parametrize("fault", ["", "omitted", "owner", "page", "stale"])
def test_provider_label_only_connects_verified_visible_pages(paths, monkeypatch, fault):
    main, extra = _hit(paths, "Flux tracking"), _hit(paths, "If tracking fails")
    pack = EvidencePack("local", items=[main, extra], qualification=(main.id, extra.id))
    monkeypatch.setattr(evidence, "build_evidence", lambda *a, **kw: pack)
    from curator.retrieval.models import StructuredLocator

    locator = StructuredLocator(source_id=1, source_kind="vault_pdf", relpath="a.pdf",
                                page_number=2, heading=None, block_id=None, locator_status="exact",
                                toc_id=None, external_uri=None)
    other = replace(locator, page_number=None if fault == "page" else 6,
                    source_id=2 if fault == "owner" else 1, locator_status="stale" if fault == "stale" else "exact")
    monkeypatch.setattr(context_service, "_locator_map", lambda *a: {main.id: locator, extra.id: other})
    if fault == "omitted":
        main.text = "large text" * 800
    result = context_service.ContextService(paths).context_fetch(
        QueryRequest(question="Flux tracking", mode="local", knowledge_mode="research"), limit_tokens=320,
    )
    assert result["ok"]
    row = result["items"][-1]
    assert row["record_id"] == extra.id and row["detail"] == extra.text
    assert (main.id in row["summary"]) == (not fault)


@pytest.mark.parametrize("question,terms", [
    ("Explain the integrated signal crossing -fallback", "integrated signal"),
    ("3쪽의 신호 예외 조건만 설명해.", "signal exception"),
    ("Explain the signal crossing.", "signal crossing -fallback"),
])
def test_qualifier_respects_user_and_working_constraints(paths, monkeypatch, question, terms):
    hit = _hit(paths, "The measured signal reaches a crossing.")
    monkeypatch.setattr(evidence, "qualifying_passage", lambda *a: pytest.fail("scope bypass"))
    pack = EvidencePack("local")
    req = QueryRequest(question=question, knowledge_mode="research", english_query=terms)
    evidence._reserve_originals(paths, req, pack, None, ranked=[hit])
    assert pack.items == [hit]
