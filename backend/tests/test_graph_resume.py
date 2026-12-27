"""v0.63.0 (ROADMAP 5c, P2): graph extraction resumes instead of re-paying.

Every graph batch must succeed for a generation to publish, and results were held
in memory, so one capacity deferral discarded the whole run. The reference
vault's largest source needs dozens of batches and completes at most ~3 per
capacity window; it could never converge.
"""

from __future__ import annotations

import json
import logging
import tempfile
from pathlib import Path

import pytest

from curator import db
from curator.llm import ChatMessage
from curator.pipeline import graph_index


class FakeClient:
    """Serves canned responses and counts provider round-trips.

    The count is the measurement that matters: resume is worth having only if a
    batch already paid for is not paid for twice.
    """

    def __init__(self, responses: list[str], model: str = "fake") -> None:
        self._responses = list(responses)
        self.model = model
        self.calls = 0
        self.prompts: list[str] = []

    @property
    def optimal_chunk_chars(self) -> int:
        return 1000  # small, so the fixture units split into 2 batches

    def chat(self, messages: list[ChatMessage], *, json_mode=False, temperature=0.3) -> str:
        self.calls += 1
        self.prompts.append(messages[-1].content)
        if not self._responses:
            raise AssertionError("provider called for a batch that should have been reused")
        return self._responses.pop(0)


@pytest.fixture()
def dbp():
    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / "state.sqlite"
        db.init_db(path)
        with db.connect(path) as conn:
            conn.execute(
                "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
                "VALUES ('04_Resources/book.md', 'h', 'md', 10, datetime('now'))"
            )
        yield path


def _units() -> list[dict]:
    """Two units large enough to land in separate batches at 1000 chars."""
    return [
        {"id": "KNU-aaaa1111", "source_id": 1, "unit_type": "claim",
         "statement": "A" * 480, "source_span_ids": ["SPAN-1"]},
        {"id": "KNU-bbbb2222", "source_id": 1, "unit_type": "claim",
         "statement": "B" * 480, "source_span_ids": ["SPAN-1"]},
    ]


def _graph_json(name: str) -> str:
    return json.dumps({
        "entities": [
            {"canonical_name": name, "entity_type": "method",
             "description": f"about {name}", "source_span_ids": ["SPAN-1"]},
        ],
        "relations": [],
    })


def _names(data) -> list[str]:
    return sorted(e.canonical_name for e, _ in data.entities)


def test_two_batches_are_staged_as_they_complete(dbp: Path) -> None:
    client = FakeClient([_graph_json("First"), _graph_json("Second")])
    data = graph_index.extract_graph_data(
        dbp, client, units=_units(), valid_span_ids=["SPAN-1"]
    )
    assert data.ok and client.calls == 2
    assert db.count_graph_batch_results(dbp, 1) == 2


def test_a_second_run_pays_nothing(dbp: Path) -> None:
    """The whole point. A run whose batches all validated earlier makes ZERO
    provider calls and returns the same graph."""
    first = FakeClient([_graph_json("First"), _graph_json("Second")])
    original = graph_index.extract_graph_data(
        dbp, first, units=_units(), valid_span_ids=["SPAN-1"]
    )

    second = FakeClient([])  # raises if the provider is called at all
    resumed = graph_index.extract_graph_data(
        dbp, second, units=_units(), valid_span_ids=["SPAN-1"]
    )

    assert second.calls == 0
    assert resumed.ok
    assert _names(resumed) == _names(original) == ["First", "Second"]


def test_an_interrupted_run_re_pays_only_the_missing_batch(dbp: Path) -> None:
    """Batch 1 validates, batch 2 fails. The resumed run issues exactly ONE
    provider call and completes."""
    bad = json.dumps({"entities": [], "relations": [
        {"source": "Nope", "target": "Also Nope", "relation_type": "x",
         "source_span_ids": ["SPAN-1"], "confidence": 0.5}]})
    first = FakeClient([_graph_json("First")] + [bad] * 40)
    failed = graph_index.extract_graph_data(
        dbp, first, units=_units(), valid_span_ids=["SPAN-1"]
    )
    assert not failed.ok
    assert db.count_graph_batch_results(dbp, 1) == 1, "only the validated batch stages"

    second = FakeClient([_graph_json("Second")])
    resumed = graph_index.extract_graph_data(
        dbp, second, units=_units(), valid_span_ids=["SPAN-1"]
    )
    assert second.calls == 1
    assert resumed.ok
    assert _names(resumed) == ["First", "Second"]


def test_a_refused_batch_is_never_staged(dbp: Path) -> None:
    """D6: only a validated result is cacheable. Caching a refusal would replay
    it forever."""
    class RefusingClient(FakeClient):
        def chat(self, messages, *, json_mode=False, temperature=0.3):
            self.calls += 1
            raise RuntimeError("permission check failed for command python3")

    data = graph_index.extract_graph_data(
        dbp, RefusingClient([]), units=_units(), valid_span_ids=["SPAN-1"]
    )
    assert not data.ok
    assert db.count_graph_batch_results(dbp, 1) == 0


def test_the_reused_count_is_logged(dbp: Path, caplog) -> None:
    """D4: a cache miss is correct, a SILENT one is the defect."""
    first = FakeClient([_graph_json("First"), _graph_json("Second")])
    graph_index.extract_graph_data(dbp, first, units=_units(), valid_span_ids=["SPAN-1"])

    with caplog.at_level(logging.INFO, logger="curator.pipeline.graph_index"):
        graph_index.extract_graph_data(
            dbp, FakeClient([]), units=_units(), valid_span_ids=["SPAN-1"]
        )
    assert "reused 2/2" in caplog.text


def test_a_total_miss_against_staged_rows_is_loud(dbp: Path, caplog) -> None:
    """The realistic silent failure: a provider failover resizes every batch, so
    every hash misses and the source re-pays in full while looking exactly like a
    run that had no cache. Say so."""
    first = FakeClient([_graph_json("First"), _graph_json("Second")])
    graph_index.extract_graph_data(dbp, first, units=_units(), valid_span_ids=["SPAN-1"])

    changed = [dict(u, statement=u["statement"].replace("A", "C").replace("B", "D"))
               for u in _units()]
    with caplog.at_level(logging.WARNING, logger="curator.pipeline.graph_index"):
        graph_index.extract_graph_data(
            dbp, FakeClient([_graph_json("X"), _graph_json("Y")]),
            units=changed, valid_span_ids=["SPAN-1"],
        )
    assert "matched NOTHING" in caplog.text


def test_units_without_a_source_id_simply_do_not_stage(dbp: Path) -> None:
    """The back-compat wrapper and older callers pass units with no `source_id`.
    They must keep working, just without resume."""
    units = [{"id": "KNU-cccc3333", "unit_type": "claim",
              "statement": "C" * 480, "source_span_ids": ["SPAN-1"]}]
    data = graph_index.extract_graph_data(
        dbp, FakeClient([_graph_json("Loner")]), units=units, valid_span_ids=["SPAN-1"]
    )
    assert data.ok
    with db.connect(dbp) as conn:
        assert conn.execute("SELECT COUNT(*) FROM graph_batch_results").fetchone()[0] == 0


def test_a_malformed_source_id_disables_resume_rather_than_failing(dbp: Path) -> None:
    """Resume is an optimisation. A unit row carrying a source_id that is not an
    integer must switch staging off, not kill an extraction that would otherwise
    succeed — the same rule the staging write follows."""
    units = [dict(u, source_id="not-an-int") for u in _units()]
    client = FakeClient([_graph_json("First"), _graph_json("Second")])
    data = graph_index.extract_graph_data(
        dbp, client, units=units, valid_span_ids=["SPAN-1"]
    )
    assert data.ok
    assert _names(data) == ["First", "Second"]
    with db.connect(dbp) as conn:
        assert conn.execute("SELECT COUNT(*) FROM graph_batch_results").fetchone()[0] == 0


def _pair() -> list[dict]:
    # Both units fit the original parent. A repair failure may bisect only here.
    return [
        dict(u, statement=rf"Projection {i} $x_{i} = \frac{{a}}{{b}}$",
             source_span_ids=[f"SPAN-{i}"])
        for i, u in enumerate(_units(), 1)
    ]


def _edge(span: str, kind: str) -> str:
    return json.dumps({
        "entities": [
            {"canonical_name": "Projection", "entity_type": kind, "source_span_ids": [span]},
            {"canonical_name": "Image", "entity_type": "concept", "source_span_ids": [span]},
        ],
        "relations": [
            {"source": "Projection", "target": "Image", "relation_type": "describes",
             "source_span_ids": [span], "confidence": 0.8},
        ],
    })


@pytest.mark.parametrize("kinds", [("concept", "method"), ("method", "concept")])
def test_failed_parse_splits_once_and_replays_typed_endpoints(dbp, kinds):
    units, spans = _pair(), ["SPAN-1", "SPAN-2"]
    client = FakeClient(["{", "{", _edge(spans[0], kinds[0]), _edge(spans[1], kinds[1])])
    original = graph_index.extract_graph_data(dbp, client, units=units, valid_span_ids=spans)
    assert original.ok and client.calls == 4
    for i, prompt in enumerate(client.prompts[2:]):
        assert units[i]["statement"] in prompt
        assert spans[i] in prompt and spans[1-i] not in prompt
    assert db.count_graph_batch_results(dbp, 1) == 2
    replay = FakeClient([])
    data = graph_index.extract_graph_data(dbp, replay, units=units, valid_span_ids=spans)
    assert replay.calls == 0 and data == original
    assert len({trace for _, trace in data.relations}) == 2
    result = graph_index.persist_graph_data(dbp, data)
    assert len(result.resolved_entity_ids) == 3
    with db.connect(dbp) as conn:
        rows = conn.execute(
            "SELECT e.entity_type,r.source_span_ids,r.prompt_run_id FROM graph_relations r "
            "JOIN graph_entities e ON e.id=r.source_entity_id ORDER BY r.source_span_ids"
        ).fetchall()
    assert [(r[0], json.loads(r[1]), r[2]) for r in rows] == [
        (kinds[i], [spans[i]], trace) for i, (_, trace) in enumerate(original.relations)
    ]


def test_interrupted_split_reuses_one_child_and_rechecks_poisoned_cache(dbp):
    units, spans = _pair(), ["SPAN-1", "SPAN-2"]

    class Interrupted(FakeClient):
        def chat(self, messages, **kwargs):
            if self.calls == 3:
                raise KeyboardInterrupt
            return super().chat(messages, **kwargs)

    left, right = _edge(spans[0], "method"), _edge(spans[1], "concept")
    with pytest.raises(KeyboardInterrupt):
        graph_index.extract_graph_data(
            dbp, Interrupted(["{", "{", left]), units=units, valid_span_ids=spans
        )
    assert db.count_graph_batch_results(dbp, 1) == 1
    resumed = FakeClient([right])
    data = graph_index.extract_graph_data(dbp, resumed, units=units, valid_span_ids=spans)
    assert data.ok and resumed.calls == 1 and spans[0] not in resumed.prompts[0]
    with db.connect(dbp) as conn:
        conn.execute("UPDATE graph_batch_results SET payload=? WHERE trace_id=?",
                     (right, data.relations[0][1]))
    fresh = FakeClient([left])
    checked = graph_index.extract_graph_data(dbp, fresh, units=units, valid_span_ids=spans)
    assert checked.ok and fresh.calls == 1 and spans[1] not in fresh.prompts[0]
    assert [r.source_span_ids for r, _ in checked.relations] == [[spans[0]], [spans[1]]]
    # A trace copied from a sibling is not proof of this batch's typed names.
    with db.connect(dbp) as conn:
        conn.execute("UPDATE graph_batch_results SET trace_id=?", (checked.relations[0][1],))
    final = FakeClient([right])
    restored = graph_index.extract_graph_data(dbp, final, units=units, valid_span_ids=spans)
    assert final.calls == 1 and spans[0] not in final.prompts[0]
    assert restored.ok and len({trace for _, trace in restored.relations}) == 2


@pytest.mark.parametrize("bad", ["{", _edge("SPAN-1", "method")], ids=["parse", "span"])
def test_permanent_child_error_cannot_publish_partial_graph(dbp, bad):
    units = [dict(unit, id=f"{unit['id']}-{i}") for unit in _pair() for i in range(2)]
    client = FakeClient(["{", "{", _edge("SPAN-1", "method"), bad, bad])
    result = graph_index.extract_entities_and_relations(
        dbp, client, units=units, valid_span_ids=["SPAN-1", "SPAN-2"]
    )
    assert not result.ok and client.calls == 5
    assert "1.2" in " ".join(result.errors)
    assert db.count_graph_batch_results(dbp, 1) == 1
    with db.connect(dbp) as conn:
        assert conn.execute("SELECT COUNT(*) FROM graph_entities").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM graph_relations").fetchone()[0] == 0


def test_parsed_rejection_and_unscoped_child_do_not_split(dbp):
    for units, bad in [
        (_pair(), _edge("SPAN-other", "method")),
        ([_pair()[0], dict(_pair()[1], source_span_ids=[])], "{"),
        ([_pair()[0]], "{"),
    ]:
        client = FakeClient([bad, bad])
        result = graph_index.extract_graph_data(
            dbp, client, units=units, valid_span_ids=["SPAN-1", "SPAN-2"]
        )
        assert not result.ok and client.calls == 2
    assert db.count_graph_batch_results(dbp, 1) == 0


def test_same_trace_ambiguous_endpoint_is_never_staged(dbp):
    bad = json.loads(_edge("SPAN-1", "concept"))
    bad["entities"].append(dict(bad["entities"][0], entity_type="method"))
    client = FakeClient([json.dumps(bad)])
    result = graph_index.extract_graph_data(
        dbp, client, units=_pair(), valid_span_ids=["SPAN-1", "SPAN-2"]
    )
    assert not result.ok and "ambiguous" in " ".join(result.errors)
    assert db.count_graph_batch_results(dbp, 1) == 0


def test_uncited_foreign_span_is_not_authorized_by_the_units(dbp):
    client = FakeClient([_edge("SPAN-2", "concept")])
    result = graph_index.extract_graph_data(
        dbp, client, units=_pair(), valid_span_ids=["SPAN-1"]
    )
    assert not result.ok and not client.calls and not db.count_graph_batch_results(dbp, 1)


def test_graph_must_not_merge_units_from_two_sources(dbp):
    units = _pair()
    units[1]["source_id"] = 2
    client = FakeClient([_edge("SPAN-1", "concept")])
    result = graph_index.extract_graph_data(
        dbp, client, units=units, valid_span_ids=["SPAN-1", "SPAN-2"]
    )
    assert not result.ok and not client.calls and not db.count_graph_batch_results(dbp, 1)


def test_size_change_alone_does_not_split_an_untried_parent(dbp):
    # Smaller completed requests might be from another provider's packer.
    # Cross-unit evidence is available to the larger provider on a first try.
    for unit in _pair():
        graph_index.extract_graph_data(
            dbp, FakeClient(["{}"]), units=[unit], valid_span_ids=["SPAN-1", "SPAN-2"]
        )
    parent = FakeClient(["{", _edge("SPAN-1", "concept")])
    data = graph_index.extract_graph_data(
        dbp, parent, units=_pair(), valid_span_ids=["SPAN-1", "SPAN-2"]
    )
    assert data.ok and parent.calls == 2 and len(data.relations) == 1
    cached = FakeClient([])
    assert data == graph_index.extract_graph_data(
        dbp, cached, units=_pair(), valid_span_ids=["SPAN-1", "SPAN-2"]
    )
    assert cached.calls == 0


@pytest.mark.parametrize("key", ["entities", "relations"])
@pytest.mark.parametrize("citations", [[], [""], ["SPAN-1", ""]])
def test_uncited_child_rejected_on_first_run_and_replay(dbp, key, citations):
    spans, units = ["SPAN-1", "SPAN-2"], _pair()
    left, right = _edge(spans[0], "method"), _edge(spans[1], "concept")
    bad = json.loads(left)
    bad[key][0]["source_span_ids"] = citations
    invalid = json.dumps(bad)
    failed = graph_index.extract_graph_data(
        dbp, FakeClient(["{", "{", invalid, right]), units=units, valid_span_ids=spans
    )
    assert not failed.ok and "citation" in " ".join(failed.errors)
    assert db.count_graph_batch_results(dbp, 1) == 1
    # Keep the first rejected sibling out of the graph. Only a newly
    # validated response may repair its missing evidence, even on replay.
    result = graph_index.extract_graph_data(
        dbp, FakeClient([left]), units=units, valid_span_ids=spans
    )
    assert result.ok and db.count_graph_batch_results(dbp, 1) == 2
    with db.connect(dbp) as conn:
        conn.execute("UPDATE graph_batch_results SET payload=? WHERE trace_id=?",
                     (invalid, result.relations[0][1]))
    retry = FakeClient([left])
    restored = graph_index.extract_graph_data(dbp, retry, units=units, valid_span_ids=spans)
    assert restored.ok and retry.calls == 1
    assert [rel.source_span_ids for rel, _ in restored.relations] == [[spans[0]], [spans[1]]]


@pytest.mark.parametrize("replay", [False, True])
@pytest.mark.parametrize("remap", [False, True])
def test_shared_span_cannot_attribute_a_relation_to_the_other_batch(dbp, replay, remap):
    # Only the first half asserts this edge. Both units happen to cite the
    # same paragraph, and both may acquire older stable IDs on publication.
    units = [dict(u, support_status="verified", source_span_ids=["SPAN-1"]) for u in _pair()]
    units[1]["statement"] = "Unrelated topic."
    first = FakeClient(["{", "{", _edge("SPAN-1", "method"), "{}"])
    data = graph_index.extract_graph_data(dbp, first, units=units, valid_span_ids=["SPAN-1"])
    assert data.ok and first.calls == 4
    if replay:
        client = FakeClient([])
        data = graph_index.extract_graph_data(dbp, client, units=units, valid_span_ids=["SPAN-1"])
        assert data.ok and client.calls == 0
    stable = {u["id"]: f"KNU-stable-{i}" for i, u in enumerate(units)} if remap else None
    result = graph_index.persist_graph_data(
        dbp, data, units=units, source_lineage_hash="one", stable_ids=stable,
    )
    assert result.ok
    with db.connect(dbp) as conn:
        rows = conn.execute(
            "SELECT knowledge_unit_id, support_status FROM graph_relation_supports"
        ).fetchall()
    expected = "KNU-stable-0" if remap else units[0]["id"]
    assert [tuple(row) for row in rows] == [(expected, "verified")]
