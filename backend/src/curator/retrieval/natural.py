"""Bounded L1 evidence for a local question without a literal reference."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..db._entities import _loads_list, _supported_relations
from ..pipeline.claim_support import _is_formula_subsequence
from ..search import SearchHit
from ..source_identity import normalize_relpath
from .literal import _LINK, _current
from .models import EvidenceItem, QueryRequest
from .notation import _register_code_guard, _REGIONS, _TAG, _tokens, has_notation

# Only indexed source text can accompany a result. A missing or mismatched
# row remains visible to the uniqueness check for an entire section.
_SOURCES = "FROM source_spans s JOIN sources src ON src.id=s.source_id"
_DOCUMENT = """JOIN search_documents d ON d.record_type='source_span'
    AND d.record_id=s.id AND d.source_id=s.source_id"""
_SPANS = f"{_SOURCES} LEFT {_DOCUMENT}"
# Older indexes emitted the contents of a fenced display twice. A second
# record in the same section and page is not independent math evidence.
_FIELDS = """s.id, CASE WHEN NOT file_only(d.provenance_json) THEN s.section_title END AS section_title,
             s.relpath, s.content_hash, s.text_preview,
             src.relpath AS current_path, d.body,
             projected_code(d.provenance_json) OR EXISTS (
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


def _usable(row: sqlite3.Row, policy: CurationPolicy | None, moved: dict[str, EvidenceItem]) -> bool:
    path = normalize_relpath(row["current_path"])
    proof = moved.get(row["id"])
    verified = proof and proof.locator and normalize_relpath(proof.locator.relpath or "") == path
    return bool(path and (normalize_relpath(row["relpath"]) == path or verified)
                and (policy is None or policy.allows_source(path))
                and row["body"] and not row["in_code"] and (verified or _current(dict(row))))


def _item(row: sqlite3.Row, text: str, label: str) -> EvidenceItem:
    return EvidenceItem(
        id=row["id"], kind="search_hit", source_span_ids=[row["id"]], text=text,
        title=f"{label} — {row['section_title'] or row['current_path']}",
    )


def interrupted_column(
    db_path: Path, anchor: EvidenceItem, policy: CurationPolicy | None,
) -> EvidenceItem | None:
    """Find an independent paragraph for an interrupted PDF column."""
    from ..pipeline.source_spans import classify_span_loss

    # A lower-case fragment followed by a new capitalized line is only
    # a nomination. A regular lower-case word wrap needs no second quote.
    # Match a long contiguous phrase, preserving case and punctuation.
    probes = []
    for split in re.finditer(r"\b[a-z]{2,}-(?=\r?\n[ \t]*[A-Z])", anchor.text):
        words = anchor.text[:split.end() - 1].split()[-8:]
        phrase = " ".join(words)
        if len(words) >= 6 and len(phrase) >= 32:
            probes.append(re.compile(r"(?<!\w)" + re.escape(phrase) + r"[a-z]+\b[^.!?]*[.!?]"))
    if not probes:
        return None

    # Both locators and original text must still agree with the registry.
    # Include the anchor itself and reject overflow rather than inferring
    # uniqueness from a truncated SQL result or from insertion order.
    with db.connect(db_path) as conn:
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        rows = conn.execute(
            f"""SELECT {_FIELDS} {_SPANS}
                JOIN source_spans a ON a.id=? AND s.source_id=a.source_id
                 AND s.page_number=a.page_number AND s.toc_id IS a.toc_id
                 AND s.section_title IS a.section_title
                WHERE src.file_type='pdf' AND a.page_number>0
                  AND (a.toc_id<>'' OR a.section_title<>'')
                  AND s.span_type='paragraph' AND NOT file_only(d.provenance_json)
                LIMIT 65""", (anchor.id,),
        ).fetchall()
    if len(rows) > 64:
        return None
    source = next((r for r in rows if r["id"] == anchor.id), None)
    if source is None or not _usable(source, policy, {}) or anchor.text not in source["body"]:
        return None
    for probe in probes:
        matches = [r for r in rows if r["id"] != anchor.id and r["body"]
                   and probe.search(" ".join(r["body"].split()))]
        if len(matches) != 1:
            continue
        row = matches[0]
        if len(row["body"]) <= 1200 and _usable(row, policy, {}) and not classify_span_loss(row["body"]):
            return _item(row, row["body"], "Same-page passage")
    return None


def _expressions(text: str, *, symbols: bool = False) -> dict[tuple[str, ...], str]:
    # Exclude annotations on both sides of a symbol lookup. For exact claim
    # matching retain textual operands, and always display the original TeX.
    ignored = _ANNOTATION if symbols else _TAG
    return {_tokens(ignored.sub("", m["math"])): m[0] for m in _REGIONS.finditer(text) if m["math"]}


def _supported(
    conn: sqlite3.Connection, hits: list[SearchHit], policy: CurationPolicy | None,
    moved: dict[str, EvidenceItem], *, displays_only: bool = False,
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
    constraint = "AND k.unit_type='equation' AND s.span_type='equation'" if displays_only else ""
    rows = conn.execute(
        f"""SELECT {_FIELDS}, k.id AS unit, k.statement, k.source_span_ids
            {_SPANS}
            JOIN claim_supports c ON c.source_span_id=s.id AND c.evidence_hash=s.content_hash
            JOIN knowledge_units k ON k.id=c.knowledge_unit_id AND k.source_id=s.source_id
            JOIN compiler_generations g ON g.id=k.generation_id AND g.source_id=s.source_id
            WHERE k.id IN ({marks}) AND g.status='authoritative' AND k.retired_at IS NULL
              AND k.support_status='verified' AND k.formula_status='preserved_in_text'
              AND c.support_status='verified' AND c.support_role IN ('primary','formula')
              AND s.span_type <> 'code' {constraint} ORDER BY s.id LIMIT 128""", tuple(claims),
    )
    found: dict[str, EvidenceItem] = {}
    for row in rows:
        hit = claims[row["unit"]]
        if (not _usable(row, policy, moved) or row["statement"].strip() != hit.full_content.strip()
                or row["id"] not in hit.source_span_ids
                or _loads_list(row["source_span_ids"]) != hit.source_span_ids):
            continue
        cited = _expressions(hit.full_content)
        proof = moved.get(row["id"])
        body = proof.text if proof else row["body"]
        if displays_only and (not body.startswith("$$") or not _REGIONS.fullmatch(body)):
            continue
        for tokens, text in _expressions(body).items():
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


def _graph(
    conn: sqlite3.Connection, hit: SearchHit, policy: CurationPolicy | None,
    moved: dict[str, EvidenceItem],
) -> list[EvidenceItem]:
    # A graph hit describes a subject. It can nominate its own sources,
    # never prove an equation or authorize a neighboring graph node.
    refs = hit.source_span_ids
    if not 0 < len(refs) <= 8 or len(set(refs)) != len(refs):
        return []
    if hit.record_type == "graph_entity":
        sql = """SELECT canonical_name AS title, description, source_span_ids FROM graph_entities
                 WHERE id=? AND resolution_state='canonical'
                   AND entity_type NOT IN ('vault_note','vault_asset','tag')"""
    else:
        sql = """SELECT a.canonical_name || ' ' || r.relation_type || ' ' || b.canonical_name AS title,
                        r.id, r.edge_class, r.description, r.source_span_ids FROM graph_relations r
                 JOIN graph_entities a ON a.id=r.source_entity_id AND a.resolution_state='canonical'
                 JOIN graph_entities b ON b.id=r.target_entity_id AND b.resolution_state='canonical'
                 WHERE r.id=? AND r.lifecycle_status='active' AND r.edge_class='extracted'"""
    row = conn.execute(sql, (hit.docid,)).fetchone()
    if not row:
        return []
    owner = dict(row)
    if hit.record_type == "graph_relation":
        # Match the materializer's supported proposition and fallback title.
        projected = _supported_relations(conn, [owner])
        if not projected:
            return []
        owner = projected[0]
        owner["description"] = owner["description"] or owner["title"]
    if (owner["title"].strip() != hit.title or owner["description"].strip() != hit.full_content
            or _loads_list(owner["source_span_ids"]) != refs):
        return []

    # A merged entity may cite many different notes. Require its entire
    # current citation set to resolve to one permitted Markdown section.
    marks = ",".join("?" for _ in refs)
    rows = conn.execute(
        f"""SELECT {_FIELDS}, s.source_id, s.span_type, s.toc_id, s.page_number {_SPANS}
            WHERE s.id IN ({marks}) AND src.file_type='md' AND s.toc_id<>''
              AND s.span_type IN ('paragraph','equation')""", refs,
    ).fetchall()
    # A second indexed copy of one display can numerically replace a filtered
    # citation. Every cited span must resolve exactly once before promotion.
    if len(rows) != len(refs) or {row["id"] for row in rows} != set(refs):
        return []
    sections = {(r["source_id"], r["toc_id"], r["section_title"], r["page_number"]) for r in rows}
    if len(sections) != 1 or any(not _usable(r, policy, moved) for r in rows):
        return []
    items = [
        _item(row, moved[row["id"]].text if row["id"] in moved else row["body"], "Graph equation candidate")
        for row in rows if row["span_type"] == "equation"
    ]
    if (len(items) > 3 or sum(len(it.text) for it in items) > _MAX_CHARS
            or any(not it.text.startswith("$$") or not _REGIONS.fullmatch(it.text) for it in items)):
        return []
    return sorted(items, key=lambda it: refs.index(it.id))


def _section(
    conn: sqlite3.Connection, hit: SearchHit, policy: CurationPolicy | None, overlap: int,
    moved: dict[str, EvidenceItem],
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
    if ((hit.docid not in moved and
         normalize_relpath(anchor["anchor_path"]) != normalize_relpath(anchor["current_path"]))
            or not _current({"body": hit.full_content, "text_preview": anchor["anchor_preview"],
                             "content_hash": anchor["anchor_hash"]})):
        return []
    if any(not row["section_title"] or not _usable(row, policy, moved) or not _REGIONS.fullmatch(row["body"])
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
    # Projection may have collapsed a short multiline display to one line.
    # Use the proven source text for the exact-membership check and budget.
    items = [
        _item(row, moved[row["id"]].text if row["id"] in moved else row["body"],
              "Section equation candidate")
        for row in rows
    ]
    return items if sum(len(item.text) for item in items) <= _MAX_CHARS else []


def plain_korean_fallback(request: QueryRequest) -> bool:
    """Reserve evidence only when translation failed on an unconstrained question."""
    from .lexical import parse_query

    if request.english_query_status != "fallback":
        return False
    raw = request.question[-8192:]
    parsed = parse_query(raw)
    return bool(re.search("[가-힣]", raw) and not (
        parsed.phrases or parsed.excludes or _LINK.search(raw) or has_notation(raw)
    ))


def _reserve_equation(
    conn: sqlite3.Connection, first: SearchHit, reserve: list[SearchHit],
    policy: CurationPolicy | None, moved: dict[str, EvidenceItem],
) -> list[EvidenceItem]:
    # A generic graph label cannot authorize another source's equation.
    # Require an actual unchanged L1 paragraph as the first result.
    if (not reserve or first.record_type != "source_span" or first.source_span_ids != [first.docid]):
        return []
    rows = conn.execute(
        f"""SELECT {_FIELDS}, s.source_id {_SPANS}
            WHERE s.id=? AND s.span_type='paragraph' AND src.file_type='md'""", (first.docid,),
    ).fetchall()
    if len(rows) != 1 or rows[0]["body"] != first.full_content or not _usable(rows[0], policy, moved):
        return []
    # At most eight candidates with sixteen references each. Check every
    # backing span before consulting the existing exact claim verifier.
    units = [h for h in reserve if h.record_type == "knowledge_unit" and 0 < len(h.source_span_ids) <= 16]
    refs = sorted({sid for h in units for sid in h.source_span_ids})
    if not refs:
        return []
    same_note = {r[0] for r in conn.execute(
        f"""SELECT id FROM source_spans WHERE source_id=? AND id IN ({','.join('?' for _ in refs)})""",
        (rows[0]["source_id"], *refs),
    )}
    candidates = [h for h in units if same_note.issuperset(h.source_span_ids)]
    return _supported(conn, candidates, policy, moved, displays_only=True)[:1]


def ranked_display(hit: SearchHit) -> bool:
    # An excerpt may have been clipped for presentation. Inspect the
    # original L1 record, allowing blank lines inside the math block.
    return hit.record_type == "source_span" and bool(re.fullmatch(r"\$\$.*\$\$", hit.full_content.strip(), re.DOTALL))


def natural_equations(
    path: Path, request: QueryRequest, hits: list[SearchHit], policy: CurationPolicy | None,
    moved: dict[str, EvidenceItem], reserve: list[SearchHit] | None = None,
) -> tuple[str, list[EvidenceItem]]:
    """Expand scoped hits once, without changing literal or semantic ranking."""
    raw = request.question[-8192:]
    if not hits or _LINK.search(raw) or has_notation(raw):
        return "", []
    with db.connect(path) as conn:
        # A short indexed preview collapses whitespace. A longer containing
        # fence may retain the original line breaks and indentation.
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        supported = _supported(conn, hits[:8], policy, moved)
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
        section = []
        for overlap, hit in sorted(anchors, key=lambda pair: -pair[0])[:3]:
            if overlap >= 2 and (group := _section(conn, hit, policy, overlap, moved)) is not None:
                if group and overlap >= 3:
                    return "section", group
                section = group
                break
        # Prefer a direct graph citation over a loose section association.
        # Score the actual description, never just a shared graph title.
        graph = [(len(terms & _terms(h.full_content)), h) for h in hits[:8]
                 if h.record_type in ("graph_entity", "graph_relation")]
        for overlap, hit in sorted(graph, key=lambda pair: -pair[0]):
            if overlap >= 2 and (cited := _graph(conn, hit, policy, moved)):
                return "graph", cited
        if section:
            return "section", section
        if plain_korean_fallback(request) and not any(map(ranked_display, hits)):
            # Cross-script retrieval can rank an English entity highly
            # without any lexical overlap. The entity can only nominate
            # a single directly cited display. Never break conflicting ties.
            cited_by_id: dict[str, EvidenceItem] = {}
            for hit in hits[:2]:
                if hit.record_type == "graph_entity":
                    for item in _graph(conn, hit, policy, moved):
                        cited_by_id[item.id] = item
            if len(cited_by_id) == 1:
                return "graph", list(cited_by_id.values())
            if not cited_by_id and (extra := _reserve_equation(conn, hits[0], reserve or [], policy, moved)):
                return "supported", extra
    return "", []


# Search cannot call a translation model. Keep lexical equivalents at the
# word level and map both scripts to one key before counting distinct terms.
_GLOSSARY = {
    "벡터": "vector", "행렬": "matrix", "텐서": "tensor", "회전": "rotation", "변환": "transform",
    "투영": "projection", "평균": "mean", "분산": "variance", "공분산": "covariance", "표본": "sample",
    "가우시안": "gaussian", "확률": "probability", "분포": "distribution", "필터": "filter",
    "컨볼루션": "convolution", "합성곱": "convolution", "함수": "function", "미분값": "derivative",
    "도함수": "derivative", "적분": "integral", "모델": "model", "학습": "training", "손실": "loss",
}
_ENDING = re.compile(r"(?<=[가-힣]{2})(?:만으로도?|으로만|에서만|까지|하면)\b")


def _concepts(text: str) -> set[str]:
    # BM25 may have matched only the heading. Mask whole ASCII identifiers
    # before _terms splits them into apparent English words. A Korean
    # particle adjacent to an English word stays outside that token.
    text = re.sub(r"[A-Za-z0-9_]+", lambda m: m[0] if m[0].isalpha() else " ", text)
    return {_GLOSSARY.get(term, term) for term in _terms(text)}


def native_sections(
    path: Path, request: QueryRequest, policy: CurationPolicy | None,
    moved: dict[str, EvidenceItem], primary: list[EvidenceItem], graph: dict[str, EvidenceItem],
    *, translated: bool = False, protect_display: bool = False,
    resolve_moves: Callable[[list[str]], dict[str, EvidenceItem]] | None = None,
) -> list[EvidenceItem]:
    """Recover sections from Korean wording, derived terms or local Search equivalents."""
    from .lexical import lexical_search, parse_query

    raw = request.question[-8192:]
    working = request.working_query[-8192:]
    # An explicit native lookup also needs section displays. Derivation was
    # never attempted there, so its trace must still say "unset".
    if ((raw == working and request.english_query_status != "fallback" and request.knowledge_mode != "search")
            or _LINK.search(raw) or has_notation(raw)):
        return []
    parsed = parse_query(raw + " " + working)
    # Split compound particles before _terms removes only their last part.
    # The literal query and the direct ranking remain intact.
    if request.knowledge_mode == "search":
        raw = _ENDING.sub("", normalize_relpath(raw))
    terms = {t for t in _terms(raw) if "가" <= t[0] <= "힣"}
    if not 3 <= len(terms) <= 64 or parsed.excludes or parsed.phrases:
        return []
    glossary = translated and request.knowledge_mode == "search"
    if glossary:
        terms = {_GLOSSARY[t] for t in terms if t in _GLOSSARY}
        if len(terms) < 3:
            return []
    elif translated:
        # Only look for an English section in the note that led the actual
        # ranking. Translation must not override a constrained user query.
        if (request.english_query_status != "derived" or _LINK.search(working) or has_notation(working)
                or not primary or primary[0].evidence_status != "ok"
                or not 1 <= len(primary[0].source_span_ids) <= 16):
            return []
        terms = {t for t in _terms(working) if t.isascii()}
        if not 3 <= len(terms) <= 64:
            return []
    # BM25 nominates paragraphs only. Check the source body separately so a
    # shared heading, FTS prefix, or stale preview cannot confer relevance.
    hits = lexical_search(path, " ".join(sorted(terms)), families={"source_span"}, limit=18, prefix=not glossary)
    if not hits:
        return []
    with db.connect(path) as conn:
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        marks = ",".join("?" for _ in hits)
        # Only a ranked document ID can nominate a paragraph. An outer
        # join here makes SQLite scan the entire span table for an IN list.
        # The later section proof still needs every unindexed sibling.
        rows = conn.execute(
            f"""SELECT {_FIELDS}, d.doc_id, s.source_id, s.toc_id, s.page_number {_SOURCES} {_DOCUMENT}
                WHERE d.doc_id IN ({marks}) AND src.file_type='md' AND s.toc_id<>''
                  AND s.span_type='paragraph'""", tuple(h.doc_id for h in hits),
        )
        by_id = {row["doc_id"]: row for row in rows}
        # Scope filtering can discard the ordinary hit before its move is
        # checked. Only an independently ranked paragraph may request proof.
        # Keep the verified siblings for section checks and current locators.
        if resolve_moves:
            changed = [
                row["id"] for h in hits if (row := by_id.get(h.doc_id)) is not None
                and row["id"] == h.record_id and row["id"] not in moved
                and normalize_relpath(row["relpath"]) != normalize_relpath(row["current_path"])
            ]
            if changed:
                moved.update(resolve_moves(changed))
        source = None
        if translated and not glossary:
            refs = set(primary[0].source_span_ids)
            sources = conn.execute(
                f"SELECT source_id FROM source_spans WHERE id IN ({','.join('?' for _ in refs)})", tuple(refs),
            ).fetchall()
            if len(sources) != len(refs) or len({r[0] for r in sources}) != 1:
                return []
            source = sources[0][0]
        candidates = []
        tokenize = _concepts if glossary else _terms
        for h in hits:
            row = by_id.get(h.doc_id)
            if not row or row["id"] != h.record_id or not _usable(row, policy, moved):
                continue
            matched = terms & tokenize(row["body"])
            overlap = len(matched)
            if translated:
                # A repeated title is not independent evidence. Count only
                # heading concepts absent from the paragraph.
                extra = (terms - matched) & tokenize(row["section_title"] or "")
                if glossary:
                    # At most one heading-only concept can contribute. A
                    # long derivation still needs three in the body itself.
                    if overlap >= 2 and (overlap >= 3 or extra):
                        candidates.append((overlap + int(bool(extra)), row))
                elif row["source_id"] == source and overlap >= 2 and extra:
                    candidates.append((overlap + len(extra), row))
            elif overlap >= 3:
                # A section named for the subject is more specific than one
                # that mentions several of the same words in passing.
                heading = len(terms & _terms(row["section_title"] or ""))
                candidates.append((overlap + 2 * heading, row))
        if translated and candidates:
            best = max(score for score, _ in candidates)
            candidates = [(score, row) for score, row in candidates if score == best]
            if len({(r["source_id"], r["toc_id"], r["section_title"], r["page_number"]) for _, r in candidates}) != 1:
                return []
        seen = {it.id for it in primary}
        result: list[EvidenceItem] = []
        sections = set()
        first: tuple[int, int] | None = None
        remaining = _MAX_CHARS
        for score, row in sorted(candidates, key=lambda pair: -pair[0]):
            # The second promotion is reserved for equally strong support
            # in the same note. Ordinary ranked results remain available.
            if first and first != (score, row["source_id"]):
                continue
            key = row["source_id"], row["toc_id"], row["section_title"], row["page_number"]
            if key in sections:
                continue
            sections.add(key)
            hit = SearchHit(full_path=row["current_path"], docid=row["id"], full_content=row["body"])
            # Heading terms can nominate a small group, never qualify a
            # long derivation by inflating its body overlap.
            strength = len(terms & tokenize(row["body"])) if translated else score
            group = _section(conn, hit, policy, strength, moved)
            if not group:
                continue
            # A graph copy can establish loss or staleness that an indexed
            # preview alone cannot detect. Check every member before dedup.
            anchor = _item(row, row["body"], "Matching passage")
            if any(
                (copy := moved.get(item.id) or graph.get(item.id)) is not None
                and (copy.evidence_status != "ok" or copy.text.split() != item.text.split())
                for item in [anchor, *group]
            ):
                continue
            displays = [item for item in group if item.id not in seen]
            chars = sum(len(it.text) for it in displays)
            if not displays or chars > remaining:
                continue
            # Never split a derivation or evict verified equations to fit in
            # the provider's first twelve slots. Reserve space for other hits.
            additions = [] if hit.docid in seen else [anchor]
            additions.extend(displays)
            # Leave a slot for other hits even when the leading passage
            # quotes and cites a member of this independently verified group.
            # Its support label stays intact, including an unchecked claim.
            corroborates = (
                not translated and not protect_display and not result
                and primary and primary[0].evidence_status == "ok"
                and request.english_query_status == "derived"
                and any(it.id in primary[0].source_span_ids and it.text in primary[0].text for it in displays)
            )
            if len(primary) + len(result) + len(additions) > (11 if corroborates else 10):
                continue
            result.extend(additions)
            remaining -= chars
            seen.update(item.id for item in additions)
            if first:
                break
            first = (score, row["source_id"])
        return result
