"""P5: embedding lifecycle for v0.3.2 DB-native search.

Two stages, both model-optional so search degrades gracefully:

1. ``materialize_chunks`` — split every ``search_documents`` row into
   content-addressed ``search_chunks`` (deterministic, no model). Runs as part of
   ``wiki reindex`` / compile after the document materializer (P3).
2. ``embed_corpus`` — embed chunks that lack a ready vector for the active
   ``provider/model``, storing L2-normalized float32 BLOBs keyed by
   ``(chunk_id, provider, model)`` with input and dependency hashes. A
   missing/unreachable embedder leaves the corpus FTS5-only (``degraded``).
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .. import db
from ..db._entities import (
    _CURRENT_CHUNK_SQL,
    _CURRENT_EMBEDDING_SQL,
    _MATCHING_VECTOR_SQL,
    _register_chunk_check,
)
from .chunking import chunk_text
from .providers import Embedder

__all__ = [
    "ChunkResult",
    "EmbedResult",
    "current_embedding_coverage",
    "materialize_chunks",
    "embed_corpus",
    "pack_vector",
    "unpack_vector",
]


@dataclass(frozen=True)
class ChunkResult:
    documents: int
    chunks: int


@dataclass(frozen=True)
class EmbedResult:
    embedded: int = 0
    skipped: int = 0
    failures: int = 0
    degraded: bool = False
    warning: str = ""
    fingerprint: str = ""


def current_embedding_coverage(
    db_path: Path,
    provider: str,
    model: str,
) -> tuple[int, int]:
    """Return ``(total_chunks, ready_current_embeddings)`` for provider/model."""
    with db.connect(db_path) as conn:
        _register_chunk_check(conn)
        row = conn.execute(
            f"""
            SELECT COUNT(*) AS total, COUNT(e.chunk_id) AS ready
            FROM search_chunks c
            JOIN search_documents d ON d.doc_id = c.doc_id
            LEFT JOIN search_embeddings e
              ON e.chunk_id = c.chunk_id
             AND e.provider = ?
             AND e.model = ?
             AND {_CURRENT_EMBEDDING_SQL}
            """,
            (provider, model),
        ).fetchone()
    return int(row["total"] or 0), int(row["ready"] or 0)


def _sha8(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _input_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pack_vector(vec: list[float] | np.ndarray) -> tuple[bytes, int]:
    """L2-normalize and pack a vector to little-endian float32 bytes."""
    arr = np.asarray(vec, dtype=np.float32)  # [D]
    if arr.ndim != 1 or arr.size == 0 or not np.isfinite(arr).all():
        raise ValueError("embedding vector must be a non-empty finite numeric sequence")
    norm = float(np.linalg.norm(arr))
    # A zero or underflowed norm cannot represent a cosine direction.
    # Reject the entire batch before any of its rows become ready.
    if not math.isfinite(norm) or norm == 0:
        raise ValueError("embedding vector norm must be finite and nonzero")
    arr = (arr / norm).astype("<f4")  # [D] / scalar -> [D]
    # Subnormal squared lengths can leave a non-unit result even with a
    # nonzero divisor. Apply the serving tolerance before publishing it.
    if abs(float(np.linalg.norm(arr)) - 1) > 1e-3:
        raise ValueError("invalid embedding norm after float32 normalization")
    return arr.tobytes(), arr.shape[0]


def unpack_vector(blob: bytes, dim: int) -> np.ndarray:
    return np.frombuffer(blob, dtype="<f4", count=dim)


def _validate_embedding_output(
    vectors: Iterable[Iterable[Any]],
    *,
    expected: int,
    expected_dim: int | None = None,
) -> tuple[list[list[float]], int]:
    """Return finite numeric vectors with exact request cardinality."""
    try:
        rows = list(vectors)
    except TypeError as exc:
        raise ValueError("embedding provider returned non-iterable output") from exc
    if len(rows) != expected:
        raise ValueError(
            f"embedding provider returned {len(rows)} vectors for {expected} inputs"
        )

    validated: list[list[float]] = []
    dim = expected_dim
    for index, row in enumerate(rows):
        if isinstance(row, (str, bytes)):
            raise ValueError(f"embedding vector {index} is not a numeric sequence")
        try:
            values = [float(value) for value in row]
        except (TypeError, ValueError) as exc:
            raise ValueError(f"embedding vector {index} contains non-numeric values") from exc
        if not values:
            raise ValueError(f"embedding vector {index} is empty")
        if not all(math.isfinite(value) for value in values):
            raise ValueError(f"embedding vector {index} contains non-finite values")
        if dim is None:
            dim = len(values)
        elif len(values) != dim:
            raise ValueError(
                f"embedding vector {index} dimension {len(values)} does not match expected dimension {dim}"
            )
        validated.append(values)
    if dim is None:
        raise ValueError("embedding provider returned no vectors")
    return validated, dim


def _chunk_config(search_config: dict) -> dict:
    cfg = dict((search_config or {}).get("chunking") or {})
    return {
        "target_tokens": int(cfg.get("target_tokens", 256)),
        "max_tokens": int(cfg.get("max_tokens", 384)),
        "overlap_tokens": int(cfg.get("overlap_tokens", 48)),
        "min_tokens": int(cfg.get("min_tokens", 32)),
    }


def materialize_chunks(db_path: Path, search_config: dict | None = None) -> ChunkResult:
    """Chunk every search document into ``search_chunks`` (content-addressed)."""
    params = _chunk_config(search_config or {})
    docs = db.list_search_documents(db_path)
    rows: list[tuple] = []
    for doc in docs:
        body = "\n".join(part for part in (doc.get("title") or "", doc.get("body") or "") if part).strip()
        chunks = chunk_text(body, **params)
        span_ids = (doc.get("provenance") or {}).get("source_span_ids") or []
        for index, chunk in enumerate(chunks):
            ihash = _input_hash(chunk.text)
            chunk_id = f"CHK-{doc['doc_id']}-{index}-{_sha8(ihash)}"
            rows.append(
                (
                    chunk_id,
                    doc["doc_id"],
                    doc["record_type"],
                    doc["record_id"],
                    index,
                    chunk.char_start,
                    chunk.char_end,
                    chunk.text,
                    ihash,
                    json.dumps([str(s) for s in span_ids]),
                    json.dumps({"dependency_hash": doc.get("dependency_hash", "")}),
                )
            )
    if rows:
        with db.connect(db_path) as conn:
            conn.execute("CREATE TEMP TABLE current_search_chunks(chunk_id TEXT PRIMARY KEY)")
            conn.executemany(
                "INSERT INTO current_search_chunks(chunk_id) VALUES (?)",
                [(row[0],) for row in rows],
            )
            conn.executemany(
                """
                INSERT INTO search_chunks
                    (chunk_id, doc_id, record_type, record_id, chunk_index, char_start,
                     char_end, text, input_hash, source_span_ids, provenance_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chunk_id) DO UPDATE SET
                    doc_id = excluded.doc_id,
                    record_type = excluded.record_type,
                    record_id = excluded.record_id,
                    chunk_index = excluded.chunk_index,
                    char_start = excluded.char_start,
                    char_end = excluded.char_end,
                    text = excluded.text,
                    input_hash = excluded.input_hash,
                    source_span_ids = excluded.source_span_ids,
                    provenance_json = excluded.provenance_json
                """,
                rows,
            )
            conn.execute(
                "DELETE FROM search_chunks "
                "WHERE NOT EXISTS ("
                "SELECT 1 FROM current_search_chunks c "
                "WHERE c.chunk_id = search_chunks.chunk_id"
                ")"
            )
            conn.execute("DROP TABLE current_search_chunks")
    else:
        with db.connect(db_path) as conn:
            conn.execute("DELETE FROM search_chunks")
    db.set_index_meta(db_path, "search_chunk_count", str(len(rows)))
    return ChunkResult(documents=len(docs), chunks=len(rows))


def embed_corpus(
    db_path: Path,
    embedder: Embedder | None,
    *,
    batch_size: int = 32,
) -> EmbedResult:
    """Embed chunks missing a ready vector for the embedder's provider/model."""
    if embedder is None:
        db.set_index_meta(db_path, "search_embed_fingerprint", "")
        return EmbedResult(degraded=True, warning="no embedder configured (FTS5-only)")

    fingerprint = embedder.fingerprint
    # Read the chunk, its document and its vector metadata in one snapshot.
    # Even a superseded ready row pins this model's dimensionality. Loading
    # every stored vector blob to identify missing chunks is unnecessary.
    pending: list[sqlite3.Row] = []
    existing_dims: set[int] = set()
    skipped = failures = 0
    with db.connect(db_path) as conn:
        # Check provenance only once per chunk, even for reusable vectors.
        _register_chunk_check(conn)
        rows = conn.execute(
            f"""SELECT c.chunk_id, c.doc_id, c.text, c.input_hash, d.dependency_hash,
                       e.dim, ({_CURRENT_CHUNK_SQL}) AS current_chunk,
                       ({_MATCHING_VECTOR_SQL}) AS matching_vector
                FROM search_chunks c JOIN search_documents d ON d.doc_id = c.doc_id
                LEFT JOIN search_embeddings e ON e.chunk_id = c.chunk_id
                  AND e.provider = ? AND e.model = ? AND e.status = 'ready'
                ORDER BY c.doc_id, c.chunk_index""",
            (embedder.provider, embedder.model),
        )
        for row in rows:
            if row["dim"] is not None:
                existing_dims.add(int(row["dim"]))
            if not row["current_chunk"]:
                failures += 1
            elif row["matching_vector"]:
                skipped += 1
            else:
                pending.append(row)

    embedded = 0
    expected_dim = next(iter(existing_dims)) if len(existing_dims) == 1 else None
    warning = "stale chunk dependencies; run `wiki reindex --embed`" if failures else ""
    if len(existing_dims) > 1:
        failures += len(pending)
        warning = (
            "embedding failed: existing embeddings have mixed dimensions; "
            "run `wiki reindex --embed` after clearing stale provider rows"
        )
        pending = []
    for start in range(0, len(pending), batch_size):
        batch = pending[start : start + batch_size]
        try:
            vectors, batch_dim = _validate_embedding_output(  # [B, D]
                embedder.embed([r["text"] for r in batch]),
                expected=len(batch),
                expected_dim=expected_dim,
            )
            # An invalid first batch must not constrain subsequent batches.
            packed_vectors = [pack_vector(vector) for vector in vectors]
            expected_dim = batch_dim
        except Exception as exc:  # transport / model failure → degrade
            failures += len(batch)
            warning = f"embedding failed: {exc}"
            continue
        # Inference can outlive a document revision. Each conditional insert
        # validates the exact input inside the batch's single write transaction.
        # A replaced or deleted chunk selects no rows and cannot overwrite a
        # newer vector. A database error rolls back the entire batch.
        with db.connect(db_path) as conn:
            _register_chunk_check(conn)
            written = conn.executemany(
                f"""INSERT OR REPLACE INTO search_embeddings
                        (chunk_id, provider, model, dim, vector, input_hash, dependency_hash,
                         status, error, updated_at)
                    SELECT c.chunk_id, ?, ?, ?, ?, c.input_hash, d.dependency_hash, 'ready', '', ?
                    FROM search_chunks c JOIN search_documents d ON d.doc_id = c.doc_id
                    WHERE c.chunk_id = ? AND c.doc_id = ? AND c.input_hash = ? AND c.text = ?
                      AND d.dependency_hash = ? AND ({_CURRENT_CHUNK_SQL})""",
                [(embedder.provider, embedder.model, dim, blob, db._now_iso(),
                  row["chunk_id"], row["doc_id"], row["input_hash"], row["text"], row["dependency_hash"])
                 for row, (blob, dim) in zip(batch, packed_vectors)],
            ).rowcount
        embedded += written
        if written < len(batch):
            failures += len(batch) - written
            warning = "chunks changed during embedding; run `wiki reindex --embed`"

    db.set_index_meta(db_path, "search_embed_fingerprint", fingerprint if embedded or skipped else "")
    db.set_index_meta(db_path, "search_embedded_count", str(embedded + skipped))
    return EmbedResult(
        embedded=embedded,
        skipped=skipped,
        failures=failures,
        degraded=bool(failures and not (embedded or skipped)),
        warning=warning,
        fingerprint=fingerprint,
    )
