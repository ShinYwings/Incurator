"""P6: brute-force NumPy cosine KNN over chunk embeddings (v0.3.2).

At personal-KB scale (hundreds–low-tens-of-thousands of chunks) a single
matrix-multiply by the normalized query vector is <50 ms and needs no ANN index
or extra dependency. Vectors are stored L2-normalized (see ``embedding.pack_vector``)
so cosine reduces to a dot product. Results collapse to the best chunk per
document; ``sqlite-vec`` is the documented accelerator only past ~50k chunks.
"""

from __future__ import annotations

import math
import os
import sqlite3
import stat
import subprocess
import warnings
from collections.abc import Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from threading import Event

import numpy as np

from .. import constants, db
from ..db._entities import _CURRENT_EMBEDDING_SQL, _register_chunk_check

__all__ = ["VectorCompatibilityError", "VectorHit", "vector_search"]


class VectorCompatibilityError(ValueError):
    """Vector index/query dimensions are incompatible for cosine search."""


@dataclass(frozen=True)
class VectorHit:
    doc_id: str
    chunk_id: str
    record_type: str
    score: float  # cosine similarity in [-1, 1]; higher = better
    rank: int  # 1-based; lower = better


@dataclass(frozen=True)
class _Projection:
    # Keep dimensions and individual byte lengths until the caller has
    # accepted this snapshot. A stale worker may read an incompatible row.
    rows: list[tuple[str, int, int, str, str]]
    buffer: bytes  # [N * D * 4] little-endian bytes when valid


def _read_rows(conn: sqlite3.Connection, provider: str, model: str) -> _Projection:
    # Both paths must retain SQLite's row order. Equal cosine scores keep
    # the first matching chunk, then the first encountered document.
    _register_chunk_check(conn)
    cursor = conn.execute(
        "SELECT e.chunk_id, e.dim, e.vector, c.doc_id, c.record_type "
        "FROM search_embeddings e JOIN search_chunks c ON e.chunk_id = c.chunk_id "
        "JOIN search_documents d ON d.doc_id = c.doc_id "
        f"WHERE e.provider = ? AND e.model = ? AND {_CURRENT_EMBEDDING_SQL}",
        (provider, model),
    )
    # Copy each BLOB directly into the one backing store while its tuple
    # is alive. Keeping the original SQLite rows until a later bytes.join
    # would materialize two complete copies of the corpus at peak.
    # Return the same immutable bytes layout as bytes.join. A bytearray
    # changes alignment and can change the BLAS reduction on Apple CPUs.
    buffer = BytesIO()

    def collect(_cursor: sqlite3.Cursor, row: tuple) -> tuple[str, int, int, str, str]:
        chunk, dim, blob, doc, family = row
        if not isinstance(blob, bytes) or not isinstance(dim, int):
            return chunk, 0, -1, doc, family
        buffer.write(blob)
        return chunk, dim, len(blob), doc, family

    cursor.row_factory = collect
    return _Projection(cursor.fetchall(), buffer.getvalue())


def _read_ahead(path: Path, info: os.stat_result) -> None:
    # The scattered overflow pages of a large vector index cost more to
    # fault individually than a sequential pass during CPU encoding. Keep
    # this bounded to regular local state files on the startup volume.
    if (not path.is_absolute() or path.name != constants.STATE_DB
            or not stat.S_ISREG(info.st_mode) or not (64 << 20) <= info.st_size <= (512 << 20)):
        return
    try:
        if info.st_dev != Path("/").stat().st_dev or path.resolve(strict=True) != path:
            return
        # Closing a second descriptor in this process can drop SQLite's
        # POSIX locks. Isolate the read and discard every byte. Only the
        # normal SQLite query below supplies evidence, including WAL rows.
        subprocess.run(
            ["/usr/bin/head", "-c", str(info.st_size), str(path)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={}, timeout=1, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return  # A failed hint leaves the authoritative read unchanged.


def _read_during_encode(
    path: Path, provider: str, model: str, encoded: Event, read_ahead: bool,
) -> _Projection | None:
    # data_version detects another connection's commit only when compared
    # on the same handle. A replacement DB has a separate counter, so verify
    # file identity as well. Exhaust the cursor BEFORE waiting: no transaction
    # or WAL snapshot spans the remaining CPU inference.
    original = path.stat()
    if read_ahead:
        if not encoded.is_set():
            _read_ahead(path, original)
        # The hint can outlast the encoder. Let the caller read once for
        # a valid vector, or avoid scanning at all if encoding failed.
        if encoded.is_set():
            return None
    try:
        with db.connect(path) as conn:
            before = conn.execute("PRAGMA data_version").fetchone()[0]
            rows = _read_rows(conn, provider, model)
            encoded.wait()
            after = conn.execute("PRAGMA data_version").fetchone()[0]
            if before == after and os.path.samestat(original, path.stat()):
                return rows
    except sqlite3.OperationalError:
        # An early lock may be gone by the ordinary read boundary. Discard
        # this attempt just like an invalidated projection. The caller's one
        # authoritative read remains outside this handler and can fail loudly.
        return None
    return None


@contextmanager
def _overlap_read(
    path: Path, provider: str, model: str, read_ahead: bool,
) -> Iterator[Future[_Projection | None] | None]:
    # Only index reads move to the worker. The caller keeps ownership of its
    # native model and must release the worker even on a failed embedding.
    encoded = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            pending = pool.submit(_read_during_encode, path, provider, model, encoded, read_ahead)
        except RuntimeError:  # Thread startup unavailable: retain synchronous retrieval.
            pending = None
        try:
            yield pending
        finally:
            encoded.set()


def vector_search(
    db_path: Path,
    query_vec,
    *,
    provider: str,
    model: str,
    families: set[str] | None = None,
    limit: int = 50,
) -> list[VectorHit]:
    """Return the best-matching documents for ``query_vec`` by cosine similarity."""
    q = np.asarray(query_vec, dtype=np.float32)  # [D]
    if q.size == 0:
        return []
    with db.connect(db_path) as conn:
        rows = _read_rows(conn, provider, model)
    return _rank_rows(rows, q, families, limit)


def _rank_rows(
    projection: _Projection, query_vec, families: set[str] | None, limit: int,
    *, diagnostics: list[str] | None = None, sources: dict[str, str] | None = None,
) -> list[VectorHit]:
    # Compute exactly the same float32 cosine on both paths. The engine's
    # embedding validator already rejects an empty query before scoring.
    q = np.asarray(query_vec, dtype=np.float32)  # [D]
    norm = float(np.linalg.norm(q))
    if q.ndim != 1 or not math.isfinite(norm) or norm == 0:
        raise VectorCompatibilityError("query vector must have a finite nonzero float32 norm")
    q = q / norm  # [D] / scalar
    # Near float32 underflow a nonzero squared norm can round so far
    # that the resulting direction would permit a cosine above one.
    if abs(float(np.linalg.norm(q)) - 1) > 1e-3:
        raise VectorCompatibilityError("invalid query norm after float32 normalization")
    if not projection or not projection.rows:
        return []

    rows = projection.rows
    dims = {row[1] for row in rows}
    if len(dims) != 1:
        raise VectorCompatibilityError(
            f"search embeddings have mixed dimensions: {sorted(dims)}"
        )
    dim = next(iter(dims))
    if dim != q.shape[0]:
        raise VectorCompatibilityError(
            f"query dimension {q.shape[0]} does not match index dimension {dim}"
        )
    for chunk, _, length, _, _ in rows:
        if length != dim * 4:
            raise VectorCompatibilityError(
                f"embedding blob for {chunk} does not match dimension {dim}"
            )

    # Validate numeric rows without changing the shape or order of the
    # float32 product. Repacking the valid subset could change rounding on
    # a tie. A zero vector can otherwise outrank every negative cosine.
    mat = np.frombuffer(projection.buffer, dtype="<f4").reshape(len(rows), dim)  # [N, D]
    with np.errstate(invalid="ignore", over="ignore"):
        norms = np.sqrt(np.einsum("ij,ij->i", mat, mat))  # [N, D] x [N, D] -> [N]
        sims = mat @ q  # [N, D] @ [D] -> [N]
    valid = (np.abs(norms - 1) <= 1e-3) & np.isfinite(sims)  # [N]
    # Count only eligible numerical failures. A valid row in an unrelated
    # family cannot turn a failed lookup into an apparently clean miss.
    invalid = 0
    best: dict[str, tuple[float, str, str]] = {}
    for i, (chunk, _, _, doc_id, record_type) in enumerate(rows):
        if families and record_type not in families:
            continue
        if not valid[i]:
            invalid += 1
            continue
        score = float(sims[i])
        current = best.get(doc_id)
        if current is None or score > current[0]:
            best[doc_id] = (score, chunk, record_type)

    if invalid and not best:
        raise VectorCompatibilityError("all eligible stored vectors have invalid norms or scores")
    if invalid:
        # Expansion can visit the same rows multiple times. Keep one
        # nonfatal warning per count without discarding usable neighbors.
        message = f"vector_partial: skipping {invalid} invalid stored vectors"
        if diagnostics is None:
            warnings.warn(message, RuntimeWarning, stacklevel=2)
        elif message not in diagnostics:
            diagnostics.append(message)

    ranked = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)
    if sources is not None:
        # Preserve the raw top-k. A section can only borrow the best chunk
        # of another eligible source document from this same cosine pass.
        sources.update((doc, chunk) for doc, (_, chunk, kind) in ranked if kind == "source_span")
    return [
        VectorHit(doc_id=doc_id, chunk_id=chunk_id, record_type=record_type, score=score, rank=i)
        for i, (doc_id, (score, chunk_id, record_type)) in enumerate(ranked[:limit], start=1)
    ]
