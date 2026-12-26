"""REDESIGN R1 (v0.3.1): shared L4 Synthesis layer.

The synthesis layer distills community reports into corpus-wide, source-grounded
synthesized insights stored in ``synthesis_nodes`` and projected to
``.curator/Collections/04_Synthesis/SYN-*.md``. It is workspace-INDEPENDENT and
regenerated wholesale, but skipped when the report corpus is unchanged.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import pytest

from curator import config as cfg
from curator import db
from curator.llm import ChatMessage
from curator.pipeline import synthesis


class SynthFakeClient:
    """Emits one cross-cutting synthesis citing the first span it sees."""

    model = "fake"

    def __init__(self) -> None:
        self.calls = 0

    def chat(self, messages: list[ChatMessage], *, json_mode=False, temperature=0.3) -> str:
        self.calls += 1
        text = "\n".join(m.content for m in messages)
        spans = re.findall(r"SPAN-[0-9a-f]{8}", text)
        first = spans[0] if spans else "SPAN-00000000"
        return json.dumps(
            {
                "syntheses": [
                    {
                        "title": "Residual learning as discretized dynamics",
                        "statement": "Residual blocks across communities behave like Euler steps.",
                        "full_content": "Cross-community synthesis.",
                        "source_span_ids": [first],
                        "confidence": 0.6,
                    }
                ]
            }
        )


@pytest.fixture()
def vault():
    with tempfile.TemporaryDirectory() as t:
        root = Path(t)
        paths = cfg.WikiPaths(root)
        db.init_db(paths.state_db)
        with db.connect(paths.state_db) as conn:
            conn.execute(
                "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
                "VALUES ('04_Resources/r.md', 'h', 'md', 1, datetime('now'))"
            )
        span = db.upsert_source_span(
            paths.state_db, source_id=1, relpath="04_Resources/r.md",
            span_type="paragraph", content_hash="c1",
            text_preview="Residual connections ease optimization.",
        )
        a = db.upsert_graph_entity(paths.state_db, canonical_name="residual learning",
                                   entity_type="concept", source_span_ids=[span])
        db.upsert_community_report(
            paths.state_db, community_key="comm-1", title="Residual community",
            summary="ResNet eases optimization.", full_content="...",
            dependency_hash="d1", entity_ids=[a], source_span_ids=[span], rank=0.7,
        )
        yield paths, span


def test_generate_synthesis_writes_nodes_and_projection(vault) -> None:
    paths, span = vault
    client = SynthFakeClient()
    ids = synthesis.generate_synthesis(paths, client)
    assert ids and ids[0].startswith("SYN-")

    nodes = db.list_synthesis_nodes(paths.state_db)
    assert len(nodes) == 1
    node = nodes[0]
    assert span in node["source_span_ids"]
    assert node["community_report_ids"]  # grounded in the report corpus
    assert node["prompt_run_id"]  # prompt trace recorded

    # Projection emitted to the disposable search projection.
    page = (paths.synthesis / f"{node['id']}.md").read_text(encoding="utf-8")
    assert "type: synthesis" in page
    assert "Residual learning as discretized dynamics" in page


def test_generate_synthesis_records_concept_ids(vault) -> None:
    paths, _ = vault
    client = SynthFakeClient()
    report_id = db.list_community_reports(paths.state_db)[0]["id"]
    ids = synthesis.generate_synthesis(
        paths,
        client,
        concept_ids_by_report={report_id: "CON-test0001"},
    )
    assert ids
    node = db.list_synthesis_nodes(paths.state_db)[0]
    assert node["concept_ids"] == ["CON-test0001"]
    page = (paths.synthesis / f"{node['id']}.md").read_text(encoding="utf-8")
    assert "concept_ids:\n- 03_Concepts/CON-test0001" in page


def test_generate_synthesis_is_skipped_when_corpus_unchanged(vault) -> None:
    paths, _ = vault
    client = SynthFakeClient()
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 1
    # Second run with no report changes must not call the LLM again.
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 1


def test_reports_block_keeps_citations_with_their_own_report():
    reports = [
        {"id": "REP-a", "title": "Alpha", "source_span_ids": ["SPAN-a", "SPAN-b"]},
        {"id": "REP-b", "title": "Beta", "source_span_ids": ["SPAN-c"]},
    ]
    first, second = synthesis._reports_block(reports).split("[REP-b]")
    assert "SPAN-a" in first and "SPAN-b" in first and "SPAN-c" not in first
    assert "SPAN-c" in second and "SPAN-a" not in second and "SPAN-b" not in second


@pytest.mark.parametrize("defect", [
    "absent", "empty", "too_many", "title", "statement", "missing", "blank", "unknown",
])
def test_bad_synthesis_keeps_prior_layer_and_projection(vault, defect):
    paths, span = vault
    path = paths.state_db
    first, = synthesis.generate_synthesis(paths, SynthFakeClient())
    nodes = db.list_synthesis_nodes(path)
    edges = db.dependents_of(path, span)
    page = paths.synthesis / f"{first}.md"
    original = page.read_bytes()
    db.upsert_community_report(
        path, community_key="comm-1", full_content="new input", source_span_ids=[span],
    )

    class Invalid(SynthFakeClient):
        def chat(self, *args, **kwargs):
            good = json.loads(super().chat(*args, **kwargs))["syntheses"][0]
            if defect == "absent":
                return "{}"
            if defect == "empty":
                return '{"syntheses": []}'
            if defect == "too_many":
                return json.dumps({"syntheses": [good] * 3})
            bad = dict(good)
            if defect in ("title", "statement"):
                bad[defect] = "   "
            elif defect == "missing":
                del bad["source_span_ids"]
            else:
                bad["source_span_ids"] = [span, "" if defect == "blank" else "SPAN-unknown"]
            return json.dumps({"syntheses": [good, bad]})

    with pytest.raises(RuntimeError, match="Synthesis"):
        synthesis.generate_synthesis(paths, Invalid(), max_syntheses=2)
    assert db.list_synthesis_nodes(path) == nodes
    assert db.dependents_of(path, span) == edges
    assert page.read_bytes() == original
    assert not synthesis.current_synthesis_nodes(path)
    with db.connect(path) as conn:
        assert not conn.execute("SELECT 1 FROM deleted_records").fetchone()


def test_generate_synthesis_regenerates_on_report_change(vault) -> None:
    paths, span = vault
    client = SynthFakeClient()
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 1
    # Mutate the report corpus -> dependency hash changes -> regenerate.
    db.upsert_community_report(
        paths.state_db, community_key="comm-2", title="Optimization community",
        summary="Skip connections improve gradient flow.", full_content="more",
        dependency_hash="d2", entity_ids=[], source_span_ids=[span], rank=0.5,
    )
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 2


def test_replacement_tracks_span_hash_and_tombstones_only_previous_layer(vault):
    paths, span = vault
    path = paths.state_db
    first, = synthesis.generate_synthesis(paths, SynthFakeClient())
    db.record_artifact_dependency(
        path, artifact_id="SYN-historical", artifact_type="synthesis_node",
        depends_on_id=span, depends_on_type="source_span", dependency_hash="historical",
    )
    db.upsert_community_report(path, community_key="comm-1", full_content="revision 2")
    second, = synthesis.generate_synthesis(paths, SynthFakeClient())
    edges = {edge["artifact_id"]: edge["dependency_hash"] for edge in db.dependents_of(path, span)}
    assert edges == {"SYN-historical": "historical", second: "c1"}
    with db.connect(path) as conn:
        removed = dict(conn.execute("SELECT table_name, record_id FROM deleted_records"))
    assert removed["synthesis_nodes"] == first
    assert "artifact_dependencies" in removed


def test_synthesis_publish_is_atomic_on_dependency_failure(vault, monkeypatch):
    paths, span = vault
    path = paths.state_db
    first = synthesis.generate_synthesis(paths, SynthFakeClient())
    edges = db.dependents_of(path, span)
    db.upsert_community_report(path, community_key="comm-1", full_content="revision 2")

    def fail(*args, **kwargs):
        raise RuntimeError("edge failed")

    monkeypatch.setattr(db, "record_artifact_dependency", fail)
    with pytest.raises(RuntimeError, match="edge failed"):
        synthesis.generate_synthesis(paths, SynthFakeClient())
    assert [n["id"] for n in db.list_synthesis_nodes(path)] == first
    assert db.dependents_of(path, span) == edges
    with db.connect(path) as conn:
        assert not conn.execute("SELECT 1 FROM deleted_records").fetchall()


@pytest.mark.parametrize("mutation", [
    "UPDATE community_reports SET full_content = 'newer'",
    "UPDATE community_reports SET retired_at = 'retired'",
    "UPDATE synthesis_nodes SET statement = 'other publisher'",
    "DELETE FROM source_spans",
])
def test_synthesis_rechecks_inputs_after_provider(vault, mutation):
    paths, _ = vault
    path = paths.state_db
    first = synthesis.generate_synthesis(paths, SynthFakeClient())
    db.upsert_community_report(path, community_key="comm-1", full_content="revision 2")

    class Concurrent(SynthFakeClient):
        def chat(self, *args, **kwargs):
            with db.connect(path) as conn:
                conn.execute(mutation)
            return super().chat(*args, **kwargs)

    with pytest.raises(RuntimeError, match="changed"):
        synthesis.generate_synthesis(paths, Concurrent())
    assert [n["id"] for n in db.list_synthesis_nodes(path)] == first


def test_no_reports_yields_no_synthesis(vault) -> None:
    paths, _ = vault
    db.clear_synthesis_nodes(paths.state_db)
    with db.connect(paths.state_db) as conn:
        conn.execute("DELETE FROM community_reports")

    class Boom:
        model = "fake"
        def chat(self, *a, **k):  # pragma: no cover - must not be called
            raise AssertionError("must not synthesize without reports")

    assert synthesis.generate_synthesis(paths, Boom()) == []


def test_generate_synthesis_regenerates_a_truncated_layer(vault) -> None:
    """B3 P5: the guard must reject an incomplete layer, through the real path.

    The unit tests around `layer_is_current` prove the helper; this proves the
    guard inside `generate_synthesis` is actually wired to it. Delete a node
    from a complete layer — simulating a crash between the wholesale clear and
    the last write — and the next run must call the LLM again instead of
    returning the survivors as finished.
    """
    paths, _ = vault
    client = SynthFakeClient()
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 1

    nodes = db.list_synthesis_nodes(paths.state_db)
    assert len(nodes) >= 1
    with db.connect(paths.state_db) as conn:
        conn.execute("DELETE FROM synthesis_nodes WHERE id = ?", (nodes[0]["id"],))

    synthesis.generate_synthesis(paths, client)
    assert client.calls == 2, (
        "a truncated layer was returned as complete; the guard is not consulting "
        "the recorded cardinality"
    )


def test_generate_synthesis_regenerates_a_legacy_layer_once(vault) -> None:
    """A vault frozen by the pre-v0.51.0 behavior must repair itself."""
    paths, _ = vault
    client = SynthFakeClient()
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 1

    # Rewrite the stored hash in the old bare form, as an existing vault holds it.
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "UPDATE synthesis_nodes SET dependency_hash = "
            "substr(dependency_hash, 1, instr(dependency_hash, '#') - 1)"
        )

    synthesis.generate_synthesis(paths, client)
    assert client.calls == 2, "a legacy bare-hash layer was accepted as current"
    # ...and having regenerated once, it is stable again.
    synthesis.generate_synthesis(paths, client)
    assert client.calls == 2
