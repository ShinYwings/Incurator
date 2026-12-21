"""Bounded L1 evidence for a local question without a literal reference."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..pipeline.claim_support import _is_formula_subsequence
from ..search import SearchHit
from ..source_identity import normalize_relpath
from .literal import _LINK, _current
from .models import EvidenceItem, QueryRequest
from .notation import _REGIONS, _TAG, _tokens, has_notation

# Only indexed source text can accompany a result. A missing or mismatched
# row remains visible to the uniqueness check for an entire section.
_SPANS = """
    FROM source_spans s JOIN sources src ON src.id=s.source_id
    LEFT JOIN search_documents d ON d.record_type='source_span'
        AND d.record_id=s.id AND d.source_id=s.source_id
"""
_FIELDS = """s.id, s.section_title, s.relpath, s.content_hash, s.text_preview,
             src.relpath AS current_path, d.body"""
_MAX_CHARS = 900


def _usable(row: sqlite3.Row, policy: CurationPolicy | None) -> bool:
    path = normalize_relpath(row["current_path"])
    return bool(path and normalize_relpath(row["relpath"]) == path
                and (policy is None or policy.allows_source(path))
                and row["body"] and _current(dict(row)))


def _item(row: sqlite3.Row, text: str, label: str) -> EvidenceItem:
    return EvidenceItem(
        id=row["id"], kind="search_hit", source_span_ids=[row["id"]], text=text,
        title=f"{label} — {row['section_title'] or row['current_path']}",
    )


def _expressions(text: str) -> dict[tuple[str, ...], str]:
    # A label is metadata. Preserve the original delimiters and label for
    # display while comparing the operands and operators in their exact order.
    return {_tokens(_TAG.sub("", m["math"])): m[0] for m in _REGIONS.finditer(text) if m["math"]}


def _supported(
    conn: sqlite3.Connection, hits: list[SearchHit], policy: CurationPolicy | None,
) -> list[EvidenceItem]:
    claims = {
        h.docid: h for h in hits if h.record_type == "knowledge_unit"
        and h.support_status == "verified" and h.formula_status == "preserved_in_text"
        and 0 < len(h.source_span_ids) <= 16
    }
    if not claims:
        return []
    # A contextual support can describe unrelated math. Recheck the actual
    # primary/formula edge and authoritative generation before trusting it.
    marks = ",".join("?" for _ in claims)
    rows = conn.execute(
        f"""SELECT {_FIELDS}, k.id AS unit, k.statement, k.source_span_ids
            {_SPANS}
            JOIN claim_supports c ON c.source_span_id=s.id AND c.evidence_hash=s.content_hash
            JOIN knowledge_units k ON k.id=c.knowledge_unit_id AND k.source_id=s.source_id
            JOIN compiler_generations g ON g.id=k.generation_id AND g.source_id=s.source_id
            WHERE k.id IN ({marks}) AND g.status='authoritative' AND k.retired_at IS NULL
              AND k.support_status='verified' AND k.formula_status='preserved_in_text'
              AND c.support_status='verified' AND c.support_role IN ('primary','formula')
              AND s.span_type <> 'code' ORDER BY s.id LIMIT 128""", tuple(claims),
    )
    found: dict[str, EvidenceItem] = {}
    for row in rows:
        hit = claims[row["unit"]]
        if (not _usable(row, policy) or row["statement"].strip() != hit.full_content.strip()
                or row["id"] not in hit.source_span_ids
                or json.loads(row["source_span_ids"]) != hit.source_span_ids):
            continue
        cited = _expressions(hit.full_content)
        for tokens, text in _expressions(row["body"]).items():
            if len(tokens) >= 3 and tokens in cited and len(text) <= _MAX_CHARS:
                found.setdefault(hit.docid, _item(row, text, "Source equation"))
                break
    # Keep the parent's rank, never the database's row order.
    result = [found[uid] for uid in claims if uid in found][:2]
    return result[:1] if sum(len(it.text) for it in result) > _MAX_CHARS else result


def _terms(text: str) -> set[str]:
    # Require overlap in the paragraph itself. Headings shared by many
    # unrelated sections and generic question words make poor selectors.
    text = _REGIONS.sub(" ", normalize_relpath(text).lower())
    text = re.sub(r"(?<=[가-힣]{2})(?:에서|으로|[은는이가을를와과의에])\b", "", text)
    return set(re.findall(r"[a-z]{3,}|[가-힣]{2,}", text)) - {
        "the", "and", "for", "how", "what", "why", "with", "can", "does", "are", "from",
        "this", "that", "explain", "formula", "equation", "어떻게", "수식", "설명", "알려줘", "설명해줘",
    }


def _section(
    conn: sqlite3.Connection, hit: SearchHit, policy: CurationPolicy | None,
) -> list[EvidenceItem]:
    # Select a small complete group from one source, section and page.
    # Do not guess adjacency from insertion order or let a stale row make
    # a multi-equation group appear unique.
    rows = conn.execute(
        f"""SELECT {_FIELDS}, a.relpath AS anchor_path, a.content_hash AS anchor_hash,
                   a.text_preview AS anchor_preview
            {_SPANS}
            JOIN source_spans a ON a.source_id=s.source_id AND a.toc_id=s.toc_id
             AND a.section_title IS s.section_title AND a.page_number IS s.page_number
            WHERE a.id=? AND a.span_type='paragraph' AND a.toc_id<>''
              AND src.file_type='md' AND s.span_type='equation'
            ORDER BY s.id LIMIT 17""", (hit.docid,),
    ).fetchall()
    if not rows or len(rows) > 16:
        return []
    anchor = rows[0]
    if (normalize_relpath(anchor["anchor_path"]) != normalize_relpath(anchor["current_path"])
            or not _current({"body": hit.full_content, "text_preview": anchor["anchor_preview"],
                             "content_hash": anchor["anchor_hash"]})):
        return []
    if any(not _usable(row, policy) or not _REGIONS.fullmatch(row["body"])
           or not row["body"].startswith("$$") for row in rows):
        return []
    # A large section needs a selector from the *prose*, e.g. r_i.
    # Require a unique ordered match. A single letter is too broad.
    if len(rows) > 3:
        symbols = [t for t in _expressions(hit.full_content) if len(t) >= 3 and "_" in t]
        rows = [row for row in rows if any(
            _is_formula_subsequence(symbol, expr)
            for expr in _expressions(row["body"]) for symbol in symbols
        )]
        if len(rows) != 1:
            return []
    if sum(len(row["body"]) for row in rows) > _MAX_CHARS:
        return []
    return [_item(row, row["body"], "Section equation candidate") for row in rows]


def natural_equations(
    path: Path, request: QueryRequest, hits: list[SearchHit], policy: CurationPolicy | None,
) -> tuple[str, list[EvidenceItem]]:
    """Expand scoped hits once, without changing literal or semantic ranking."""
    raw = request.question[-8192:]
    if not hits or _LINK.search(raw) or has_notation(raw):
        return "", []
    with db.connect(path) as conn:
        supported = _supported(conn, hits[:8], policy)
        if supported:
            return "supported", supported
        terms = _terms(raw + "\n" + request.working_query[-8192:])
        for hit in hits[:3]:
            if (hit.record_type == "source_span" and hit.source_span_ids == [hit.docid]
                    and len(terms & _terms(hit.full_content)) >= 2):
                return "section", _section(conn, hit, policy)
    return "", []
