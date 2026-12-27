"""Evidence-pack construction per route (v0.3.1).

Combines the DB graph (entities/relations/community_reports/memory_paths/
source_spans — the source of truth) with DB-native hybrid search (FTS5 + vector
+ RRF + reranking). Search is the fallback path; when unavailable or the graph
is incomplete, evidence degrades with a warning.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import uuid
from collections import Counter
from dataclasses import replace
from itertools import zip_longest
from pathlib import Path
from typing import TypeVar

from ..source_identity import normalize_relpath
from .. import config as cfg
from .. import curate_yml, db
from ..db.schema import _chunked
from ..pipeline import memory_paths as mp
from ..pipeline.claim_support import _formula_tokens
from ..pipeline.source_spans import _PICTURE_OMITTED, _PREVIEW_CHARS, classify_span_loss, describe_span_loss
from ..search import SearchHit, _matched_passage
from .models import EvidenceItem, EvidencePack, QueryRequest, StructuredLocator
from .natural import _ANNOTATION, interrupted_column, native_sections, natural_equations, plain_korean_fallback, ranked_display
from .notation import _register_code_guard, _REGIONS
from .paper import (
    _link_terms,
    _title_phrase,
    allows_qualification,
    named_limits,
    named_passages,
    qualification_terms,
    qualifying_passage,
    secondary_passage,
)

__all__ = ["build_evidence", "seed_terms"]

_STOP = {
    "the", "and", "for", "with", "what", "which", "that", "this", "from", "into",
    "does", "are", "how", "why", "when", "where", "between", "about", "of", "to",
    "is", "a", "an", "in", "on",
}

# §28.2 / §22.6: maximum community reports / synthesis nodes for global route.
_MAX_GLOBAL_REPORTS = 10
_MAX_GLOBAL_SYNTHESIS = 6
_Candidate = TypeVar("_Candidate", dict, mp.MemoryPath, EvidenceItem)


def _hydrate_full_texts(
    db_path: Path, span_ids: list[str], locations: dict[str, dict],
) -> dict[str, str]:
    """Hydrate exact full span text for evidence items (F10, §10.2).

    Lazy-imports the compile pipeline to avoid a module-level import cycle
    (``pipeline.compile`` imports ``retrieval.materializer``).
    """
    from ..pipeline.compile import hydrate_spans

    # Only serving can request a file destination without an exact span.
    # Leave the full-text result empty for these stale previews.
    destinations: dict[str, tuple[int, str]] = {}
    full = hydrate_spans(db_path, span_ids, locations, file_only_paths=destinations)
    for sid, (source_id, relpath) in destinations.items():
        locations[sid] = {
            "source_id": source_id, "relpath": relpath, "file_only": True,
            "section_title": None, "toc_id": None, "page_number": None,
        }
    return full


def _markdown_alias(span: dict, source: dict) -> bool:
    """Only an ordinary note with a different spelling needs an alias proof."""
    return (source.get("file_type") == "md" and not source.get("is_reference")
            and span["relpath"] != source["relpath"]
            and normalize_relpath(span["relpath"]) == normalize_relpath(source["relpath"]))


def _unverified_markdown_move(span: dict, source: dict, location: dict) -> bool:
    """Do not fall back to a former path after a failed move proof."""
    return (source.get("file_type") == "md" and not source.get("is_reference")
            and normalize_relpath(span["relpath"]) != normalize_relpath(source["relpath"])
            and normalize_relpath(location.get("relpath") or "") != normalize_relpath(source["relpath"]))


def _span_relpaths(db_path: Path, span_ids: list[str]) -> dict[str, str]:
    """Authorize only a span whose path still names its registered source."""
    if not span_ids:
        return {}
    # macOS can return decomposed characters. A genuinely different path,
    # unlike an NFC/NFD pair, cannot establish the provenance of this text.
    # Resolve the union of all candidates' citations in one read snapshot.
    relpaths = {}
    with db.connect(db_path) as conn:
        conn.execute("BEGIN")
        for chunk in _chunked(span_ids):
            marks = ",".join("?" for _ in chunk)
            rows = conn.execute(
                "SELECT s.id, s.relpath, src.relpath FROM source_spans s "
                f"JOIN sources src ON src.id=s.source_id WHERE s.id IN ({marks})", chunk,
            )
            relpaths.update({sid: normalize_relpath(current) for sid, stored, current in rows
                             if current and normalize_relpath(stored) == normalize_relpath(current)})
    return relpaths


def _scope_filter_spans(
    db_path: Path,
    span_ids: list[str],
    policy: "curate_yml.CurationPolicy | None",
) -> list[str]:
    """Return only the span ids whose source relpath is in policy scope (§28.1).

    A ``None`` policy is the open default — all spans pass.
    """
    if policy is None or not span_ids or not (policy.source_include or policy.source_exclude):
        return list(span_ids)
    relpaths = _span_relpaths(db_path, span_ids)
    return [s for s in span_ids if s in relpaths and policy.allows_source(relpaths[s])]


def _admitted(
    db_path: Path,
    records: list[_Candidate],
    policy: curate_yml.CurationPolicy | None,
    omitted_counts: dict | None,
    *,
    retain_entity_labels: bool = False,
    report_paths: cfg.WikiPaths | None = None,
) -> list[_Candidate]:
    """Apply §28.1 before ranking, persisting a path or publishing evidence."""
    if not policy or not (policy.source_include or policy.source_exclude):
        return records
    # A generated text already mixes its cited inputs. Keep the complete
    # item or reject it. An L4 node cites its own spans, while the full list
    # of reports is a generation dependency. Only local entity labels can
    # stand on their own without a citation.
    citations = [r["source_span_ids"] if isinstance(r, dict) else r.source_span_ids for r in records]
    span_ids = sorted({sid for refs in citations for sid in refs})
    allowed = set(_scope_filter_spans(db_path, span_ids, policy))
    # The report's wording depends on each cited source, even if a
    # passage now occurs twice. Verify source membership separately from
    # its exact anchor, before ranking and again on the final report set.
    # Never let another layer inherit this proof via a shared citation.
    def report(row: _Candidate) -> bool:
        return ((isinstance(row, dict) and "community_key" in row)
                or (isinstance(row, EvidenceItem) and row.kind == "community_report"))

    anchors: dict[str, bool] = {}
    if report_paths:
        missing = {sid for row, refs in zip(records, citations) if report(row) for sid in refs if sid not in allowed}
        if missing:
            _moved_passages(report_paths, sorted(missing), policy, report_anchors=anchors)
    admitted: list[_Candidate] = []
    for row, refs in zip(records, citations):
        if not refs and not (retain_entity_labels and isinstance(row, EvidenceItem) and row.kind == "entity"):
            continue
        if not allowed.issuperset(refs):
            unresolved = set(refs) - allowed
            if not report(row) or not unresolved.issubset(anchors):
                continue
            if isinstance(row, EvidenceItem) and not all(anchors[sid] for sid in unresolved):
                row.evidence_status = "stale"
        admitted.append(row)
    dropped = len(records) - len(admitted)
    if dropped and omitted_counts is not None:
        omitted_counts["policy_excluded"] = omitted_counts.get("policy_excluded", 0) + dropped
    return admitted


def _apply_policy_scope(
    db_path: Path,
    pack: EvidencePack,
    policy: "curate_yml.CurationPolicy | None",
    *, report_paths: cfg.WikiPaths | None = None,
) -> None:
    """Drop out-of-scope evidence from the pack and recompute provenance (§28.1).

    Single source of truth for every route: strictly excludes any item with an
    out-of-scope backing span, records the number dropped in
    ``omitted_counts['policy_excluded']`` (conservation of candidate mass), then
    rebuilds ``source_span_ids`` and the per-kind id lists from the survivors so
    no excluded span/report/synthesis lingers in the pack.
    """
    if policy is None:
        return
    pack.items = _admitted(
        db_path, pack.items, policy, pack.omitted_counts, retain_entity_labels=pack.route == "local",
        report_paths=report_paths,
    )
    spans: set[str] = set()
    reports: list[str] = []
    syntheses: list[str] = []
    mpaths: list[str] = []
    for it in pack.items:
        spans.update(it.source_span_ids)
        if it.community_report_id:
            reports.append(it.community_report_id)
        if it.synthesis_node_id:
            syntheses.append(it.synthesis_node_id)
        if it.memory_path_id:
            mpaths.append(it.memory_path_id)
    pack.source_span_ids = sorted(spans)
    pack.community_report_ids = sorted(set(reports))
    pack.synthesis_node_ids = sorted(set(syntheses))
    pack.memory_path_ids = mpaths


def _source_meta_by_ids(db_path: Path, source_ids: list[int]) -> dict[int, dict]:
    """Batch-fetch source metadata for locator resolution (§29.4)."""
    if not source_ids:
        return {}
    with db.connect(db_path) as conn:
        ph = ",".join("?" for _ in source_ids)
        rows = conn.execute(
            f"SELECT id, relpath, file_type, external_ref, import_origin_ref, "
            f"logical_source_id, is_reference "
            f"FROM sources WHERE id IN ({ph})",
            tuple(source_ids),
        ).fetchall()
    return {row["id"]: dict(row) for row in rows}


def _pdf_locator_span(
    span: dict, current_path: str, page: int | None, *, file_only: bool,
) -> dict | None:
    from ..path_refs import _validate_relative

    # Another source may own the former path by now. The current registered
    # file is the only possible fallback, and only for a safe vault path.
    try:
        _validate_relative(current_path)
    except ValueError:
        return None
    if current_path == "." or re.search(r"[\x00-\x1f]", current_path):
        return None
    if type(page) is not int or page <= 0 or normalize_relpath(span["relpath"]) != normalize_relpath(current_path):
        page = None
    if file_only or page is None or page != span["page_number"]:
        return {**span, "relpath": current_path, "page_number": page, "section_title": None, "toc_id": None}
    return span


def _build_locator(span: dict, src: dict) -> StructuredLocator:
    """Build a StructuredLocator from a span row and its source metadata (§29.4)."""
    ft = src.get("file_type", "md")
    relpath = span.get("relpath")
    if ft == "pdf":
        source_kind = "vault_pdf"
    elif src.get("is_reference"):
        source_kind = "external_uri"
    elif relpath and relpath.lstrip("/").startswith("02_Wiki/"):
        source_kind = "promoted_wiki"  # §29.2: note promoted from L4
    else:
        source_kind = "vault_markdown"
    heading = span.get("section_title")
    toc_id = span.get("toc_id")
    page_number = span.get("page_number")
    logical = str(src.get("logical_source_id") or "")
    external_uri = None
    if src.get("is_reference"):
        external_uri = (
            f"zotero://open-pdf/library/items/{logical.split(':', 1)[1]}"
            if logical.startswith("zotero:")
            else (src.get("external_ref") or src.get("import_origin_ref"))
        )
    if not relpath:
        locator_status = "fallback_source"
    elif heading or toc_id or page_number:
        locator_status = "exact"
    else:
        locator_status = "fallback_file"
    return StructuredLocator(
        source_id=span.get("source_id"),
        source_kind=source_kind,
        relpath=relpath,
        heading=heading,
        block_id=None,
        page_number=page_number,
        toc_id=toc_id,
        external_uri=external_uri,
        locator_status=locator_status,
    )


def seed_terms(query: str, limit: int = 8) -> list[str]:
    """Entity seed terms from the INTERNAL (English) query.

    Latin-only on purpose: `working_query` is English by contract. Tokenizing
    other scripts here would mean the internals had gone multilingual, which is
    what the boundary translation exists to prevent. If a non-English question
    reaches this point, the caller failed to supply `english_query` and
    `context_fetch` warns about it rather than quietly returning nothing.
    """
    terms: list[str] = []
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9+\-]*", query):
        low = tok.lower()
        if low in _STOP or (len(tok) <= 3 and not tok.isupper()):
            continue
        if tok not in terms:
            terms.append(tok)
    return terms[:limit]


def _render_loss(text: str, loss: dict | None) -> tuple[str, bool]:
    """Keep readable prose around each image. A remedy alone is derived text."""
    if not loss:
        return text, False
    if not _PICTURE_OMITTED.search(text) or not _PICTURE_OMITTED.sub("", text).strip():
        return describe_span_loss(loss), True
    return _PICTURE_OMITTED.sub(
        lambda match: describe_span_loss(classify_span_loss(match[0]) or loss), text,
    ), False


def _search_hits(
    paths: cfg.WikiPaths, query: str, limit: int, warnings: list[str], *,
    literal_question: str | None = None,
    policy: curate_yml.CurationPolicy | None = None,
    records: dict[str, SearchHit] | None = None,
    reserve: list[SearchHit] | None = None,
    families: set[str] | None = None,
    lexical: bool = False,
) -> tuple[list[EvidenceItem], dict]:
    """DB-native ranked hits. Lexical requests never initialize a model."""
    from .lexical import parse_query

    try:
        from .. import search

        # min_score=0 — native RRF/rerank scores are not on a fixed 0–1 scale, so the
        # engine ranks and caps by `limit` rather than hard-thresholding.
        results = search.query(
            paths, query, mode="lex" if lexical else "hybrid", limit=limit, min_score=0.0,
            hydrate=True, rerank=not lexical, persist=False,
            literal_question=literal_question, policy=policy, families=families,
            _equation_reserve=reserve,
        )
    except Exception as e:  # backend error → degrade gracefully
        warnings.append(f"search unavailable: {e}")
        return [], {}
    warnings.extend(results.warnings if hasattr(results, "warnings") else [])
    items: list[EvidenceItem] = []
    parsed = parse_query(query)
    path_counts = Counter(hit.full_path for hit in results.hits)
    for hit in results.hits:
        # Re-projecting a literal match with the English terms would lose it.
        text = hit.passage or search._matched_passage(hit.full_content or hit.snippet or "", parsed, 1200)
        # A search hit over a report or synthesis node IS L3/L4 evidence. The
        # engine knows the record type; dropping it here made real L4 content
        # arrive as an anonymous `search_hit` with an empty `synthesis_node_id`,
        # so the pack's own counters reported zero synthesis while serving it.
        record_type = getattr(hit, "record_type", "") or ""
        # A parser placeholder can match the section title. Expose the
        # same remedy as the graph reader, never the artifact as a quote.
        text, image_only = _render_loss(text, classify_span_loss(text) if record_type == "source_span" else None)
        # L1 spans share one context path and L2 units may share an atom.
        # Their expansion and verification handles must address separate rows.
        use_record = record_type == "source_span" or path_counts[hit.full_path] > 1
        item_id = hit.docid if use_record and hit.docid else hit.full_path
        if records is not None:
            records[item_id] = hit
        items.append(
            EvidenceItem(
                id=item_id, kind="search_hit", title=hit.title or hit.full_path,
                text=text, score=hit.score, source_span_ids=hit.source_span_ids,
                support_status=getattr(hit, "support_status", "") or "",
                formula_status=hit.formula_status,
                truth_status="derived" if image_only else hit.truth_status,
                artifact_id=hit.docid,
                # Authenticate the same revision we ranked, before the
                # provider window clips the displayed passage further.
                artifact_body_hash=(
                    hashlib.sha256(hit.full_content.encode()).hexdigest()
                    if record_type in {"knowledge_unit", "graph_entity", "graph_relation",
                                       "community_report", "synthesis_node"} else ""
                ),
                community_report_id=(
                    hit.docid if record_type == "community_report" else ""
                ),
                synthesis_node_id=(
                    hit.docid if record_type == "synthesis_node" else ""
                ),
            )
        )
    return items, results.retrieval_trace


# Definitions must name a symbol. A mention alone, or a case-insensitive
# textual match between a matrix and a different variable, is insufficient.
_DEFINITION = re.compile(
    r"(?<!\$)\$\s*(\\[A-Za-z]+|[A-Za-z])\s*\$(?!\$)\s*"
    r"(?:(?:denotes|means|represents|stands for|is (?:a|an|the|defined as))\b"
    r"|[은는이가]\s*[^.!?\n]{1,160}(?:이다|입니다|의미한다|나타낸다|뜻한다|로 정의))"
)


def _definition(db_path: Path, equation: EvidenceItem) -> EvidenceItem | None:
    """Find a single indexed explanation in the equation's own section."""
    from .literal import _current

    # Use the same Markdown regions as retrieval. Neither an inline code
    # example nor the letters of a TeX annotation introduce variables.
    expressions = [r["math"] for r in _REGIONS.finditer(equation.text) if r["math"]]
    if (len(expressions) != 1 or equation.source_span_ids != [equation.id]
            or equation.evidence_status != "ok"):
        return None
    symbols = set(_formula_tokens(_ANNOTATION.sub(" ", expressions[0])))
    # The splitter stores no reliable offsets. Require the same source,
    # section and page, and decline ambiguity instead of using row order.
    with db.connect(db_path) as conn:
        _register_code_guard(conn)
        rows = conn.execute(
            """
            SELECT s.id, d.title, d.body, s.content_hash, s.text_preview,
                   a.relpath AS anchor_path, s.relpath
            FROM source_spans a JOIN source_spans s
              ON s.source_id = a.source_id AND s.id <> a.id
             AND s.toc_id IS a.toc_id AND s.section_title IS a.section_title
             AND s.page_number IS a.page_number
            JOIN search_documents d ON d.record_type = 'source_span'
             AND d.record_id = s.id AND d.source_id = s.source_id
            LEFT JOIN search_documents anchor ON anchor.record_type='source_span'
             AND anchor.record_id=a.id AND anchor.source_id=a.source_id
            WHERE a.id = ? AND (a.toc_id <> '' OR a.section_title <> '')
              AND NOT file_only(anchor.provenance_json)
              AND NOT file_only(d.provenance_json)
              AND s.span_type IN ('paragraph', 'heading_section')
              AND NOT projected_code(d.provenance_json)
              AND length(d.body) <= 1200
            LIMIT 65
            """, (equation.id,),
        ).fetchall()
    if len(rows) > 64:
        return None
    matches = [
        row for row in rows
        if normalize_relpath(row["relpath"]) == normalize_relpath(row["anchor_path"])
        and _current(row)
        and any(
            region["math"] and (m := _DEFINITION.match(row["body"], region.start())) and m[1] in symbols
            for region in _REGIONS.finditer(row["body"])
        )
    ]
    if len(matches) != 1:
        return None
    match = matches[0]
    return EvidenceItem(
        id=match["id"], kind="search_hit", title=match["title"], text=match["body"],
        source_span_ids=[match["id"]],
    )


def _moved_passages(
    paths: cfg.WikiPaths, ids: list[str], policy: curate_yml.CurationPolicy | None,
    *, file_only_paths: dict[str, tuple[int, str]] | None = None,
    report_anchors: dict[str, bool] | None = None,
) -> dict[str, EvidenceItem]:
    """Resolve an interrupted Markdown move without mutating the source registry.

    Passing report_anchors requests L3 scope proof only. A key means the
    source was proven, its boolean marks whether the location is exact.
    This mode supplies no replacement passages or file links.
    """
    from .. import ingest_raw, parsers
    from ..path_refs import _validate_relative
    from ..pipeline.compile import _local_markdown_revision, _markdown_spelling
    from ..pipeline.source_spans import SpanRecord, spans_from_sections

    # A stale path must never bypass a workspace lens, a current file
    # or another registered owner. Test both paths before any file read.
    if not ids:
        return {}
    with db.connect(paths.state_db) as conn:
        conn.execute("BEGIN")
        candidates = {}
        for chunk in _chunked(ids):
            for row in conn.execute(
                f"""SELECT DISTINCT src.id,src.relpath,src.content_hash,src.sync_key,s.relpath AS old
                    FROM source_spans s JOIN sources src ON s.source_id=src.id
                    WHERE s.id IN ({','.join('?' for _ in chunk)}) AND src.file_type='md'
                      AND src.is_reference=0 AND s.relpath<>src.relpath""", chunk,
            ):
                candidates[row["id"], row["old"]] = row
        if not candidates:
            return {}
        # SQLite's path uniqueness is bytewise. A legacy decomposed spelling
        # can conceal a second owner of either side of the move on macOS.
        owners = Counter(normalize_relpath(row[0]) for row in conn.execute("SELECT relpath FROM sources"))
    resolved: dict[str, EvidenceItem] = {}
    requested = set(ids) if file_only_paths is not None or report_anchors is not None else set()
    reports: dict[tuple[int, str], dict[str, bool]] = {}
    root = paths.root.resolve()
    for src in candidates.values():
        old, new = (normalize_relpath(src[key]) for key in ("old", "relpath"))
        if owners[old] or owners[new] != 1 or not new.lower().endswith(".md"):
            continue
        if policy and not (policy.allows_source(old) and policy.allows_source(new)):
            continue
        # Policy and ownership use canonical keys. Disk reads and links
        # must agree on one regular file, including on case-sensitive Linux.
        if any(p == "." or re.search(r"[\x00-\x1f]", p) for p in (old, new)):
            continue
        try:
            _validate_relative(old)
            _validate_relative(new)
        except ValueError:
            continue
        spelling = _markdown_spelling(root, src["relpath"], new, unicodedata.normalize("NFD", new))
        if not spelling:
            continue
        try:
            current = root / spelling
            former = {root / old, root / src["old"], root / unicodedata.normalize("NFD", old)}
            if any(f.resolve() != f or f.exists() or f.is_symlink() for f in former):
                continue
            parsed = parsers.parse(current)
            if parsed.content_hash != src["content_hash"] or not _local_markdown_revision(current, parsed):
                continue
            if any(f.exists() or f.is_symlink() for f in former):
                continue
            records = spans_from_sections(ingest_raw._extract_structural_sections(parsed))
        except (OSError, RuntimeError, parsers.ParserError):
            continue
        # Compare every occurrence before trusting the destination. Only a
        # unique occurrence under the original heading can prove a passage.
        by_hash: dict[str, list[SpanRecord]] = {}
        for record in records:
            by_hash.setdefault(record.content_hash, []).append(record)
        with db.connect(paths.state_db) as conn:
            spans = conn.execute(
                """SELECT s.*, d.source_id AS indexed_source, d.body
                   FROM source_spans s JOIN sources src ON src.id=s.source_id
                   LEFT JOIN search_documents d ON d.record_type='source_span' AND d.record_id=s.id
                   WHERE s.source_id=? AND s.relpath=? AND src.relpath=? AND src.content_hash=?""",
                (src["id"], src["old"], src["relpath"], src["content_hash"]),
            ).fetchall()
        indexed = Counter(row["id"] for row in spans)
        for row in spans:
            matches = by_hash.get(row["content_hash"])
            if not matches or any(
                r.span_type == "code" or r.loss or r.text != matches[0].text
                or r.span_type != row["span_type"] or r.page_number != row["page_number"]
                or r.text_preview != row["text_preview"] for r in matches
            ):
                continue
            rec = matches[0]
            # A graph-only span can stand on its own. Where an indexed copy
            # exists, require the exact source body or materializer preview.
            if row["body"] is not None and (
                indexed[row["id"]] != 1 or row["indexed_source"] != src["id"]
                or row["body"] not in (rec.text, rec.text_preview.strip())
            ):
                continue
            # A verified body can establish the source of a derived report.
            # Only a unique section match can grant an exact citation.
            anchored = len(matches) == 1 and (rec.section_title, rec.toc_id) == (row["section_title"], row["toc_id"])
            if report_anchors is not None:
                if row["id"] in requested and not _span_loss(dict(row)):
                    reports.setdefault((src["id"], src["old"]), {})[row["id"]] = anchored
                continue
            # The exact map also feeds math inference and materialization.
            # A file proof cannot authorize either or reveal unrequested IDs.
            if not anchored:
                if file_only_paths is not None and row["id"] in requested and not _span_loss(dict(row)):
                    file_only_paths[row["id"]] = (src["id"], spelling)
                continue
            resolved[row["id"]] = EvidenceItem(
                id=row["id"], kind="source_span", text=rec.text, title=rec.section_title or new,
                source_span_ids=[row["id"]], locator=_build_locator({**row, "relpath": spelling}, {}),
            )
    # A new owner, reassignment or reference conversion during parsing
    # invalidates a source proof. Recheck all owners in one snapshot,
    # independent of the number of moved files in the candidate reports.
    if reports and report_anchors is not None:
        wanted = {normalize_relpath(candidates[k][field]) for k in reports for field in ("old", "relpath")}
        current_owners: dict[str, list[tuple]] = {}
        with db.connect(paths.state_db) as conn:
            for row in conn.execute("SELECT id, relpath, content_hash, sync_key, file_type, is_reference FROM sources"):
                path = normalize_relpath(row["relpath"])
                if path in wanted:
                    current_owners.setdefault(path, []).append(tuple(row))
        for key, proofs in reports.items():
            src = candidates[key]
            if normalize_relpath(src["old"]) in current_owners:
                continue
            expected = (src["id"], src["relpath"], src["content_hash"], src["sync_key"], "md", 0)
            if current_owners.get(normalize_relpath(src["relpath"])) == [expected]:
                report_anchors.update(proofs)
    return resolved


def _prefer_passage(hit: EvidenceItem, spans: dict[str, EvidenceItem]) -> EvidenceItem:
    """Keep a focused index slice when the complete graph span would crowd it out."""
    span = spans.get(hit.id)
    if span is None:
        return hit
    # Preserve loss descriptions, stale markers and richer short bodies.
    # A capped preview or text from another revision cannot win this slot.
    if (span.evidence_status == "ok" and len(span.text) > 1200
            and len(hit.text) > _PREVIEW_CHARS and hit.text in span.text):
        # The fresh PDF proof belongs to this exact substring too. An
        # indexed section start cannot override it, even on file fallback.
        if span.locator and span.locator.source_kind == "vault_pdf":
            return replace(hit, locator=span.locator)
        return hit
    return span


def _entity_evidence(db_path: Path, query: str) -> tuple[list[EvidenceItem], list[str]]:
    items: list[EvidenceItem] = []
    span_ids: set[str] = set()
    seen: set[str] = set()
    terms = seed_terms(query)
    if not terms:
        return [], []
    # Resolve aliases and seed descriptions against one snapshot. Preserve
    # term order and the per-term cap without reopening SQLite for each term.
    with db.connect(db_path) as conn:
        conn.execute("BEGIN")
        for term in terms:
            for ent in db.find_graph_entities(db_path, term, limit=5, conn=conn):
                if ent["id"] in seen:
                    continue
                seen.add(ent["id"])
                items.append(
                    EvidenceItem(
                        id=ent["id"], kind="entity",
                        title=f'{ent["canonical_name"]} ({ent["entity_type"]})',
                        text=ent.get("description", ""),
                        source_span_ids=ent.get("source_span_ids", []),
                    )
                )
                span_ids.update(ent.get("source_span_ids") or [])
    return items, sorted(span_ids)


def _span_items(db_path: Path, span_ids: list[str]) -> list[EvidenceItem]:
    if not span_ids:
        return []
    locations: dict[str, dict] = {}
    full = _hydrate_full_texts(db_path, span_ids, locations)
    span_by_id = {span["id"]: span for span in db.get_source_spans_by_ids(db_path, span_ids)}
    spans = [span_by_id[span_id] for span_id in span_ids if span_id in span_by_id]
    src_ids = [s["source_id"] for s in spans if s.get("source_id") is not None]
    src_meta = _source_meta_by_ids(db_path, list(set(src_ids)))
    items: list[EvidenceItem] = []
    for span in spans:
        text = full.get(span["id"])
        sid = span.get("source_id")
        src = src_meta.get(sid, {}) if sid is not None else {}
        location = locations.get(span["id"], {})
        file_only_move = location.get("file_only") and "source_id" in location
        alias = _markdown_alias(span, src)
        # A spelling alone cannot authorize either inode. Keep the historic
        # ranking title, but expose only text and links from the same proof.
        rejected_move = _unverified_markdown_move(span, src, location)
        if rejected_move or (alias and (text is None or location.get("relpath") not in (span["relpath"], src["relpath"]))):
            target = None
            text = None
        elif file_only_move:
            # A second move or ownership change between the two reads
            # invalidates the file proof. Never restore the old anchor.
            valid = (sid == location["source_id"] and src.get("file_type") == "md"
                     and not src.get("is_reference")
                     and normalize_relpath(src["relpath"]) == normalize_relpath(location["relpath"]))
            target = {**span, **location} if valid else None
        elif src.get("file_type") == "pdf":
            page = location.get("page_number") if text is not None else None
            target = _pdf_locator_span(span, src["relpath"], page, file_only=location.get("file_only") is True)
        else:
            target = {**span, **location}
        locator = _build_locator(target, src) if target else None
        # Navigation cannot change the title used by the ranker.
        label = span if file_only_move or alias or rejected_move else target
        body = text if text is not None else span.get("text_preview", "")
        # A region the parser could not read reaches the model as a bare artifact
        # (`**==> picture [185 x 12] intentionally omitted <==**`) unless we say
        # what it is. That produced answers that hedged — "I cannot retrieve the
        # text of equation 29" — without ever naming the cause or the remedy.
        # Substituting the description does not hide evidence: there is no text
        # here to hide, and the artifact conveys nothing the description does not.
        body, image_only = _render_loss(body, _span_loss(span))
        items.append(
            EvidenceItem(
                id=span["id"], kind="source_span",
                title=(label.get("section_title") or label.get("relpath", "")) if label else span["id"],
                text=body,
                evidence_status="ok" if text is not None else "stale",
                truth_status="derived" if image_only else "",
                source_span_ids=[span["id"]],
                locator=locator,
            )
        )
    return items


def _span_loss(span: dict) -> dict | None:
    """Read a span's §26.2b loss record, tolerating rows never backfilled.

    Falls back to classifying the stored text directly: `backfill_span_loss`
    fills the record in during `wiki sync`, but a vault that has not synced yet
    must still get a truthful answer rather than the raw parser artifact.
    """
    raw = span.get("metadata")
    if raw:
        try:
            metadata = json.loads(raw) if isinstance(raw, str) else raw
        except (TypeError, ValueError):
            metadata = None
        if isinstance(metadata, dict):
            loss = metadata.get("loss")
            if isinstance(loss, dict):
                return loss
    return classify_span_loss(str(span.get("text_preview") or ""))


def _report_score(rep: dict, query_terms: set[str]) -> float:
    """Query-relevance score: overlap of query terms with report title+summary (§22.6)."""
    if not query_terms:
        return rep.get("rank", 0.0)
    target = f'{rep.get("title", "")} {rep.get("summary", "")}'.lower()
    target_tokens = set(re.findall(r"[a-z][a-z0-9+\-]*", target))
    overlap = len(query_terms & target_tokens)
    return overlap / len(query_terms) + rep.get("rank", 0.0) * 0.01


def _report_body(rep: dict) -> str:
    # Verification and direct global fetch must project the same prose.
    findings = "; ".join(f.get("summary", "") for f in rep.get("findings", []) if isinstance(f, dict))
    return f'{rep.get("summary","")}\n{findings}'.strip() or rep["full_content"]


def _report_items(
    paths: cfg.WikiPaths, reports: list[dict],
    query: str = "",
    limit: int = _MAX_GLOBAL_REPORTS,
    *,
    policy: curate_yml.CurationPolicy | None = None,
    omitted_counts: dict | None = None,
) -> tuple[list[EvidenceItem], list[str], list[str], int]:
    """Return top-N query-relevant community reports (§28.2 / §22.6).

    Returns (items, report_ids, span_ids, omitted_count).
    """
    query_terms = {t.lower() for t in re.findall(r"[a-zA-Z][a-zA-Z0-9+\-]*", query)
                   if t.lower() not in _STOP and len(t) > 2}
    # A pending skeleton has nothing to cite. It must not occupy one of
    # the bounded report slots or suppress the scoped search fallback.
    all_reports = [
        r for r in reports
        if r["summary"].strip() or r["full_content"].strip()
        or any(isinstance(f, dict) and str(f.get("summary") or "").strip() for f in r["findings"])
    ]
    # Only eligible reports compete for the bounded results. Count a report
    # rejected by policy separately from one below the relevance cut.
    admitted = _admitted(paths.state_db, all_reports, policy, omitted_counts, report_paths=paths)
    scored = sorted(admitted, key=lambda r: _report_score(r, query_terms), reverse=True)
    selected = scored[:limit]
    omitted = len(scored) - len(selected)
    items: list[EvidenceItem] = []
    report_ids: list[str] = []
    span_ids: set[str] = set()
    for rep in selected:
        items.append(
            EvidenceItem(
                id=rep["id"], kind="community_report", title=rep.get("title", ""),
                text=_report_body(rep),
                source_span_ids=rep.get("source_span_ids", []),
                community_report_id=rep["id"], score=rep.get("rank", 0.0),
            )
        )
        report_ids.append(rep["id"])
        span_ids.update(rep.get("source_span_ids") or [])
    return items, report_ids, sorted(span_ids), omitted


def _synthesis_body(node: dict) -> str:
    return f'{node.get("statement","")}\n{node.get("full_content","")}'.strip()


def _synthesis_items(
    db_path: Path, nodes: list[dict], limit: int = 6, *,
    policy: curate_yml.CurationPolicy | None = None,
    omitted_counts: dict | None = None,
) -> tuple[list[EvidenceItem], list[str], list[str]]:
    """Shared L4 Synthesis nodes — the durable corpus-wide cross-cutting insights.

    These are the highest-level standing evidence for broad/global reasoning; the
    dynamic Curation lens recombines them with community reports at query time.
    """
    items: list[EvidenceItem] = []
    node_ids: list[str] = []
    span_ids: set[str] = set()

    nodes = _admitted(db_path, nodes, policy, omitted_counts)
    for node in nodes[:limit]:
        items.append(
            EvidenceItem(
                id=node["id"], kind="synthesis", title=node.get("title", ""),
                text=_synthesis_body(node),
                source_span_ids=node.get("source_span_ids", []),
                synthesis_node_id=node["id"], score=node.get("confidence", 0.0),
            )
        )
        node_ids.append(node["id"])
        span_ids.update(node.get("source_span_ids") or [])
    return items, node_ids, sorted(span_ids)


def _resolve_source_id(db_path: Path, source_key: str) -> int | None:
    if source_key.isdigit():
        return int(source_key)
    with db.connect(db_path) as conn:
        row = conn.execute(
                "SELECT id FROM sources WHERE relpath = ?",
                (normalize_relpath(source_key),),
            ).fetchone()
    return int(row["id"]) if row else None


def _native_lookup(query: str) -> str:
    """Give both FTS tokenizers the bare identifier alongside its inflected form."""
    from .lexical import parse_query
    from .notation import has_notation

    # Match only a whole Latin identifier plus a known particle. Stripping
    # endings from ordinary Korean words could change the subject entirely.
    if not re.search(r"[A-Za-z0-9][가-힣]", query) or "[[" in query or has_notation(query):
        return query
    parsed = parse_query(query)
    if parsed.phrases or parsed.excludes:
        return query
    extra = []
    for term in parsed.terms:
        match = re.fullmatch(
            r"([A-Za-z0-9][A-Za-z0-9_.-]*[A-Za-z0-9])(?:에서|으로|이란|란|[은는이가을를와과의에])", term,
        )
        if match and re.search("[A-Za-z]", match[1]) and match[1] not in parsed.terms:
            extra.append(match[1])
    return " ".join([query, *dict.fromkeys(extra)])


def _method_question(question: str) -> bool:
    from .notation import has_notation

    # Explicit references and citation requests keep their own ranking.
    # Match the user's words, since a translated query can omit the intent.
    # A publication year or a citation range can identify a method's paper.
    # A year alone may just identify the user's experiment.
    return bool(
        re.search(r"\b(?:how|methods?|algorithms?|experiments?|hypothes[ie]s|compare|explain|"
                  r"exceptions?|conditions?|limitations?|what if|what happens)\b"
                  r"|어떻게|방법|기법|가설|실험|비교|설명|원리|알고리즘|예외|조건|한계|경우|이유", question, re.I)
        and not re.search(
            r'\[\[|\[\s*\d+(?:\s*[,;–—-]\s*\d+)*\s*\]|"'
            r"|\b(?:references?|bibliograph\w*|citations?|cite|doi|authors?|titles?|venues?|"
            r"publishers?|published|(?:publication|what|which)\s+year)\b"
            r"|\b(?:figs?|figures?|captions?)\b|그림|캡션|도표"
            r"|참고\s*문헌|인용|서지|저자|논문명|제목|학회|학술지|출판|(?:발표|게재)\s*[연년]도",
            question, re.I,
        )
        and not has_notation(question)
    )


def _paper_entities(db_path: Path, first: str, policy: curate_yml.CurationPolicy | None) -> list[EvidenceItem]:
    # An English query can miss a mechanism whose terminology occurs only
    # in the retrieved paper. The index is a shortlist, never the authority
    # for an entity's text or support. Reject cross-paper support as a whole.
    with db.connect(db_path) as conn:
        conn.execute("BEGIN")
        owner = conn.execute(
            """SELECT p.id, p.relpath, s.relpath FROM source_spans s JOIN sources p ON p.id=s.source_id
               WHERE s.id=? AND p.file_type='pdf'""", (first,),
        ).fetchone()
        if not owner or normalize_relpath(owner[1]) != normalize_relpath(owner[2]):
            return []
        if policy and not policy.allows_source(normalize_relpath(owner[1])):
            return []
        rows = conn.execute(
            """SELECT g.id, g.canonical_name, g.entity_type, g.description, g.source_span_ids
               FROM search_documents d JOIN graph_entities g ON g.id=d.record_id
               WHERE d.record_type='graph_entity' AND d.source_id=? AND g.resolution_state='canonical'
                 AND g.entity_type IN ('method','concept','metric')
                 AND length(g.description) BETWEEN 24 AND 1200 AND length(g.source_span_ids) <= 4096
               ORDER BY g.id LIMIT 513""", (owner[0],),
        ).fetchall()
        if not rows or len(rows) > 512:
            return []
        result = []
        for row in rows:
            try:
                refs = json.loads(row["source_span_ids"] or "[]")
                if not isinstance(refs, list) or not refs or not all(isinstance(v, str) and v.encode() for v in refs):
                    continue
            except (ValueError, TypeError, RecursionError):
                # A malformed citation array or isolated surrogate cannot
                # name a SQLite text key. Reject this entire candidate.
                continue
            result.append(EvidenceItem(
                id=row["id"], kind="entity", title=f'{row["canonical_name"]} ({row["entity_type"]})',
                text=row["description"], source_span_ids=refs, truth_status="derived",
            ))
        allowed: set[str] = set()
        for group in _chunked(sorted({s for item in result for s in item.source_span_ids})):
            cited = conn.execute(
                f"SELECT id, relpath FROM source_spans WHERE source_id=? AND id IN ({','.join('?' for _ in group)})",
                (owner[0], *group),
            )
            allowed.update(sid for sid, path in cited if normalize_relpath(path) == normalize_relpath(owner[1]))
    return [item for item in result if allowed.issuperset(item.source_span_ids)]


def _discovery_leads(
    db_path: Path, items: list[EvidenceItem], prefix: list[EvidenceItem], request: QueryRequest,
    policy: curate_yml.CurationPolicy | None, *, named: bool,
) -> list[EvidenceItem]:
    """Prefer topical explanations to bare path labels, without inventing a directed edge."""
    # A walk may run backwards. Its scope alone does not authorize
    # either endpoint description or establish a causal direction.
    entities = [it for it in items if it.kind == "entity" and it.source_span_ids
                and it.evidence_status == "ok" and it.truth_status in ("", "derived", "source_supported")]
    if named:
        known = {it.id for it in items}
        entities.extend(it for it in _paper_entities(db_path, prefix[0].id, policy) if it.id not in known)
    if not entities:
        return []
    originals = {it.id for it in prefix if it.source_span_ids == [it.id]}
    locations = _span_relpaths(db_path, sorted(originals | {s for it in entities for s in it.source_span_ids}))
    papers = {locations[s] for s in originals if s in locations}
    terms = _link_terms(request.working_query)[0] | _link_terms(request.question)[0]
    # Protect phrase boundaries between passages. A multiword method
    # name in the paper helps rank descriptions that already have support.
    focus: set[str] = set()
    phrases: set[str] = set()
    for original in prefix:
        if original.id in originals:
            tokens, pairs, _ = _link_terms(original.text)
            focus.update(tokens)
            phrases.update(pairs)
    if named:
        # A search for a named method can repeat every word of a paper
        # title, including inside a passage. Require independent terms
        # from its mechanism even when the prose repeats the paper name.
        for path in papers:
            title_terms = _link_terms(_title_phrase(path))[0]
            terms -= title_terms
            focus -= title_terms
    ranked = []
    for it in entities:
        if it.title.endswith((" (person)", " (organization)", " (other)", " (dataset)")):
            continue
        if any(s not in locations or (policy and not policy.allows_source(locations[s])) for s in it.source_span_ids):
            continue
        # A shared title or lone word in another document is weak evidence.
        # Favor the actual cited paragraph, then other passages in its source.
        words = _link_terms(it.text)[0]
        name = it.title.rsplit(" (", 1)[0]
        shared = len(focus & words)
        publication = re.search(r"\b(?:published|presented|authored) (?:by|in|at)\b", it.text, re.I)
        if (not words - _link_terms(name)[0] or (publication and shared < 2)
                or re.match(r"^\s*(?:[-*]\s+)?\[\d+\]", it.text)):
            continue
        overlap = len(words & terms)
        same = any(locations[s] in papers for s in it.source_span_ids)
        anchored = bool(originals.intersection(it.source_span_ids))
        if (overlap >= (1 if same else 2) or (same and shared >= 3)) and not secondary_passage(it.text):
            mechanism = bool(phrases & _link_terms(name)[1])
            ranked.append(((anchored, same, mechanism, shared + overlap, overlap), it))

    seen = {" ".join(it.text.lower().split()) for it in prefix}
    names: set[str] = set()
    leads: list[EvidenceItem] = []
    for _, it in sorted(ranked, key=lambda pair: pair[0], reverse=True):
        text = " ".join(it.text.lower().split())
        name = it.title.rsplit(" (", 1)[0].casefold()
        # Reordered words and plural forms can name the same mechanism.
        # This affects only early preference. Keep both expansion handles.
        name = " ".join(sorted(_link_terms(name)[0])) or name
        if name in names or text in seen:
            continue
        names.add(name)
        seen.add(text)
        leads.append(replace(it, truth_status="derived"))
        if len(leads) == 3:
            break
    return leads


def _reserve_originals(
    paths: cfg.WikiPaths, request: QueryRequest, pack: EvidencePack,
    policy: curate_yml.CurationPolicy | None, *, ranked: list[EvidenceItem] | None = None,
) -> None:
    """Reserve ranked passages for deep modes before the caller applies its budget."""
    if request.knowledge_mode not in ("research", "discovery"):
        return

    # A current locator can still point to an unreadable image. Its
    # generated loss description cannot suppress a readable supplement.
    def readable(item: EvidenceItem) -> bool:
        return (item.source_span_ids == [item.id] and item.evidence_status == "ok"
                and item.truth_status != "derived" and bool(item.text.strip()))

    # A graph has no primary ranking. An unambiguous paper with corroborating
    # prose can supply it directly. Keep a completed ranking and require the
    # ordinary lookup whenever the graph is empty or the proof fails.
    defer = _method_question(request.question)
    candidates = [it for it in ranked or [] if readable(it)]
    named: list[EvidenceItem] = []
    if defer and pack.items:
        named = named_passages(paths.state_db, request, policy)
        if named:
            pack.retrieval_trace["named_pdf_items"] = len(named)
            candidates = named + candidates
    if not candidates:
        candidates, trace = _search_hits(
            paths, request.working_query, 8, pack.warnings, literal_question=request.question,
            policy=policy, families={"source_span"}, lexical=ranked is not None,
        )
        if ranked is None:
            pack.retrieval_trace = trace
        else:
            pack.retrieval_trace["primary_lexical"] = trace
        if excluded := trace.get("policy_excluded"):
            pack.omitted_counts["policy_excluded"] = pack.omitted_counts.get("policy_excluded", 0) + excluded

    # Two passages in one paper can be complementary, but prefer independent
    # sources when available. Preserve richer promoted equations, stale
    # markers and unique expansion handles for any coincident span IDs.
    indexed = {it.id: it for it in pack.items}
    locations = _span_relpaths(paths.state_db, [it.id for it in candidates])
    originals: dict[str, EvidenceItem] = {}
    for candidate in candidates:
        item = indexed.get(candidate.id, candidate)
        if item.id not in locations:
            continue
        if readable(item):
            originals.setdefault(item.id, item)
        elif item.source_span_ids == [item.id] and item.truth_status == "derived" and item.id not in indexed:
            # A graph-only lookup has no existing row to explain this gap.
            # Keep the remedy in ordinary evidence, outside the reserved slots.
            indexed[item.id] = item
            pack.items.append(item)
            pack.source_span_ids = sorted(set(pack.source_span_ids) | {item.id})
    # Diversify within each group. A bibliography hit from another paper
    # must not displace a second method passage from the relevant paper.
    body: list[EvidenceItem] = []
    secondary: list[EvidenceItem] = []
    for item in originals.values():
        if defer and secondary_passage(item.text):
            secondary.append(item)
        else:
            body.append(item)
    prioritized: dict[str, EvidenceItem] = {}
    for group in (body, secondary):
        distinct: dict[str, EvidenceItem] = {}
        for item in group:
            distinct.setdefault(locations[item.id], item)
        prioritized.update((it.id, it) for it in [*distinct.values(), *group])
    prefix = list(prioritized.values())[:3]
    if not prefix:
        return
    # Preserve the retrieval ranking. A corroborating paragraph carries
    # its own locator and fits the same budget as every other item.
    for primary in prefix:
        sibling = interrupted_column(paths.state_db, primary, policy)
        if sibling and sibling.id not in indexed and all(sibling.id != it.id for it in prefix):
            prefix.append(sibling)
            break
    # Reserve one separately verifiable passage after the primary evidence.
    # A lower ranked preview can omit the conditional sentence, while a
    # stale copy of the same ID must still veto promotion.
    earlier: list[EvidenceItem] = []
    if defer and allows_qualification(request) and (
        pair := qualifying_passage(paths.state_db, prefix, policy, qualification_terms(request), indexed, earlier)
    ):
        anchor, condition = pair
        existing = indexed.get(condition.id)
        if (existing is None or readable(existing)) and all(it.id != condition.id for it in prefix):
            prefix.append(condition)
            pack.qualification = (anchor, condition.id)
    for claim in earlier:
        # Preserve the ranked preview and its locator. Only spare tokens
        # after ordinary admission can pay for the whole paragraph.
        for i, primary in enumerate(prefix[:3]):
            if primary.id == claim.id and primary.text in claim.text:
                prefix[i] = replace(primary, expanded_claim=claim.text)
        existing = indexed.get(claim.id)
        if (existing is None or readable(existing)) and all(it.id != claim.id for it in prefix):
            prefix.append(claim)
    # Preserve the ranking and the stale veto for the whole pair. An
    # independently admitted paper passage has no new relationship label.
    if named and allows_qualification(request):
        extra = named_limits(paths.state_db, request, policy, prefix)
        if all(it.id not in indexed or readable(indexed[it.id]) for it in extra):
            prefix.extend(extra)
    # Source diversification may have displaced a verified named
    # passage absent from the ordinary ranking. Keep its own locator
    # after higher-priority evidence, respecting any existing ID veto.
    if not pack.qualification:
        for item in named:
            if item.id in originals and item.id not in indexed and all(it.id != item.id for it in prefix):
                prefix.append(item)
    promoted = {item.id for item in prefix}
    pack.source_span_ids = sorted(set(pack.source_span_ids) | promoted)
    if request.knowledge_mode == "discovery" and pack.route == "explore":
        # Repeated hop labels can occupy the whole initial window. Keep the
        # first original, then the first related report in its ranked order.
        # A generic primer gets no preference merely for being L3 or L4.
        terms = {t.lower() for t in seed_terms(request.working_query)}
        layers: dict[str, EvidenceItem] = {}
        for item in pack.items:
            if item.kind not in ("community_report", "synthesis") or item.kind in layers:
                continue
            words = re.findall(r"[a-z][a-z0-9+\-]*", (item.title + " " + item.text).lower())
            if promoted.intersection(item.source_span_ids) or terms.intersection(words):
                layers[item.kind] = item
        if "community_report" in layers:
            prefix.insert(1, layers["community_report"])
        if "synthesis" in layers:
            prefix.insert(len(prefix) if "community_report" in layers else 1, layers["synthesis"])
        promoted.update(item.id for item in layers.values())
        if defer and allows_qualification(request):
            leads = _discovery_leads(
                paths.state_db, pack.items, prefix, request, policy, named=bool(pack.retrieval_trace.get("named_pdf_items")),
            )
            pack.source_span_ids = sorted(set(pack.source_span_ids) | {s for it in leads for s in it.source_span_ids})
            prefix.extend(leads)
            promoted.update(item.id for item in leads)
    pack.items = prefix + [item for item in pack.items if item.id not in promoted]


def build_evidence(
    paths: cfg.WikiPaths,
    request: QueryRequest,
    route: str,
    *,
    policy: curate_yml.CurationPolicy | None = None,
    limit: int = 8,
) -> EvidencePack:
    """Build an evidence pack for the given route (§28–§30).

    ``policy`` — the resolved CurationPolicy forwarded by the orchestrator
    (§28.1).  When None, defaults to open policy (no source filter, no
    workspace-specific constraints) for backward compatibility.
    """
    db_path = paths.state_db
    lightweight = request.knowledge_mode == "search"
    q = _native_lookup(request.working_query) if lightweight else request.working_query
    warnings: list[str] = []
    pack = EvidencePack(route=route, warnings=warnings)

    # `seed_terms`' docstring has promised since v0.47.0 that "context_fetch
    # warns about it rather than quietly returning nothing" when a non-English
    # question reaches seeding. It never did — nothing in this module or in
    # `context_service` inspected `english_query` at all. A documented invariant
    # with no implementation is why ROADMAP A1 was misdiagnosed twice, so land
    # the warning the contract already advertises.
    #
    # Scoped to `unset`: a derived-but-empty query is a whole-corpus question,
    # which `intent` routes to `global`, and `global` does not seed entities —
    # warning there would fire on a path working exactly as designed, and a
    # warning that fires when nothing is wrong is one the user learns to skip.
    if not lightweight and request.english_query_status in ("unset", "fallback") and q and not seed_terms(q):
        cause = (
            "the derivation failed and terms were scraped from the raw message"
            if request.english_query_status == "fallback"
            else "english_query was not derived by the caller"
        )
        warnings.append(
            f"{cause}; internals received text in the user's language and "
            "English-only entity seeding matched nothing"
        )
    # §30.1: generate a unique retrieval execution ID for this call.
    pack.retrieval_execution_id = f"RTR-{uuid.uuid4().hex[:8]}"

    if route == "source-section":
        sid = _resolve_source_id(db_path, request.source_key)
        if sid is None:
            warnings.append(f"unknown source: {request.source_key}")
        else:
            spans = db.list_source_spans(db_path, sid)
            span_ids = [s["id"] for s in spans]
            pack.items.extend(_span_items(db_path, span_ids))
            pack.source_span_ids = span_ids
        _apply_policy_scope(db_path, pack, policy)
        return pack

    if route in ("global", "explore"):
        from ..pipeline.synthesis import global_evidence_rows

        nodes, reports = global_evidence_rows(db_path)
        # Both routes apply scope before their respective limits (§28.2).
        syn_items, syn_ids, syn_spans = _synthesis_items(
            db_path, nodes, limit=_MAX_GLOBAL_SYNTHESIS if route == "global" else 3,
            policy=policy, omitted_counts=pack.omitted_counts,
        )
        report_items, report_ids, report_spans, report_omitted = _report_items(
            paths, reports, query=q, limit=_MAX_GLOBAL_REPORTS if route == "global" else 3,
            policy=policy, omitted_counts=pack.omitted_counts,
        )

    if route == "global":
        items = syn_items + report_items
        if not items:
            warnings.append("no synthesis or community reports; falling back to search")
            # Scoped fallback has already accounted for every L3/L4 record.
            # Searching their indexed copies could charge them twice and
            # crowd permitted source evidence out of the native shortlist.
            restricted = policy and (policy.source_include or policy.source_exclude)
            pack.items, pack.retrieval_trace = _search_hits(
                paths, q, limit, warnings, literal_question=request.question, policy=policy,
                families={"source_span", "knowledge_unit", "graph_entity", "graph_relation"} if restricted else None,
            )
            pack.source_span_ids = sorted({sid for it in pack.items for sid in it.source_span_ids})
            syn_ids = sorted({it.synthesis_node_id for it in pack.items if it.synthesis_node_id})
            report_ids = sorted({it.community_report_id for it in pack.items if it.community_report_id})
            if excluded := pack.retrieval_trace.get("policy_excluded"):
                pack.omitted_counts["policy_excluded"] = pack.omitted_counts.get("policy_excluded", 0) + excluded
        else:
            pack.items = items
            pack.source_span_ids = sorted(set(syn_spans) | set(report_spans))
        if report_omitted:
            pack.omitted_counts["global_reports"] = report_omitted
        pack.synthesis_node_ids = syn_ids
        pack.community_report_ids = report_ids
        _reserve_originals(paths, request, pack, policy, ranked=None if items else pack.items)
        _apply_policy_scope(db_path, pack, policy, report_paths=paths)
        return pack

    if route == "explore":
        ent_items, span_ids = _entity_evidence(db_path, q)
        # An allowed relation alone cannot authorize the entity that seeded
        # the walk. Exclude ungrounded or out-of-scope seeds before traversal.
        ent_items = _admitted(db_path, ent_items, policy, pack.omitted_counts)
        seed_ids = [it.id for it in ent_items]
        paths_found = mp.build_memory_paths(db_path, seed_entity_ids=seed_ids, max_depth=2)
        # Once recorded, a path is retrievable by query hash independently
        # of the pack. Filter its evidence before issuing any durable ID.
        paths_found = _admitted(db_path, paths_found, policy, pack.omitted_counts)
        mpath_ids = mp.record_memory_paths(db_path, paths_found, q_hash=mp.query_hash(q), route="explore")
        for path_obj, pid in zip(paths_found, mpath_ids):
            hop_desc = " → ".join(h.get("relation_type", "") for h in path_obj.hops)
            pack.items.append(
                EvidenceItem(
                    id=pid, kind="memory_path", title="associative path",
                    text=hop_desc, score=path_obj.score,
                    source_span_ids=path_obj.source_span_ids, memory_path_id=pid,
                )
            )
            span_ids = sorted(set(span_ids) | set(path_obj.source_span_ids))
        pack.items.extend(syn_items)  # synthesis primer (highest-level)
        pack.items.extend(report_items)  # community primer (already bounded to 3)
        pack.items.extend(ent_items)
        pack.memory_path_ids = mpath_ids
        pack.synthesis_node_ids = syn_ids
        pack.community_report_ids = report_ids
        pack.source_span_ids = sorted(set(span_ids) | set(report_spans) | set(syn_spans))
        _reserve_originals(paths, request, pack, policy)
        _apply_policy_scope(db_path, pack, policy, report_paths=paths)
        return pack

    # Language derivation can lose an equation. Carry the original reference
    # alongside the English query through the same scoped retrieval.
    ent_items, span_ids = ([], []) if lightweight else _entity_evidence(db_path, q)
    records: dict[str, SearchHit] = {}
    reserve: list[SearchHit] | None = [] if plain_korean_fallback(request) else None
    hits, pack.retrieval_trace = _search_hits(
        paths, q, limit, warnings, literal_question=request.question, policy=policy, records=records,
        reserve=reserve, families={"source_span"} if lightweight else None, lexical=lightweight,
    )
    pack.items = ent_items + _span_items(db_path, span_ids) + hits
    # Search already removed restricted candidates. Count them once before
    # whole-item policy filtering adds any excluded graph evidence.
    if excluded := pack.retrieval_trace.get("policy_excluded"):
        pack.omitted_counts["policy_excluded"] = excluded
    _apply_policy_scope(db_path, pack, policy)
    admitted = sorted({sid for item in pack.items for sid in item.source_span_ids})
    moved = _moved_passages(paths, admitted, policy)
    graph_spans = {it.id: it for it in pack.items if it.kind == "source_span"}
    # Recovered paragraphs can be much longer than a fallback preview.
    # Focus them with the ordinary excerpt budget before graph interleaving.
    if moved:
        from .lexical import parse_query

        query = parse_query(q)
        graph_spans.update({
            sid: replace(item, text=_matched_passage(item.text, query, 1200))
            if len(item.text) > 1200 else item for sid, item in moved.items()
        })
    scoped = [_prefer_passage(it, graph_spans) for it in pack.items if it.kind == "search_hit"]
    anchors = {key: hit.anchor for key, hit in records.items() if hit.anchor}
    direct = [it for it in scoped if it.id in anchors]
    formulas = [it for it in direct if anchors[it.id] == "formula"]
    # A natural-language question may retrieve a standalone equation by
    # meaning. Incidental inline notation in a prose hit is not this signal.
    if (not direct and scoped and records[scoped[0].id].record_type == "source_span"
            and re.fullmatch(r"\$\$.*\$\$", scoped[0].text.strip(), re.DOTALL)):
        formulas = [scoped[0]]
    if len(formulas) == 1:
        definition = _definition(db_path, formulas[0])
        if definition and definition.id not in anchors:
            if not direct:
                direct.append(formulas[0])
            direct.append(graph_spans.get(definition.id, definition))

    # Preserve the strongest original hit. Give its source evidence room
    # before bulk graph expansion, under the same budget and parent trace.
    if not direct and not formulas and scoped:
        kind, equations = natural_equations(
            db_path, request, [records[it.id] for it in scoped if it.evidence_status == "ok"], policy, moved,
            reserve=reserve,
        )
        if equations and all(
            eq.id not in graph_spans or (graph_spans[eq.id].evidence_status == "ok"
                                         and eq.text in (moved.get(eq.id) or graph_spans[eq.id]).text)
            for eq in equations
        ):
            # Promote the existing passage when the same L1 id is already
            # present. A bare formula can erase the explanation it came from.
            existing = {**graph_spans, **{it.id: it for it in scoped}}
            promoted = {scoped[0].id: scoped[0]}
            for eq in equations:
                item = existing.get(eq.id, eq)
                body = item.text
                if len(body) > 1200:
                    from .lexical import parse_query

                    body = _matched_passage(body, parse_query(q), 1200)
                # A distant equation may be outside that query window.
                # Keep both excerpts under one citation and one budget.
                if eq.text not in body:
                    body += "\n…\n" + eq.text
                promoted[eq.id] = replace(item, title=eq.title, text=body)
            direct = list(promoted.values())
            pack.retrieval_trace["natural_equations"] = {kind: len({eq.id for eq in equations})}

    if not anchors and (scoped or pack.retrieval_trace):
        # A fallback supplement cannot leapfrog a display that ranked
        # directly. Keep the primary prefix before appending the new group.
        keep = 1
        if reserve is not None:
            for index, item in enumerate(scoped, 1):
                if ranked_display(records[item.id]):
                    keep = index
        # A verified formula or definition may already be promoted.
        # Keep that richer copy once, then the rest of the ranked prefix.
        promoted_ids = {it.id for it in direct}
        primary = direct + [it for it in scoped[:keep] if it.id not in promoted_ids]
        # A clipped excerpt can hide the closing delimiter. Check the full
        # ranked hit before using the extra corroboration slot.
        protected = {it.id for it in primary}
        displays = {it.id for it in scoped if ranked_display(records[it.id])}

        def resolve_moves(ids: list[str]) -> dict[str, EvidenceItem]:
            return _moved_passages(paths, ids, policy)

        extra = native_sections(
            db_path, request, policy, moved, primary, graph_spans, protect_display=bool(displays - protected),
            resolve_moves=resolve_moves if lightweight else None,
        )
        supplement_key = "original_language_items"
        # A successful translation can rank only graph summaries. Use a
        # second lexical nomination only if no primary display or stronger
        # equation evidence would be displaced. Never rescore the candidates.
        # Search can retry with local word equivalents without deriving a
        # new query. Keep the original ranking and protect every display.
        if (not extra and not direct and not formulas and not displays
                and (lightweight or request.english_query_status == "derived")):
            supplement_key = "translated_section_items"
            extra = native_sections(
                db_path, request, policy, moved, primary, graph_spans, translated=True,
                resolve_moves=resolve_moves if lightweight else None,
            )
        if extra:
            from .lexical import parse_query

            parsed = parse_query(request.question)
            direct = primary + [
                replace(it, text=_matched_passage(it.text, parsed, 1200)) if len(it.text) > 1200 else it
                for it in extra
            ]
            pack.retrieval_trace[supplement_key] = len(extra)

    # A graph span and the same indexed L1 hit need one slot. Preserve
    # independent claims even if they cite that span. Alternate the rest so
    # graph volume cannot bury the best normal hit before budgeting.
    seen = {it.id for it in direct}
    ranked = [it for it in scoped if it.id not in seen]
    seen.update(it.id for it in ranked)
    graph = [graph_spans.get(it.id, it) for it in pack.items if it.kind != "search_hit" and it.id not in seen]
    pack.items = direct + [it for pair in zip_longest(ranked, graph) for it in pair if it is not None]
    for item in pack.items:
        if item.source_span_ids and (proof := moved.get(item.source_span_ids[0])):
            item.locator = proof.locator
    pack.source_span_ids = sorted({sid for item in pack.items for sid in item.source_span_ids})
    _reserve_originals(paths, request, pack, policy, ranked=direct + ranked)
    return pack
