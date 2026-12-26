"""P6: brute-force NumPy cosine KNN over chunk embeddings (v0.3.2).

At personal-KB scale (hundreds–low-tens-of-thousands of chunks) a single
matrix-multiply by the normalized query vector is <50 ms and needs no ANN index
or extra dependency. Vectors are stored L2-normalized (see ``embedding.pack_vector``)
so cosine reduces to a dot product. Results collapse to the best chunk per
document; ``sqlite-vec`` is the documented accelerator only past ~50k chunks.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .. import db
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
    q = np.asarray(query_vec, dtype=np.float32)
    if q.size == 0:
        return []
    norm = float(np.linalg.norm(q)) or 1.0
    q = q / norm

    with db.connect(db_path) as conn:
        _register_chunk_check(conn)
        rows = conn.execute(
            "SELECT e.chunk_id, e.dim, e.vector, c.doc_id, c.record_type "
            "FROM search_embeddings e JOIN search_chunks c ON e.chunk_id = c.chunk_id "
            "JOIN search_documents d ON d.doc_id = c.doc_id "
            f"WHERE e.provider = ? AND e.model = ? AND {_CURRENT_EMBEDDING_SQL}",
            (provider, model),
        ).fetchall()
    if not rows:
        return []

    dims = {int(row["dim"]) for row in rows}
    if len(dims) != 1:
        raise VectorCompatibilityError(
            f"search embeddings have mixed dimensions: {sorted(dims)}"
        )
    dim = next(iter(dims))
    if dim != q.shape[0]:
        raise VectorCompatibilityError(
            f"query dimension {q.shape[0]} does not match index dimension {dim}"
        )
    for row in rows:
        if len(row["vector"]) != dim * 4:
            raise VectorCompatibilityError(
                f"embedding blob for {row['chunk_id']} does not match dimension {dim}"
            )

    mat = np.frombuffer(b"".join(r["vector"] for r in rows), dtype="<f4").reshape(len(rows), dim)
    sims = mat @ q  # all normalized → cosine

    # collapse to the single best chunk per document
    best: dict[str, tuple[float, str, str]] = {}
    for i, row in enumerate(rows):
        doc_id = row["doc_id"]
        record_type = row["record_type"]
        if families and record_type not in families:
            continue
        score = float(sims[i])
        current = best.get(doc_id)
        if current is None or score > current[0]:
            best[doc_id] = (score, row["chunk_id"], record_type)

    ranked = sorted(best.items(), key=lambda kv: kv[1][0], reverse=True)[:limit]
    return [
        VectorHit(doc_id=doc_id, chunk_id=chunk_id, record_type=record_type, score=score, rank=i)
        for i, (doc_id, (score, chunk_id, record_type)) in enumerate(ranked, start=1)
    ]
