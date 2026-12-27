"""Complete portable prompt diagnostics and immutable capture observations.

Capture identity describes an observation, not the unknowable original device
of a legacy row. Operational source IDs may be projected onto each receiving
database; the ordered captured values remain unchanged through every hop.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from datetime import datetime
from typing import Any

_TEXT = {
    "trace_id", "prompt_id", "prompt_version", "family", "role", "model_provider",
    "model_name", "input_hash", "output_hash", "validator_status", "curate_spec_hash",
    "created_at",
}
_FIELDS = _TEXT | {
    "validator_errors", "retry_count", "source_ids", "source_span_ids", "query_trace_id",
    "latency_ms", "finished_at", "provenance_json",
}
_IMMUTABLE = {
    "trace_id", "prompt_id", "prompt_version", "family", "role", "input_hash",
    "curate_spec_hash", "query_trace_id", "created_at",
}
_COMPLETION = {
    "model_provider", "model_name", "output_hash", "validator_status", "validator_errors",
    "retry_count", "latency_ms", "finished_at",
}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _array(value: Any, element: type, label: str) -> list:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {label} JSON") from exc
    if not isinstance(value, list) or any(type(item) is not element for item in value):
        raise ValueError(f"{label} must be an array of {element.__name__}")
    return value


def _provenance(value: Any) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError as exc:
            raise ValueError("Invalid provenance JSON") from exc
    if (not isinstance(value, dict) or set(value) != {"version", "observations"}
            or type(value["version"]) is not int or value["version"] != 1
            or not isinstance(value["observations"], list) or not value["observations"]):
        raise ValueError("Expected version1 provenance observations")
    captures: dict[str, dict] = {}
    for observation in value["observations"]:
        if not isinstance(observation, dict) or set(observation) != {
            "capture_id", "namespace", "source_ids", "source_span_ids", "source_identities",
        }:
            raise ValueError("Incomplete capture observation")
        for key in ("capture_id", "namespace"):
            if not isinstance(observation[key], str) or not observation[key]:
                raise ValueError(f"Capture {key} must be nonempty text")
        if any(not isinstance(observation[key], list) for key in ("source_ids", "source_span_ids")):
            raise ValueError("Captured source and span arrays must be JSON arrays")
        sources = _array(observation["source_ids"], int, "captured source_ids")
        _array(observation["source_span_ids"], str, "captured source_span_ids")
        identities = observation["source_identities"]
        if not isinstance(identities, list) or len(identities) != len(sources):
            raise ValueError("Capture requires one source identity per position")
        for position, identity in enumerate(identities):
            if (not isinstance(identity, dict) or type(identity.get("position")) is not int
                    or identity["position"] != position):
                raise ValueError("Invalid source identity position")
            resolved = (set(identity) == {"position", "sync_key"}
                        and isinstance(identity["sync_key"], str) and bool(identity["sync_key"]))
            unresolved = set(identity) == {"position", "unresolved"} and identity["unresolved"] is True
            if not (resolved or unresolved):
                raise ValueError("Source identity must be resolved or explicitly unresolved")
        capture_id = observation["capture_id"]
        if capture_id in captures and captures[capture_id] != observation:
            raise ValueError(f"Conflicting capture {capture_id}")
        captures[capture_id] = observation
    return {"version": 1, "observations": [captures[key] for key in sorted(captures)]}


def capture_provenance(
    conn: sqlite3.Connection, source_ids: list[int], span_ids: list[str],
    namespace: str, capture_id: str,
) -> str:
    """Capture identities in the caller's snapshot; never fetch source content."""
    sources = _array(source_ids, int, "source_ids")
    spans = _array(span_ids, str, "source_span_ids")
    # Fetch each unique identity once, then project back onto the original order.
    # Missing historical IDs remain integers in this observation, never guesses.
    keys = {}
    for source_id in set(sources):
        row = conn.execute("SELECT sync_key FROM sources WHERE id = ?", (source_id,)).fetchone()
        keys[source_id] = row[0] if row else None
    identities = [
        {"position": index, "sync_key": keys[source_id]} if keys[source_id]
        else {"position": index, "unresolved": True}
        for index, source_id in enumerate(sources)
    ]
    return _json(_provenance({"version": 1, "observations": [{
        "capture_id": capture_id, "namespace": namespace, "source_ids": sources,
        "source_span_ids": spans, "source_identities": identities,
    }]}))


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError(f"Invalid {label}")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Invalid {label}") from exc


def validate_evidence(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return canonical storage-shaped evidence, refusing incomplete diagnostics."""
    result = dict(row)
    if set(result) != _FIELDS:
        raise ValueError(f"Incomplete or unknown prompt fields: {sorted(set(result) ^ _FIELDS)}")
    for field in _TEXT:
        if not isinstance(result[field], str):
            raise ValueError(f"{field} must be text")
    if not result["trace_id"]:
        raise ValueError("Empty trace_id")
    for field in ("query_trace_id", "finished_at"):
        if result[field] is not None and not isinstance(result[field], str):
            raise ValueError(f"{field} must be text or null")
    for field in ("retry_count", "latency_ms"):
        value = result[field]
        if field == "latency_ms" and value is None:
            continue
        if type(value) is not int or value < 0:
            raise ValueError(f"{field} must be a nonnegative integer")
    for field, element in (("source_ids", int), ("source_span_ids", str), ("validator_errors", str)):
        result[field] = _json(_array(result[field], element, field))
    status = result["validator_status"]
    if status not in {"pending", "ok", "repaired", "failed"}:
        raise ValueError("Unknown validator status")
    created = _timestamp(result["created_at"], "created_at")
    if status == "pending":
        if result["finished_at"] is not None:
            raise ValueError("Pending run cannot be finished")
    else:
        finished = _timestamp(result["finished_at"], "finished_at")
        try:
            if finished < created:
                raise ValueError("Completion predates creation")
        except TypeError as exc:
            raise ValueError("Inconsistent timestamp timezones") from exc
    result["provenance_json"] = _json(_provenance(result["provenance_json"]))
    return result


def merge_evidence(local: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    """Union observations and advance lifecycle without replacing local ID projection."""
    left, right = validate_evidence(local), validate_evidence(incoming)
    for field in _IMMUTABLE:
        if left[field] != right[field]:
            raise ValueError(f"Conflicting immutable prompt field {field}")
    left_done, right_done = left["finished_at"] is not None, right["finished_at"] is not None
    if left_done == right_done:
        for field in _COMPLETION:
            if left[field] != right[field]:
                raise ValueError(f"Conflicting prompt payload {field}")
    # Completion may fill the actual provider/model, independently of provenance.
    result = dict(right if right_done and not left_done else left)
    for field in ("source_ids", "source_span_ids"):
        result[field] = left[field]
    observations = json.loads(left["provenance_json"])["observations"]
    observations += json.loads(right["provenance_json"])["observations"]
    result["provenance_json"] = _json(_provenance({"version": 1, "observations": observations}))
    return result
