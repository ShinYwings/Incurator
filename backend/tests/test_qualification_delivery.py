"""Keep a qualifier's own citation separate from the main method."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from curator import context_service, db
from curator.retrieval import evidence
from curator.retrieval.models import EvidenceItem, EvidencePack, QueryRequest

from .test_natural_evidence import paths as paths, span
from .test_paper_conditions import _EXCEPTION, _RULE, passage, path as path
from .test_paper_passages import paper as paper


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

    def check_query(path, anchors, policy, query, ranked, earlier):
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


@pytest.mark.parametrize("mode", ["research", "discovery"])
@pytest.mark.parametrize("limit,slots,form", [
    (200, 2, "full"), (100, 2, "compact"), (70, 2, "omitted"), (100, 1, "omitted"),
    (38, 2, "no anchor"),
])
def test_budget_uses_verified_condition_only_when_full_preview_would_be_lost(
    path, monkeypatch, mode, limit, slots, form,
):
    rule = passage(path, _RULE, 4)
    full = _EXCEPTION + " The detector records the residual delay to correct the following frame."
    extra = passage(path, full, 17)
    paths = SimpleNamespace(state_db=path, root=path.parent)
    req = QueryRequest(question="Explain the integrated signal threshold.", mode="local", knowledge_mode=mode)
    pack = EvidencePack("local", items=[rule, extra])
    evidence._reserve_originals(paths, req, pack, None, ranked=[rule])
    monkeypatch.setattr(evidence, "build_evidence", lambda *a, **kw: pack)
    result = context_service.ContextService(paths, config={}).context_fetch(req, limit_tokens=limit, max_items=slots)
    trace = db.get_query_trace(path, result["trace_id"])
    snapshot = trace["retrieval_trace"]["context_service"]
    assert "compact_condition" not in str(trace) and "compact_condition" not in str(result)
    assert pack.items[1].text == full
    expected = [] if form == "no anchor" else [rule.id]
    if form in ("full", "compact"):
        expected.append(extra.id)
        last = result["items"][-1]
        assert last["detail"] == (full if form == "full" else _EXCEPTION)
        assert last["locator"]["page_number"] == 17 and rule.id in last["summary"]
        assert not result["next"]
    else:
        assert snapshot["omitted_items"][-1]["detail"] == full
        assert result["next"][-1]["item_id"] == extra.id
    assert [row["record_id"] for row in result["items"]] == expected
    assert snapshot["selected_items"] == result["items"]
    assert result["budget"]["used_tokens"] == sum(row["token_cost"] for row in result["items"])


@pytest.mark.parametrize("fault", ["stale rule", "stale condition", "derived", "different text", "other source"])
def test_compact_fallback_never_reuses_invalidated_proof(path, fault):
    rule = passage(path, _RULE, 4)
    extra = passage(path, _EXCEPTION + " More contextual explanation." * 4, 17)
    pack = EvidencePack("local", items=[rule, extra])
    req = QueryRequest(question="Explain the integrated signal threshold.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), req, pack, None, ranked=[rule])
    if fault == "stale rule":
        pack.items[0].evidence_status = "stale"
    elif fault == "stale condition":
        pack.items[1].evidence_status = "stale"
    elif fault == "derived":
        pack.items[1].truth_status = "derived"
    elif fault == "different text":
        pack.items[1].text = "Different observation. " * 10
    else:
        pack.items[1].source_span_ids = [rule.id]
    selected, omitted, _ = context_service._apply_budget(pack.items, limit_tokens=100)
    assert selected == [rule] and omitted == [pack.items[1]]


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


@pytest.mark.parametrize("tail,allowed", [
    ("page numbers", True), ("page number", True), ("Page Numbers.", True),
    ("-page numbers", False), ("flipped-page numbers", False),
    ("page numbers: 4-6", False), ("page number 4", False), ("page IV", False),
    ("pages 2-5", False), ("page 2 page numbers", False), ("-drift page numbers", False),
    ('"displacement" page numbers', False), ("4 page numbers", False),
])
def test_output_page_numbers_do_not_select_a_page(paper, tail, allowed):
    path, first, _ = paper
    request = QueryRequest(
        question="Polar Flux Tracking 논문의 변위 보정이 필요한 이유를 본문과 부록의 쪽수와 함께 알려줘.",
        english_query=f"polar flux tracking drift displacement {tail}", knowledge_mode="research",
    )
    from curator.retrieval import paper as source
    assert source.allows_qualification(request) is allowed
    assert (first in [it.id for it in source.named_passages(path, request, None)]) is allowed
    assert not source.allows_qualification(replace(request, question="Polar Flux Tracking 3쪽의 이유는?"))
    assert not source.allows_qualification(replace(request, question="Polar Flux Tracking 예외는?"))


def test_korean_causal_question_still_respects_bibliography_and_figures():
    assert evidence._method_question("논문에서 보정이 필요한 이유를 본문과 부록에서 찾아 쪽수와 함께 알려줘.")
    assert not evidence._method_question("논문에서 보정이 필요한 이유를 언급한 참고문헌의 저자는?")
    assert not evidence._method_question("보정이 필요한 이유를 그림 4에서 찾아줘.")


@pytest.mark.parametrize("locator", ["페이지 번호 4", "쪽수 4–6", "페이지 번호: 4", "쪽수 #4", "페이지 4"])
def test_original_page_number_constrains_an_incomplete_translation(paper, locator):
    from curator.retrieval import paper as source
    request = QueryRequest(
        question=f"Polar Flux Tracking 논문의 {locator}에서 변위 보정이 필요한 이유를 알려줘.",
        english_query="polar flux tracking drift displacement page numbers", knowledge_mode="research",
    )
    assert not source.allows_qualification(request)
    assert not source.named_passages(paper[0], request, None)


@pytest.mark.parametrize("mode", ["research", "discovery"])
@pytest.mark.parametrize("form", ["minimum", "method", "formula"])
def test_reserve_earlier_method_when_evaluation_outranks_it(path, mode, form):
    # Even a preview longer than the budget for an ordinary excerpt can
    # end before the paragraph's decisive constraint or displayed formula.
    rule, query = {
        "minimum": ("The local solver requires a minimum of three beacons for stable triangulation.",
                    "3 beacons fewer observations fallback"),
        "method": ("We have developed a sparse beacon solver for stable triangulation.",
                   "sparse beacon solver unstable observations"),
        "formula": ("A pair of sparse beacons allows stable triangulation to be reconstructed up to "
                    "a free parameter in the form\nM(a) = X + aY.", "sparse beacons unstable observations"),
    }[form]
    prior = passage(path, "An earlier proposition follows. " * 70 + rule, 2)
    original = passage(path, "If observations are unreliable, the sparse beacon solver can fail "
                       "to deliver stable triangulation.", 9)
    pack = EvidencePack("local", items=[original])
    request = QueryRequest(question="Explain the conditions on beacon triangulation.",
                           english_query=query, knowledge_mode=mode)
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert [item.id for item in pack.items] == [original.id, prior.id]
    assert pack.qualification is None
    added = pack.items[1]
    assert rule in added.text and added.text in prior.text and len(added.text) <= 1200
    assert context_service._locator_map(path, [added])[added.id].page_number == 2


@pytest.mark.parametrize("fault", [
    "unrelated", "other number", "other unit", "section", "split", "same page", "later", "caption",
    "bibliography", "duplicate claim", "stale", "code", "other source", "scope", "corrupt",
])
def test_do_not_add_unverified_or_unrelated_minimum(path, fault):
    rule = "The local solver requires a minimum of three beacons for stable triangulation."
    text = {
        "unrelated": "A radio transmitter requires a minimum of three beacons for a stronger signal.",
        "other number": rule.replace("three", "six"),
        "other unit": rule.replace("three beacons", "three cameras"),
        "split": "We see three beacons. The local solver requires a minimum of six cameras for triangulation.",
        "caption": "Figure 1. " + rule,
        "bibliography": "[8] " + rule,
    }.get(fault, rule)
    prior = passage(path, text, {"same page": 9, "later": 10}.get(fault, 2),
                    owner=2 if fault == "other source" else 1, code=fault == "code")
    if fault == "duplicate claim":
        passage(path, rule.replace("stable", "stable and accurate"), 4)
    if fault == "corrupt":
        with db.connect(path) as conn:
            conn.execute("UPDATE search_documents SET body=body || ' corrupted' WHERE record_id=?", (prior.id,))
    original = passage(path, "If observations are unreliable, the sparse beacon solver can fail "
                       "to deliver stable triangulation.", 9)
    pack = EvidencePack("local", items=[original])
    if fault == "stale":
        pack.items.append(replace(prior, evidence_status="stale"))
    prompt = "Explain beacon triangulation." if fault != "scope" else "Explain beacon triangulation on page 9."
    count = "section 3" if fault == "section" else "three"
    request = QueryRequest(question=prompt, english_query=f"{count} beacons fewer observations fallback",
                           knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert [it.id for it in pack.items if it.evidence_status == "ok"] == [original.id]


@pytest.mark.parametrize("text", [
    "We have developed a sparse beacon solver. Only our simulations include residual uncertainty.",
    "We have developed a detector for beacons. The sparse solver also needs stable triangulation.",
    "We develop a sparse beacon sol-\nver for stable triangulation.",
    "• We develop a sparse beacon solver for stable triangulation. • We report its accuracy.",
    "[Smith-97] We develop a sparse beacon solver for stable triangulation. Pages 4-5.",
])
def test_earlier_method_needs_independent_support_in_unbroken_prose(path, text):
    passage(path, text, 1)
    original = passage(path, "If observations are unreliable, the sparse beacon solver can fail "
                       "to deliver stable triangulation.", 9)
    pack = EvidencePack("local", items=[original])
    request = QueryRequest(question="Explain the sparse beacon solver.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert pack.items == [original]


def test_preserve_long_verified_method_preview_and_its_formula(path):
    rule = "We have developed a sparse beacon solver for stable triangulation."
    formula = " Our observation equation is z(a) = b + aX."
    prior = passage(path, "An earlier proposition follows. " * 70 + rule + formula, 2)
    original = passage(path, "If observations are unreliable, the sparse beacon solver can fail "
                       "to deliver stable triangulation.", 9)
    pack = EvidencePack("local", items=[original, replace(prior, text=rule + formula)])
    request = QueryRequest(question="Explain the sparse beacon solver.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert [it.id for it in pack.items] == [original.id, prior.id]
    assert pack.items[1].text == rule + formula


@pytest.mark.parametrize("count,phrase,expected", [
    ("3 calibrated cameras", "three calibrated beacons", False),
    ("3 calibrated cameras", "three calibrated\nbeacons", False),
    ("3 calibrated cameras", "three calibrated  beacons", False),
    ("3 calibrated beacons", "three calibrated\nbeacons", True),
    ("3 calibrated beacons", "three calibrated beacons", True),
    ("3 beacons", "1,003 beacons", False), ("1,003 beacons", "three beacons", False),
    ("1/3 beacons", "three beacons", False), ("twenty three beacons", "three beacons", False),
    ("twenty-three beacons", "three beacons", False),
])
def test_counted_phrase_must_match_as_a_whole(path, count, phrase, expected):
    prior = passage(path, f"The local solver requires a minimum of {phrase} for stable triangulation.", 1)
    original = passage(path, "The local solver fails to ensure stable triangulation using calibrated beacons.", 7)
    request = QueryRequest(question="Explain the local solver.", knowledge_mode="research",
                           english_query=count + " fewer observations fallback")
    pack = EvidencePack("local", items=[original])
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert (prior.id in pack.source_span_ids) is expected


_CLAIM = "We have developed a sparse beacon solver for stable triangulation."
_SUPPORT = "The sparse beacon solver relies on stable triangulation for each observation."


@pytest.mark.parametrize("caption", ["Figure 1.", "Table 1.", "Fig. 2:", "Table IV."])
def test_earlier_claim_cannot_come_from_embedded_caption(path, caption):
    passage(path, f"We compare baseline runs.\n{caption} {_CLAIM}", 1)
    original = passage(path, _SUPPORT, 7)
    pack = EvidencePack("local", items=[original])
    request = QueryRequest(question="Explain the sparse beacon solver.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert pack.items == [original]


def test_tied_separate_claim_windows_abstain(path):
    padding = "This other observation does not help. " * 40
    passage(path, f"{_CLAIM[:-1]} ACCEPTED. {padding}{_CLAIM[:-1]} REJECTED.", 1)
    original = passage(path, _SUPPORT, 7)
    pack = EvidencePack("local", items=[original])
    request = QueryRequest(question="Explain the sparse beacon solver.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert pack.items == [original]


@pytest.mark.parametrize("tail", [" pp. 5–6 only.", " pp.5–6 only.", ""])
def test_clipped_original_uses_only_surplus_budget_and_preserves_scope(path, tail):
    preview = "The following section introduces the first algorithm in detail."
    prior = passage(path, preview + " " + _CLAIM, 2)
    original = passage(path, _SUPPORT, 7)
    clipped = replace(prior, text=preview)
    pack = EvidencePack("local", items=[original, clipped])
    request = QueryRequest(question="Explain the sparse beacon solver" + tail, knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original, clipped])
    enough, _, _ = context_service._apply_budget(pack.items, limit_tokens=500)
    assert enough[1].text == (preview if tail else prior.text)
    # With no reliable heading the citation title falls back to the
    # file, and the provider still receives only the admitted text.
    loc = context_service._locator_map(path, enough)
    loc[prior.id] = replace(loc[prior.id], heading=None)
    payload = context_service._item_payload(enough[1], loc)
    assert payload["detail"] == enough[1].text and payload["title"] == "Experiment1.md"
    assert "expanded_claim" not in payload
    tight, _, budget = context_service._apply_budget(pack.items, limit_tokens=80)
    assert [it.text for it in tight] == [original.text, preview]
    assert "expanded_claim" not in context_service._item_payload(tight[1], loc)
    assert _CLAIM not in str(context_service._item_payload(tight[1], loc))
    assert budget["used_tokens"] == sum(context_service._estimate_tokens(it.text) for it in tight)


def test_same_id_claim_keeps_verified_compact_condition(path):
    condition = "If the sparse beacon solver fails to converge, we repeat the triangulation."
    prior = passage(path, _CLAIM + " " + condition, 2)
    original = passage(path, _SUPPORT, 7)
    pack = EvidencePack("local", items=[original])
    request = QueryRequest(question="Explain the sparse beacon solver.", knowledge_mode="research")
    evidence._reserve_originals(SimpleNamespace(state_db=path), request, pack, None, ranked=[original])
    assert pack.qualification == (original.id, prior.id)
    assert [it.text for it in pack.items] == [original.text, prior.text]
    assert pack.items[1].compact_condition == (original.id, condition)
    tight, _, _ = context_service._apply_budget(pack.items, limit_tokens=80)
    assert [it.text for it in tight] == [original.text, condition]


@pytest.mark.parametrize("support", ["independent", "duplicate", "elsewhere", "other paper"])
def test_corroborating_phrases_must_belong_to_the_same_method_sentence(path, support):
    # The translated question may name the measurement, while two
    # independent primary passages name different parts of the method.
    first = passage(path, "The sensor obtains range measurements from partially visible targets.", 6)
    second = passage(path, "The range measurements vary with the nominal camera pose.", 7,
                     owner=2 if support == "other paper" else 1)
    if support == "duplicate":
        second = passage(path, first.text + " See the other figure.", 7)
    text = "We develop a simple model for partially visible targets given a nominal camera pose."
    if support == "elsewhere":
        text = text.replace(" given a", ". We later evaluate the")
    prior = passage(path, text, 1)
    extra = []
    evidence.qualifying_passage(path, [first, second], None, "range measurements sensor", earlier=extra)
    assert [p.id for p in extra] == ([prior.id] if support == "independent" else [])


@pytest.mark.parametrize("wording,expected", [
    ("three or more images", True), ("three or more cameras", False),
    ("twenty three or more images", False), ("three or fewer images", False),
])
def test_lower_bound_preserves_unit_with_intervening_words(path, wording, expected):
    prior = passage(path, "The local calibration solver uses at least three images for reconstruction.", 3)
    rule = passage(path, "The calibration solver fails to reconstruct the scene from noisy images.", 6)
    extra = []
    evidence.qualifying_passage(path, [rule], None, f"calibration {wording} motion", earlier=extra)
    assert [p.id for p in extra] == ([prior.id] if expected else [])


@pytest.mark.parametrize("fault", ["none", "unit", "number", "later", "missing condition", "query conflict"])
def test_repeated_minimum_needs_a_later_proven_condition_and_an_exact_unit(path, fault):
    # An abstract can be the only ranked text. A verified qualification
    # supplies the far side of the page interval for locating its derivation.
    earlier = passage(path, "The local calibration solver uses at least three images for stable reconstruction.",
                      19 if fault == "later" else 3)
    unit = {"unit": "three cameras", "number": "four images"}.get(fault, "three images")
    lead = passage(path, f"For stable reconstruction, a local calibration solver uses at least {unit}. "
                   + _RULE, 1)
    if fault != "missing condition":
        passage(path, _EXCEPTION, 9)
    extra = []
    query = "local calibration images integrated signal"
    if fault == "query conflict":
        query += " four images"
    evidence.qualifying_passage(path, [lead], None, query, earlier=extra)
    assert [p.id for p in extra] == ([earlier.id] if fault == "none" else [])


def test_later_summary_cannot_mask_the_earlier_verified_method(path):
    lead = passage(path, "A calibration solver uses at least three images for stable reconstruction. " + _RULE, 1)
    prior = passage(path, "The calibration solver is stable with at least three images for reconstruction.", 3)
    passage(path, _EXCEPTION, 9)
    passage(path, "The accurate calibration solver is stable with at least three images for reconstruction.", 10)
    extra = []
    evidence.qualifying_passage(path, [lead], None, "accurate calibration three images integrated signal", earlier=extra)
    assert [p.id for p in extra] == [prior.id]


@pytest.mark.parametrize("blocked", [True, False])
def test_supplementary_method_retains_stale_veto_and_distinct_locators(paths, monkeypatch, blocked):
    main, earlier, exception = [_hit(paths, s) for s in ("sensor", "calibration", "failure")]
    pack = EvidencePack("local", items=[main, replace(exception, evidence_status="stale")] if blocked else [main])
    req = QueryRequest(question="Explain sensor failure.", knowledge_mode="research")
    monkeypatch.setattr(evidence, "named_passages", lambda *a: [main])
    monkeypatch.setattr(evidence, "named_limits", lambda *a: [earlier, exception])
    evidence._reserve_originals(paths, req, pack, None)
    assert [it.id for it in pack.items if it.evidence_status == "ok"] == (
        [main.id] if blocked else [main.id, earlier.id, exception.id]
    )
    assert pack.qualification is None


def test_shared_experiment_boilerplate_cannot_nominate_an_unrelated_operation(path):
    first = passage(path, "The sensor obtains range measurements in our experimental setup.", 6)
    second = passage(path, "The range measurements follow the convention of our training data.", 7)
    passage(path, "We apply a color correction to the training data for our experimental setup.", 1)
    extra = []
    evidence.qualifying_passage(path, [first, second], None, "range measurements sensor", earlier=extra)
    assert not extra


@pytest.mark.parametrize("native,accepted", [
    ("세 영상 이상", True), ("4 영상 이상", False), ("세 카메라 이상", False),
    ("세 보정 영상 이상", False), ("세 영상 미만", False), ("3.3 영상 이상", False),
    ("열세 영상 이상", False), ("3 영상 이상 4 영상 이상", False),
])
def test_literal_lower_bound_can_survive_a_paraphrased_unit(path, native, accepted):
    prior = passage(path, "The local calibration solver uses at least three images for stable reconstruction.", 1)
    original = passage(path, "The calibration solver fails to reconstruct the scene from noisy images.", 6)
    req = QueryRequest(question=f"센서에 {native} 적용하는 조건을 설명해줘.",
                       english_query="calibration three or more views motion", knowledge_mode="research")
    pack = EvidencePack("local", items=[original])
    evidence._reserve_originals(SimpleNamespace(state_db=path), req, pack, None, ranked=[original])
    assert (prior.id in pack.source_span_ids) == accepted


def test_other_predicates_cannot_be_removed_as_a_translated_lower_bound():
    query = "at least partially visible tracks under motion"
    req = QueryRequest(question="세 영상 이상 촬영하는 조건", english_query=query)
    assert query in evidence.qualification_terms(req)
