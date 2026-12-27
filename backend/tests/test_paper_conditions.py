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


@pytest.mark.parametrize("fault", ["", "citation", "other topic", "no support", "different claim", "other sentence"])
def test_repeated_cited_limitation_needs_shared_topic_and_local_query_support(path, fault):
    anchor = passage(path, "The fitting heuristic [9] averages the trace, which is not enough to locate a beacon.", 2)
    body = "This is not enough to stabilize flux according to [9], because each beacon spreads light."
    body = {
        "citation": body.replace("[9]", "[7]"),
        "other topic": body.replace("beacon", "sample"),
        "no support": body.replace("stabilize flux", "reduce drift"),
        "different claim": body.replace("not enough", "undefined"),
        "other sentence": "Previously shown in [9]. " + body.replace(" according to [9]", ""),
    }.get(fault, body)
    target = passage(path, body, 21)
    pair = paper.qualifying_passage(path, [anchor], None, "beacon fitting trace stabilize flux")
    if fault:
        assert not pair
    else:
        assert pair and pair[0] == anchor.id and pair[1].id == target.id and pair[1].text == body


@pytest.mark.parametrize("other", ["[5, 6]", "[5–6]", "[5-6]", "[9]"])
def test_second_reference_makes_a_repeated_limitation_ambiguous(path, other):
    anchor = passage(path, "The fitting heuristic [9] averages the trace, which is not enough to locate a beacon.", 2)
    passage(path, f"This is not enough to stabilize flux according to {other}, "
                  "although [9] describes the beacon hardware.", 21)
    assert not paper.qualifying_passage(path, [anchor], None, "beacon fitting trace stabilize flux")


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
    "- [Lee-98] J. Lee. On degeneracy of the focal envelope at a broad baseline. Proceedings, 1998.",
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


@pytest.mark.parametrize("ref", ["Algorithm 4.2(p109)", "(4.2–p89)", "Section 4.2"])
def test_cross_references_are_not_thresholds(path, ref):
    anchor = passage(path, f"See {ref} for an envelope of the baseline in the camera.", 6)
    passage(path, f"If the camera fails at the baseline, see the envelope in {ref}.", 9)
    assert paper.qualifying_passage(path, [anchor], None) is None


def test_absent_query_terms_do_not_mask_a_verified_threshold(path):
    anchor = passage(path, _RULE, 3)
    target = passage(path, _EXCEPTION, 19)
    pair = paper.qualifying_passage(path, [anchor], None, "calibration uncertainty")
    assert pair and pair[1].id == target.id


def test_specific_limitation_requires_topic_and_preserves_premise(path):
    anchor = passage(path, "The algorithm reconstructs the focal envelopes of the alignment baseline.", 3)
    body = ("The baseline may move during capture. "
            "Because in these cases the focal envelope may fail, repeat baseline calibration.")
    target = passage(path, body, 8)
    assert not paper.qualifying_passage(path, [anchor], None, "camera latency")
    pair = paper.qualifying_passage(path, [anchor], None, "focal envelope alignment")
    assert pair and pair[1].id == target.id and pair[1].text == body


@pytest.mark.parametrize("body", [
    "If the integrated signal (x = y, y = z, z = 3, q = 0.72), discard the first crossing.",
    "If the integrated signal fails to reach 0.72, choose the last cross-\ning instead.",
])
def test_equation_and_column_noise_do_not_create_new_links(path, body):
    anchor = passage(path, _RULE, 3)
    passage(path, body, 12)
    assert paper.qualifying_passage(path, [anchor], None) is None


def test_no_repeated_markdown_extraction_across_ranked_pages(path):
    anchor = passage(path, _RULE, 3)
    existing = passage(path, _EXCEPTION.replace("integrated", "**integrated**"), 8)
    passage(path, _EXCEPTION, 9)
    assert paper.qualifying_passage(path, [anchor, existing], None) is None


@pytest.mark.parametrize("unrelated", [
    "Compared with our detector, the estimated alignment gives a better focal envelope except on dataset B.",
    "We present our non-degenerate alignment of the baseline and the focal envelope.",
    "A focal envelope and baseline must be initialized simultaneously.",
])
def test_generic_description_not_a_method_exception(path, unrelated):
    anchor = passage(path, "The estimator reconstructs the focal envelope from the alignment baseline.", 3)
    passage(path, unrelated, 9)
    assert paper.qualifying_passage(path, [anchor], None) is None


def test_shared_temporal_phrase_and_plural_forms(path):
    anchor = passage(path, "Each marker is one that existed at some point in the previous frames.", 3)
    rule = passage(path, "For speed, we only include every marker that existed in the previous frame.", 9)
    pair = paper.qualifying_passage(path, [anchor], None)
    assert pair and pair[1].id == rule.id


def test_ranked_threshold_exception_is_not_followed_by_weaker_limitations(path):
    rule = passage(path, _RULE, 3)
    existing = passage(path, _EXCEPTION, 8)
    passage(path, "One limitation of the detector is that integrated signal needs processing.", 10)
    assert not paper.qualifying_passage(path, [rule, existing], None, "integrated signal crossing")


def test_explicit_failure_takes_priority_over_generic_alternative(path):
    anchor = passage(path, "The integrated signal, focal envelope and density baseline determine the crossing.", 2)
    body = ("The focal envelope and integrated signal in the density baseline may otherwise change. "
            "Skipping the focal envelope results in significant errors in the integrated signal.")
    passage(path, "Additional notes on this process. " * 40 + body, 9)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result and "Skipping" in result[1].text


def test_anaphor_keeps_adjacent_condition_in_long_paragraph(path):
    anchor = passage(path, "The integrated signal, focal envelope and density baseline determine the crossing.", 2)
    premise = "The baseline is valid only if the sensor remains fixed."
    body = premise + " Analogously, the focal envelope fails unless the baseline is stable."
    passage(path, "Some background on this process. " * 40 + body, 10)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result and result[1].text == body


def test_low_rank_tie_does_not_hide_clear_winner(path):
    anchor = passage(path, _RULE, 3)
    target = passage(path, _EXCEPTION, 19)
    for n in range(10):
        passage(path, f"The integrated signal cannot be used to detect the crossing in sample {n}.", 4+n)
    result = paper.qualifying_passage(path, [anchor], None)
    assert result and result[1].id == target.id


def test_unrelated_mid_sentence_if_is_not_a_limitation(path):
    anchor = passage(path, "A marker pair contributes to trajectory overlap measured as the distance between points.", 4)
    passage(path, "We add a marker pair to the graph if the distance between points is small.", 15)
    assert not paper.qualifying_passage(path, [anchor], None, "marker pair trajectory distance")


def test_incomplete_tie_at_proof_cutoff_abstains(path):
    anchor = passage(path, _RULE, 3)
    for n in range(9):
        passage(path, f"If the integrated signal fails to reach 0.72, use crossing n{n}.", 6+n)
    assert not paper.qualifying_passage(path, [anchor], None)


@pytest.mark.parametrize("label", ["[Lee-98]", "[7]"])
def test_embedded_reference_does_not_donate_a_condition(path, label):
    anchor = passage(path, _RULE, 3)
    passage(path, "Earlier results.\n- " + label + " J. Lee. " + _EXCEPTION + " Proceedings, 1998.", 11)
    assert paper.qualifying_passage(path, [anchor], None) is None


def test_consequence_stops_at_sentence_boundary(path):
    anchor = passage(path, _RULE, 3)
    relevant = _EXCEPTION + " Therefore, the targets in Tab. 3, i.e. C and D, remain defined."
    passage(path, relevant + " Another paper computes unrelated scores.", 11)
    hit = paper.qualifying_passage(path, [anchor], None)
    assert hit and hit[1].text == relevant


def test_do_not_add_another_topic_to_an_explicit_exception(path):
    anchor = passage(path, "The focal envelope is undefined in the degenerate case of a missing baseline.", 3)
    passage(path, "The only exception is when the focal envelope overlaps the alignment baseline.", 11)
    assert paper.qualifying_passage(path, [anchor], None, "focal envelope degenerate") is None


@pytest.mark.parametrize("fault", ["", "gap", "unshown end", "different paragraph", "balanced", "new sentence"])
def test_another_limitation_cannot_hide_a_verified_split_exception(path, fault):
    rule = "The focal envelope overlaps the alignment baseline (drawn as a dark"
    clause = "line), the only exception being a focal envelope disjoint from the baseline."
    if fault == "balanced":
        rule += " line)."
    if fault == "new sentence":
        clause = "Another " + clause
    anchor = passage(path, rule + (" line)." if fault == "unshown end" else ""), 2)
    other = passage(path, "One exception to the focal envelope sampling procedure is a fixed lens.", 3)
    prefix = "Different topic. " if fault == "different paragraph" else ""
    target = passage(path, prefix + clause, 4 if fault == "gap" else 3)
    pair = paper.qualifying_passage(path, [replace(anchor, text=rule), other], None, "focal envelope baseline")
    if fault:
        assert pair is None
    else:
        assert pair and pair[0] == anchor.id and pair[1].id == target.id
