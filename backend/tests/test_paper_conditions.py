"""A condition in a distant paragraph is a separate, independently checked citation."""

from dataclasses import replace

import pytest

from curator import curate_yml, db
from curator.context_service import _locator_map
from curator.pipeline.source_spans import _hash
from curator.retrieval import paper
from curator.retrieval.materializer import pdf_page_revision
from curator.retrieval.models import EvidenceItem

from .test_paper_passages import register

_RULE = "For a target, the detector keeps the earliest crossing when integrated signal reaches 0.72."
_EXCEPTION = "If the integrated signal fails to reach 0.72, choose the last crossing instead."


def passage(path, text, page, owner=1, *, code=False):
    name = f"Experiment{owner}.md"
    sid = db.upsert_source_span(
        path, source_id=owner, relpath=name, content_hash=_hash(text), text_preview=text[:200],
        span_type="paragraph", section_title="Details", toc_id="q", page_number=page,
    )
    row = db.get_source_spans_by_ids(path, [sid])[0]
    db.upsert_search_document(
        path, record_type="source_span", source_id=owner, record_id=sid, title="Details", body=text,
        content_hash="h", dependency_hash="d", provenance={
            "source_span_ids": [sid], "page_number": page, "span_type": "code" if code else "paragraph",
            "pdf_page_revision": pdf_page_revision(row, "h", page, file_only=False),
        },
    )
    return EvidenceItem(sid, "search_hit", "Details", text, source_span_ids=[sid])


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    for i in (1, 2):
        register(path, f"Experiment{i}.md")
    return path


@pytest.mark.parametrize("long", [True, False])
def test_separate_condition_follows_visible_excerpt_and_preserves_navigation(path, long):
    padding = "Several observations are available. " * (60 if long else 0)
    anchor = passage(path, padding + _RULE, 3)
    target = passage(path, padding + _EXCEPTION + " " + padding, 19)
    result = paper.qualifying_passage(path, [replace(anchor, text=_RULE)], None)
    assert result is not None
    source, item = result
    assert source == anchor.id and item.id == item.artifact_id == target.id
    assert item.source_span_ids == [item.id] and item.kind == "source_span"
    assert _EXCEPTION in item.text and item.text in target.text and len(item.text) <= 1200
    assert _locator_map(path, [item])[item.id].page_number == 19


def test_shared_technical_phrase_without_number(path):
    anchor = passage(path, "The estimator reconstructs the focal envelope from the alignment baseline.", 3)
    exception = passage(path, "The only exception is when the focal envelope overlaps the baseline.", 11)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result is not None and result[1].id == exception.id


@pytest.mark.parametrize("fault", [
    "different paper", "same page", "code", "changed", "new source", "wrong citation", "caption", "stale",
    "scope", "tie", "not shown", "already ranked", "other threshold", "boilerplate", "unrelated", "plain",
])
def test_conditions_require_visible_specific_link_and_verified_source(path, fault):
    anchor = passage(path, _RULE, 3)
    body = {
        "other threshold": _EXCEPTION.replace("0.72", "0.27"),
        "caption": "Figure 6. " + _EXCEPTION,
        "boilerplate": "Except for this watermark, " + _RULE,
        "unrelated": "If the experiment fails to reach 0.72, the detector will discard the target.",
        "plain": "The integrated signal at the first crossing for this experiment is 0.72.",
    }.get(fault, _EXCEPTION)
    target = passage(path, body, 3 if fault == "same page" else 19,
                     2 if fault == "different paper" else 1, code=fault == "code")
    if fault == "tie":
        passage(path, _EXCEPTION.replace("last", "next"), 20)
    if fault == "not shown":
        anchor = replace(anchor, text="For a target, the detector keeps the earliest crossing")
    if fault == "stale":
        anchor = replace(anchor, evidence_status="stale")
    with db.connect(path) as conn:
        if fault == "changed":
            conn.execute("UPDATE search_documents SET body=body || ' corrupted' WHERE record_id=?", (target.id,))
        if fault == "new source":
            conn.execute("UPDATE sources SET content_hash='edited'")
        if fault == "wrong citation":
            conn.execute("UPDATE search_documents SET provenance_json=json_set(provenance_json, "
                         "'$.source_span_ids[0]', ?) WHERE record_id=?", (anchor.id, target.id))
    policy = None
    if fault == "scope":
        policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=("Experiment1.md",))
    anchors = [anchor, target] if fault == "already ranked" else [anchor]
    assert paper.qualifying_passage(path, anchors, policy) is None


def test_conditional_exception_beats_unrelated_negative_assertion(path):
    anchor = passage(path, "The estimator reconstructs the focal envelope from the alignment baseline.", 3)
    noise = "The estimator and focal envelope are not independent of the alignment baseline."
    passage(path, noise, 8)
    exception = passage(path, "The only exception is when the focal envelope overlaps the baseline.", 11)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result is not None and result[1].id == exception.id


@pytest.mark.parametrize("noise", [
    "The estimator and focal envelope are not independent of the alignment baseline.",
    "An exception is the focal envelope alignment baseline by Pei et al. [3].",
    "In contrast to earlier work ([25] being an exception), the focal envelope uses a baseline.",
    "If camera speed exceeds its limit, shorten the exposure. The focal envelope uses a baseline.",
])
def test_affirmative_comparisons_citations_and_disjoint_sentences_are_not_qualifiers(path, noise):
    anchor = passage(path, "The estimator reconstructs the focal envelope from the alignment baseline.", 3)
    passage(path, noise, 9)
    assert paper.qualifying_passage(path, [anchor], None) is None


def test_explicit_exception_has_priority_over_weak_limitations_and_number_words(path):
    anchor = passage(path, "Our focal envelope contains three channels on one alignment baseline.", 3)
    passage(path, "A focal envelope with three channels cannot be obtained for every alignment baseline.", 4)
    passage(path, "Our only exception occurs when one of three filters is used in the focal envelope.", 5)
    exception = passage(path, "The only exception occurs when the focal envelope overlaps the baseline.", 6)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result is not None and result[1].id == exception.id


def test_interrupted_page_text_cannot_borrow_terms_from_a_caption(path):
    anchor = passage(path, _RULE, 3)
    interrupted = "If this scenario applies, the error is shown in\nFigure 1: Integrated signal crossing 0.72."
    passage(path, "An introductory note. " * 60 + interrupted, 9)
    assert paper.qualifying_passage(path, [anchor], None) is None


@pytest.mark.parametrize("field,value", [
    ("record_id", "unknown"), ("record_type", "knowledge_unit"), ("relpath", "Experiment2.md"),
    ("span_type", "heading_section"),
])
def test_conflicting_projection_identity_is_not_evidence(path, field, value):
    anchor = passage(path, _RULE, 3)
    target = passage(path, _EXCEPTION, 19)
    with db.connect(path) as conn:
        conn.execute("UPDATE search_documents SET provenance_json=json_set(provenance_json, ?, ?) WHERE record_id=?",
                     ("$." + field, value, target.id))
    assert paper.qualifying_passage(path, [anchor], None) is None
