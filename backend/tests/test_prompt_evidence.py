"""Portable diagnostics preserve observations without resurrecting source rows."""

import json
import sqlite3

import pytest

from curator.prompt_evidence import capture_provenance, merge_evidence, validate_evidence


def evidence(**changes):
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE sources (id INTEGER, sync_key TEXT)")
        conn.execute("INSERT INTO sources VALUES (1, 'SRC-one')")
        provenance = capture_provenance(conn, [1, 99, 1], ["gone", "gone"], "device-a", "capture-a")
    row = dict(
        trace_id="PTR-one", prompt_id="extract", prompt_version="v1", family="compile",
        role="extractor", model_provider="", model_name="", input_hash="input",
        output_hash="", validator_status="pending", validator_errors="[]", retry_count=0,
        source_ids="[1,99,1]", source_span_ids='["gone","gone"]', curate_spec_hash="",
        query_trace_id=None, latency_ms=None, created_at="2026-09-14T00:00:00+00:00",
        finished_at=None, provenance_json=provenance,
    )
    row.update(changes)
    return row


def test_capture_preserves_positions_duplicates_and_unresolved_identity():
    capture = json.loads(evidence()["provenance_json"])["observations"][0]
    assert capture["source_ids"] == [1, 99, 1]
    assert capture["source_span_ids"] == ["gone", "gone"]
    assert capture["source_identities"] == [
        {"position": 0, "sync_key": "SRC-one"},
        {"position": 1, "unresolved": True},
        {"position": 2, "sync_key": "SRC-one"},
    ]


@pytest.mark.parametrize("field", list(evidence()))
def test_incomplete_diagnostics_are_rejected(field):
    row = evidence()
    del row[field]
    with pytest.raises(ValueError):
        validate_evidence(row)


@pytest.mark.parametrize("changes", [
    {"retry_count": True}, {"latency_ms": -1}, {"source_ids": "[true]"},
    {"source_span_ids": "[3]"}, {"validator_errors": "{}"},
    {"validator_status": "unknown"}, {"finished_at": "yesterday"},
    {"validator_status": "ok"}, {"provenance_json": '{"version":2,"observations":[]}'},
])
def test_malformed_diagnostics_are_rejected(changes):
    with pytest.raises(ValueError):
        validate_evidence(evidence(**changes))


def test_completed_wins_both_orders_and_retains_local_projection():
    pending = evidence(source_ids="[42]")
    completed = evidence(validator_status="ok", output_hash="output", model_provider="actual",
                         model_name="actual-model", finished_at="2026-09-14T00:00:01+00:00")
    assert merge_evidence(pending, completed)["validator_status"] == "ok"
    assert merge_evidence(pending, completed)["source_ids"] == "[42]"
    assert merge_evidence(completed, pending)["validator_status"] == "ok"


def test_conflicting_completed_payload_and_immutable_input_rejected():
    done = evidence(validator_status="failed", finished_at="2026-09-14T00:00:01+00:00")
    with pytest.raises(ValueError):
        merge_evidence(done, dict(done, output_hash="other"))
    with pytest.raises(ValueError):
        merge_evidence(evidence(), evidence(input_hash="other"))


def test_distinct_legacy_captures_union_but_same_capture_conflict_rejected():
    left = evidence()
    provenance = json.loads(left["provenance_json"])
    provenance["observations"][0]["namespace"] = "device-b"
    right = evidence(provenance_json=json.dumps(provenance))
    with pytest.raises(ValueError):
        merge_evidence(left, right)
    provenance["observations"][0]["capture_id"] = "capture-b"
    right["provenance_json"] = json.dumps(provenance)
    assert len(json.loads(merge_evidence(left, right)["provenance_json"])["observations"]) == 2
    assert merge_evidence(left, right)["provenance_json"] == merge_evidence(right, left)["provenance_json"]


def test_capture_rejects_conflicting_or_missing_positional_identity():
    row = evidence()
    provenance = json.loads(row["provenance_json"])
    provenance["observations"][0]["source_identities"].pop()
    row["provenance_json"] = json.dumps(provenance)
    with pytest.raises(ValueError):
        validate_evidence(row)


def test_decoded_api_rows_roundtrip_to_storage_shape():
    row = evidence()
    for field in ("source_ids", "source_span_ids", "validator_errors", "provenance_json"):
        row[field] = json.loads(row[field])
    normalized = validate_evidence(row)
    assert json.loads(normalized["source_ids"]) == [1, 99, 1]
    assert validate_evidence(normalized) == normalized


def test_capture_arrays_are_arrays_not_nested_json_strings():
    row = evidence()
    provenance = json.loads(row["provenance_json"])
    provenance["observations"][0]["source_ids"] = "[1,99,1]"
    row["provenance_json"] = json.dumps(provenance)
    with pytest.raises(ValueError):
        validate_evidence(row)


def test_empty_source_capture_does_not_require_source_table():
    with sqlite3.connect(":memory:") as conn:
        captured = capture_provenance(conn, [], [], "fresh", "empty")
    assert json.loads(captured)["observations"][0]["source_identities"] == []
