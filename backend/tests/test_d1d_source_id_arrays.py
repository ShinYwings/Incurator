"""D1d: `prompt_runs.source_ids` names another device's integer source ids.

`sources.id` is an AUTOINCREMENT integer and deliberately replica-local — the
portable identity is `sources.sync_key`. Import already knows this: it resolves a
peer's source by `sync_key`, keeps the receiving device's own integer, and
remaps every synchronized child's `source_id` column onto it.

`prompt_runs.source_ids` is a JSON ARRAY of those integers, and a column remap
cannot reach inside a JSON string. So the array arrives holding the peer's
numbering, where each entry now points at whatever unrelated source happens to
occupy that row number locally — or at nothing.

This is not a gap in D1's entity/span work; it is a pre-existing hole in the
`sources` transport itself, which `SCHEMA.md` describes as remapping "every
synchronized child `source_id`". 2,984 rows carry one on the reference vault.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from curator import db
from curator.db_sync import export_knowledge, import_knowledge


@pytest.fixture()
def device(tmp_path: Path):
    def _make(name: str, sources: list[str]) -> Path:
        p = tmp_path / name / "state.sqlite"
        p.parent.mkdir(parents=True, exist_ok=True)
        db.init_db(p)
        with db.connect(p) as conn:
            for relpath in sources:
                conn.execute(
                    "INSERT INTO sources (relpath, content_hash, file_type, bytes,"
                    " added_at, last_ingested) VALUES (?, ?, 'md', 1, ?, ?)",
                    (relpath, f"hash-{relpath}", "2026-01-01T00:00:00Z",
                     "2026-01-01T00:00:00Z"),
                )
        return p

    return _make


def _local_id(path: Path, relpath: str) -> int:
    with db.connect(path) as conn:
        return int(
            conn.execute("SELECT id FROM sources WHERE relpath = ?", (relpath,))
            .fetchone()["id"]
        )


@pytest.mark.parametrize("second_tables", [None, ["sources"]])
def test_late_sources_extend_local_projection_in_capture_order(device, tmp_path, second_tables):
    a = device("a", ["paper.md", "other.md"])
    b = device("b", ["other.md", "unrelated.md"])
    keys = [_local_id(a, "paper.md"), _local_id(a, "other.md")]
    other = _local_id(b, "other.md")
    # The sender's 99 is permanently unresolved. The duplicate first source
    # must return on both sides of the already projected second source.
    traces = [
        db.record_prompt_run(a, prompt_id="extract", prompt_version="v1", family="extract",
                             input_hash="h", source_ids=ids)
        for ids in (keys + [99, keys[0]], keys[:1])
    ]
    file = tmp_path / "peer.jsonl"
    export_knowledge(a, file, tables=["prompt_runs"])
    import_knowledge(b, file)
    assert [db.get_prompt_run(b, t)["source_ids"] for t in traces] == [[other], []]

    export_knowledge(a, file, tables=second_tables)
    import_knowledge(b, file, dry_run=True)
    assert [db.get_prompt_run(b, t)["source_ids"] for t in traces] == [[other], []]
    import_knowledge(b, file)
    paper = _local_id(b, "paper.md")
    assert [db.get_prompt_run(b, t)["source_ids"] for t in traces] == [
        [paper, other, paper], [paper],
    ]
    assert import_knowledge(b, file).updated == 0
    for trace in traces:
        assert db.get_prompt_run(b, trace)["provenance_json"] == db.get_prompt_run(a, trace)["provenance_json"]


def test_distinct_legacy_capture_cannot_rewrite_existing_local_order(device, tmp_path):
    a = device("a", ["paper.md", "other.md"])
    b = device("b", ["other.md", "paper.md"])
    trace = db.record_prompt_run(a, prompt_id="extract", prompt_version="v1", family="extract",
                                 input_hash="h", source_ids=[1, 2])
    file = tmp_path / "peer.jsonl"
    export_knowledge(a, file)
    import_knowledge(b, file)
    # An independent legacy observation sees more resolved positions, but
    # the two sources are reversed. It is evidence, not a better projection.
    from curator.prompt_evidence import capture_provenance

    with db.connect(a) as conn:
        capture = capture_provenance(conn, [2, 2, 1], [], "legacy-peer", "another-capture")
        conn.execute("UPDATE prompt_runs SET source_ids='[2,2,1]',provenance_json=?", (capture,))
    export_knowledge(a, file)
    import_knowledge(b, file)
    run = db.get_prompt_run(b, trace)
    assert run["source_ids"] == [2, 1]
    assert len(run["provenance_json"]["observations"]) == 2


def test_a_prompt_runs_source_array_is_remapped_to_local_ids(
    device, tmp_path: Path
) -> None:
    """The two devices registered the same file in a different order, so it holds
    a different integer id on each. The array must arrive naming ours."""
    # A registered paper.md first (id 1); B registered it second (id 2).
    a = device("a", ["03_Notes/paper.md", "03_Notes/other.md"])
    b = device("b", ["03_Notes/other.md", "03_Notes/paper.md"])
    a_paper, b_paper = _local_id(a, "03_Notes/paper.md"), _local_id(b, "03_Notes/paper.md")
    assert a_paper != b_paper, "the fixture must give the same file different ids"

    trace_id = db.record_prompt_run(
        a, prompt_id="extract", prompt_version="v1", family="extract",
        input_hash="h", source_ids=[a_paper],
    )

    export_path = tmp_path / "a.json"
    export_knowledge(a, export_path)
    import_knowledge(b, export_path)

    with db.connect(b) as conn:
        row = conn.execute(
            "SELECT source_ids FROM prompt_runs WHERE trace_id = ?", (trace_id,)
        ).fetchone()
    assert row is not None, "the prompt run did not arrive"
    got = json.loads(row["source_ids"])
    assert got == [b_paper], (
        f"the array still names the peer's numbering: {got} (this device uses "
        f"{b_paper} for that file, and {a_paper} is a different source here)"
    )


def test_an_id_for_a_source_this_device_lacks_is_dropped_not_left_dangling(
    device, tmp_path: Path
) -> None:
    """A peer id with no local counterpart must not be kept verbatim — kept, it
    silently names an unrelated local source rather than nothing."""
    a = device("a", ["03_Notes/paper.md"])
    b = device("b", ["03_Notes/other.md"])
    trace_id = db.record_prompt_run(
        a, prompt_id="extract", prompt_version="v1", family="extract",
        input_hash="h", source_ids=[_local_id(a, "03_Notes/paper.md"), 99],
    )

    export_path = tmp_path / "a.json"
    export_knowledge(a, export_path)
    import_knowledge(b, export_path)

    with db.connect(b) as conn:
        row = conn.execute(
            "SELECT source_ids FROM prompt_runs WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        live = {int(r["id"]) for r in conn.execute("SELECT id FROM sources")}
    got = json.loads(row["source_ids"])
    assert all(i in live for i in got), (
        f"the array names source ids this device does not have: {got}, live={live}"
    )
    # `all(i in live)` alone is too weak: an untranslated peer id can happen to
    # BE a valid local id for a DIFFERENT file, which is the exact failure this
    # release exists to stop. Assert the surviving entry is the id this device
    # actually uses for A's source — which the import creates here — and that the
    # bogus 99 is gone.
    assert got == [_local_id(b, "03_Notes/paper.md")], (
        f"expected exactly this device's id for A's source, got {got}"
    )


def test_dropping_a_source_reference_is_reported_not_silent(device, tmp_path: Path) -> None:
    """An id can be unmapped because the file simply did not carry that source —
    `wiki db export --since` omits anything unchanged, so a device that already
    HOLDS the source still loses the reference. The singular-column path raises
    for the same condition; staying quiet here would be the one inconsistency."""
    a = device("a", ["03_Notes/paper.md"])
    b = device("b", ["03_Notes/other.md"])
    trace_id = db.record_prompt_run(
        a, prompt_id="extract", prompt_version="v1", family="extract",
        input_hash="h", source_ids=[_local_id(a, "03_Notes/paper.md"), 99],
    )

    export_path = tmp_path / "a.json"
    export_knowledge(a, export_path)
    stats = import_knowledge(b, export_path)

    observation = db.get_prompt_run(b, trace_id)["provenance_json"]["observations"][0]
    assert observation["source_ids"] == [_local_id(a, "03_Notes/paper.md"), 99]
    assert observation["source_identities"][1] == {"position": 1, "unresolved": True}
    assert stats.provenance_dropped >= 1, (
        "a provenance reference was dropped and nothing said so"
    )
