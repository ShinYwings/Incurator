"""Let a dense prose neighbor support the low-cosine math in its own section."""

from __future__ import annotations

import sqlite3
from itertools import islice
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..search import SearchHit
from ..source_identity import normalize_relpath
from . import natural
from .lexical import LexicalQuery
from .literal import _LINK
from .notation import _register_code_guard, has_notation


def concepts(question: str, parsed: LexicalQuery | None) -> set[str]:
    # Reuse local Search's bilingual concepts only to check dense nominations.
    # Do not silently drop a constraint from the start of an oversized query.
    if (not parsed or not parsed.is_cjk or parsed.excludes or parsed.phrases
            or len(question) > 8192 or _LINK.search(question) or has_notation(question)):
        return set()
    raw = natural._ENDING.sub("", normalize_relpath(question))
    if not 3 <= sum("가" <= t[0] <= "힣" for t in natural._terms(raw)) <= 64:
        return set()
    return natural._concepts(raw)


def _paragraphs(
    conn: sqlite3.Connection, neighbors: list[str], terms: set[str], policy: CurationPolicy | None,
) -> list[tuple[sqlite3.Row, int]]:
    # Only consider embedded Markdown paragraphs in descending cosine order.
    # A heading may corroborate two concepts, never repeat one for extra credit.
    marks = ",".join("?" for _ in neighbors)
    rows = conn.execute(
        f"""SELECT {natural._FIELDS}, d.doc_id, s.source_id, s.toc_id, s.page_number
            {natural._SOURCES} {natural._DOCUMENT}
            WHERE d.doc_id IN ({marks}) AND src.file_type='md' AND s.toc_id<>''
              AND s.span_type='paragraph'""", neighbors,
    )
    by_id = {row["doc_id"]: row for row in rows}
    candidates = []
    for doc in neighbors:
        row = by_id.get(doc)
        if not row or not row["section_title"] or row["in_code"] or not row["body"]:
            continue
        if policy and (policy.source_include or policy.source_exclude):
            # The final scope filter rejects historical paths. Do not let
            # them occupy a nomination slot or evict a current result.
            path = normalize_relpath(row["current_path"])
            if path != normalize_relpath(row["relpath"]) or not policy.allows_source(path):
                continue
        matched = terms & natural._concepts(row["body"])
        if len(matched) >= 3 or (len(matched) == 2 and (terms - matched) & natural._concepts(row["section_title"])):
            candidates.append((row, len(matched)))
            if len(candidates) == 8:
                break
    return candidates


def sections(
    path: Path, sources: dict[str, str], terms: set[str], policy: CurationPolicy | None,
) -> list[list[str]]:
    """Return at most two current groups in order of their dense anchors."""
    from .evidence import _moved_passages

    if not sources:
        return []
    groups = []
    seen = set()
    with db.connect(path) as conn:
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        # Search source neighbors separately so other families cannot exhaust
        # the budget. Bound structural verification and moved-file reads too.
        candidates = _paragraphs(conn, list(islice(sources, 512)), terms, policy)
        changed = [row["id"] for row, _ in candidates
                   if normalize_relpath(row["relpath"]) != normalize_relpath(row["current_path"])]
        moved: dict = {}
        if changed:
            from ..pipeline.compile import _paths_from_state_db

            try:
                paths = _paths_from_state_db(path)
            except RuntimeError:
                # An isolated index cannot prove a moved passage.
                pass
            else:
                if paths.state_db.resolve() == path.resolve():
                    moved = _moved_passages(paths, changed, policy)
        for row, overlap in candidates:
            section = (row["source_id"], row["toc_id"], row["section_title"], row["page_number"])
            if section in seen or not natural._usable(row, policy, moved):
                continue
            hit = SearchHit(full_path=row["current_path"], docid=row["id"], full_content=row["body"])
            displays = natural._section(conn, hit, policy, overlap, moved)
            if not displays:
                continue
            # Each display needs its own valid vector from this pass, even
            # when an older index used a noncanonical document identifier.
            ids = [item.id for item in displays]
            docs = dict(conn.execute(
                f"""SELECT record_id, doc_id FROM search_documents WHERE record_type='source_span'
                    AND source_id=? AND record_id IN ({','.join('?' for _ in ids)})""",
                (row["source_id"], *ids),
            ))
            if len(docs) != len(ids) or any(doc not in sources for doc in docs.values()):
                continue
            seen.add(section)
            groups.append([row["doc_id"], *(docs[sid] for sid in ids)])
            if len(groups) == 2:
                break
    return groups
