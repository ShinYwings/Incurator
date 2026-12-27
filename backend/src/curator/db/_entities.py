"""Curator state DB — entity repository queries.

Split from the original db.py god-file (DB-2). Schema DDL, migrations, connect(),
and shared constants live in ``db.schema``; this module holds the per-entity query
functions and the ingest job queue, re-exported by ``db/__init__.py``.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import unicodedata
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Iterable, Mapping

from curator.prompt_lifetime import require_prompt_runs
from curator.prompt_references import row_reference_ids
from curator.prompt_evidence import capture_provenance, merge_evidence, validate_evidence

if TYPE_CHECKING:
    from curator.prompt_lifetime import PromptLifetime

from .schema import (
    _QUARANTINE_REEVAL_TRIGGERS,
    _RELATION_CORROBORATION_THRESHOLD,
    _chunked,
    _maybe_conn,
    _now_iso,
    connect,
)

# =====================================================================
# v0.3.1 curation-native accessors (SCHEMA.md §11)
# =====================================================================


def _new_id(prefix: str) -> str:
    """Generate a typed `<PREFIX>-<UUID8>` id."""
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _portable_graph_source_key(value: Any) -> str:
    normalized = unicodedata.normalize("NFC", str(value or ""))
    return PurePosixPath(normalized.replace("\\", "/").lstrip("/")).as_posix()


def _loads_list(raw: Any) -> list:
    if not raw:
        return []
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _loads_obj(raw: Any) -> Any:
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return {}


def generation_authored_relation_ids(audit_json: object) -> tuple[str, ...] | None:
    """Return exact canonical authored membership, or ``None`` if malformed."""
    if isinstance(audit_json, Mapping):
        audit = audit_json
    else:
        try:
            audit = json.loads(str(audit_json or "{}"))
        except (TypeError, ValueError):
            return None
    if not isinstance(audit, Mapping):
        return None
    raw = audit.get("authored_relation_ids")
    if (
        not isinstance(raw, list)
        or any(not isinstance(value, str) or not value for value in raw)
        or raw != sorted(set(raw))
    ):
        return None
    return tuple(raw)


def strict_successor_timestamp(*revisions: object) -> str:
    """Return a UTC LWW revision newer than now and every valid input revision."""
    candidates = [datetime.now(timezone.utc)]
    for revision in revisions:
        if not isinstance(revision, str):
            continue
        try:
            parsed = datetime.fromisoformat(revision.replace("Z", "+00:00"))
        except ValueError:
            continue
        if parsed.tzinfo is not None:
            candidates.append(parsed.astimezone(timezone.utc))
    try:
        successor = max(candidates) + timedelta(microseconds=1)
    except OverflowError as exc:
        raise ValueError("cannot advance past maximum LWW revision") from exc
    return successor.isoformat(timespec="microseconds").replace("+00:00", "Z")


def _decode_span_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["metadata"] = _loads_obj(data.get("metadata"))
    return data


# --- source_spans ----------------------------------------------------


def upsert_source_span(
    db_path: Path,
    *,
    source_id: int,
    relpath: str,
    span_type: str,
    content_hash: str,
    page_number: int | None = None,
    section_title: str | None = None,
    toc_id: str | None = None,
    start_char: int | None = None,
    end_char: int | None = None,
    text_preview: str = "",
    metadata: dict | None = None,
) -> str:
    """Insert a source span, or return the existing id for the same
    (source_id, content_hash). Span ids are stable across re-parses when the
    exact span text is unchanged."""
    with connect(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM source_spans WHERE source_id = ? AND content_hash = ?",
            (source_id, content_hash),
        ).fetchone()
        if existing:
            return str(existing["id"])
        span_id = _new_id("SPAN")
        conn.execute(
            """
            INSERT INTO source_spans
                (id, source_id, relpath, span_type, page_number, section_title,
                 toc_id, start_char, end_char, content_hash, text_preview,
                 metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                span_id,
                source_id,
                relpath,
                span_type,
                page_number,
                section_title,
                toc_id,
                start_char,
                end_char,
                content_hash,
                text_preview,
                json.dumps(metadata) if metadata else None,
                _now_iso(),
            ),
        )
        return span_id


def list_source_spans(db_path: Path, source_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM source_spans WHERE source_id = ? ORDER BY "
            "page_number IS NULL, page_number, start_char IS NULL, start_char",
            (source_id,),
        ).fetchall()
        return [_decode_span_row(row) for row in rows]


def get_source_spans_by_ids(db_path: Path, span_ids: list[str]) -> list[dict]:
    if not span_ids:
        return []
    # A single L4 node can cite more spans than SQLite permits in one IN
    # clause. Preserve one snapshot and the old one-row-per-ID semantics.
    with connect(db_path) as conn:
        conn.execute("BEGIN")
        spans: list[dict] = []
        for chunk in _chunked(list(dict.fromkeys(span_ids))):
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(f"SELECT * FROM source_spans WHERE id IN ({placeholders})", chunk)
            spans.extend(_decode_span_row(row) for row in rows)
        return spans


def sources_for_spans(db_path: Path, span_ids: list[str]) -> list[dict]:
    """Distinct source documents backing the given spans, in first-seen span order.

    Forward provenance trace: ``span_id -> source_spans.source_id ->
    sources.relpath`` (the authoritative source path). High-level abstraction
    records (graph entities/relations, community reports, synthesis nodes)
    aggregate spans from one or MORE sources; this returns every distinct source,
    not just the first, so a multi-source record traces back to all of its
    origins. Unknown span ids and spans whose source row is gone are skipped.
    Returns dicts ``{"source_id": int, "relpath": str}``.
    """
    if not span_ids:
        return []
    spans = {str(span["id"]): span for span in get_source_spans_by_ids(db_path, span_ids)}
    # Collect unique source_ids in first-seen span order, then resolve all their
    # relpaths in a single batched IN query (avoids an N+1 per-source lookup).
    ordered_source_ids: list[int] = []
    seen: set[int] = set()
    for span_id in span_ids:
        span = spans.get(str(span_id))
        if span is None or span.get("source_id") is None:
            continue
        source_id = int(span["source_id"])
        if source_id not in seen:
            seen.add(source_id)
            ordered_source_ids.append(source_id)
    if not ordered_source_ids:
        return []
    placeholders = ",".join("?" for _ in ordered_source_ids)
    with connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT id, relpath FROM sources WHERE id IN ({placeholders})",
            tuple(ordered_source_ids),
        ).fetchall()
    relpath_by_id = {int(row["id"]): str(row["relpath"]) for row in rows}
    return [
        {"source_id": source_id, "relpath": relpath_by_id[source_id]}
        for source_id in ordered_source_ids
        if source_id in relpath_by_id
    ]


def delete_source_spans(
    db_path: Path,
    span_ids: list[str],
    *,
    conn: sqlite3.Connection | None = None,
    now: str | None = None,
) -> int:
    """Remove stale source spans and their derived support/dependency rows
    (SYSTEM_BEHAVIOR §26.4 / F7 reconciliation). The span rows of an edited
    source are removed rather than left lingering beside their replacements;
    dependent `claim_supports` and `artifact_dependencies` rows are removed in
    the same transaction so the compiler audit finds no dangling references —
    including stale span ids scrubbed from graph entity/relation
    `source_span_ids` arrays (those are L1-anchored, so a removed span must not
    linger there). Returns the number of span rows deleted. Source truth files
    are untouched. Pass ``conn`` to run inside a caller's transaction (atomic
    publish)."""
    if not span_ids:
        return 0
    deleted = 0
    deleted_set = set(span_ids)
    from ..db_sync import (
        delete_rows_with_tombstones_on_connection,
        record_tombstone_on_connection,
    )

    with _maybe_conn(db_path, conn) as c:
        observed_revisions: list[object] = [now]
        touched_graph_rows: dict[str, list[sqlite3.Row]] = {
            "graph_entities": [],
            "graph_relations": [],
        }
        for chunk in _chunked(span_ids):
            placeholders = ",".join("?" for _ in chunk)
            params = tuple(chunk)
            observed_revisions.extend(
                row["created_at"]
                for row in c.execute(
                    f"SELECT created_at FROM source_spans "
                    f"WHERE id IN ({placeholders})",
                    params,
                ).fetchall()
            )
            observed_revisions.extend(
                row["updated_at"]
                for row in c.execute(
                    "SELECT updated_at FROM claim_supports "
                    f"WHERE source_span_id IN ({placeholders})",
                    params,
                ).fetchall()
            )
            observed_revisions.extend(
                row["created_at"]
                for row in c.execute(
                    "SELECT created_at FROM artifact_dependencies "
                    "WHERE depends_on_type = 'source_span' "
                    f"AND depends_on_id IN ({placeholders})",
                    params,
                ).fetchall()
            )
        for table in ("graph_entities", "graph_relations"):
            for row in c.execute(
                f"SELECT id, source_span_ids, updated_at FROM {table}"
            ).fetchall():
                if deleted_set.intersection(_loads_list(row["source_span_ids"])):
                    touched_graph_rows[table].append(row)
                    observed_revisions.append(row["updated_at"])
        revision = strict_successor_timestamp(*observed_revisions)
        for chunk in _chunked(span_ids):
            placeholders = ",".join("?" for _ in chunk)
            params = tuple(chunk)
            delete_rows_with_tombstones_on_connection(
                c,
                "claim_supports",
                f"source_span_id IN ({placeholders})",
                params,
                deleted_at=revision,
            )
            delete_rows_with_tombstones_on_connection(
                c,
                "artifact_dependencies",
                "depends_on_type = 'source_span' "
                f"AND depends_on_id IN ({placeholders})",
                params,
                deleted_at=revision,
            )
            existing_ids = [
                str(row["id"])
                for row in c.execute(
                    f"SELECT id FROM source_spans WHERE id IN ({placeholders})",
                    params,
                ).fetchall()
            ]
            cur = c.execute(
                f"DELETE FROM source_spans WHERE id IN ({placeholders})", params
            )
            deleted += cur.rowcount
            for span_id in existing_ids:
                record_tombstone_on_connection(
                    c,
                    "source_spans",
                    span_id,
                    deleted_at=revision,
                )
        # Scrub the deleted span ids out of graph entity/relation source_span_ids
        # JSON arrays so no graph record carries a dangling span reference.
        for table in ("graph_entities", "graph_relations"):
            for row in touched_graph_rows[table]:
                spans = _loads_list(row["source_span_ids"])
                kept = [s for s in spans if s not in deleted_set]
                c.execute(
                    f"UPDATE {table} SET source_span_ids = ?, updated_at = ? "
                    "WHERE id = ?",
                    (json.dumps(kept), revision, row["id"]),
                )
    return deleted


# --- knowledge_units -------------------------------------------------


def upsert_knowledge_unit(
    db_path: Path,
    *,
    unit_type: str,
    canonical_name: str,
    statement: str,
    source_span_ids: list[str],
    source_id: int | None = None,
    confidence: float = 0.0,
    truth_status: str = "source_supported",
    atom_node_id: str | None = None,
    prompt_run_id: str | None = None,
    unit_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Insert a typed knowledge unit, or update it in place when `unit_id` is
    given and already exists."""
    now = _now_iso()
    spans_json = json.dumps(source_span_ids)
    with _maybe_conn(db_path, conn) as c:
        require_prompt_runs(c, prompt_run_id)
        if unit_id:
            existing = c.execute(
                "SELECT id FROM knowledge_units WHERE id = ?", (unit_id,)
            ).fetchone()
            if existing:
                c.execute(
                    """
                    UPDATE knowledge_units
                       SET unit_type = ?, canonical_name = ?, statement = ?,
                           source_span_ids = ?, source_id = ?, confidence = ?,
                           truth_status = ?, atom_node_id = ?, prompt_run_id = ?,
                           updated_at = ?
                     WHERE id = ?
                    """,
                    (
                        unit_type, canonical_name, statement, spans_json,
                        source_id, confidence, truth_status, atom_node_id,
                        prompt_run_id, now, unit_id,
                    ),
                )
                return unit_id
        new_unit_id = unit_id or _new_id("KNU")
        c.execute(
            """
            INSERT INTO knowledge_units
                (id, unit_type, canonical_name, statement, source_span_ids,
                 source_id, confidence, truth_status, atom_node_id,
                 prompt_run_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                new_unit_id, unit_type, canonical_name, statement, spans_json,
                source_id, confidence, truth_status, atom_node_id,
                prompt_run_id, now, now,
            ),
        )
        return new_unit_id


def _decode_unit_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    return data



def list_knowledge_units_for_source(db_path: Path, source_id: int) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM knowledge_units WHERE source_id = ? ORDER BY created_at",
            (source_id,),
        ).fetchall()
        return [_decode_unit_row(row) for row in rows]


# --- claim_supports / compiler_generations (Plan B, v0.8.0, SCHEMA §20) ------

SUPPORT_ROLES = frozenset({"primary", "contextual", "formula"})
SUPPORT_STATUSES = frozenset({"unchecked", "verified", "failed", "stale"})
FORMULA_STATUSES = frozenset({
    "not_applicable", "preserved_in_text", "linked_evidence",
    "omitted_incidental", "missing", "uncertain",
})
GENERATION_STATUSES = frozenset({"staged", "authoritative", "discarded"})


def upsert_claim_support(
    db_path: Path,
    *,
    knowledge_unit_id: str,
    source_span_id: str,
    support_role: str,
    support_status: str,
    evidence_hash: str,
    support_reason: str = "",
    validator_trace_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> None:
    """Insert or update one minimal-support record (SCHEMA §20.2). Storage only:
    callers (P4 validation) decide roles/statuses; a valid span id is never
    proof of support on its own. Pass ``conn`` to run inside a caller's
    transaction (atomic re-publish)."""
    if support_role not in SUPPORT_ROLES:
        raise ValueError(f"invalid support_role: {support_role!r}")
    if support_status not in SUPPORT_STATUSES:
        raise ValueError(f"invalid support_status: {support_status!r}")
    from ..db_sync import clear_row_tombstone_on_connection

    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, validator_trace_id)
        conn.execute(
            """
            INSERT INTO claim_supports
                (knowledge_unit_id, source_span_id, support_role, support_status,
                 support_reason, evidence_hash, validator_trace_id,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (knowledge_unit_id, source_span_id, support_role)
            DO UPDATE SET support_status = excluded.support_status,
                          support_reason = excluded.support_reason,
                          evidence_hash  = excluded.evidence_hash,
                          validator_trace_id = excluded.validator_trace_id,
                          updated_at = excluded.updated_at
            """,
            (knowledge_unit_id, source_span_id, support_role, support_status,
             support_reason, evidence_hash, validator_trace_id, now, now),
        )
        clear_row_tombstone_on_connection(
            conn,
            "claim_supports",
            {
                "knowledge_unit_id": knowledge_unit_id,
                "source_span_id": source_span_id,
                "support_role": support_role,
            },
        )


def list_claim_supports(db_path: Path, knowledge_unit_id: str) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM claim_supports WHERE knowledge_unit_id = ? "
            "ORDER BY support_role, source_span_id",
            (knowledge_unit_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def set_unit_support_status(
    db_path: Path, unit_id: str, status: str, reason: str = "",
    *, conn: sqlite3.Connection | None = None,
) -> None:
    """Update a knowledge unit's claim-level support verdict (SCHEMA §20.1).
    Pass ``conn`` to run inside a caller's transaction (atomic re-publish)."""
    if status not in SUPPORT_STATUSES:
        raise ValueError(f"invalid support_status: {status!r}")
    if status in {"failed", "stale"} and not reason:
        raise ValueError(f"support_status={status!r} requires a non-empty reason")
    with _maybe_conn(db_path, conn) as conn:
        conn.execute(
            "UPDATE knowledge_units SET support_status = ?, support_reason = ?, "
            "updated_at = ? WHERE id = ?",
            (status, reason, _now_iso(), unit_id),
        )


def set_unit_formula_status(
    db_path: Path, unit_id: str, status: str, reason: str = "",
    *, conn: sqlite3.Connection | None = None,
) -> None:
    """Update a knowledge unit's formula lifecycle status (SCHEMA §20.1). Pass
    ``conn`` to run inside a caller's transaction (atomic re-publish)."""
    if status not in FORMULA_STATUSES:
        raise ValueError(f"invalid formula_status: {status!r}")
    with _maybe_conn(db_path, conn) as conn:
        if reason:
            conn.execute(
                "UPDATE knowledge_units SET formula_status = ?, support_reason = ?, "
                "updated_at = ? WHERE id = ?",
                (status, reason, _now_iso(), unit_id),
            )
        else:
            conn.execute(
                "UPDATE knowledge_units SET formula_status = ?, updated_at = ? "
                "WHERE id = ?",
                (status, _now_iso(), unit_id),
            )


def retire_knowledge_unit(
    db_path: Path,
    unit_id: str,
    *,
    conn: sqlite3.Connection | None = None,
    now: str | None = None,
) -> None:
    """Tombstone a unit retired by source edit/delete/split reconciliation
    (SCHEMA §20.1). Retired rows are never deleted by the compiler and never
    feed downstream stages. Its `claim_supports` rows are removed so the
    compiler audit finds no support row citing a retired unit (§20.5 #3).
    Pass ``conn`` to run inside a caller's transaction (atomic publish)."""
    from ..db_sync import delete_rows_with_tombstones_on_connection

    with _maybe_conn(db_path, conn) as c:
        unit = c.execute(
            "SELECT updated_at, retired_at FROM knowledge_units WHERE id = ?",
            (unit_id,),
        ).fetchone()
        if unit is None:
            return
        support_revisions = [
            row["updated_at"]
            for row in c.execute(
                "SELECT updated_at FROM claim_supports WHERE knowledge_unit_id = ?",
                (unit_id,),
            ).fetchall()
        ]
        revision = strict_successor_timestamp(
            now,
            unit["updated_at"],
            *support_revisions,
        )
        c.execute(
            "UPDATE knowledge_units SET retired_at = ?, updated_at = ? "
            "WHERE id = ? AND retired_at IS NULL",
            (revision, revision, unit_id),
        )
        delete_rows_with_tombstones_on_connection(
            c,
            "claim_supports",
            "knowledge_unit_id = ?",
            (unit_id,),
            deleted_at=revision,
        )


def list_eligible_knowledge_units(
    db_path: Path, source_id: int | None = None
) -> list[dict]:
    """Active downstream-eligible units: retired_at IS NULL AND
    support_status='verified' (SCHEMA §20.1 eligibility rule). `unchecked`
    legacy rows are intentionally excluded from compiler inputs.

    NOTE (Plan B2): generation-agnostic. Serving callers must use
    :func:`list_serving_units` (authoritative-generation only); the compiler's
    staged build must use :func:`list_generation_units`."""
    sql = (
        "SELECT * FROM knowledge_units "
        "WHERE retired_at IS NULL AND support_status = 'verified'"
    )
    params: tuple = ()
    if source_id is not None:
        sql += " AND source_id = ?"
        params = (source_id,)
    sql += " ORDER BY created_at"
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_decode_unit_row(row) for row in rows]


def list_serving_units(db_path: Path, source_id: int | None = None) -> list[dict]:
    """Units visible to serving surfaces (query / evidence / search materialization)
    — SYSTEM_BEHAVIOR §26.3. Served = `retired_at IS NULL` ∧
    `support_status='verified'` ∧ owned by an `authoritative` generation. A staged
    or discarded generation's units (and any NULL-generation legacy row not yet
    migrated) are excluded by construction. The generation and unit must also
    belong to the same still-live source row."""
    sql = (
        "SELECT ku.* FROM knowledge_units ku "
        "JOIN compiler_generations g ON g.id = ku.generation_id "
        "JOIN sources s ON s.id = ku.source_id AND s.id = g.source_id "
        "WHERE ku.retired_at IS NULL AND ku.support_status = 'verified' "
        "AND g.status = 'authoritative'"
    )
    params: tuple = ()
    if source_id is not None:
        sql += " AND ku.source_id = ?"
        params = (source_id,)
    sql += " ORDER BY ku.created_at"
    with connect(db_path) as conn:
        rows = conn.execute(sql, params).fetchall()
    return [_decode_unit_row(row) for row in rows]


def list_generation_units(
    db_path: Path, generation_id: str, *, conn: sqlite3.Connection | None = None
) -> list[dict]:
    """The compiler-internal view of ONE generation's verified active units
    (SYSTEM_BEHAVIOR §26.3) — used while building/auditing a staged generation
    before it publishes. Visible to the compiler only, never to serving.
    Pass ``conn`` to read within a caller's transaction (atomic publish)."""
    with _maybe_conn(db_path, conn) as c:
        rows = c.execute(
            # `, id` is NOT cosmetic. `created_at` has one-second granularity and
            # L2 inserts a whole batch inside one second: measured on the
            # reference vault, ALL 5,358 units of source 45 sit in tie groups
            # (279 distinct timestamps, largest group 57). Without a tiebreaker
            # the order of tied rows is decided by SQLite's sorter, which is not
            # documented as stable. Graph extraction batches these units in
            # order and keys resume on the rendered prompt's hash, so a reorder
            # moves every batch boundary and misses every cached batch from the
            # first divergence onward -- a silent full re-pay of the source.
            "SELECT * FROM knowledge_units WHERE generation_id = ? "
            "AND retired_at IS NULL AND support_status = 'verified' "
            "ORDER BY created_at, id",
            (generation_id,),
        ).fetchall()
    return [_decode_unit_row(row) for row in rows]


def refresh_support_freshness(
    db_path: Path, *, conn: sqlite3.Connection | None = None
) -> set[str]:
    """Re-check every verified claim_supports.evidence_hash against the cited
    span's current content_hash; mark mismatched support rows and their owning
    units `stale` (SYSTEM_BEHAVIOR §26.1 freshness re-check). Returns the set of
    unit ids newly marked stale.

    Pass ``conn`` so the freshness writes join a caller's open transaction (the
    publish gate audits the uncommitted re-validated state — §26.3); without it
    a second connection would block on the caller's write lock."""
    now = _now_iso()
    stale_units: set[str] = set()
    with _maybe_conn(db_path, conn) as conn:
        rows = conn.execute(
            """
            SELECT cs.knowledge_unit_id AS uid, cs.source_span_id AS span,
                   cs.support_role AS role, cs.evidence_hash AS hash,
                   ss.content_hash AS current_hash
            FROM claim_supports cs
            LEFT JOIN source_spans ss ON ss.id = cs.source_span_id
            WHERE cs.support_status = 'verified'
            """
        ).fetchall()
        for r in rows:
            if r["current_hash"] is None or r["current_hash"] != r["hash"]:
                conn.execute(
                    "UPDATE claim_supports SET support_status = 'stale', "
                    "support_reason = ?, updated_at = ? "
                    "WHERE knowledge_unit_id = ? AND source_span_id = ? "
                    "AND support_role = ?",
                    ("cited span content changed or was removed", now,
                     r["uid"], r["span"], r["role"]),
                )
                stale_units.add(r["uid"])
        for uid in stale_units:
            conn.execute(
                "UPDATE knowledge_units SET support_status = 'stale', "
                "support_reason = ?, updated_at = ? "
                "WHERE id = ? AND support_status = 'verified'",
                ("stale support: cited span content changed or was removed", now, uid),
            )
    return stale_units


def create_compiler_generation(
    db_path: Path,
    *,
    prompt_contract_version: str,
    source_id: int | None = None,
) -> str:
    """Open a new staged compiler generation (SCHEMA §20.3). Rows attributed to
    it stay invisible to query/search until it publishes."""
    gen_id = _new_id("GEN")
    with connect(db_path) as conn:
        conn.execute(
            "INSERT INTO compiler_generations "
            "(id, source_id, status, prompt_contract_version, created_at, audit_json) "
            "VALUES (?, ?, 'staged', ?, ?, '{}')",
            (gen_id, source_id, prompt_contract_version, _now_iso()),
        )
    return gen_id


def get_authoritative_generation(
    db_path: Path, source_id: int | None
) -> dict | None:
    """The single authoritative generation for a source scope, or None."""
    with connect(db_path) as conn:
        if source_id is None:
            row = conn.execute(
                "SELECT * FROM compiler_generations "
                "WHERE source_id IS NULL AND status = 'authoritative' LIMIT 1"
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT * FROM compiler_generations "
                "WHERE source_id = ? AND status = 'authoritative' LIMIT 1",
                (source_id,),
            ).fetchone()
    return dict(row) if row else None


def publish_compiler_generation(
    db_path: Path, gen_id: str, *, audit_json: str = "{}",
    conn: sqlite3.Connection | None = None,
) -> None:
    """Flip a staged generation to authoritative (SCHEMA §20.3). Discards the
    prior authoritative generation for the same source scope so the
    at-most-one-authoritative invariant holds. The publish GATE (audit
    validation) is enforced by the compiler in P6, not here. Pass ``conn`` to
    flip inside a caller's transaction (atomic publish)."""
    now = _now_iso()
    with _maybe_conn(db_path, conn) as c:
        row = c.execute(
            "SELECT source_id, status FROM compiler_generations WHERE id = ?",
            (gen_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"unknown compiler generation: {gen_id}")
        if row["status"] != "staged":
            raise ValueError(f"generation {gen_id} is not staged (is {row['status']})")
        source_id = row["source_id"]
        if source_id is None:
            c.execute(
                "UPDATE compiler_generations SET status = 'discarded', "
                "discarded_at = ? WHERE source_id IS NULL AND status = 'authoritative'",
                (now,),
            )
        else:
            c.execute(
                "UPDATE compiler_generations SET status = 'discarded', "
                "discarded_at = ? WHERE source_id = ? AND status = 'authoritative'",
                (now, source_id),
            )
        c.execute(
            "UPDATE compiler_generations SET status = 'authoritative', "
            "published_at = ?, audit_json = ? WHERE id = ?",
            (now, audit_json, gen_id),
        )
        if source_id is not None:
            # This IS the moment the source was (re)ingested, so it is where the
            # stamp belongs -- and it is inside the caller's transaction, so the
            # timestamp is atomic with the publish it describes.
            #
            # `run_l1_to_l3` selects only pending/force_pending/error sources, so
            # its own `_mark_source_status(..., "curated", last_ingested=...)`
            # fires at most ONCE in a source's life, when it first leaves the
            # pending set. Every later recompile published a new authoritative
            # generation and touched nothing. On the reference vault the result
            # was 44 sources, 44 authoritative generations, and 0 non-NULL
            # `last_ingested` -- so `ledger.md`, which `wiki sync` rebuilds,
            # reported "Last curated: never" over 1,098 atoms.
            #
            # A corpus-wide generation (`source_id IS NULL`) is deliberately
            # excluded: it is the global L3/L4 scope, and stamping every source
            # from it would claim each had been individually re-ingested.
            c.execute(
                "UPDATE sources SET last_ingested = ? WHERE id = ?",
                (now, source_id),
            )


def discard_compiler_generation(db_path: Path, gen_id: str) -> None:
    """Mark a staged generation discarded after a failed compile (SCHEMA §20.3).
    No partial authoritative publish is representable."""
    with connect(db_path) as conn:
        conn.execute(
            "UPDATE compiler_generations SET status = 'discarded', discarded_at = ? "
            "WHERE id = ? AND status = 'staged'",
            (_now_iso(), gen_id),
        )


# --- graph_entities / graph_relations --------------------------------


def upsert_graph_entity(
    db_path: Path,
    *,
    canonical_name: str,
    entity_type: str,
    description: str = "",
    source_span_ids: list[str] | None = None,
    knowledge_unit_ids: list[str] | None = None,
    prompt_run_id: str | None = None,
    entity_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Insert or merge an entity, deduplicated by (canonical_name, entity_type).
    On merge, span/knowledge-unit references are unioned and a non-empty
    description replaces an empty one. Pass ``conn`` to run inside a caller's
    transaction (atomic publish)."""
    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, prompt_run_id)
        existing = conn.execute(
            "SELECT * FROM graph_entities WHERE canonical_name = ? AND entity_type = ?",
            (canonical_name, entity_type),
        ).fetchone()
        if existing:
            if entity_id is not None and str(existing["id"]) != entity_id:
                raise ValueError(
                    "graph entity key already has a different id: "
                    f"{existing['id']} != {entity_id}"
                )
            merged_spans = sorted(
                set(_loads_list(existing["source_span_ids"]))
                | set(source_span_ids or [])
            )
            merged_units = sorted(
                set(_loads_list(existing["knowledge_unit_ids"]))
                | set(knowledge_unit_ids or [])
            )
            new_desc = description or str(existing["description"])
            conn.execute(
                """
                UPDATE graph_entities
                   SET description = ?, source_span_ids = ?,
                       knowledge_unit_ids = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    new_desc, json.dumps(merged_spans), json.dumps(merged_units),
                    now, existing["id"],
                ),
            )
            return str(existing["id"])
        chosen_id = entity_id or _new_id("ENT")
        collision = conn.execute(
            "SELECT canonical_name, entity_type FROM graph_entities WHERE id = ?",
            (chosen_id,),
        ).fetchone()
        if collision is not None:
            raise ValueError(
                "graph entity id collision: "
                f"{chosen_id} owns ({collision['canonical_name']}, "
                f"{collision['entity_type']})"
            )
        conn.execute(
            """
            INSERT INTO graph_entities
                (id, canonical_name, entity_type, description, source_span_ids,
                 knowledge_unit_ids, prompt_run_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chosen_id, canonical_name, entity_type, description,
                json.dumps(source_span_ids or []),
                json.dumps(knowledge_unit_ids or []),
                prompt_run_id, now, now,
            ),
        )
        return chosen_id


def upsert_graph_relation(
    db_path: Path,
    *,
    source_entity_id: str,
    target_entity_id: str,
    relation_type: str,
    description: str = "",
    assertion_source: str = "source_states",
    source_span_ids: list[str] | None = None,
    confidence: float = 0.0,
    prompt_run_id: str | None = None,
    relation_id: str | None = None,
    lifecycle_status: str | None = None,
    quarantine_reason: str | None = None,
    edge_class: str | None = None,
    topology_weight: float | None = None,
    reeval_trigger: str | None = None,
    generation_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Insert or re-assert a relation whose endpoints are declared entities.

    Lifecycle metadata defaults only on insert; omitted metadata preserves an
    existing proposition's compiled state. Pass ``conn`` to join a caller's
    atomic publish transaction.
    """
    if not 0.0 <= confidence <= 1.0:
        raise ValueError(f"relation confidence out of range: {confidence}")
    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, prompt_run_id)
        for endpoint in (source_entity_id, target_entity_id):
            found = conn.execute(
                "SELECT 1 FROM graph_entities WHERE id = ?", (endpoint,)
            ).fetchone()
            if not found:
                raise ValueError(f"relation endpoint is not a declared entity: {endpoint}")
        existing = conn.execute(
            """
            SELECT * FROM graph_relations
            WHERE source_entity_id = ? AND target_entity_id = ? AND relation_type = ?
            """,
            (source_entity_id, target_entity_id, relation_type),
        ).fetchone()
        now = _now_iso()
        if existing:
            if relation_id is not None and str(existing["id"]) != relation_id:
                raise ValueError(
                    "graph relation proposition already has a different id: "
                    f"{existing['id']} != {relation_id}"
                )
            conn.execute(
                """
                UPDATE graph_relations
                   SET description = ?, assertion_source = ?, source_span_ids = ?,
                       confidence = ?, lifecycle_status = ?,
                       quarantine_reason = ?, edge_class = ?, topology_weight = ?,
                       reeval_trigger = ?, generation_id = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    description, assertion_source,
                    json.dumps(source_span_ids or []), confidence,
                    lifecycle_status
                    if lifecycle_status is not None
                    else existing["lifecycle_status"],
                    quarantine_reason
                    if quarantine_reason is not None
                    else existing["quarantine_reason"],
                    edge_class if edge_class is not None else existing["edge_class"],
                    topology_weight
                    if topology_weight is not None
                    else existing["topology_weight"],
                    reeval_trigger
                    if reeval_trigger is not None
                    else existing["reeval_trigger"],
                    generation_id
                    if generation_id is not None
                    else existing["generation_id"],
                    now,
                    existing["id"],
                ),
            )
            return str(existing["id"])
        chosen_id = relation_id or _new_id("REL")
        collision = conn.execute(
            "SELECT source_entity_id, target_entity_id, relation_type "
            "FROM graph_relations WHERE id = ?",
            (chosen_id,),
        ).fetchone()
        if collision is not None:
            raise ValueError(
                "graph relation id collision: "
                f"{chosen_id} owns ({collision['source_entity_id']}, "
                f"{collision['target_entity_id']}, {collision['relation_type']})"
            )
        conn.execute(
            """
            INSERT INTO graph_relations
                (id, source_entity_id, target_entity_id, relation_type, description,
                 assertion_source, source_span_ids, confidence, prompt_run_id,
                 created_at, updated_at, lifecycle_status, quarantine_reason,
                 edge_class, topology_weight, reeval_trigger, generation_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chosen_id, source_entity_id, target_entity_id, relation_type,
                description, assertion_source, json.dumps(source_span_ids or []),
                confidence, prompt_run_id, now, now,
                lifecycle_status or "provisional",
                quarantine_reason or "",
                edge_class or "extracted",
                topology_weight if topology_weight is not None else 0.0,
                reeval_trigger or "",
                generation_id,
            ),
        )
        return chosen_id


def retire_graph_relations_on_connection(
    conn: sqlite3.Connection,
    relation_ids: Iterable[str],
    *,
    now: str | None = None,
) -> int:
    """Retire relations and their dependent served reports atomically."""
    ids = sorted(set(relation_ids))
    if not ids:
        return 0
    revisions: list[object] = [now]
    for chunk in _chunked(ids):
        placeholders = ",".join("?" for _ in chunk)
        revisions.extend(
            row["updated_at"]
            for row in conn.execute(
                "SELECT updated_at FROM graph_relations "
                f"WHERE id IN ({placeholders})",
                chunk,
            ).fetchall()
        )
        revisions.extend(
            row["updated_at"]
            for row in conn.execute(
                "SELECT updated_at FROM community_reports "
                "WHERE retired_at IS NULL AND id IN ("
                "SELECT artifact_id FROM artifact_dependencies "
                "WHERE artifact_type = 'community_report' "
                "AND depends_on_type = 'relation' "
                f"AND depends_on_id IN ({placeholders}))",
                chunk,
            ).fetchall()
        )
    retired_at = strict_successor_timestamp(*revisions)
    retired = 0
    for chunk in _chunked(ids):
        placeholders = ",".join("?" for _ in chunk)
        result = conn.execute(
            "UPDATE graph_relations SET lifecycle_status = 'retired', "
            "quarantine_reason = '', reeval_trigger = '', updated_at = ? "
            f"WHERE id IN ({placeholders}) AND lifecycle_status != 'retired'",
            (retired_at, *chunk),
        )
        retired += result.rowcount
        conn.execute(
            "UPDATE community_reports SET retired_at = ?, updated_at = ? "
            "WHERE retired_at IS NULL AND id IN ("
            "SELECT artifact_id FROM artifact_dependencies "
            "WHERE artifact_type = 'community_report' "
            "AND depends_on_type = 'relation' "
            f"AND depends_on_id IN ({placeholders}))",
            (retired_at, retired_at, *chunk),
        )
    return retired


def retire_community_reports_for_relation_endpoints_on_connection(
    conn: sqlite3.Connection,
    relation_ids: Iterable[str],
    *,
    now: str | None = None,
) -> int:
    """Retire reports predating newly-active topology at either endpoint."""
    relation_endpoints: dict[str, frozenset[str]] = {}
    revisions: list[object] = [now]
    for relation_id in sorted(set(relation_ids)):
        row = conn.execute(
            "SELECT source_entity_id, target_entity_id, updated_at "
            "FROM graph_relations "
            "WHERE id = ? AND lifecycle_status = 'active'",
            (relation_id,),
        ).fetchone()
        if row is not None:
            relation_endpoints[relation_id] = frozenset(
                (str(row["source_entity_id"]), str(row["target_entity_id"]))
            )
            revisions.append(row["updated_at"])
    if not relation_endpoints:
        return 0

    dependencies: dict[str, set[str]] = defaultdict(set)
    for chunk in _chunked(sorted(relation_endpoints)):
        placeholders = ",".join("?" for _ in chunk)
        for row in conn.execute(
            "SELECT artifact_id, depends_on_id FROM artifact_dependencies "
            "WHERE artifact_type = 'community_report' "
            "AND depends_on_type = 'relation' "
            f"AND depends_on_id IN ({placeholders})",
            chunk,
        ).fetchall():
            dependencies[str(row["artifact_id"])].add(str(row["depends_on_id"]))

    report_ids: list[str] = []
    for row in conn.execute(
        "SELECT id, entity_ids, updated_at FROM community_reports "
        "WHERE retired_at IS NULL"
    ).fetchall():
        report_id = str(row["id"])
        entities = {str(value) for value in _loads_list(row["entity_ids"])}
        relevant_relations = {
            relation_id
            for relation_id, endpoints in relation_endpoints.items()
            if endpoints.intersection(entities)
        }
        if (
            relevant_relations
            and not relevant_relations.issubset(dependencies.get(report_id, set()))
        ):
            report_ids.append(report_id)
            revisions.append(row["updated_at"])
    if not report_ids:
        return 0

    retired_at = strict_successor_timestamp(*revisions)
    conn.executemany(
        "UPDATE community_reports SET retired_at = ?, updated_at = ? "
        "WHERE id = ? AND retired_at IS NULL",
        [(retired_at, retired_at, report_id) for report_id in report_ids],
    )
    return len(report_ids)


def upsert_graph_relation_support(
    db_path: Path,
    *,
    relation_id: str,
    knowledge_unit_id: str,
    source_span_ids: list[str],
    source_lineage_hash: str,
    assertion_source: str = "source_states",
    confidence: float = 0.0,
    support_status: str = "verified",
    conn: sqlite3.Connection | None = None,
) -> str:
    """Aggregate ONE independent claim-level support onto a relation (§27.2).

    Re-asserting the same proposition ADDS a support; it never overwrites
    (SCHEMA §21.5). The PK ``(relation_id, knowledge_unit_id, support_hash)``
    dedups the SAME unit re-citing the SAME spans — so an idempotent recompile
    leaves the support count unchanged — while ``source_lineage_hash`` is the
    INDEPENDENCE key: a relation reaches the ``active`` floor with **≥1
    DISTINCT** ``verified`` lineage (§27.2; only 0 is ``unsupported``).
    Copied/forked sources share a lineage and therefore count once, which is why
    one lineage means one genuine source rather than a duplicate. Returns the row's ``support_hash``. Pass
    ``conn`` to run inside the caller's atomic publish transaction (§27.8)."""
    if support_status not in SUPPORT_STATUSES:
        raise ValueError(f"invalid support_status: {support_status!r}")
    from ..db_sync import clear_row_tombstone_on_connection

    # Canonicalize the cited spans: dedup THEN sort, so a duplicate span id (from a
    # noisy LLM array or an over-counting caller) cannot make support_hash vary by
    # multiplicity. Two supports citing the same set of spans must hash identically,
    # else the ON-CONFLICT idempotency below silently breaks (a "new" duplicate row).
    spans = sorted(set(source_span_ids or []))
    # Content hash of (proposition, cited spans): dedups re-assertion of the same
    # evidence within a relation. The relation_id already encodes the canonical
    # proposition (upsert_graph_relation dedups on src/tgt/type), so the spans are
    # what distinguish two supports of one relation.
    support_hash = _sha16(["relation_support", relation_id, spans])
    with _maybe_conn(db_path, conn) as conn:
        # Reassertion must outrank a stale revision imported from a faster peer.
        prior = conn.execute(
            "SELECT updated_at FROM graph_relation_supports WHERE relation_id=? "
            "AND knowledge_unit_id=? AND support_hash=?",
            (relation_id, knowledge_unit_id, support_hash),
        ).fetchone()
        now = strict_successor_timestamp(prior[0]) if prior else _now_iso()
        conn.execute(
            """
            INSERT INTO graph_relation_supports
                (relation_id, knowledge_unit_id, source_span_ids, assertion_source,
                 confidence, support_status, support_hash, source_lineage_hash,
                 created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(relation_id, knowledge_unit_id, support_hash)
            DO UPDATE SET
                support_status = excluded.support_status,
                confidence = excluded.confidence,
                source_lineage_hash = excluded.source_lineage_hash,
                source_span_ids = excluded.source_span_ids,
                assertion_source = excluded.assertion_source,
                updated_at = excluded.updated_at
            """,
            (
                relation_id, knowledge_unit_id, json.dumps(spans), assertion_source,
                confidence, support_status, support_hash, source_lineage_hash,
                now, now,
            ),
        )
        clear_row_tombstone_on_connection(
            conn,
            "graph_relation_supports",
            {
                "relation_id": relation_id,
                "knowledge_unit_id": knowledge_unit_id,
                "support_hash": support_hash,
            },
        )
    return support_hash


# --- Plan C (v0.9.0, SCHEMA §21.1-§21.4) entity resolution / reversible merges --


def _entity_context(conn: sqlite3.Connection, entity_id: str) -> dict[str, Any]:
    """Fetch the (entity_type, spans, knowledge units, neighbours) context the
    §27.1 merge guards compare. Neighbours are the entities directly linked to
    ``entity_id`` by any relation (either direction)."""
    row = conn.execute(
        "SELECT entity_type, source_span_ids, knowledge_unit_ids "
        "FROM graph_entities WHERE id = ?",
        (entity_id,),
    ).fetchone()
    if row is None:
        return {"entity_type": None, "spans": set(), "units": set(), "neighbours": set()}
    neighbours: set[str] = set()
    for r in conn.execute(
        "SELECT target_entity_id FROM graph_relations WHERE source_entity_id = ?",
        (entity_id,),
    ):
        neighbours.add(str(r[0]))
    for r in conn.execute(
        "SELECT source_entity_id FROM graph_relations WHERE target_entity_id = ?",
        (entity_id,),
    ):
        neighbours.add(str(r[0]))
    return {
        "entity_type": row["entity_type"],
        "spans": set(_loads_list(row["source_span_ids"])),
        "units": set(_loads_list(row["knowledge_unit_ids"])),
        "neighbours": neighbours,
    }


def evaluate_merge_guards(
    db_path: Path,
    *,
    source_entity_id: str,
    target_entity_id: str,
    avoid_merges: Iterable[tuple[str, str]] = (),
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    """Evaluate the four SYSTEM_BEHAVIOR §27.1 merge guards for a candidate pair
    and return their booleans plus an overall ``verdict``. This is read-only:
    similarity is candidate generation ONLY (Arena decision 3/4), so even an exact
    surface-form match is never auto-accepted here.

    Returned keys:

    - ``type_match`` — both entities share the same ``entity_type``.
    - ``context_overlap`` — they share ≥1 source span, knowledge unit, or graph
      neighbour (the deterministic "above threshold" floor for the gold fixtures).
    - ``no_contradiction`` — no ``contradicts`` relation joins the pair (either
      direction).
    - ``not_avoid_listed`` — the pair is not on the workspace ``avoid_merges`` list.
    - ``verdict`` ∈ {``accept``, ``ambiguous_candidate``, ``rejected``}: a pair on
      ``avoid_merges`` is durable negative knowledge → ``rejected``; ALL four guards
      passing → ``accept``; any other guard failure downgrades the candidate to
      ``ambiguous_candidate`` (it may at most PROPOSE, never auto-fuse).
    """
    if source_entity_id == target_entity_id:
        return {
            "type_match": True,
            "context_overlap": True,
            "no_contradiction": True,
            "not_avoid_listed": True,
            "verdict": "rejected",
        }
    pair = frozenset((source_entity_id, target_entity_id))
    avoid_pairs = {frozenset((s, t)) for s, t in avoid_merges}
    not_avoid_listed = pair not in avoid_pairs
    with _maybe_conn(db_path, conn) as conn:
        src = _entity_context(conn, source_entity_id)
        tgt = _entity_context(conn, target_entity_id)
        type_match = (
            src["entity_type"] is not None
            and src["entity_type"] == tgt["entity_type"]
        )
        context_overlap = bool(
            (src["spans"] & tgt["spans"])
            or (src["units"] & tgt["units"])
            or (src["neighbours"] & tgt["neighbours"])
        )
        no_contradiction = (
            conn.execute(
                "SELECT 1 FROM graph_relations WHERE relation_type = 'contradicts' "
                "AND ((source_entity_id = ? AND target_entity_id = ?) "
                "  OR (source_entity_id = ? AND target_entity_id = ?)) LIMIT 1",
                (source_entity_id, target_entity_id,
                 target_entity_id, source_entity_id),
            ).fetchone()
            is None
        )
    if not not_avoid_listed:
        verdict = "rejected"
    elif type_match and context_overlap and no_contradiction:
        verdict = "accept"
    else:
        verdict = "ambiguous_candidate"
    return {
        "type_match": type_match,
        "context_overlap": context_overlap,
        "no_contradiction": no_contradiction,
        "not_avoid_listed": not_avoid_listed,
        "verdict": verdict,
    }


def propose_entity_merge(
    db_path: Path,
    *,
    source_entity_id: str,
    target_entity_id: str,
    rationale: str,
    evidence: Mapping[str, Any] | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Record a merge proposal (``decision='proposed'``) of ``source_entity_id``
    (origin, merged away) into ``target_entity_id`` (surviving canonical) and
    return the ``DEC-<UUID8>`` decision id. A proposal NEVER rewrites the graph
    (SCHEMA §21.2); only :func:`accept_entity_merge` does."""
    now = _now_iso()
    decision_id = _new_id("DEC")
    payload = json.dumps(dict(evidence or {}), sort_keys=True)
    with _maybe_conn(db_path, conn) as conn:
        conn.execute(
            "INSERT INTO entity_merge_proposals "
            "(id, source_entity_id, target_entity_id, decision, rationale, "
            " evidence_json, created_at, updated_at) "
            "VALUES (?, ?, ?, 'proposed', ?, ?, ?, ?)",
            (decision_id, source_entity_id, target_entity_id, rationale,
             payload, now, now),
        )
    return decision_id


def accept_entity_merge(
    db_path: Path, *, decision_id: str, conn: sqlite3.Connection | None = None
) -> None:
    """Accept a proposed merge (§27.1). Redirects the origin entity onto the
    surviving canonical entity, re-points every relation endpoint that referenced
    the origin, and persists a complete reversible ``entity_resolution_lineage``
    row (SCHEMA §21.3). The origin entity is NEVER deleted — its identity is
    preserved for reversal."""
    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        proposal = conn.execute(
            "SELECT source_entity_id, target_entity_id "
            "FROM entity_merge_proposals WHERE id = ?",
            (decision_id,),
        ).fetchone()
        if proposal is None:
            raise ValueError(f"unknown merge decision: {decision_id}")
        origin = str(proposal["source_entity_id"])
        survivor = str(proposal["target_entity_id"])
        origin_row = conn.execute(
            "SELECT * FROM graph_entities WHERE id = ?", (origin,)
        ).fetchone()
        if origin_row is None:
            raise ValueError(f"merge origin entity not found: {origin}")
        survivor_row = conn.execute(
            "SELECT 1 FROM graph_entities WHERE id = ?", (survivor,)
        ).fetchone()
        if survivor_row is None:
            raise ValueError(f"merge target entity not found: {survivor}")
        # Capture the exact pre-merge origin row + every relation endpoint rewrite
        # so reversal can reconstruct the prior graph byte-for-byte (SCHEMA §21.3).
        relation_rewrites: list[dict[str, str]] = []
        for rel in conn.execute(
            "SELECT id, source_entity_id, target_entity_id FROM graph_relations "
            "WHERE source_entity_id = ? OR target_entity_id = ?",
            (origin, origin),
        ).fetchall():
            if str(rel["source_entity_id"]) == origin:
                relation_rewrites.append(
                    {"relation_id": str(rel["id"]), "field": "source_entity_id",
                     "from": origin, "to": survivor}
                )
            if str(rel["target_entity_id"]) == origin:
                relation_rewrites.append(
                    {"relation_id": str(rel["id"]), "field": "target_entity_id",
                     "from": origin, "to": survivor}
                )
        rewrite_json = json.dumps(
            {"origin_entity": dict(origin_row),
             "relation_rewrites": relation_rewrites},
            sort_keys=True,
        )
        # Apply: re-point relation endpoints onto the survivor (explicit per-column
        # so no column name is interpolated into SQL)...
        for rw in relation_rewrites:
            if rw["field"] == "source_entity_id":
                conn.execute(
                    "UPDATE graph_relations SET source_entity_id = ?, updated_at = ? "
                    "WHERE id = ?",
                    (survivor, now, rw["relation_id"]),
                )
            else:
                conn.execute(
                    "UPDATE graph_relations SET target_entity_id = ?, updated_at = ? "
                    "WHERE id = ?",
                    (survivor, now, rw["relation_id"]),
                )
        # ...redirect the origin entity (never delete it)...
        conn.execute(
            "UPDATE graph_entities SET resolution_state = 'redirected', "
            "redirect_to_entity_id = ?, decision_id = ?, updated_at = ? WHERE id = ?",
            (survivor, decision_id, now, origin),
        )
        # ...persist the reversible lineage...
        conn.execute(
            "INSERT OR REPLACE INTO entity_resolution_lineage "
            "(decision_id, origin_entity_id, canonical_entity_id, rewrite_json) "
            "VALUES (?, ?, ?, ?)",
            (decision_id, origin, survivor, rewrite_json),
        )
        from ..db_sync import clear_row_tombstone_on_connection

        clear_row_tombstone_on_connection(
            conn,
            "entity_resolution_lineage",
            {
                "decision_id": decision_id,
                "origin_entity_id": origin,
            },
        )
        # ...and record the accepted decision.
        conn.execute(
            "UPDATE entity_merge_proposals SET decision = 'accepted', updated_at = ? "
            "WHERE id = ?",
            (now, decision_id),
        )


def reverse_entity_merge(
    db_path: Path, *, decision_id: str, conn: sqlite3.Connection | None = None
) -> None:
    """Reverse a previously accepted merge (§27.1). Replays the §21.3 rewrite
    lineage in reverse — restoring the origin entity to ``canonical`` and every
    relation endpoint to its pre-merge value. The decision row is retained as
    ``reversed`` audit, never hard-deleted; the acceptance test is that reversal
    yields endpoints byte-identical to the pre-merge state."""
    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        lineage_rows = conn.execute(
            "SELECT origin_entity_id, rewrite_json FROM entity_resolution_lineage "
            "WHERE decision_id = ?",
            (decision_id,),
        ).fetchall()
        if not lineage_rows:
            raise ValueError(f"no resolution lineage for decision: {decision_id}")
        for lin in lineage_rows:
            origin = str(lin["origin_entity_id"])
            rewrite = _loads_obj(lin["rewrite_json"])
            for rw in rewrite.get("relation_rewrites", []):
                if rw["field"] == "source_entity_id":
                    conn.execute(
                        "UPDATE graph_relations SET source_entity_id = ?, "
                        "updated_at = ? WHERE id = ?",
                        (rw["from"], now, rw["relation_id"]),
                    )
                else:
                    conn.execute(
                        "UPDATE graph_relations SET target_entity_id = ?, "
                        "updated_at = ? WHERE id = ?",
                        (rw["from"], now, rw["relation_id"]),
                    )
            conn.execute(
                "UPDATE graph_entities SET resolution_state = 'canonical', "
                "redirect_to_entity_id = NULL, decision_id = NULL, updated_at = ? "
                "WHERE id = ?",
                (now, origin),
            )
        conn.execute(
            "UPDATE entity_merge_proposals SET decision = 'reversed', updated_at = ? "
            "WHERE id = ?",
            (now, decision_id),
        )


# --- Plan C (v0.9.0, SCHEMA §21.5/§21.6) relation lifecycle / topology ----------


def detect_bridge_risk_relations(
    db_path: Path, *, conn: sqlite3.Connection | None = None
) -> list[str]:
    """Return the ids of relations that are structural ``bridge_risk`` edges
    (SCHEMA §21.6 / SYSTEM_BEHAVIOR §27.3): a single edge whose removal
    disconnects two otherwise-separate DENSE components.

    Detection is purely TOPOLOGICAL — a cut edge (graph-theory bridge) between two
    components that each have >=2 nodes. It deliberately does NOT threshold on
    ``confidence``: GQ07 (§21.9) proved production confidence is non-discriminative,
    so a raw-confidence filter is a rejected default. Parallel edges between the
    same pair are NOT cut edges (removing one leaves the other), and a low-confidence
    chord inside a dense block is on a cycle and therefore not a cut edge — only a
    genuine cut edge between dense blocks is flagged.

    Self-loops and ``retired`` relations are excluded from the topology.
    """
    with _maybe_conn(db_path, conn) as conn:
        rows = conn.execute(
            "SELECT id, source_entity_id, target_entity_id FROM graph_relations "
            "WHERE source_entity_id != target_entity_id "
            "AND lifecycle_status != 'retired'"
        ).fetchall()

    # Undirected adjacency; each relation row is one undirected edge keyed by its
    # index so parallel relations between a pair are distinct edges (and thus never
    # cut edges of each other).
    adj: dict[str, list[tuple[str, int]]] = defaultdict(list)
    edge_rel: list[str] = []
    for r in rows:
        u, v, rid = (
            str(r["source_entity_id"]),
            str(r["target_entity_id"]),
            str(r["id"]),
        )
        ei = len(edge_rel)
        edge_rel.append(rid)
        adj[u].append((v, ei))
        adj[v].append((u, ei))

    # Component sizes (a bridge's two sides must each be dense: >=2 nodes).
    comp_size: dict[str, int] = {}
    seen: set[str] = set()
    for start in adj:
        if start in seen:
            continue
        queue: deque[str] = deque([start])
        seen.add(start)
        members: list[str] = []
        while queue:
            x = queue.popleft()
            members.append(x)
            for y, _ in adj[x]:
                if y not in seen:
                    seen.add(y)
                    queue.append(y)
        for x in members:
            comp_size[x] = len(members)

    # Iterative Tarjan bridge finding with subtree sizes for the density check.
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    subsize: dict[str, int] = {}
    visited: set[str] = set()
    timer = 0
    bridges: set[str] = set()
    for root in adj:
        if root in visited:
            continue
        disc[root] = low[root] = timer
        timer += 1
        subsize[root] = 1
        visited.add(root)
        # frame = [node, parent_edge_index, next_neighbour_index]
        stack: list[list] = [[root, -1, 0]]
        while stack:
            frame = stack[-1]
            u, parent_ei, idx = frame
            neighbours = adj[u]
            if idx < len(neighbours):
                frame[2] = idx + 1
                w, ei = neighbours[idx]
                if ei == parent_ei:
                    continue  # do not walk back over the SAME physical edge
                if w not in visited:
                    disc[w] = low[w] = timer
                    timer += 1
                    subsize[w] = 1
                    visited.add(w)
                    stack.append([w, ei, 0])
                else:
                    low[u] = min(low[u], disc[w])
            else:
                stack.pop()
                if stack:
                    parent = stack[-1][0]
                    low[parent] = min(low[parent], low[u])
                    subsize[parent] += subsize[u]
                    if low[u] > disc[parent]:
                        v_side = subsize[u]
                        u_side = comp_size[u] - v_side
                        if v_side >= 2 and u_side >= 2:
                            bridges.add(edge_rel[parent_ei])
    return sorted(bridges)


def compile_relation_lifecycle(
    db_path: Path,
    *,
    relation_id: str,
    bridge_risk_ids: set[str] | None = None,
    conn: sqlite3.Connection | None = None,
    now: str | None = None,
    _eligible: dict[str, list[sqlite3.Row]] | None = None,
) -> str:
    """Compile and persist a single relation's ``lifecycle_status`` and
    ``quarantine_reason`` (SCHEMA §21.5/§21.6, SYSTEM_BEHAVIOR §27.3) and return the
    resulting ``lifecycle_status``.

    Decision order (structural admissibility before support quality):

    1. ``self_loop`` — source == target.
    2. ``endpoint_unresolved`` — an endpoint resolves to a non-canonical
       (``redirected``) entity; endpoints normalize through ACCEPTED resolution
       only (§27.1) before entering topology.
    3. ``contradiction`` — a ``contradicts`` relation joins the same endpoints.
    4. ``bridge_risk`` — the relation is a structural cut edge between two dense
       components (see :func:`detect_bridge_risk_relations`).
    5. Edge-class proof: an authored relation is active only under its current
       authoritative source generation; extracted support corroboration counts
       DISTINCT ``verified`` source lineages (§21.5): ``0`` -> ``unsupported``;
       ``>=1`` -> ``active``. There is no ``duplicate_proposition`` outcome —
       re-assertion aggregates support — and since v0.43.0 no
       ``copied_source_only`` outcome either: the lineage hash already collapses
       copied sources, so a single lineage means one genuine source, which is a
       normal Zettelkasten fact rather than something to exclude.

    Pass a precomputed ``bridge_risk_ids`` set (from one
    :func:`detect_bridge_risk_relations` pass) when compiling a whole generation so
    the topology is not recomputed per relation; standalone callers may omit it and
    it is computed lazily only if the earlier checks did not already decide.
    """
    with _maybe_conn(db_path, conn) as conn:
        rel = conn.execute(
            "SELECT source_entity_id, target_entity_id, relation_type, edge_class, "
            "generation_id, lifecycle_status, quarantine_reason, reeval_trigger, "
            "updated_at FROM graph_relations WHERE id = ?",
            (relation_id,),
        ).fetchone()
        if rel is None:
            raise ValueError(f"unknown relation: {relation_id}")
        src = str(rel["source_entity_id"])
        tgt = str(rel["target_entity_id"])
        rtype = str(rel["relation_type"])

        status, reason = _classify_relation_lifecycle(
            conn,
            relation_id,
            src,
            tgt,
            rtype,
            str(rel["edge_class"]),
            str(rel["generation_id"] or ""),
            bridge_risk_ids,
            db_path,
            _eligible,
        )

        desired_reason = "" if status == "active" else reason
        desired_trigger = (
            "" if status == "active" else _QUARANTINE_REEVAL_TRIGGERS[reason]
        )
        if (
            str(rel["lifecycle_status"]) == status
            and str(rel["quarantine_reason"]) == desired_reason
            and str(rel["reeval_trigger"]) == desired_trigger
        ):
            return status
        revision = strict_successor_timestamp(now, rel["updated_at"])
        if status == "active":
            conn.execute(
                "UPDATE graph_relations SET lifecycle_status = 'active', "
                "quarantine_reason = '', reeval_trigger = '', updated_at = ? "
                "WHERE id = ?",
                (revision, relation_id),
            )
        else:  # quarantined
            conn.execute(
                "UPDATE graph_relations SET lifecycle_status = 'quarantined', "
                "quarantine_reason = ?, reeval_trigger = ?, updated_at = ? "
                "WHERE id = ?",
                (
                    reason,
                    _QUARANTINE_REEVAL_TRIGGERS[reason],
                    revision,
                    relation_id,
                ),
            )
        return status


def _classify_relation_lifecycle(
    conn: sqlite3.Connection,
    relation_id: str,
    src: str,
    tgt: str,
    rtype: str,
    edge_class: str,
    generation_id: str,
    bridge_risk_ids: set[str] | None,
    db_path: Path,
    eligible: dict[str, list[sqlite3.Row]] | None,
) -> tuple[str, str]:
    """Return ``(lifecycle_status, quarantine_reason)`` for a relation without
    writing. ``reason`` is ``''`` when the status is ``active``."""
    if src == tgt:
        return "quarantined", "self_loop"

    # Endpoint normalization: an endpoint that is not a canonical entity (it was
    # redirected by an accepted merge but this relation was not re-pointed) cannot
    # enter authoritative topology (§27.3 endpoint normalization).
    for endpoint in (src, tgt):
        state = conn.execute(
            "SELECT resolution_state FROM graph_entities WHERE id = ?",
            (endpoint,),
        ).fetchone()
        if state is None or str(state[0]) != "canonical":
            return "quarantined", "endpoint_unresolved"

    # Authored relations are structural topology, not extracted propositions.
    # Exact presence in the current published source generation is their proof
    # rule; they never acquire synthetic graph_relation_supports (§27.3.1).
    if edge_class == "authored":
        current = conn.execute(
            "SELECT s.relpath, s.file_type, e.canonical_name, e.entity_type, "
            "g.audit_json "
            "FROM compiler_generations g "
            "JOIN sources s ON s.id = g.source_id "
            "JOIN graph_entities e ON e.id = ? "
            "WHERE g.id = ? AND g.status = 'authoritative' LIMIT 1",
            (src, generation_id),
        ).fetchone()
        if (
            current is not None
            and str(current["file_type"]).casefold() in {"md", "markdown"}
            and str(current["entity_type"]) == "vault_note"
            and _portable_graph_source_key(current["canonical_name"])
            == _portable_graph_source_key(current["relpath"])
            and relation_id
            in (generation_authored_relation_ids(current["audit_json"]) or ())
        ):
            return "active", ""
        return "quarantined", "unsupported"

    # Contradiction: a `contradicts` relation joins the same endpoints (either
    # direction), excluding the relation being compiled. This quarantines a NON-
    # contradiction relation (e.g. `extends`) when the graph ALSO asserts the
    # endpoints contradict — an inconsistent pair. A `contradicts` relation is itself
    # exempt: it must not be quarantined by the very rule it embodies, otherwise two
    # mutual `contradicts` edges (A→B and B→A) would quarantine each other (§27.3).
    if rtype != "contradicts":
        contradicted = conn.execute(
            "SELECT 1 FROM graph_relations WHERE relation_type = 'contradicts' "
            "AND id != ? "
            "AND ((source_entity_id = ? AND target_entity_id = ?) "
            "  OR (source_entity_id = ? AND target_entity_id = ?)) LIMIT 1",
            (relation_id, src, tgt, tgt, src),
        ).fetchone()
        if contradicted is not None:
            return "quarantined", "contradiction"

    # Bridge risk (topology): cut edge between two dense components. A structural
    # bridge cannot silently enter communities even if otherwise supported, so this
    # is checked before support promotion.
    if bridge_risk_ids is None:
        bridge_risk_ids = set(detect_bridge_risk_relations(db_path, conn=conn))
    if relation_id in bridge_risk_ids:
        return "quarantined", "bridge_risk"

    # Support corroboration by DISTINCT verified source lineage (§21.5).
    if eligible is None:
        eligible, _ = _graph_supports(conn, [relation_id])
    distinct_lineages = len({s["source_lineage_hash"] for s in eligible.get(relation_id, [])})
    if distinct_lineages < _RELATION_CORROBORATION_THRESHOLD:
        return "quarantined", "unsupported"
    return "active", ""


def _decode_entity_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    data["knowledge_unit_ids"] = _loads_list(data.get("knowledge_unit_ids"))
    return data


def _decode_relation_row(row: dict) -> dict:
    data = dict(row)
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    return data


def get_graph_entity(
    db_path: Path, entity_id: str, *, conn: sqlite3.Connection | None = None,
) -> dict | None:
    with _maybe_conn(db_path, conn) as conn:
        row = conn.execute(
            "SELECT * FROM graph_entities WHERE id = ?", (entity_id,)
        ).fetchone()
        return _decode_entity_row(row) if row else None


def find_graph_entities(
    db_path: Path, name_like: str, limit: int = 12, *, conn: sqlite3.Connection | None = None,
) -> list[dict]:
    # A matched name determines order, but only its surviving canonical
    # entity can provide evidence. UNION visits each (name, id) once, so
    # broken cycles terminate. Collapse aliases before taking the limit.
    with _maybe_conn(db_path, conn) as conn:
        rows = conn.execute(
            """WITH RECURSIVE matches(name, id) AS (
                   SELECT canonical_name, id FROM graph_entities WHERE canonical_name LIKE ?
                   UNION
                   SELECT m.name, e.redirect_to_entity_id
                   FROM matches m JOIN graph_entities e ON e.id = m.id
                   WHERE e.resolution_state = 'redirected'
               )
               SELECT e.* FROM matches m JOIN graph_entities e ON e.id = m.id
               WHERE e.resolution_state = 'canonical'
               GROUP BY e.id ORDER BY MIN(m.name), e.entity_type, e.id LIMIT ?""",
            (f"%{name_like}%", limit),
        ).fetchall()
        return [_decode_entity_row(row) for row in rows]


def relation_neighborhood(
    db_path: Path,
    entity_ids: list[str],
    *,
    lifecycle_status: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> list[dict]:
    """Return relations touching the given entities.

    ``lifecycle_status=None`` is the explicit inspection view. Authoritative
    consumers pass ``"active"`` so provisional/quarantined/retired rows cannot
    shape serving traversal.
    """
    if not entity_ids:
        return []
    with _maybe_conn(db_path, conn) as conn:
        placeholders = ",".join("?" for _ in entity_ids)
        lifecycle_clause = (
            "" if lifecycle_status is None else "AND lifecycle_status = ?"
        )
        params: tuple[Any, ...] = (
            tuple(entity_ids) + tuple(entity_ids)
            + (() if lifecycle_status is None else (lifecycle_status,))
        )
        rows = conn.execute(
            f"""
            SELECT * FROM graph_relations
            WHERE (
                source_entity_id IN ({placeholders})
                OR target_entity_id IN ({placeholders})
            )
            {lifecycle_clause}
            ORDER BY id
            """,
            params,
        ).fetchall()
        records = [dict(row) for row in rows]
        if lifecycle_status == "active":
            records = _supported_relations(conn, records)
        return [_decode_relation_row(row) for row in records]


# --- community construction (hierarchy fallback) ---------------------


def connected_components(
    db_path: Path,
    *,
    only_active: bool = True,
    conn: sqlite3.Connection | None = None,
) -> list[set[str]]:
    """Return the connected components of the canonical entity graph as a list of
    entity-id sets — the EXPLICIT degraded hierarchy fallback (SYSTEM_BEHAVIOR §27.4,
    Arena decision 10).

    Nodes are the ``canonical`` (§27.1) entities; edges are non-self-loop relations
    between two canonical endpoints. ``only_active=True`` (the default) restricts the
    edge set to ``active`` (§27.3) relations, so a ``quarantined`` noisy bridge or an
    ``unsupported`` edge cannot silently fuse two clusters into one giant component.
    ``only_active=False`` admits every non-``retired`` relation (provisional +
    quarantined) for diagnostics. A ``retired`` reconciliation tombstone (§27.8) is
    NEVER a topology input in either mode, so its endpoints fall apart.

    An entity with no qualifying edge is its own singleton component. The result is
    deterministic — components are sorted by ``(size, sorted members)`` and the
    union always roots at the smaller id — so a fixed graph yields an identical
    partition on repeat runs.
    """
    edge_filter = (
        "lifecycle_status = 'active'" if only_active else "lifecycle_status != 'retired'"
    )
    with _maybe_conn(db_path, conn) as conn:
        node_rows = conn.execute(
            "SELECT id FROM graph_entities WHERE resolution_state = 'canonical' "
            "ORDER BY id"
        ).fetchall()
        edge_rows = conn.execute(
            "SELECT source_entity_id, target_entity_id FROM graph_relations "
            f"WHERE source_entity_id != target_entity_id AND {edge_filter} "
            "ORDER BY id"
        ).fetchall()

    nodes = [str(r["id"]) for r in node_rows]
    canonical = set(nodes)
    parent: dict[str, str] = {n: n for n in nodes}

    def find(x: str) -> str:
        root = x
        while parent[root] != root:
            root = parent[root]
        while parent[x] != root:  # path compression
            parent[x], x = root, parent[x]
        return root

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        # Root at the smaller id for a deterministic forest shape.
        parent[max(ra, rb)] = min(ra, rb)

    for r in edge_rows:
        u, v = str(r["source_entity_id"]), str(r["target_entity_id"])
        # Both endpoints must be canonical nodes; a relation onto a redirected or
        # missing entity is not authoritative topology (§27.1/§27.4).
        if u in canonical and v in canonical:
            union(u, v)

    groups: dict[str, set[str]] = defaultdict(set)
    for n in nodes:
        groups[find(n)].add(n)
    return sorted(groups.values(), key=lambda c: (len(c), sorted(c)))


# --- community_reports -----------------------------------------------


def _report_owner(
    conn: sqlite3.Connection, community_key: str, dependency_hash: str | None,
) -> sqlite3.Row | None:
    # A replica can have a different REP id for the same community. Inspect
    # and update the same owner, including when every replica was retired.
    # A missing requested hash leaves all rows tied on the second key.
    return conn.execute(
        "SELECT * FROM community_reports WHERE community_key = ? "
        "ORDER BY retired_at IS NOT NULL, dependency_hash = ? DESC, id LIMIT 1",
        (community_key, dependency_hash),
    ).fetchone()


def upsert_community_report(
    db_path: Path,
    *,
    community_key: str,
    title: str | None = None,
    summary: str | None = None,
    full_content: str | None = None,
    dependency_hash: str | None = None,
    level: int | None = None,
    findings: list | None = None,
    entity_ids: list[str] | None = None,
    relation_ids: list[str] | None = None,
    source_span_ids: list[str] | None = None,
    rank: float | None = None,
    prompt_run_id: str | None = None,
    member_hash: str | None = None,
    support_hash: str | None = None,
    config_hash: str | None = None,
    parent_community_key: str | None = None,
    clear_retired: bool = True,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Merge-upsert the report for a community key (SCHEMA §21.7).

    Identity is the ``community_key``: an existing row keeps its ``REP-`` id and
    ``created_at``. Every column defaults to ``None`` meaning *preserve the existing
    value* (or the table default on first insert), so the deterministic rebuild
    skeleton (structural columns + ``member_hash``/``support_hash``/``config_hash``)
    and the LLM prose pass (``title``/``summary``/``findings``) can write the SAME
    row without clobbering each other. ``clear_retired`` un-retires a re-emitted
    community (a present community key is never simultaneously retired). Pass
    ``conn`` to run inside a caller's atomic publish transaction (§27.8)."""
    now = _now_iso()

    def _pick(provided: Any, column: str, default: Any) -> Any:
        if provided is not None:
            return provided
        if existing is not None and existing[column] is not None:
            return existing[column]
        return default

    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, prompt_run_id)
        existing = _report_owner(conn, community_key, dependency_hash)
        # A peer may have retired this row ahead of our wall clock. A
        # revival has to outrank that revision even when prose is reused.
        if existing:
            now = strict_successor_timestamp(existing["updated_at"], existing["retired_at"])
        report_id = str(existing["id"]) if existing else _new_id("REP")
        created_at = str(existing["created_at"]) if existing else now
        retired_at = None if clear_retired else (
            existing["retired_at"] if existing is not None else None
        )
        conn.execute(
            """
            INSERT OR REPLACE INTO community_reports
                (id, community_key, level, title, summary, full_content,
                 finding_json, entity_ids, relation_ids, source_span_ids, rank,
                 prompt_run_id, dependency_hash, created_at, updated_at,
                 parent_community_key, config_hash, member_hash, support_hash,
                 retired_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report_id,
                community_key,
                _pick(level, "level", 0),
                _pick(title, "title", ""),
                _pick(summary, "summary", ""),
                _pick(full_content, "full_content", ""),
                json.dumps(findings) if findings is not None
                else _pick(None, "finding_json", "[]"),
                json.dumps(entity_ids) if entity_ids is not None
                else _pick(None, "entity_ids", "[]"),
                json.dumps(relation_ids) if relation_ids is not None
                else _pick(None, "relation_ids", "[]"),
                json.dumps(source_span_ids) if source_span_ids is not None
                else _pick(None, "source_span_ids", "[]"),
                _pick(rank, "rank", 0.0),
                _pick(prompt_run_id, "prompt_run_id", None),
                _pick(dependency_hash, "dependency_hash", ""),
                created_at,
                now,
                _pick(parent_community_key, "parent_community_key", None),
                _pick(config_hash, "config_hash", ""),
                _pick(member_hash, "member_hash", ""),
                _pick(support_hash, "support_hash", ""),
                retired_at,
            ),
        )
        return report_id


def _decode_report_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    # Inspection must still show the other fields of a damaged peer row.
    # Treat excessive nesting like the other malformed arrays in this view.
    data["findings"] = data.pop("finding_json", "[]")
    for key in ("findings", "entity_ids", "relation_ids", "source_span_ids"):
        try:
            data[key] = _loads_list(data.get(key))
        except RecursionError:
            data[key] = []
    return data


def _supported_reports(
    conn: sqlite3.Connection, rows: Iterable[sqlite3.Row],
    supports: dict[str, list[sqlite3.Row]] | None = None,
) -> list[dict]:
    # Strictly decode peer IDs on serving reads. The diagnostic decoder
    # intentionally coerces malformed arrays to [], which would make a
    # damaged linked report indistinguishable from a standalone report.
    reports = []
    for row in rows:
        report = dict(row)
        if report["retired_at"] is not None:
            continue
        try:
            for key in ("entity_ids", "relation_ids", "source_span_ids"):
                ids = json.loads(report[key])
                # JSON permits escaped lone surrogates. Require SQLite-safe
                # UTF-8 before a single bad ID can abort the shared lookup.
                if not isinstance(ids, list) or not all(
                    isinstance(v, str) and v.strip().encode("utf-8") for v in ids
                ):
                    break
                report[key] = ids
            else:
                report["findings"] = _loads_list(report.pop("finding_json"))
                reports.append(report)
        except (TypeError, ValueError, RecursionError):
            continue

    # Validate linked legacy reports even when they predate the support
    # stamp. Materialization already has the eligible assertions in hand.
    if supports is None:
        relation_ids = sorted({rid for r in reports for rid in r["relation_ids"]})
        supports, _ = _graph_supports(conn, relation_ids, serving=True)
    return [
        r for r in reports
        if not (r["support_hash"] or r["relation_ids"])
        or _report_supported(r["relation_ids"], r["source_span_ids"], supports)
    ]


def list_community_reports(
    db_path: Path, *, level: int | None = None, include_retired: bool = False,
    conn: sqlite3.Connection | None = None,
) -> list[dict]:
    """List community reports. By default RETIRED communities are excluded — a
    retired/stale report never serves and never feeds synthesis (§27.5). Pass
    ``include_retired=True`` for the audit/diagnostic view."""
    retired_clause = "" if include_retired else "retired_at IS NULL"
    with _maybe_conn(db_path, conn) as conn:
        clauses = [c for c in (retired_clause,) if c]
        params: tuple = ()
        if level is not None:
            clauses.append("level = ?")
            params = (level,)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM community_reports {where} ORDER BY rank DESC, level",
            params,
        ).fetchall()
        if include_retired:
            return [_decode_report_row(row) for row in rows]
        return _supported_reports(conn, rows)


def get_community_report(
    db_path: Path, report_id: str, *, conn: sqlite3.Connection | None = None
) -> dict | None:
    with _maybe_conn(db_path, conn) as conn:
        row = conn.execute(
            "SELECT * FROM community_reports WHERE id = ?", (report_id,)
        ).fetchone()
        return _decode_report_row(row) if row else None


# --- Plan C (v0.9.0) graph-generation compiler: claim-grounded reports ----------
# §27.5/§27.8. The deterministic core that compiles the authoritative graph into
# content/config-derived community reports and reconciles a one-source change to
# its measured downstream closure. LLM report PROSE is layered on top (the pipeline
# fills title/summary/findings by community_key); the GROUNDING, IDENTITY, and
# CLOSURE computed here are deterministic and need no model.

# Until the P5 hierarchy benchmark freezes a richer config, the shipped partition is
# the degraded filtered-connected-components fallback (§27.4); its config identity is
# content-derived from this constant so a fixed (graph, config) is reproducible.
_GRAPH_FALLBACK_CONFIG = {
    "algorithm": "connected_components",
    "only_active": True,
    "corroboration_threshold": _RELATION_CORROBORATION_THRESHOLD,
    "authored_topology": True,
    "seed": 0,
    "version": 2,
}


def _sha16(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:16]


def graph_config_hash() -> str:
    """Content-derived identity of the active hierarchy/partition config (§21.7)."""
    return _sha16(_GRAPH_FALLBACK_CONFIG)


def _graph_supports(
    conn: sqlite3.Connection, relation_ids: list[str] | None = None, *, serving: bool = False,
) -> tuple[dict[str, list[sqlite3.Row]], list[sqlite3.Row]]:
    """Partition stored assertions into eligible, contradicted and pending.

    Partial table sync can deliver a verified assertion before its evidence.
    Pending rows go into neither result. Only proven contradictions may
    advance a stale revision, which would otherwise propagate to the sender.
    """
    # Rebuild and audit inspect the full graph once. Reads check only the
    # selected relations and their units, in bounded batches without JSON1.
    # Require the published relation and both endpoints on reads only.
    # Rebuild must be able to reactivate a formerly quarantined relation.
    published = (
        "JOIN graph_relations e ON e.id=r.relation_id "
        "AND e.lifecycle_status='active' AND e.edge_class='extracted' "
        "JOIN graph_entities a ON a.id=e.source_entity_id AND a.resolution_state='canonical' "
        "JOIN graph_entities b ON b.id=e.target_entity_id AND b.resolution_state='canonical' "
    ) if serving else ""
    rows: list[sqlite3.Row] = []
    batches = [()] if relation_ids is None else _chunked(relation_ids)
    for ids in batches:
        where = "AND r.relation_id IN (" + ",".join("?" for _ in ids) + ")" if ids else ""
        rows.extend(conn.execute(
            "SELECT r.*, k.source_span_ids AS unit_spans, k.retired_at, "
            "k.support_status AS unit_status, k.source_id, g.source_id AS generation_source, "
            "g.status, s.content_hash FROM graph_relation_supports r "
            "LEFT JOIN knowledge_units k ON k.id=r.knowledge_unit_id "
            "LEFT JOIN compiler_generations g ON g.id=k.generation_id "
            f"LEFT JOIN sources s ON s.id=k.source_id {published} "
            f"WHERE r.support_status='verified' {where} "
            "ORDER BY r.relation_id, r.source_lineage_hash, r.support_hash, r.knowledge_unit_id",
            ids,
        ))

    # One verified role with fresh evidence proves the pair. A role whose
    # evidence is absent can arrive later. A known hash mismatch cannot.
    fresh: set[tuple[str, str]] = set()
    disproved: set[tuple[str, str]] = set()
    owners = {r["knowledge_unit_id"]: r["source_id"] for r in rows}
    for chunk in _chunked(sorted(owners)):
        marks = ",".join("?" for _ in chunk)
        for uid, sid, status, expected, actual, source in conn.execute(
            "SELECT c.knowledge_unit_id, c.source_span_id, c.support_status, c.evidence_hash, "
            "p.content_hash, p.source_id FROM claim_supports c "
            "LEFT JOIN source_spans p ON p.id=c.source_span_id "
            f"WHERE c.knowledge_unit_id IN ({marks})",
            chunk,
        ):
            wrong_owner = owners[uid] is not None and source != owners[uid]
            if status in ("failed", "stale") or (actual is not None and (actual != expected or wrong_owner)):
                disproved.add((uid, sid))
            elif status == "verified" and actual is not None:
                fresh.add((uid, sid))
    disproved -= fresh
    deleted = {r[0] for r in conn.execute(
        "SELECT record_id FROM deleted_records WHERE table_name='source_spans'"
    )} if rows else set()

    eligible: dict[str, list[sqlite3.Row]] = {}
    invalid = []
    for row in rows:
        spans = _loads_list(row["source_span_ids"])
        unit_spans = _loads_list(row["unit_spans"])
        uid = row["knowledge_unit_id"]
        if (
            row["retired_at"] is not None or row["status"] == "discarded"
            or row["unit_status"] in ("failed", "stale")
            or (row["status"] is not None and row["source_id"] != row["generation_source"])
            or (row["content_hash"] is not None and row["source_lineage_hash"] != row["content_hash"])
            or not spans or any(not isinstance(sid, str) or not sid for sid in spans)
            or (row["unit_spans"] is not None and any(sid not in unit_spans for sid in spans))
            or any(sid in deleted or (uid, sid) in disproved for sid in spans)
        ):
            invalid.append(row)
        elif (
            row["status"] == "authoritative" and row["unit_status"] == "verified"
            and row["content_hash"] is not None and all((uid, sid) in fresh for sid in spans)
        ):
            eligible.setdefault(row["relation_id"], []).append(row)
    return eligible, invalid


def _invalid_graph_supports(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Inspect proven contradictions separately from incomplete peer data."""
    return _graph_supports(conn)[1]


def _report_supported(
    relation_ids: list[str], span_ids: list[str], supports: dict[str, list[sqlite3.Row]],
) -> bool:
    # Each cited relation needs a live assertion. The report may cite the
    # union of their evidence, but never a passage from a missing sibling.
    if not relation_ids or not all(supports.get(rid) for rid in relation_ids):
        return False
    available = {
        sid for rid in relation_ids for row in supports[rid]
        for sid in _loads_list(row["source_span_ids"])
    }
    return set(span_ids).issubset(available)


def _supported_relations(
    conn: sqlite3.Connection, rows: list[dict],
    supports: dict[str, list[sqlite3.Row]] | None = None,
) -> list[dict]:
    """Keep a supported proposition without borrowing evidence for stale prose."""
    # Reassertion replaces the relation's cached description and citations.
    # Only the proposition is common to its independent supporting claims.
    # The original row remains available for inspection and future revival.
    if supports is None:
        ids = [r["id"] for r in rows if r["edge_class"] == "extracted"]
        supports, _ = _graph_supports(conn, ids, serving=True)
    projected = []
    for row in rows:
        evidence = supports.get(row["id"])
        if row["edge_class"] == "extracted":
            if not evidence:
                continue
            verified = {sid for s in evidence for sid in _loads_list(s["source_span_ids"])}
            cited = _loads_list(row["source_span_ids"])
            if not cited or any(sid not in verified for sid in cited):
                row = {
                    **row, "description": "", "prompt_run_id": None,
                    "source_span_ids": json.dumps(sorted(verified)),
                    "assertion_source": evidence[0]["assertion_source"],
                    "confidence": evidence[0]["confidence"],
                }
        projected.append(row)
    return projected


def rebuild_graph_generation(
    db_path: Path,
    *,
    config_hash: str | None = None,
    conn: sqlite3.Connection | None = None,
    now: str | None = None,
) -> dict:
    """Deterministically (re)compile the authoritative graph into claim-grounded
    community reports (SYSTEM_BEHAVIOR §27.5/§27.8), inside one atomic transaction:

    1. Compile every non-retired relation's lifecycle (§27.3) with one shared
       bridge-risk topology pass, so the ``active`` set reflects current support.
    2. Build communities from ``connected_components(only_active=True)`` (§27.4),
       keeping only multi-node components (a lone node yields no community).
    3. Derive content/config identity per community (§21.7): ``member_hash`` over
       sorted canonical members and ``support_hash`` over eligible verified
       extracted supports plus active authored relation ids. Then derive
       ``community_key = f(level, member_hash, support_hash, config_hash)`` and
       ``dependency_hash`` over the active-canonical-support closure.
    4. Merge-upsert one ``community_reports`` row per ``community_key`` — the
       structural skeleton citing the EXACT active extracted factual relations
       and eligible-support span closure. Active authored relations may shape
       membership but are dependencies, never report evidence. There is NO
       whole-community-span fallback: a community with no eligible extracted
       support emits no report (§27.5).
    5. Retire (set ``retired_at``) every prior non-retired report whose
       ``community_key`` is absent from the rebuilt set, before synthesis consumes
       it (§27.5).
    6. Record precise ``artifact_dependencies`` for each report over every active
       topology relation that shaped membership and every factual support span.

    Idempotent: an unchanged rebuild yields identical keys, so the same ``REP-`` ids
    are reused and nothing is retired — no count amplification (§27.8). Returns
    ``{communities, reports, retired, community_keys}``.
    """
    cfg_hash = config_hash if config_hash is not None else graph_config_hash()
    with _maybe_conn(db_path, conn) as conn:
        # Protect the proof snapshot through lifecycle and report publication.
        # Invalidate only the contradictory assertion, never its siblings.
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        supports_by_rel, invalid = _graph_supports(conn)
        if invalid:
            revision = strict_successor_timestamp(now, *(s["updated_at"] for s in invalid))
            conn.executemany(
                "UPDATE graph_relation_supports SET support_status='stale', updated_at=? "
                "WHERE relation_id=? AND knowledge_unit_id=? AND support_hash=?",
                [(revision, s["relation_id"], s["knowledge_unit_id"], s["support_hash"])
                 for s in invalid],
            )
        # (1) compile lifecycle for all non-retired relations with one bridge pass.
        bridge_ids = set(detect_bridge_risk_relations(db_path, conn=conn))
        for r in conn.execute(
            "SELECT id FROM graph_relations WHERE lifecycle_status != 'retired' "
            "ORDER BY id"
        ).fetchall():
            compile_relation_lifecycle(
                db_path, relation_id=str(r["id"]),
                bridge_risk_ids=bridge_ids, conn=conn, now=now, _eligible=supports_by_rel,
            )

        # (2) active communities (multi-node only — a singleton is no community).
        components = [
            c for c in connected_components(db_path, only_active=True, conn=conn)
            if len(c) >= 2
        ]
        # Bucket the graph with a FIXED number of bulk queries instead of one
        # per-community `IN (?, …)` query: arbitrary-length member / relation / span
        # lists would otherwise blow past SQLITE_MAX_VARIABLE_NUMBER for a large
        # community or source and crash the compiler. One pass each over active
        # relations, verified supports, and canonical entities; the rest is grouped in
        # Python. Map every canonical member to its community index first.
        comp_of: dict[str, int] = {}
        for idx, members_set in enumerate(components):
            for m in members_set:
                comp_of[str(m)] = idx

        comp_rels: dict[int, list[dict]] = defaultdict(list)
        for r in conn.execute(
            "SELECT id, source_entity_id, target_entity_id, relation_type, "
            "description, edge_class, source_span_ids "
            "FROM graph_relations WHERE lifecycle_status = 'active' "
            "AND source_entity_id != target_entity_id ORDER BY id"
        ).fetchall():
            si = comp_of.get(str(r["source_entity_id"]))
            ti = comp_of.get(str(r["target_entity_id"]))
            if si is not None and si == ti:  # active edges always join one community
                comp_rels[si].append(dict(r))

        entity_content: dict[str, sqlite3.Row] = {}
        for e in conn.execute(
            "SELECT id, canonical_name, entity_type, description FROM graph_entities "
            "WHERE resolution_state = 'canonical'"
        ).fetchall():
            entity_content[str(e["id"])] = e

        current_keys: dict[str, str] = {}
        for idx, members_set in enumerate(components):
            members = sorted(members_set)
            rel_rows = _supported_relations(conn, comp_rels.get(idx, []), supports_by_rel)
            topology_rel_ids = [str(r["id"]) for r in rel_rows]
            factual_rel_rows = [
                relation
                for relation in rel_rows
                if str(relation["edge_class"]) == "extracted"
                and supports_by_rel.get(str(relation["id"]))
            ]
            factual_rel_ids = [str(r["id"]) for r in factual_rel_rows]
            if not factual_rel_ids:
                # Authored topology can form a component but never fabricates a
                # factual community report (§27.3.1/§27.5).
                continue

            # (3) eligible verified support closure for active EXTRACTED relations —
            # flattened from the single bulk fetch in (rel_id asc, lineage asc, hash
            # asc) order, byte-identical to the prior per-community
            # ORDER BY relation_id, source_lineage_hash, support_hash.
            support_rows = [
                s for rid in factual_rel_ids for s in supports_by_rel.get(rid, [])
            ]
            support_keys = [
                [str(s["relation_id"]), str(s["source_lineage_hash"]),
                 str(s["support_hash"])]
                for s in support_rows
            ]
            span_ids = sorted({
                sid for s in support_rows
                for sid in _loads_list(s["source_span_ids"])
            })

            member_hash = _sha16(members)
            authored_topology_ids = [
                str(relation["id"])
                for relation in rel_rows
                if str(relation["edge_class"]) == "authored"
            ]
            support_hash = _sha16({
                "extracted_supports": support_keys,
                "authored_topology": authored_topology_ids,
            })
            level = 0
            community_key = "comm-" + hashlib.sha256(
                f"{level}|{member_hash}|{support_hash}|{cfg_hash}".encode("utf-8")
            ).hexdigest()[:12]
            # dependency_hash is over the active-canonical-support closure CONTENT
            # (entities/relations/spans, §27.5 fresh dependencies) — distinct from the
            # community_key IDENTITY (membership + support set + config, §21.7). So an
            # input entity's content edit re-stales the report without changing its
            # identity, while a membership/support change restructures the community.
            entity_payload = []
            for mid in members:
                e = entity_content.get(mid)
                if e is None:
                    entity_payload.append([mid, "", "", ""])
                else:
                    entity_payload.append([
                        mid, str(e["canonical_name"] or ""),
                        str(e["entity_type"] or ""), str(e["description"] or ""),
                    ])
            dependency_hash = _sha16({
                "entities": entity_payload,
                "relations": [
                    [str(r["id"]), str(r["relation_type"]),
                     str(r["description"] or "")]
                    for r in rel_rows
                ],
                "support": support_keys,
                "spans": span_ids,
                "config": cfg_hash,
            })

            # Skip the write for an UNCHANGED community: a non-retired row already
            # carrying this content-derived community_key AND the identical
            # dependency_hash has an unchanged identity and content closure, so
            # re-emitting it would only churn updated_at and rewrite its dependency
            # rows (write amplification + spurious downstream sync). The rebuild is a
            # true no-op for it (§27.8 — unchanged rebuild has no amplification).
            # Peers can contribute different REP ids under the same key.
            # Prefer a current live copy, then the same stable owner as the
            # upsert. Check all siblings in the retirement sweep below.
            current_keys[community_key] = dependency_hash
            existing = _report_owner(conn, community_key, dependency_hash)
            if (
                existing is not None
                and existing["retired_at"] is None
                and str(existing["dependency_hash"]) == dependency_hash
            ):
                continue

            report_id = upsert_community_report(
                db_path,
                community_key=community_key,
                level=level,
                entity_ids=members,
                relation_ids=factual_rel_ids,
                source_span_ids=span_ids,
                member_hash=member_hash,
                support_hash=support_hash,
                config_hash=cfg_hash,
                dependency_hash=dependency_hash,
                conn=conn,
            )
            # The membership key survives a description edit. A newly stamped
            # dependency must not make the old prose eligible for L4, even if
            # its replacement fails. Invalidate it in this same transaction.
            if existing is not None and existing["dependency_hash"] != dependency_hash:
                conn.execute(
                    "UPDATE community_reports SET title='', summary='', full_content='', "
                    "finding_json='[]', rank=0, prompt_run_id=NULL WHERE id=?",
                    (report_id,),
                )

            # (6) precise dependencies (idempotent: PK is artifact+dep+type).
            for rid in topology_rel_ids:
                record_artifact_dependency(
                    db_path, artifact_id=report_id,
                    artifact_type="community_report", depends_on_id=rid,
                    depends_on_type="relation", dependency_hash=dependency_hash,
                    conn=conn,
                )
            for sid in span_ids:
                record_artifact_dependency(
                    db_path, artifact_id=report_id,
                    artifact_type="community_report", depends_on_id=sid,
                    depends_on_type="source_span", dependency_hash=dependency_hash,
                    conn=conn,
                )

        # (5) Retire absent communities and obsolete replicas before synthesis.
        # Matching replicas need no rewrite or historical identity merge.
        retirement_revisions: list[object] = [now]
        rows_to_retire: list[sqlite3.Row] = []
        for row in conn.execute(
            "SELECT id, community_key, updated_at, dependency_hash FROM community_reports "
            "WHERE retired_at IS NULL"
        ).fetchall():
            if current_keys.get(str(row["community_key"])) != row["dependency_hash"]:
                rows_to_retire.append(row)
                retirement_revisions.append(row["updated_at"])
        retired_at = strict_successor_timestamp(*retirement_revisions)
        retired = 0
        for row in rows_to_retire:
            conn.execute(
                "UPDATE community_reports SET retired_at = ?, updated_at = ? "
                "WHERE id = ?",
                (retired_at, retired_at, row["id"]),
            )
            retired += 1

    return {
        "communities": len(current_keys),
        "reports": len(current_keys),
        "retired": retired,
        "community_keys": sorted(current_keys),
    }


def reconcile_source_change(
    db_path: Path,
    *,
    source_id: int,
    removed_span_ids: list[str] | None = None,
    removed_unit_ids: list[str] | None = None,
    config_hash: str | None = None,
    conn: sqlite3.Connection | None = None,
    now: str | None = None,
) -> dict:
    """Reconcile the graph/report closure after a source edit/delete (§27.8).

    The closure is MEASURED, not assumed:

    1. Verified relation supports whose span basis intersects ``removed_span_ids``
       (this source's removed spans) are marked ``stale`` — their source basis
       disappeared.
    2. :func:`rebuild_graph_generation` recompiles lifecycle, so a relation dropping
       below the §21.5 corroboration floor (>=1 independent verified source
       lineage) leaves the ``active`` set, the communities whose active
       membership/support changed retire, and dependent reports regenerate or
       retire.

    A community untouched by the change keeps its content-derived ``community_key``
    and ``REP-`` id — no collateral churn. Returns the measured closure: the rebuild
    summary plus ``stale_supports`` and the reconciled ``source_id``."""
    removed_list = list(dict.fromkeys(removed_span_ids or []))  # dedup, keep order
    removed = set(removed_list)
    removed_units = set(removed_unit_ids or [])
    with _maybe_conn(db_path, conn) as conn:
        stale_supports = 0
        if removed or removed_units:
            # Push the scope filter down into SQLite instead of loading the whole
            # verified support layer into Python: an OR of `source_span_ids LIKE`
            # restricts the payload to rows whose JSON span array MIGHT carry a removed
            # span. The needle is `json.dumps(sid)` (the exact JSON string literal,
            # incl. quotes and any `\"`/`\\` escaping) so it matches how the array was
            # serialized — a raw `"%sid%"` would silently MISS a span id containing a
            # quote/backslash (false negative -> under-staling, which the Python guard
            # below cannot recover). The quoting keeps prefixes distinct (`"SPAN-1"`
            # never matches `["SPAN-10"]`). LIKE clauses are CHUNKED under
            # SQLITE_MAX_VARIABLE_NUMBER so deleting a source with thousands of spans
            # cannot crash the query. The exact set-intersection then confirms exact
            # membership, so a LIKE over-match (a `%`/`_` wildcard in an id) never
            # over-stales; LIKE wildcards only broaden, so the real row is never missed.
            candidates: dict[tuple, sqlite3.Row] = {}
            for chunk in _chunked(removed_list):
                like_clause = " OR ".join("source_span_ids LIKE ?" for _ in chunk)
                like_params = tuple(f"%{json.dumps(sid)}%" for sid in chunk)
                for row in conn.execute(
                    "SELECT relation_id, knowledge_unit_id, support_hash, "
                    "source_span_ids, updated_at FROM graph_relation_supports "
                    f"WHERE support_status = 'verified' AND ({like_clause})",
                    like_params,
                ).fetchall():
                    candidates[
                        (row["relation_id"], row["knowledge_unit_id"],
                         row["support_hash"])
                    ] = row
            for chunk in _chunked(sorted(removed_units)):
                placeholders = ",".join("?" for _ in chunk)
                for row in conn.execute(
                    "SELECT relation_id, knowledge_unit_id, support_hash, "
                    "source_span_ids, updated_at FROM graph_relation_supports "
                    "WHERE support_status = 'verified' "
                    f"AND knowledge_unit_id IN ({placeholders})",
                    tuple(chunk),
                ).fetchall():
                    candidates[
                        (
                            row["relation_id"],
                            row["knowledge_unit_id"],
                            row["support_hash"],
                        )
                    ] = row
            revisions = [now, *(row["updated_at"] for row in candidates.values())]
            revision = strict_successor_timestamp(*revisions)
            for row in candidates.values():
                if (
                    str(row["knowledge_unit_id"]) in removed_units
                    or set(_loads_list(row["source_span_ids"])) & removed
                ):
                    conn.execute(
                        "UPDATE graph_relation_supports SET support_status = 'stale', "
                        "updated_at = ? WHERE relation_id = ? "
                        "AND knowledge_unit_id = ? AND support_hash = ?",
                        (revision, row["relation_id"], row["knowledge_unit_id"],
                         row["support_hash"]),
                    )
                    stale_supports += 1
        summary = rebuild_graph_generation(
            db_path,
            config_hash=config_hash,
            conn=conn,
            now=now,
        )
    return {**summary, "stale_supports": stale_supports, "source_id": source_id}


# --- graph audit (read-only invariants) -----------------------------------
# SYSTEM_BEHAVIOR §27.6 / SCHEMA §21.8. A READ-ONLY assertion pass over the
# authoritative graph/report state. It NEVER writes — it runs both as the
# graph/report publish gate inside the rebuild transaction and on demand via
# `wiki lint` (the Graph Quality section). Each returned mapping carries a `code`
# (one of GRAPH_AUDIT_CODES) and the offending artifact's `subject_id`; an empty
# list means the served graph is clean. Output is sorted by (code, subject_id) for
# deterministic reporting.

# Frozen graph-audit violation codes (the schema-level §21.8 invariants this phase
# enforces). The broader §27.6 invariants that depend on GQ07 relation-quality
# labels (homonym false merges) remain benchmark-later and
# are NOT asserted here yet — adding speculative untested checks would risk false
# positives (§21.9).
GRAPH_AUDIT_CODES = frozenset(
    {
        "active_authored_relation_stale_generation",
        "active_relation_insufficient_support",
        "reference_to_redirected_entity",
        "endpoint_not_canonical",
        "quarantined_relation_missing_reason",
        "report_finding_without_active_support",
    }
)


def graph_audit(
    db_path: Path, *, conn: sqlite3.Connection | None = None
) -> list[dict]:
    """Read-only graph/report invariant audit (SYSTEM_BEHAVIOR §27.6 / SCHEMA §21.8).

    Returns the list of violations (empty == clean). Each violation is a mapping
    with a frozen ``code``, the offending artifact's ``subject_id``, and a human
    ``detail``. The enforced invariants:

    1. ``active_relation_insufficient_support`` — an ``active`` extracted
       relation backed by zero distinct ``verified`` source lineages (below the
       §21.5 corroboration floor, which is >=1 since v0.43.0). The check reads
       ``_RELATION_CORROBORATION_THRESHOLD`` rather than a literal.
       ``active_authored_relation_stale_generation`` — an authored relation not
       owned by a current authoritative source generation (§27.3.1).
    2. ``reference_to_redirected_entity`` / ``endpoint_not_canonical`` — an
       ``active`` relation whose source/target endpoint is not a canonical entity
       (specifically ``redirected``, or any other non-canonical state).
    3. ``quarantined_relation_missing_reason`` — a ``quarantined`` relation missing
       its reason code and/or re-eval trigger (§27.3: quarantine is never an opaque
       discard pile).
    4. ``report_finding_without_active_support`` — a served (non-retired) community
       report that cites an ineligible relation or spans whose supporting
       assertions have lost their proof (§27.6 report freshness).
    """
    violations: list[dict] = []
    with _maybe_conn(db_path, conn) as conn:
        entities = {
            str(r["id"]): r
            for r in conn.execute(
                "SELECT id, resolution_state, canonical_name, entity_type "
                "FROM graph_entities"
            ).fetchall()
        }
        # Use the rebuild's proof rules even before its first repair pass.
        supports, _ = _graph_supports(conn)
        eligible_spans: dict[str, set[str]] = defaultdict(set)
        for rid, proofs in supports.items():
            for proof in proofs:
                eligible_spans[rid].update(_loads_list(proof["source_span_ids"]))
        current_authored_generations = {
            str(r["id"]): (
                _portable_graph_source_key(r["relpath"]),
                generation_authored_relation_ids(r["audit_json"]),
            )
            for r in conn.execute(
                "SELECT g.id, g.audit_json, s.relpath FROM compiler_generations g "
                "JOIN sources s ON s.id = g.source_id "
                "WHERE g.status = 'authoritative' "
                "AND lower(s.file_type) IN ('md', 'markdown')"
            ).fetchall()
        }
        rel_status: dict[str, str] = {}
        rel_class: dict[str, str] = {}
        for r in conn.execute(
            "SELECT id, source_entity_id, target_entity_id, lifecycle_status, "
            "quarantine_reason, reeval_trigger, edge_class, generation_id "
            "FROM graph_relations ORDER BY id"
        ).fetchall():
            rid = str(r["id"])
            status = str(r["lifecycle_status"])
            edge_class = str(r["edge_class"])
            rel_status[rid] = status
            rel_class[rid] = edge_class
            if status == "active":
                if edge_class == "authored":
                    generation_id = str(r["generation_id"] or "")
                    source_entity = entities.get(str(r["source_entity_id"]))
                    generation = current_authored_generations.get(generation_id)
                    owns_source = (
                        source_entity is not None
                        and generation is not None
                        and str(source_entity["entity_type"]) == "vault_note"
                        and _portable_graph_source_key(
                            source_entity["canonical_name"]
                        ) == generation[0]
                        and generation[1] is not None
                        and rid in generation[1]
                    )
                    if not owns_source:
                        violations.append({
                            "code": "active_authored_relation_stale_generation",
                            "subject_id": rid,
                            "detail": (
                                "authored relation is not owned by a current "
                                "authoritative source generation"
                            ),
                        })
                else:
                    lineages = len({s["source_lineage_hash"] for s in supports.get(rid, [])})
                    if lineages < _RELATION_CORROBORATION_THRESHOLD:
                        violations.append({
                            "code": "active_relation_insufficient_support",
                            "subject_id": rid,
                            "detail": (
                                f"{lineages} verified independent source lineages "
                                f"(< {_RELATION_CORROBORATION_THRESHOLD})"
                            ),
                        })
                for endpoint in (
                    str(r["source_entity_id"]), str(r["target_entity_id"])
                ):
                    entity = entities.get(endpoint)
                    state = (
                        str(entity["resolution_state"])
                        if entity is not None
                        else None
                    )
                    # ONLY an explicitly-canonical endpoint is admissible. A missing
                    # endpoint (state is None — a dangling reference to an entity that
                    # does not exist in graph_entities) is NOT canonical and must be
                    # flagged: whitelisting None would silently ignore a broken
                    # authoritative reference (§27.6 "0 endpoints that are not
                    # canonical entities").
                    if state == "canonical":
                        continue
                    code = (
                        "reference_to_redirected_entity"
                        if state == "redirected"
                        else "endpoint_not_canonical"
                    )
                    detail = (
                        f"endpoint {endpoint} does not exist in graph_entities "
                        "(dangling reference)"
                        if state is None
                        else f"endpoint {endpoint} resolution_state={state}"
                    )
                    violations.append({
                        "code": code,
                        "subject_id": rid,
                        "detail": detail,
                    })
            elif status == "quarantined":
                reason = str(r["quarantine_reason"] or "")
                trigger = str(r["reeval_trigger"] or "")
                if not reason or not trigger:
                    violations.append({
                        "code": "quarantined_relation_missing_reason",
                        "subject_id": rid,
                        "detail": (
                            "quarantined relation missing reason code "
                            "and/or re-eval trigger"
                        ),
                    })

        for rep in conn.execute(
            "SELECT id, relation_ids, finding_json, source_span_ids FROM community_reports "
            "WHERE retired_at IS NULL ORDER BY id"
        ).fetchall():
            cited: set[str] = {str(x) for x in _loads_list(rep["relation_ids"])}
            for finding in _loads_list(rep["finding_json"]):
                if isinstance(finding, dict):
                    cited.update(str(x) for x in (finding.get("relation_ids") or []))
            # A cited relation that is missing or not `active` is not eligible claim
            # support. `.get(rid)` defaults to None (missing) so a dangling citation
            # is flagged too.
            stale = sorted(
                relation_id
                for relation_id in cited
                if rel_status.get(relation_id) != "active"
                or rel_class.get(relation_id) != "extracted"
            )
            if stale:
                violations.append({
                    "code": "report_finding_without_active_support",
                    "subject_id": str(rep["id"]),
                    "detail": f"cites non-active relations: {stale}",
                })
            elif cited:
                # One surviving lineage keeps the relation active but cannot
                # authorize a report to keep citing a different, stale source.
                available = {sid for rid in cited for sid in eligible_spans[rid]}
                if not set(_loads_list(rep["source_span_ids"])).issubset(available):
                    violations.append({
                        "code": "report_finding_without_active_support",
                        "subject_id": str(rep["id"]),
                        "detail": "cites spans outside eligible relation support",
                    })

    violations.sort(key=lambda v: (v["code"], v["subject_id"]))
    return violations


# --- memory_paths ----------------------------------------------------


def record_memory_path(
    db_path: Path,
    *,
    query_hash: str,
    route: str,
    path: list[dict],
    start_node_id: str = "",
    score: float = 0.0,
    source_span_ids: list[str] | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    with _maybe_conn(db_path, conn) as conn:
        path_id = _new_id("MPATH")
        conn.execute(
            """
            INSERT INTO memory_paths
                (id, query_hash, route, start_node_id, path_json, score,
                 source_span_ids, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                path_id, query_hash, route, start_node_id, json.dumps(path),
                score, json.dumps(source_span_ids or []), _now_iso(),
            ),
        )
        return path_id


def list_memory_paths(db_path: Path, query_hash: str) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM memory_paths WHERE query_hash = ? ORDER BY score DESC",
            (query_hash,),
        ).fetchall()
        out = []
        for row in rows:
            data = dict(row)
            data["path"] = _loads_list(data.pop("path_json", "[]"))
            data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
            out.append(data)
        return out


# --- prompt_runs -----------------------------------------------------


def record_prompt_run(
    db_path: Path,
    *,
    prompt_id: str,
    prompt_version: str,
    family: str,
    role: str = "",
    model_provider: str = "",
    model_name: str = "",
    input_hash: str,
    source_ids: list[int] | None = None,
    source_span_ids: list[str] | None = None,
    curate_spec_hash: str = "",
    query_trace_id: str | None = None,
    owner: PromptLifetime | None = None,
) -> str:
    """Start a prompt run. Returns the PTR- trace id; status begins 'pending'."""
    if owner is not None:
        owner.validate()
        if owner.db_path != db_path.resolve():
            raise ValueError("Prompt owner belongs to another database")
    with connect(db_path) as conn:
        # Capture source identities and reserve lifetime in the same write
        # transaction as creation, so neither GC nor remapping sees half a run.
        conn.execute("BEGIN IMMEDIATE")
        # A retired UUID8 is still an identity. A new run under that key
        # would inherit an unrelated peer's retention or deletion marker.
        for _ in range(8):
            trace_id = _new_id("PTR")
            if conn.execute(
                "SELECT 1 FROM prompt_runs WHERE trace_id=? "
                "UNION ALL SELECT 1 FROM prompt_retention_marks WHERE trace_id=? "
                "UNION ALL SELECT 1 FROM deleted_records "
                "WHERE table_name='prompt_runs' AND record_id=? LIMIT 1",
                (trace_id, trace_id, trace_id),
            ).fetchone() is None:
                break
        else:
            raise RuntimeError("Could not allocate a fresh prompt trace ID")
        provenance = capture_provenance(
            conn, source_ids or [], source_span_ids or [],
            "record_prompt_run", str(uuid.uuid4()),
        )
        conn.execute(
            """
            INSERT INTO prompt_runs
                (trace_id, prompt_id, prompt_version, family, role,
                 model_provider, model_name, input_hash, source_ids,
                 source_span_ids, curate_spec_hash, query_trace_id, created_at, provenance_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                trace_id, prompt_id, prompt_version, family, role,
                model_provider, model_name, input_hash,
                json.dumps(source_ids or []), json.dumps(source_span_ids or []),
                curate_spec_hash, query_trace_id, _now_iso(), provenance,
            ),
        )
        if owner is not None:
            owner.reserve(conn, trace_id)
        return trace_id


def finish_prompt_run(
    db_path: Path,
    trace_id: str,
    *,
    output_hash: str = "",
    validator_status: str = "ok",
    validator_errors: list[str] | None = None,
    retry_count: int = 0,
    latency_ms: int | None = None,
    model_provider: str | None = None,
    model_name: str | None = None,
    owner: PromptLifetime | None = None,
) -> None:
    with connect(db_path) as conn:
        # Serialize read/validation/update. A retry is idempotent only when it
        # repeats the exact completed payload; completion cannot rewrite history.
        conn.execute("BEGIN IMMEDIATE")
        if owner is not None:
            owner.validate(conn)
            if conn.execute(
                "SELECT 1 FROM prompt_run_owners WHERE owner_id=? AND trace_id=? AND db_binding=?",
                (owner.owner_id, trace_id, owner.db_binding),
            ).fetchone() is None:
                raise ValueError(f"Missing prompt reservation for {trace_id}")
        row = conn.execute("SELECT * FROM prompt_runs WHERE trace_id = ?", (trace_id,)).fetchone()
        if row is None:
            raise ValueError(f"Missing prompt run {trace_id}")
        original = validate_evidence(dict(row))
        candidate = dict(original)
        candidate.update(
            model_provider=original["model_provider"] if model_provider is None else model_provider,
            model_name=original["model_name"] if model_name is None else model_name,
            output_hash=output_hash, validator_status=validator_status,
            validator_errors=json.dumps(validator_errors or []), retry_count=retry_count,
            latency_ms=latency_ms, finished_at=original["finished_at"] or _now_iso(),
        )
        completed = merge_evidence(original, candidate)
        conn.execute(
            """
            UPDATE prompt_runs
               SET model_provider = COALESCE(?, model_provider),
                   model_name = COALESCE(?, model_name),
                   output_hash = ?, validator_status = ?, validator_errors = ?,
                   retry_count = ?, latency_ms = ?, finished_at = ?
             WHERE trace_id = ?
            """,
            (
                completed["model_provider"], completed["model_name"],
                completed["output_hash"], completed["validator_status"],
                completed["validator_errors"], completed["retry_count"], completed["latency_ms"],
                completed["finished_at"], trace_id,
            ),
        )


def _decode_prompt_run_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["validator_errors"] = _loads_list(data.get("validator_errors"))
    data["source_ids"] = _loads_list(data.get("source_ids"))
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    data["provenance_json"] = json.loads(data["provenance_json"])
    return data


def get_prompt_run(db_path: Path, trace_id: str) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM prompt_runs WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return _decode_prompt_run_row(row) if row else None


def list_prompt_runs_for_query(db_path: Path, query_trace_id: str) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM prompt_runs WHERE query_trace_id = ? ORDER BY created_at",
            (query_trace_id,),
        ).fetchall()
        return [_decode_prompt_run_row(row) for row in rows]


# --- curation_plans --------------------------------------------------


def record_curation_plan(
    db_path: Path,
    *,
    workspace_id: str,
    curate_spec_hash: str,
    route: str,
    source_policy: dict,
    retrieval_policy: dict,
    workspace_path: str = "",
    project: str = "",
    prompt_profile: str = "",
    evidence_plan: dict | None = None,
    prompt_run_id: str | None = None,
) -> str:
    with connect(db_path) as conn:
        require_prompt_runs(conn, prompt_run_id)
        plan_id = _new_id("PLAN")
        conn.execute(
            """
            INSERT INTO curation_plans
                (id, workspace_id, workspace_path, project, curate_spec_hash,
                 route, source_policy_json, retrieval_policy_json, prompt_profile,
                 evidence_plan_json, prompt_run_id, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id, workspace_id, workspace_path, project, curate_spec_hash,
                route, json.dumps(source_policy), json.dumps(retrieval_policy),
                prompt_profile, json.dumps(evidence_plan or {}), prompt_run_id,
                _now_iso(),
            ),
        )
        return plan_id


def _decode_plan_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["source_policy"] = _loads_obj(data.pop("source_policy_json", "{}"))
    data["retrieval_policy"] = _loads_obj(data.pop("retrieval_policy_json", "{}"))
    data["evidence_plan"] = _loads_obj(data.pop("evidence_plan_json", "{}"))
    return data


def get_curation_plan(db_path: Path, workspace_id: str) -> dict | None:
    """Return the most recent curation plan for a workspace."""
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM curation_plans WHERE workspace_id = ? "
            "ORDER BY created_at DESC, rowid DESC LIMIT 1",
            (workspace_id,),
        ).fetchone()
        return _decode_plan_row(row) if row else None


# --- insight_candidates ----------------------------------------------


def create_insight_candidate(
    db_path: Path,
    *,
    classification: str,
    statement: str,
    workspace_id: str = "",
    source_event_id: str = "",
    evidence: list | None = None,
    affected_node_ids: list[str] | None = None,
    confidence: float = 0.0,
    status: str = "pending",
    prompt_run_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, prompt_run_id)
        ins_id = _new_id("INS")
        conn.execute(
            """
            INSERT INTO insight_candidates
                (id, workspace_id, source_event_id, classification, statement,
                 evidence_json, affected_node_ids, confidence, status,
                 prompt_run_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ins_id, workspace_id, source_event_id, classification, statement,
                json.dumps(evidence or []), json.dumps(affected_node_ids or []),
                confidence, status, prompt_run_id, now, now,
            ),
        )
        return ins_id


def _decode_insight_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["evidence"] = _loads_list(data.pop("evidence_json", "[]"))
    data["affected_node_ids"] = _loads_list(data.get("affected_node_ids"))
    return data


def list_insight_candidates(
    db_path: Path,
    *,
    workspace_id: str | None = None,
    status: str = "pending",
) -> list[dict]:
    clauses = []
    params: list[object] = []
    if workspace_id is not None:
        clauses.append("workspace_id = ?")
        params.append(workspace_id)
    if status:
        clauses.append("status = ?")
        params.append(status)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with connect(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM insight_candidates{where} ORDER BY created_at DESC",
            tuple(params),
        ).fetchall()
        return [_decode_insight_row(row) for row in rows]


def get_insight_candidate(db_path: Path, insight_id: str) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM insight_candidates WHERE id = ?", (insight_id,)
        ).fetchone()
        return _decode_insight_row(row) if row else None


def update_insight_candidate_status(
    db_path: Path, insight_id: str, *, status: str
) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "UPDATE insight_candidates SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now_iso(), insight_id),
        )


# --- artifact_dependencies -------------------------------------------


def record_artifact_dependency(
    db_path: Path,
    *,
    artifact_id: str,
    artifact_type: str,
    depends_on_id: str,
    depends_on_type: str,
    dependency_hash: str,
    conn: sqlite3.Connection | None = None,
) -> None:
    from ..db_sync import clear_row_tombstone_on_connection

    with _maybe_conn(db_path, conn) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO artifact_dependencies
                (artifact_id, artifact_type, depends_on_id, depends_on_type,
                 dependency_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                artifact_id, artifact_type, depends_on_id, depends_on_type,
                dependency_hash, _now_iso(),
            ),
        )
        clear_row_tombstone_on_connection(
            conn,
            "artifact_dependencies",
            {
                "artifact_id": artifact_id,
                "depends_on_id": depends_on_id,
                "depends_on_type": depends_on_type,
            },
        )


def dependents_of(db_path: Path, depends_on_id: str) -> list[dict]:
    """Return artifacts that depend on the given record (for invalidation)."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM artifact_dependencies WHERE depends_on_id = ?",
            (depends_on_id,),
        ).fetchall()
        return [dict(row) for row in rows]


# --- synthesis_nodes (L4 shared synthesis) ---------------------------


def upsert_synthesis_node(
    db_path: Path,
    *,
    title: str,
    statement: str,
    dependency_hash: str,
    full_content: str = "",
    community_report_ids: list[str] | None = None,
    concept_ids: list[str] | None = None,
    source_span_ids: list[str] | None = None,
    confidence: float = 0.0,
    prompt_run_id: str | None = None,
    node_id: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Insert or replace a shared synthesis node (SYN-)."""
    now = _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        require_prompt_runs(conn, prompt_run_id)
        existing = None
        if node_id:
            existing = conn.execute(
                "SELECT created_at FROM synthesis_nodes WHERE id = ?", (node_id,)
            ).fetchone()
        syn_id = node_id or _new_id("SYN")
        created_at = str(existing["created_at"]) if existing else now
        conn.execute(
            """
            INSERT OR REPLACE INTO synthesis_nodes
                (id, title, statement, full_content, community_report_ids,
                 concept_ids, source_span_ids, confidence, prompt_run_id,
                 dependency_hash, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                syn_id, title, statement, full_content,
                json.dumps(community_report_ids or []), json.dumps(concept_ids or []),
                json.dumps(source_span_ids or []), confidence, prompt_run_id,
                dependency_hash, created_at, now,
            ),
        )
        return syn_id


def _decode_synthesis_row(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["community_report_ids"] = _loads_list(data.get("community_report_ids"))
    data["concept_ids"] = _loads_list(data.get("concept_ids"))
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    return data


def list_synthesis_nodes(
    db_path: Path, *, conn: sqlite3.Connection | None = None
) -> list[dict]:
    with _maybe_conn(db_path, conn) as conn:
        rows = conn.execute(
            "SELECT * FROM synthesis_nodes ORDER BY confidence DESC, created_at"
        ).fetchall()
        return [_decode_synthesis_row(row) for row in rows]


def get_synthesis_node(db_path: Path, node_id: str) -> dict | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM synthesis_nodes WHERE id = ?", (node_id,)
        ).fetchone()
        return _decode_synthesis_row(row) if row else None


def clear_synthesis_nodes(
    db_path: Path, *, conn: sqlite3.Connection | None = None
) -> None:
    """Retire the current L4 layer and its outgoing dependencies together."""
    from ..db_sync import delete_rows_with_tombstones_on_connection, record_tombstone_on_connection

    with _maybe_conn(db_path, conn) as conn:
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")
        # Scope the deletion to existing owners. Their peer copies must not
        # restore an obsolete layer, even when a peer's clock ran ahead.
        nodes = conn.execute("SELECT id, updated_at FROM synthesis_nodes").fetchall()
        if not nodes:
            return
        owned = "artifact_type='synthesis_node' AND artifact_id IN (SELECT id FROM synthesis_nodes)"
        edges = conn.execute(
            f"SELECT created_at FROM artifact_dependencies WHERE {owned}"
        ).fetchall()
        revision = strict_successor_timestamp(
            *(r["updated_at"] for r in nodes), *(r["created_at"] for r in edges)
        )
        delete_rows_with_tombstones_on_connection(
            conn, "artifact_dependencies", owned, (), deleted_at=revision,
        )
        conn.execute("DELETE FROM synthesis_nodes")
        for row in nodes:
            record_tombstone_on_connection(conn, "synthesis_nodes", row["id"], deleted_at=revision)


# ---------------------------------------------------------------------------
# v0.3.2 DB-native search accessors (SCHEMA §11.12–§11.16)
# ---------------------------------------------------------------------------


def upsert_search_document(
    db_path: Path,
    *,
    record_type: str,
    record_id: str,
    body: str,
    content_hash: str,
    dependency_hash: str,
    doc_id: str | None = None,
    source_id: int | None = None,
    projection_path: str = "",
    title: str = "",
    language: str = "",
    provenance: dict | None = None,
) -> str:
    """Insert/replace one row of the authoritative search corpus and re-index FTS."""
    did = doc_id or f"DOC-{record_type}-{record_id}"
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO search_documents
                (doc_id, record_type, record_id, source_id, projection_path, title,
                 body, language, content_hash, dependency_hash, provenance_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                did, record_type, record_id, source_id, projection_path, title,
                body, language, content_hash, dependency_hash,
                json.dumps(provenance or {}), _now_iso(),
            ),
        )
        for tbl in ("search_documents_fts", "search_documents_fts_tri"):
            conn.execute(f"DELETE FROM {tbl} WHERE doc_id = ?", (did,))
            conn.execute(
                f"INSERT INTO {tbl} (title, body, record_type, record_id, doc_id) "
                "VALUES (?, ?, ?, ?, ?)",
                (title, body, record_type, record_id, did),
            )
    return did


def _decode_search_document(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["provenance"] = _loads_obj(data.pop("provenance_json", "{}"))
    return data


def get_search_document(
    db_path: Path, doc_id: str, *, conn: sqlite3.Connection | None = None,
) -> dict | None:
    with _maybe_conn(db_path, conn) as conn:
        row = conn.execute(
            "SELECT * FROM search_documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        return _decode_search_document(row) if row else None


def list_search_documents(db_path: Path) -> list[dict]:
    with connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM search_documents ORDER BY doc_id").fetchall()
        return [_decode_search_document(r) for r in rows]


def delete_search_document(db_path: Path, doc_id: str) -> None:
    """Delete a search document (cascades chunks/embeddings) and its FTS rows."""
    with connect(db_path) as conn:
        conn.execute("DELETE FROM search_documents WHERE doc_id = ?", (doc_id,))
        for tbl in ("search_documents_fts", "search_documents_fts_tri"):
            conn.execute(f"DELETE FROM {tbl} WHERE doc_id = ?", (doc_id,))


def clear_search_corpus(db_path: Path) -> None:
    """Drop the entire derived search corpus (rebuilt by `wiki reindex`)."""
    with connect(db_path) as conn:
        conn.execute("DELETE FROM search_documents")  # cascades chunks → embeddings
        conn.execute("DELETE FROM search_documents_fts")
        conn.execute("DELETE FROM search_documents_fts_tri")


def fts_search(
    db_path: Path,
    match: str,
    *,
    trigram: bool = False,
    limit: int = 50,
) -> list[dict]:
    """BM25 lexical search over one FTS table. Lower bm25() = more relevant.

    Returns rows: doc_id, record_type, record_id, title, score (rank, ascending).
    """
    table = "search_documents_fts_tri" if trigram else "search_documents_fts"
    with connect(db_path) as conn:
        rows = conn.execute(
            f"""
            SELECT doc_id, record_type, record_id, title, bm25({table}) AS score
            FROM {table}
            WHERE {table} MATCH ?
            ORDER BY score
            LIMIT ?
            """,
            (match, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def upsert_search_chunk(
    db_path: Path,
    *,
    chunk_id: str,
    doc_id: str,
    record_type: str,
    record_id: str,
    chunk_index: int,
    char_start: int,
    char_end: int,
    text: str,
    input_hash: str,
    source_span_ids: list[str] | None = None,
    provenance: dict | None = None,
) -> str:
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO search_chunks
                (chunk_id, doc_id, record_type, record_id, chunk_index, char_start,
                 char_end, text, input_hash, source_span_ids, provenance_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chunk_id, doc_id, record_type, record_id, chunk_index, char_start,
                char_end, text, input_hash, json.dumps(source_span_ids or []),
                json.dumps(provenance or {}),
            ),
        )
    return chunk_id


def _decode_search_chunk(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["source_span_ids"] = _loads_list(data.get("source_span_ids"))
    data["provenance"] = _loads_obj(data.pop("provenance_json", "{}"))
    return data


def list_search_chunks_for_doc(
    db_path: Path, doc_id: str, *, conn: sqlite3.Connection | None = None,
) -> list[dict]:
    with _maybe_conn(db_path, conn) as conn:
        rows = conn.execute(
            "SELECT * FROM search_chunks WHERE doc_id = ? ORDER BY chunk_index", (doc_id,)
        ).fetchall()
        return [_decode_search_chunk(r) for r in rows]


def get_search_chunk(
    db_path: Path, chunk_id: str, *, conn: sqlite3.Connection | None = None,
) -> dict | None:
    with _maybe_conn(db_path, conn) as conn:
        row = conn.execute(
            "SELECT * FROM search_chunks WHERE chunk_id = ?", (chunk_id,)
        ).fetchone()
        return _decode_search_chunk(row) if row else None


def upsert_search_embedding(
    db_path: Path,
    *,
    chunk_id: str,
    provider: str,
    model: str,
    dim: int,
    vector: bytes,
    input_hash: str,
    dependency_hash: str,
    status: str = "ready",
    error: str = "",
) -> None:
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO search_embeddings
                (chunk_id, provider, model, dim, vector, input_hash, dependency_hash,
                 status, error, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (chunk_id, provider, model, dim, vector, input_hash, dependency_hash,
             status, error, _now_iso()),
        )


def get_search_embeddings(db_path: Path, provider: str, model: str) -> list[dict]:
    """Inspect stored ready rows, including superseded vectors awaiting refresh."""
    with connect(db_path) as conn:
        rows = conn.execute(
            "SELECT chunk_id, dim, vector, input_hash, dependency_hash FROM search_embeddings "
            "WHERE provider = ? AND model = ? AND status = 'ready'",
            (provider, model),
        ).fetchall()
        return [dict(r) for r in rows]


# Documents and their chunks can be refreshed in separate transactions. A
# materialized chunk records the dependency it was built from. A chunk with
# no such field inherits its document's dependency, but an invalid record
# cannot prove freshness. Validate locally even when SQLite lacks JSON1.
def _chunk_matches_document(raw: object, dependency: object) -> bool:
    if not isinstance(raw, str) or not isinstance(dependency, str):
        return False
    try:
        provenance = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    if not isinstance(provenance, dict):
        return False
    recorded = provenance.get("dependency_hash", dependency)
    return isinstance(recorded, str) and recorded == dependency


def _register_chunk_check(conn: sqlite3.Connection) -> None:
    conn.create_function("chunk_matches_document", 2, _chunk_matches_document, deterministic=True)


# Reuse this predicate for serving, readiness, coverage and reindexing.
# A stable chunk id proves neither a full input hash nor current grounding.
_CURRENT_CHUNK_SQL = "chunk_matches_document(c.provenance_json, d.dependency_hash)"
_MATCHING_VECTOR_SQL = """
    e.status = 'ready' AND e.input_hash = c.input_hash
    AND e.dependency_hash = d.dependency_hash
"""
_CURRENT_EMBEDDING_SQL = f"{_MATCHING_VECTOR_SQL} AND {_CURRENT_CHUNK_SQL}"


def has_search_embeddings(db_path: Path, provider: str, model: str) -> bool:
    """Cheap probe: True if any current embedding exists for this provider/model."""
    with connect(db_path) as conn:
        _register_chunk_check(conn)
        row = conn.execute(
            f"""SELECT 1 FROM search_embeddings e
                JOIN search_chunks c ON c.chunk_id = e.chunk_id
                JOIN search_documents d ON d.doc_id = c.doc_id
                WHERE e.provider = ? AND e.model = ? AND {_CURRENT_EMBEDDING_SQL}
                LIMIT 1""",
            (provider, model),
        ).fetchone()
        return row is not None


def get_index_meta(db_path: Path, key: str, default: str | None = None) -> str | None:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT value FROM search_index_meta WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row else default


def set_index_meta(db_path: Path, key: str, value: str) -> None:
    with connect(db_path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO search_index_meta (key, value) VALUES (?, ?)",
            (key, value),
        )


def new_query_trace_id() -> str:
    """Generate a durable QTR- query trace id without writing a row."""
    return _new_id("QTR")


def insert_query_trace(
    db_path: Path,
    *,
    route: str,
    question_hash: str,
    workspace_id: str = "default",
    route_reason: str = "",
    evidence: list | None = None,
    source_span_ids: list[str] | None = None,
    community_report_ids: list[str] | None = None,
    synthesis_node_ids: list[str] | None = None,
    memory_path_ids: list[str] | None = None,
    prompt_trace_ids: list[str] | None = None,
    insight_candidate_ids: list[str] | None = None,
    retrieval_trace: dict | None = None,
    warnings: list[str] | None = None,
    latency_ms: int | None = None,
    trace_id: str | None = None,
    created_at: str | None = None,
    conn: sqlite3.Connection | None = None,
) -> str:
    """Persist a durable QTR- query trace. Returns the trace_id."""
    tid = trace_id or _new_id("QTR")
    ts = created_at or _now_iso()
    with _maybe_conn(db_path, conn) as conn:
        if prompt_trace_ids is not None:
            # The shared decoder accepts stored JSON too. This writer must
            # receive a list because it serializes the input exactly once.
            if not isinstance(prompt_trace_ids, list):
                raise ValueError("prompt_trace_ids must be a list")
            refs = row_reference_ids("query_traces", {"prompt_trace_ids": prompt_trace_ids})
            require_prompt_runs(conn, *refs)
        conn.execute(
            """
            INSERT OR REPLACE INTO query_traces
                (trace_id, workspace_id, question_hash, route, route_reason,
                 evidence_json, source_span_ids, community_report_ids,
                 synthesis_node_ids, memory_path_ids, prompt_trace_ids,
                 insight_candidate_ids, retrieval_trace_json, warnings_json,
                 latency_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                tid, workspace_id, question_hash, route, route_reason,
                json.dumps(evidence or []), json.dumps(source_span_ids or []),
                json.dumps(community_report_ids or []), json.dumps(synthesis_node_ids or []),
                json.dumps(memory_path_ids or []), json.dumps(prompt_trace_ids or []),
                json.dumps(insight_candidate_ids or []), json.dumps(retrieval_trace or {}),
                json.dumps(warnings or []), latency_ms, ts,
            ),
        )
    return tid


def _decode_query_trace(row: sqlite3.Row) -> dict:
    data = dict(row)
    data["evidence"] = _loads_list(data.pop("evidence_json", "[]"))
    for key in (
        "source_span_ids", "community_report_ids", "synthesis_node_ids",
        "memory_path_ids", "prompt_trace_ids", "insight_candidate_ids",
    ):
        data[key] = _loads_list(data.get(key))
    data["retrieval_trace"] = _loads_obj(data.pop("retrieval_trace_json", "{}"))
    data["warnings"] = _loads_list(data.pop("warnings_json", "[]"))
    return data


def list_query_traces(
    db_path: Path, workspace_id: str | None = None, limit: int = 50
) -> list[dict]:
    with connect(db_path) as conn:
        if workspace_id:
            rows = conn.execute(
                "SELECT * FROM query_traces WHERE workspace_id = ? "
                "ORDER BY created_at DESC LIMIT ?",
                (workspace_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM query_traces ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_decode_query_trace(r) for r in rows]


def get_query_trace(
    db_path: Path, trace_id: str, *, conn: sqlite3.Connection | None = None,
) -> dict | None:
    with _maybe_conn(db_path, conn) as conn:
        row = conn.execute(
            "SELECT * FROM query_traces WHERE trace_id = ?", (trace_id,)
        ).fetchone()
        return _decode_query_trace(row) if row else None


def get_query_trace_by_context_pack(
    db_path: Path, pack_id: str, *, conn: sqlite3.Connection | None = None,
) -> dict | None:
    """Fetch the query trace whose ContextService root pack id matches ``pack_id``.

    Prefer SQLite JSON extraction so filtering happens in the database. Some
    SQLite builds may omit JSON1, so fall back to a narrow LIKE candidate query
    followed by exact decoded validation. The fallback avoids the old recent-trace
    scan and only decodes rows whose JSON contains the requested pack id string.
    """
    if not pack_id:
        return None
    with _maybe_conn(db_path, conn) as conn:
        try:
            row = conn.execute(
                """
                SELECT * FROM query_traces
                WHERE json_extract(retrieval_trace_json, '$.context_service.pack_id') = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (pack_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            row = None
        if row is not None:
            return _decode_query_trace(row)

        candidates = conn.execute(
            """
            SELECT * FROM query_traces
            WHERE retrieval_trace_json LIKE ?
            ORDER BY created_at DESC
            LIMIT 20
            """,
            (f"%{pack_id}%",),
        ).fetchall()
    for candidate in candidates:
        decoded = _decode_query_trace(candidate)
        context = (decoded.get("retrieval_trace") or {}).get("context_service")
        if isinstance(context, dict) and context.get("pack_id") == pack_id:
            return decoded
    return None


# --- staged graph extraction batches (v0.63.0, ROADMAP 5c) -------------------


def put_graph_batch_result(
    db_path: Path,
    *,
    source_id: int,
    input_hash: str,
    payload: str,
    trace_id: str = "",
) -> str:
    """Stage one validated graph-extraction batch so a later run can reuse it.

    **Takes no caller connection, deliberately.** Every other graph writer accepts
    ``conn=`` so it can join the atomic publish; this one must not. The entire
    point of the row is to outlive the compile that wrote it, and joining the
    caller's transaction would roll it back with the failure it exists to
    survive. That is not hypothetical: v0.62.0 shipped per-batch L2 persistence
    that was worthless because ``compile.py``'s error handler deleted the staged
    rows, and all 19 unit tests passed because none of them reached that handler.

    Safe to call outside a transaction because graph extraction runs after the
    staging block closes (``compile.py``) -- no writer is holding the DB.

    Re-staging the same ``(source_id, input_hash)`` replaces the payload rather
    than duplicating it, so a re-run after a payload-format change converges.
    """
    row_id = _new_id("GBR")
    now = _now_iso()
    with connect(db_path) as conn:
        require_prompt_runs(conn, trace_id)
        conn.execute(
            """
            INSERT INTO graph_batch_results
                (id, source_id, input_hash, trace_id, payload, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, input_hash) DO UPDATE SET
                trace_id = excluded.trace_id,
                payload = excluded.payload,
                created_at = excluded.created_at
            """,
            (row_id, int(source_id), input_hash, trace_id, payload, now),
        )
    return row_id


def get_graph_batch_result(
    db_path: Path, source_id: int, input_hash: str
) -> dict[str, Any] | None:
    """Return a staged batch, or None when this batch has not been paid for yet.

    A miss is ordinary and correct -- a first run, a resized batch after a
    provider failover, or shifted unit ids all miss legitimately and re-extract.
    Callers are responsible for making a miss VISIBLE (D4): a silent full re-pay
    looks exactly like a run that had no cache at all.
    """
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM graph_batch_results "
            "WHERE source_id = ? AND input_hash = ?",
            (int(source_id), input_hash),
        ).fetchone()
    return dict(row) if row else None


def count_graph_batch_results(db_path: Path, source_id: int) -> int:
    """How many batches are staged for a source. Used for the resume summary."""
    with connect(db_path) as conn:
        return int(
            conn.execute(
                "SELECT COUNT(*) FROM graph_batch_results WHERE source_id = ?",
                (int(source_id),),
            ).fetchone()[0]
        )


def delete_graph_batch_results(
    db_path: Path, source_id: int, *, conn: sqlite3.Connection | None = None
) -> int:
    """Drop a source's staged batches and return how many were removed.

    Unlike the write, this one DOES accept a caller connection: deletion happens
    inside the publish transaction, so staged rows disappear exactly when the
    generation they fed becomes authoritative -- never before, and never after a
    publish that rolled back.

    Source removal is handled by the table's ON DELETE CASCADE, not here.
    """
    with _maybe_conn(db_path, conn) as conn:
        cur = conn.execute(
            "DELETE FROM graph_batch_results WHERE source_id = ?", (int(source_id),)
        )
        return int(cur.rowcount or 0)
