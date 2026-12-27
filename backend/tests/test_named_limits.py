"""A named method and its limitation must each survive an independent source check."""

from dataclasses import replace

import pytest

from curator import curate_yml, db
from curator.context_service import _locator_map
from curator.retrieval import paper as source
from curator.retrieval.models import EvidenceItem, QueryRequest

from .test_paper_passages import add, paper as paper

_METHOD = ("The fitted drift of the sensor may deviate from the optimum due to noise. "
           "To mitigate, we apply local refinement to each trajectory.")
_LIMIT = ("Despite our method's accuracy, strong interference or heavy noise can still induce failures. "
          "The drift detector is unreliable under these conditions.")
_MINIMUM = "The drift solver requires a minimum of three calibrated beacons for triangulation."
_RELAX = "Adding samples allows the drift solver to overcome the minimal requirement of 3 calibrated beacons."
_FAILURE = QueryRequest(question="Polar Flux Tracking 논문에서 잡음 보정에도 실패하는 조건은?",
                        english_query="drift estimation noise correction failure", knowledge_mode="research")
_FEWER = QueryRequest(question="Polar Flux Tracking 논문에서 수량이 적을 때 적용 조건은?",
                      english_query="fewer than three calibrated beacons additional samples",
                      knowledge_mode="discovery")


def _original(path, text, page):
    key = add(path, text, page=page)
    return EvidenceItem(key, "search_hit", "Approach", text, source_span_ids=[key])


def test_named_method_and_adverse_result_follow_other_ranked_prose(paper):
    path = paper[0]
    start = _original(path, "The accelerated drift estimation step combines the measurements.", 2)
    method = _original(path, _METHOD, 5)
    limit = _original(path, _LIMIT, 11)
    items = source.named_limits(path, _FAILURE, None, [start])
    assert [(i.id, i.text) for i in items] == [(i.id, i.text) for i in (method, limit)]
    assert all(i.kind == "source_span" and i.source_span_ids == [i.id] for i in items)
    locators = _locator_map(path, items)
    assert [locators[i.id].page_number for i in items] == [5, 11]
    assert [i.id for i in source.named_limits(path, _FAILURE, None, [method])] == [limit.id]
    assert not source.named_limits(path, _FAILURE, None, [method, limit])


@pytest.mark.parametrize("fault", [
    "page", "other topic", "other method", "scope", "other paper", "policy", "caption", "conflict",
    "stale", "code", "missing", "derived", "unsupported", "search", "not requested", "comparison",
    "unrelated", "no subject", "disconnected", "different rule", "title only",
])
def test_named_pairs_require_unambiguous_visible_source(paper, fault):
    path = paper[0]
    method = {
        "other method": _METHOD.replace("noise", "oversampling"),
        "disconnected": "The noise distorts drift measurements. We report speeds. To mitigate, we apply a filter.",
        "title only": _METHOD.replace("noise", "tracking"),
    }.get(fault, _METHOD)
    limit = {
        "caption": "The results were measured. Figure 1. " + _LIMIT,
        "other topic": _LIMIT.replace("noise", "corrosion"),
        "comparison": "Compared with another approach, " + _LIMIT.lower(),
        "unrelated": "Unrelated cable noise can induce failures. We omit the remaining server analysis.",
        "no subject": "Poor signal can induce failures. Measurements of drift and noise were recorded.",
        "different rule": "Exposure to noise did not induce failures in the drift detector.",
        "title only": _LIMIT.replace("noise", "tracking"),
    }.get(fault, _LIMIT)
    start = _original(path, "The accelerated drift estimation step combines the measurements.", 2)
    add(path, method, page=5)
    key = add(path, limit, page=5 if fault == "page" else 11, code=fault == "code")
    if fault == "conflict":
        add(path, _LIMIT.replace("strong", "weak"), page=12)
    if fault == "stale":
        with db.connect(path) as conn:
            conn.execute("UPDATE search_documents SET body=body || ' invalid' WHERE record_id=?", (key,))
    if fault == "missing":
        start.text += " Unverified."
    if fault == "derived":
        start.truth_status = "derived"
    policy = None
    if fault == "policy":
        policy = replace(curate_yml.compile_curate_policy(curate_yml.CurateSpec(project="lab")),
                         source_exclude=("refs/**",))
    question = {
        "scope": _FAILURE.question + " 2쪽",
        "other paper": "Unrelated Analysis Paper 실패 조건은?",
        "not requested": "Polar Flux Tracking 논문에서 보정해줘.",
    }.get(fault, _FAILURE.question)
    request = replace(_FAILURE, question=question,
                      knowledge_mode="search" if fault == "search" else "research",
                      english_query="tracking drift failure" if fault == "unsupported" else _FAILURE.english_query)
    assert not source.named_limits(path, request, policy, [start])


@pytest.mark.parametrize("fault", ["", "value", "unit", "fraction", "modifier", "no match", "wrong query"])
def test_relaxation_keeps_the_entire_minimum_unit(paper, fault):
    path = paper[0]
    prior = _original(path, _MINIMUM, 3)
    limit = {
        "value": _RELAX.replace("3", "13"),
        "unit": _RELAX.replace("beacons", "cameras"),
        "fraction": _RELAX.replace("3", "1/3"),
        "modifier": _RELAX.replace("calibrated ", ""),
        "no match": _RELAX.replace("samples", "observations"),
    }.get(fault, _RELAX)
    key = add(path, limit, page=7)
    req = _FEWER
    if fault == "wrong query":
        req = replace(req, english_query=req.english_query.replace("three", "two"))
    items = source.named_limits(path, req, None, [prior])
    assert [(i.id, i.text) for i in items] == ([] if fault else [(key, limit)])
