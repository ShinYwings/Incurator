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
# Older indexes emitted the contents of a fenced display twice. A second
# record in the same section and page is not independent math evidence.
_FIELDS = """s.id, s.section_title, s.relpath, s.content_hash, s.text_preview,
             src.relpath AS current_path, d.body,
             EXISTS (
                 SELECT 1 FROM source_spans code
                 LEFT JOIN search_documents doc ON doc.record_type='source_span'
                   AND doc.record_id=code.id AND doc.source_id=s.source_id
                 WHERE code.source_id=s.source_id AND code.span_type='code'
                   AND code.toc_id IS s.toc_id AND code.section_title IS s.section_title
                   AND code.page_number IS s.page_number
                   AND instr(collapsed(coalesce(doc.body, code.text_preview)), collapsed(d.body))>0
             ) AS in_code"""
_MAX_CHARS = 900
_ANNOTATION = re.compile(r"\\(?:text[a-z]*|mbox|operatorname|label|tag)\*?\s*\{(?:[^{}]|\{[^{}]*\})*\}")


def _usable(row: sqlite3.Row, policy: CurationPolicy | None) -> bool:
    path = normalize_relpath(row["current_path"])
    return bool(path and normalize_relpath(row["relpath"]) == path
                and (policy is None or policy.allows_source(path))
                and row["body"] and not row["in_code"] and _current(dict(row)))


def _item(row: sqlite3.Row, text: str, label: str) -> EvidenceItem:
    return EvidenceItem(
        id=row["id"], kind="search_hit", source_span_ids=[row["id"]], text=text,
        title=f"{label} — {row['section_title'] or row['current_path']}",
    )


def _expressions(text: str, *, symbols: bool = False) -> dict[tuple[str, ...], str]:
    # Exclude annotations on both sides of a symbol lookup. For exact claim
    # matching retain textual operands, and always display the original TeX.
    ignored = _ANNOTATION if symbols else _TAG
    return {_tokens(ignored.sub("", m["math"])): m[0] for m in _REGIONS.finditer(text) if m["math"]}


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
    text = re.sub(r"(?<!\S)-\S+", " ", text)
    text = re.sub(r"(?<=[가-힣]{2})(?:에서|으로|[은는이가을를와과의에])\b", "", text)
    return set(re.findall(r"[a-z]{3,}|[가-힣]{2,}", text)) - {
        "the", "and", "for", "how", "what", "why", "with", "can", "does", "are", "from",
        "this", "that", "explain", "formula", "equation", "어떻게", "수식", "설명", "알려줘", "설명해줘",
    }


def _section(
    conn: sqlite3.Connection, hit: SearchHit, policy: CurationPolicy | None, overlap: int,
) -> list[EvidenceItem] | None:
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
    # A prose-only overview may precede a separately matched paragraph.
    # An ambiguous or stale equation group, however, ends expansion.
    if not rows:
        return None
    if len(rows) > 16:
        return []
    anchor = rows[0]
    if (normalize_relpath(anchor["anchor_path"]) != normalize_relpath(anchor["current_path"])
            or not _current({"body": hit.full_content, "text_preview": anchor["anchor_preview"],
                             "content_hash": anchor["anchor_hash"]})):
        return []
    if any(not _usable(row, policy) or not _REGIONS.fullmatch(row["body"])
           or not row["body"].startswith("$$") for row in rows):
        return []
    # Prefer a unique symbol in the prose. A short derivation can also be
    # useful as a complete group when three distinct subject terms agree.
    # Keep room for other passages in the provider's twelve visible items.
    if len(rows) > 3:
        symbols = [t for t in _expressions(hit.full_content, symbols=True) if len(t) >= 3 and "_" in t]
        selected = [row for row in rows if any(
            _is_formula_subsequence(symbol, expr)
            for expr in _expressions(row["body"], symbols=True) for symbol in symbols
        )]
        if len(selected) == 1:
            rows = selected
        elif overlap < 3 or len(rows) > 8:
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
        # A short indexed preview collapses whitespace. A longer containing
        # fence may retain the original line breaks and indentation.
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        supported = _supported(conn, hits[:8], policy)
        if supported:
            return "supported", supported
        # A broad match on the translation can precede the paragraph that
        # also answers the original question. Rank only the section anchors,
        # retaining the native order for ties and the original search hits.
        terms = _terms(raw) | _terms(request.working_query[-8192:])
        anchors = [
            (len(terms & _terms(h.full_content)), h) for h in hits[:8]
            if h.record_type == "source_span" and h.source_span_ids == [h.docid]
        ]
        for overlap, hit in sorted(anchors, key=lambda pair: -pair[0])[:3]:
            if overlap >= 2 and (group := _section(conn, hit, policy, overlap)) is not None:
                return "section", group
    return "", []
