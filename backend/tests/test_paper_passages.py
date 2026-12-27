"""Named PDF evidence is allowed to replace a primary ranking only on strong proof."""

from dataclasses import replace

import pytest

from curator import curate_yml, db
from curator.context_service import _locator_map
from curator.pipeline.source_spans import _hash
from curator.retrieval.materializer import pdf_page_revision
from curator.retrieval.models import QueryRequest
from curator.retrieval.paper import _method_threshold, _paper, named_passages

_TITLE = "refs/Polar Flux Tracking2022 - Smith.md"
_REQUEST = QueryRequest(
    question="Polar Flux Tracking 논문과 내 실험의 변위 오차를 비교해 줘. 이전 채팅과 웹은 제외해.",
    english_query="polar flux tracking drift displacement",
    knowledge_mode="discovery",
)


def register(path, name, kind="pdf"):
    with db.connect(path) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) VALUES (?, 'h', ?, 1, 'now')",
            (name, kind),
        )


def add(path, body, *, file_only=False, code=False, page=5):
    sid = db.upsert_source_span(
        path, source_id=1, relpath=_TITLE, content_hash=_hash(body), text_preview=body[:200],
        span_type="paragraph", section_title="Approach", toc_id="s", page_number=page,
    )
    row = db.get_source_spans_by_ids(path, [sid])[0]
    db.upsert_search_document(
        path, record_type="source_span", source_id=1, record_id=sid, title="Approach", body=body,
        content_hash="h", dependency_hash="d", provenance={
            "source_span_ids": [sid], "file_only": file_only, "page_number": page,
            "span_type": "code" if code else "paragraph",
            "pdf_page_revision": pdf_page_revision(row, "h", page, file_only=file_only),
        },
    )
    return sid


@pytest.fixture
def paper(tmp_path):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    register(path, _TITLE)
    register(path, "notes/Polar Flux Tracking.md", "md")
    add(path, "**----- Start of picture text -----**<br> Displacement drift displacement drift " * 3)
    add(path, "Fig. 2. The estimated displacement and drift for three trajectories. " * 2)
    add(path, "- [19] Fox, J., Farmer, E., G. Smith. Robust drift and displacement tracking. _Science_, 2017.")
    add(path, "- Fox, J., Farmer, E. Robust drift and displacement tracking. arXiv:2009.12345 (2020)")
    add(path, "_Drift displacement._ The drift of the displacement coincides with the trend." * 2, code=True)
    first = add(path, "_Displacement._ A displacement of the fitted path is corrected by taking the mean offset.")
    second = add(path, "Measuring drift along each axis helps us compensate for displacements in the sensor.", file_only=True)
    return path, first, second


def test_heading_with_body_beats_title_labels_and_preserves_provenance(paper):
    path, first, second = paper
    items = named_passages(path, _REQUEST, None)
    assert [it.id for it in items] == [first, second]
    for it in items:
        assert it.kind == "source_span" and it.source_span_ids == [it.artifact_id] == [it.id]
        assert it.text == db.get_search_document(path, f"DOC-source_span-{it.id}")["body"]
    locators = _locator_map(path, items)
    assert locators[first].heading == "Approach" and locators[second].heading is None
    assert locators[first].page_number == locators[second].page_number == 5


@pytest.mark.parametrize("fault", ["", "code", "stale", "caption", "reference", "distant", "tie", "oversize"])
def test_long_page_requires_local_proof_and_keeps_the_late_method(tmp_path, fault):
    # Page OCR may conflate prose with an earlier figure. A caption cannot
    # support a method, but an independent numbered section can restart it.
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    register(path, _TITLE)
    padding = "We describe the experimental setup and the choice of monitoring equipment. " * 23
    claim = "We derive a stable displacement from the measured drift along the observation path."
    first = "Figure 2: Displacement drift in preliminary samples.\n" + padding + "\n3.1 Method\n" + claim
    limit = "A displacement measurement fails if the sensor drift exceeds the calibration range."
    conditions = {
        "caption": "Figure 4: " + limit,
        "reference": "[14] Fox et al. " + limit,
        "distant": "The displacement was recorded. " + padding + "The drift was measured.",
        "tie": limit + " " + padding + "\n4.1 Second set\n" + limit.replace("fails", "succeeds"),
        "oversize": limit + padding * 6,
    }
    second = conditions.get(fault, limit) + "\n" + padding
    a = add(path, first, page=2)
    b = add(path, second, page=3, code=fault == "code")
    if fault == "stale":
        with db.connect(path) as conn:
            conn.execute("UPDATE search_documents SET provenance_json='{}' WHERE record_id=?", (b,))
    items = named_passages(path, _REQUEST, None)
    if fault:
        assert not items
        return
    shown = {it.id: it.text for it in items}
    assert set(shown) == {a, b}
    assert claim in shown[a] and shown[a] in first and "Figure" not in shown[a]
    assert limit in shown[b] and shown[b] in second
    assert all(len(text) <= 1200 for text in shown.values())
    assert {key: loc.page_number for key, loc in _locator_map(path, items).items()} == {a: 2, b: 3}


def test_long_pages_preserve_a_supported_short_ranking(paper):
    path, first, second = paper
    add(path, "We derive a displacement from the observed drift and estimate the camera pose. " * 24)
    assert [it.id for it in named_passages(path, _REQUEST, None)] == [first, second]


@pytest.mark.parametrize("question", [
    "Explain the drift displacement method.",  # a translation cannot choose a paper
    "Explain Polar Flux Tracking and Lunar Sampling drift displacement.",
    "Explain Polar Flux Tracking -wind.",
    'Explain Polar Flux Tracking "displacement".',
    "Explain Polar Flux Tracking Figure 2.",
    "Polar Flux Tracking 논문 4쪽 방법 설명해 줘.",
    "Compare Polar Flux Tracking with other papers.",
    "Compare Polar Flux Tracking with UnregisteredMethod.",
    "Explain drift displacement without Polar Flux Tracking.",
    "Polar Flux Tracking 논문 말고 다른 방법을 설명해 줘.",
    "Explain Polar Flux TrackingPlus.",
])
def test_full_search_for_uncertain_or_constrained_request(paper, question):
    path, _, _ = paper
    register(path, "Lunar Sampling.pdf")
    assert not named_passages(path, replace(_REQUEST, question=question), None)


def test_insufficient_topic_proof_ambiguous_title_and_policy(paper):
    path, _, _ = paper
    assert not named_passages(path, replace(_REQUEST, english_query="polar flux tracking drift"), None)
    policy = curate_yml.compile_curate_policy(curate_yml.CurateSpec(project="lab"))
    assert not named_passages(path, _REQUEST, replace(policy, source_exclude=("refs/**",)))
    register(path, "archive/Polar Flux Tracking.pdf")
    assert not named_passages(path, _REQUEST, None)


@pytest.mark.parametrize("update", [
    "UPDATE sources SET content_hash='changed'",
    "UPDATE source_spans SET relpath='old.pdf'",
    "UPDATE search_documents SET body='A different account of drift from other displacement estimates.'",
    "UPDATE search_documents SET provenance_json='{}'",
])
def test_no_stale_evidence(paper, update):
    path, _, _ = paper
    with db.connect(path) as conn:
        conn.execute(update)
    assert not named_passages(path, _REQUEST, None)


@pytest.mark.parametrize("question", [
    "Explain Polar Flux Tracking++.",
    "Polar 별도 Flux Tracking 설명해줘.",
    "Polar Flux Tracking 논문은 제외하고 비교해줘.",
    "Contrast Polar Flux Tracking vs other work.",
])
def test_ambiguous_or_different_paper(paper, question):
    path, _, _ = paper
    assert not named_passages(path, replace(_REQUEST, question=question), None)


def test_exact_multiword_heading_and_independent_prose(paper):
    path, _, _ = paper
    named = add(path, "**Field Tests:** random drift is corrected using the observed motion of the target.")
    query = replace(_REQUEST, question="Polar Flux Tracking의 field test 방법을 설명해 줘.")
    assert named_passages(path, query, None)[0].id == named


def test_question_acronym_and_prose_phrase_beat_translation_only_heading(paper):
    path, _, _ = paper
    heading = add(path, "**Sample Rate.** The rate of each sample indicates average calibration accuracy.")
    rule = add(path, "We define lost pulses as those whose PRT fell below the sample minimum.")
    query = replace(_REQUEST, question="Polar Flux Tracking 논문에서 PRT를 어떻게 처리해?",
                    english_query="lost pulse PRT sample rate")
    assert named_passages(path, query, None)[0].id == rule
    explicit = replace(query, question="Explain the PRT sample rate in Polar Flux Tracking.")
    assert named_passages(path, explicit, None)[0].id == heading


def test_acronym_does_not_reorder_independent_body_evidence(paper):
    path, _, _ = paper
    rule = add(path, "We consider each sample lost if its pulse falls outside the prescribed rate.")
    add(path, "We define lost pulses as those whose PRT fell below the specified minimum.")
    query = replace(_REQUEST, question="Polar Flux Tracking 논문에서 PRT를 어떻게 처리해?",
                    english_query="lost pulse PRT sample rate")
    assert named_passages(path, query, None)[0].id == rule


def test_exception_is_not_an_independent_topic_or_ranking_bonus(paper):
    path, _, _ = paper
    rule = add(path, "The auxiliary axis defines the contact interval of the two probes in the receiver.")
    add(path, "One exception for this axis is when the contact interval vanishes.")
    query = replace(_REQUEST, english_query="axis contact interval exceptions")
    assert named_passages(path, query, None)[0].id == rule
    assert not named_passages(path, replace(query, english_query="axis exception"), None)


def test_generic_instructions_are_not_topic_support(paper):
    path, _, _ = paper
    add(path, "Our model uses several techniques to improve on the previous work and explain its results.")
    add(path, "Our proposed model compares previous work on this task with alternative techniques.")
    query = replace(_REQUEST, question="How does the Polar Flux Tracking model work?", english_query="")
    assert not named_passages(path, query, None)


def test_explicit_source_and_negative_decisions_keep_normal_routing(paper):
    path, _, _ = paper
    assert not named_passages(path, replace(_REQUEST, source_key="2"), None)
    assert not named_passages(path, replace(_REQUEST, is_knowledge_question=False), None)


def test_page_context_does_not_displace_independent_terms(paper):
    path, first, second = paper
    add(path, "The displacement of the fitted path is reduced by tracking mean shifts in nearby trajectories.")
    add(path, "We corrected the measured displacement by estimating the mean offset of the observed path.")
    items = named_passages(path, _REQUEST, None)
    assert items[0].id == first
    assert second in [it.id for it in items]


def test_no_title_alias_or_caption_rescue(paper):
    path, _, _ = paper
    request = replace(_REQUEST, question="Explain Polar Flux Tracking++ background and drift.")
    assert not named_passages(path, request, None)
    request = replace(_REQUEST, question="Polar Flux Tracking의 모순을 비교해줘.")
    assert not named_passages(path, request, None)


@pytest.mark.parametrize("question", [
    "Polar Flux Tracking은 빼고 변위 오차를 설명해줘.",
    "Polar Flux Tracking 대신 다른 방법을 설명해 줘.",
    "Polar Flux Tracking과 Lunar Sampling의 변위 오차를 비교해줘.",
    "Compare Polar Flux Tracking and Lunar Sampling drift displacement.",
    "Polar Flux Tracking v2 논문 방법을 설명해 줘.",
])
def test_exclusion_or_unknown_comparison_subject_needs_normal_lookup(paper, question):
    path, _, _ = paper
    assert not named_passages(path, replace(_REQUEST, question=question), None)


@pytest.mark.parametrize("variant", ["System++", "Systematic"])
def test_partial_title_cannot_override_conflicting_suffix(paper, variant):
    path, _, _ = paper
    with db.connect(path) as conn:
        conn.execute("UPDATE sources SET relpath='Polar Flux Tracking System.pdf' WHERE id=1")
        query = f"Explain Polar Flux Tracking {variant} drift displacement."
        assert _paper(conn, query, None) is None


def test_comparatives_and_heading_cannot_supply_independent_prose(paper):
    path, _, _ = paper
    add(path, "Our method is better than those tested in previous work on closely related models.")
    add(path, "This work is better than the methods and models proposed in previous research.")
    req = replace(_REQUEST, question="How are the results of Polar Flux Tracking better than those of previous methods?",
                  english_query="polar flux tracking")
    assert not named_passages(path, req, None)
    add(path, "**Field Tests:** The drift of the fitted path is corrected by taking the mean offset.")
    req = replace(req, question="Explain Polar Flux Tracking field tests drift.")
    assert not named_passages(path, req, None)


def test_pair_of_local_terms_does_not_negate_paper_vs_workspace(paper):
    path, first, _ = paper
    req = replace(_REQUEST, question="내 Alpha와 Beta를 Polar Flux Tracking 논문과 비교해 줘.")
    assert named_passages(path, req, None)[0].id == first


def test_corroborating_topic_preserves_complete_explanation(paper):
    path, first, second = paper
    add(path, "consisting of the displacement of the fitted path corrected by taking the mean offset.")
    full = add(path, "The displacement of the probe was limited by the physical size of the image.")
    items = named_passages(path, _REQUEST, None)
    assert {item.id for item in items} == {first, second, full}


def test_lower_case_symbol_definition_keeps_its_page_priority(paper):
    path, first, second = paper
    definition = add(path, "where the displacement of the fitted path denotes the mean offset of all measurements.")
    add(path, "This displacement was compared to the size of a single pixel in the image.")
    items = named_passages(path, _REQUEST, None)
    assert {item.id for item in items} == {first, second, definition}


@pytest.mark.parametrize("fault", [
    "", "other heading", "unit", "percent", "more digits", "section", "two thresholds", "evaluation", "tie",
    "another condition", "new topic", "wrong page", "code", "different wording",
    "accuracy", "accuracy reaches", "metric subject", "other subject", "alternate threshold",
])
def test_same_page_context_cannot_bury_a_second_requested_method(paper, fault):
    path, _, _ = paper
    primary = add(path, "_Gate score:_ We compute this score for the current gate from the available samples.")
    condition = add(path, "If the integrated energy does not reach 0.72, the gate score uses the current sample.")
    third = "The authors compare several gate score estimates on forty reference plots."
    if fault == "another condition":
        third += " If the sensor fails, they record a blank frame."
    if fault == "new topic":
        third += " The threshold is chosen experimentally."
    background = add(path, third)
    number = {
        "unit": "0.72 mm", "percent": "0.72%", "more digits": "0.723",
        "section": "Section 0.72", "two thresholds": "0.72, compared with 0.71",
    }.get(fault, "0.72")
    text = f"_Signal calibration._ The integrated energy of each sample reaches {number}. We rescale observations."
    if fault == "evaluation":
        text = "_Signal calibration._ We study integrated energy. A separate experiment had an accuracy of 0.72."
    variants = {
        "accuracy": "The integrated energy prediction achieved a validation accuracy of 0.72.",
        "accuracy reaches": "When integrated energy is high, validation accuracy reaches 0.72.",
        "metric subject": "The integrated energy reconstruction accuracy reaches 0.72.",
        "other subject": "When integrated energy is high, the ambient light level reaches 0.72.",
        "alternate threshold": "The integrated energy drops below 0.72, so the sensor remains idle.",
    }
    if fault in variants:
        text = "_Signal calibration._ " + variants[fault]
    rule = add(path, text, page=5 if fault == "wrong page" else 2, code=fault == "code")
    if fault == "tie":
        add(path, text.replace("rescale", "normalize"), page=3)
    terms = "signal calibration gate score integrated energy threshold"
    if fault == "different wording":
        terms = terms.replace("integrated energy", "integrated observations")
    if fault == "other heading":
        terms = terms.replace("signal calibration", "signal analysis calibration")
    items = named_passages(path, replace(_REQUEST, english_query=terms), None)
    expected = rule if fault in ("", "different wording", "alternate threshold") else background
    assert [it.id for it in items] == [primary, condition, expected]


@pytest.mark.parametrize("version", ["in v0.72", "and reaches v0.72"])
def test_numeric_substring_in_condition_cannot_borrow_an_evaluation(version):
    text = f"If integrated energy is unstable {version}, skip this sample. The measured accuracy is 0.72."
    assert _method_threshold(text, conditional=True) is None


@pytest.mark.parametrize("fault", [
    "", "attached author", "copy", "extension", "shorter title", "version", "outside", "alias", "split",
])
def test_complete_original_title_can_resolve_only_an_internal_fragment(tmp_path, fault):
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    title = "Polar Flux Tracking With Optical Sensors"
    name = title + ("Barlow et al. - .md" if fault == "attached author" else ".pdf")
    register(path, name)
    register(path, "OpticalTrack Polar Flux Tracking Under Fast Motion.pdf")
    question = title + " 논문에서 본문과 부록의 근거를 설명해줘."
    if fault == "copy":
        register(path, "refs/" + title + "2020 - Fox.md")
    if fault == "extension":
        register(path, title + " Revised.pdf")
    if fault == "shorter title":
        register(path, "Polar Flux Tracking.pdf")
    if fault == "version":
        question = question.replace(title, title + " v2")
    if fault == "outside":
        question += " Check under fast motion."
    if fault == "alias":
        question += " Also explain OpticalTrack."
    if fault == "split":
        question = question.replace(" With ", " and With ")
    with db.connect(path) as conn:
        match = _paper(conn, question, None)
    assert match == ((1, name) if fault in ("", "attached author") else None)


@pytest.mark.parametrize("fault", ["", "unrequested", "same page", "conflicting citation", "conflicting thresholds", "code", "third match"])
def test_appendix_request_preserves_a_unique_repeated_cited_objection(paper, fault):
    path, _, _ = paper
    for i in range(3):
        add(path, f"Experiment {i} measures beacon fitting, trace stability, flux and sampling with a new filter.")
    claim = "The fitting heuristic [9] averages the trace, which is not enough to locate a beacon."
    condition = "This is not enough to stabilize flux according to [9], because each beacon spreads light."
    if fault == "conflicting thresholds":
        claim = "The fitting trace in [9] does not reach 0.70 for measurements of a beacon."
        condition = "The beacon used to stabilize flux in [9] does not reach 0.95 after calibration."
    rule = add(path, claim, page=2)
    if fault == "conflicting citation":
        condition = condition.replace("[9]", "[11]")
    add(path, condition, page=2 if fault == "same page" else 15, code=fault == "code")
    if fault == "third match":
        add(path, condition.replace("light", "energy"), page=16)
    question = "Polar Flux Tracking 논문에서 본문과 부록의 근거를 설명해 줘."
    if fault == "unrequested":
        question = question.replace("본문과 부록", "실험")
    query = replace(_REQUEST, question=question, english_query="beacon fitting trace stability stabilize flux sampling")
    items = named_passages(path, query, None)
    assert items and (items[0].id == rule) == (not fault)


def test_long_title_does_not_override_requested_experiment_heading(paper, monkeypatch):
    from curator.retrieval import paper as source
    path, _, _ = paper
    name = "Polar Flux Tracking With Optical Sensors"
    monkeypatch.setattr(source, "_paper", lambda *a: (1, name + ".pdf"))
    first = add(path, "_Field Tests:_ Each field test measures beacon stability, trace and flux.")
    add(path, "The fitting heuristic [9] averages the trace, which is not enough to locate a beacon.", page=2)
    add(path, "This is not enough to stabilize flux according to [9], because each beacon spreads light.", page=15)
    request = replace(_REQUEST, question=f"{name} 논문의 Field Tests 실험을 설명해줘.",
                      english_query="field tests fitting trace beacon stability stabilize flux")
    assert named_passages(path, request, None)[0].id == first


@pytest.mark.parametrize("case", ["paper", "title", "citation", "positive", "bad_unicode", "nested", "repeat", "inline"])
def test_discovery_projection_requires_a_mechanism_and_valid_support(paper, case):
    from types import SimpleNamespace

    from curator.retrieval import evidence

    # Candidate discovery is intentionally broader than seed resolution.
    # A title repeated in a citation, or a damaged unseeded entity, must
    # not supply a new mechanism or prevent reading the original.
    path, first, _ = paper
    db.upsert_graph_entity(path, canonical_name="Drift", entity_type="concept",
                           description="General topic.", source_span_ids=[first])
    extra = add(path, "The sensor offset depends on the mean of the displacement.", page=24)
    if case in {"repeat", "inline"}:
        add(path, "In Polar Flux Tracking, the sign of the displacement identifies the direction of drift.", page=9)
    name = "Mean offset of the fitted path"
    description = {
        "repeat": "A study of Polar Flux Tracking",
        "inline": "The initial method, presented in [19], estimates displacement with mean offset.",
        "paper": "The Polar Flux Tracking paper on drift was published in 2022.",
        "title": name, "citation": "[19] Fox, J. Polar Flux Tracking: drift displacement. Science, 2022.",
    }.get(case, "Polar Flux Tracking estimates displacement with the mean offset [19].")
    if case != "title":
        name = "Estimation"
    eid = db.upsert_graph_entity(path, canonical_name=name, entity_type="concept",
                                 description=description, source_span_ids=[extra])
    db.upsert_search_document(path, record_type="graph_entity", record_id=eid, source_id=1, title=name,
                              body=description, content_hash="h", dependency_hash="d",
                              provenance={"source_span_ids": [extra]})
    if case in {"bad_unicode", "nested"}:
        raw = r'["\ud800"]' if case == "bad_unicode" else "[" * 1100 + "]" * 1100
        with db.connect(path) as conn:
            conn.execute("UPDATE graph_entities SET source_span_ids=? WHERE id=?", (raw, eid))
    pack = evidence.build_evidence(SimpleNamespace(state_db=path), _REQUEST, "explore")
    assert first in pack.source_span_ids
    assert (eid in [item.id for item in pack.items]) == (case in {"positive", "inline"})


@pytest.mark.parametrize("prefix", ["Fig. 3(b): ", "Figure 2 — ", "Table II – ", "Figure 2a shows "])
def test_long_caption_cannot_reenter_through_a_later_window(prefix):
    from curator.retrieval.paper import _page_window

    body = (prefix + "The visible panel shows a histogram. " * 18
            + "The measured range includes the displacement caused by sensor drift. "
            + "The lower panel was instead plotted with respect to central time. " * 11)
    if "shows" in prefix:
        # Keep both topical words in a single unambiguous window.
        body = prefix + "a displacement caused by sensor drift. " + "The other panel is blank. " * 55
    assert bool(_page_window(body, {"drift", "displacement"})) == ("shows" in prefix)
