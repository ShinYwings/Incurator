"""Deterministic source-span extraction (L1).

Splits parsed source sections into atomic, hashed ``source_spans`` — the citation
unit of v0.3.1. This runs WITHOUT an LLM (the instant-L1 guarantee): it preserves
structure, it does not refine. Equation (``$$...$$``) and fenced code blocks are
kept as specialized spans with their exact text/delimiters.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import db
from ..db._entities import _new_id
from ..parsers.base import ParsedDocument

__all__ = [
    "SpanRecord",
    "backfill_span_loss",
    "classify_span_loss",
    "describe_span_loss",
    "markdown_blocks",
    "markdown_regions",
    "spans_from_parsed",
    "spans_from_sections",
    "store_source_spans",
]

_FENCE_START = re.compile(r"^ {0,3}(?:`{3}|~~~)", re.MULTILINE)
_INLINE_OR_DISPLAY = re.compile(r"(?<!\\)(?P<ticks>`+).*?(?:(?P=ticks)|$)|\$\$", re.MULTILINE)
_PREVIEW_CHARS = 200

# SCHEMA §20.4a states this verdict shares `formula_recovery.LOSS_VERDICTS`'s
# vocabulary. It is NOT imported from there: `formula_recovery` pulls in
# `claim_support`, and this module is on the instant-L1 path that must stay
# free of the compiler's imports. The documented equivalence is enforced by
# `test_loss_verdict_matches_the_formula_recovery_vocabulary` instead, so a
# rename on either side fails a test rather than drifting silently.
_IMAGE_ONLY = "image_only"

# What a PDF parser leaves behind where it could not read a rendered region.
# Geometry is optional: some emitters state `[W x H]`, some state nothing.
_PICTURE_OMITTED = re.compile(
    r"\*\*==>\s*picture\s*(?:\[\s*(\d+)\s*x\s*(\d+)\s*\])?[^<]*?intentionally omitted\s*<==\*\*",
    re.IGNORECASE,
)


def classify_span_loss(text: str) -> dict[str, Any] | None:
    """Record that a region could not be read at all (SYSTEM_BEHAVIOR §26.2b).

    This is NOT §26.2 recovery: there is no text to repair and no claim to
    anchor to, so no provider call happens and no ``formula_status`` changes.
    It only makes an otherwise silent deletion observable.

    Returns ``None`` when nothing was lost. Geometry is included only when the
    parser stated it — the placeholder carries no page coordinates, so the
    result is never a crop locator (SCHEMA §20.4a).
    """
    if not text or not text.strip():
        return None
    match = _PICTURE_OMITTED.search(text)
    if match is None:
        return None

    loss: dict[str, Any] = {
        "verdict": _IMAGE_ONLY,
        "classified_at": datetime.now(timezone.utc).isoformat(),
    }
    width, height = match.group(1), match.group(2)
    if width and height:
        loss["region"] = {"width": int(width), "height": int(height)}
    return loss


def describe_span_loss(loss: dict[str, Any]) -> str:
    """Reader-facing text for a region that could not be read (§26.2b).

    The stored span text is a parser artifact — ``**==> picture [185 x 12]
    intentionally omitted <==**`` — which means nothing to a reader or a model.
    Retrieved verbatim it produced answers that hedged without ever saying what
    was missing or why. This is the single place that wording lives, so the CLI,
    the projection, and retrieval cannot drift apart.

    States the remedy, because "I could not read this" without "here is what to
    do" is the same dead end in politer language.
    """
    region = loss.get("region") or {}
    width, height = region.get("width"), region.get("height")
    geometry = f"{width}x{height} " if width and height else ""
    return (
        f"[unreadable region] The source stores this as a {geometry}image, so its "
        f"text was never extracted and no transcription of it exists in the "
        f"knowledge base. Do not guess at its contents. To read it: snip the "
        f"region in the PDF viewer, or set `llm.vision_model` in "
        f"`.curator/settings.yml` and re-add the source."
    )


def backfill_span_loss(db_path: Path) -> int:
    """Classify loss on spans stored before §26.2b shipped. Returns rows written.

    `classify_span_loss` is called only by the span *builder*, so it runs at
    ingest time and never revisits existing rows. Every span ingested before
    v0.49.0 therefore carries no loss record — measured on the reporting vault
    as 132 placeholder spans with 2 records between them. The feature worked and
    had simply never run on the corpus it was built for.

    This needs no LLM call, no re-ingest, and no schema change: the verdict is a
    pure function of text that is already stored. Idempotent — a span that
    already carries a `loss` key is left exactly as it is, so a re-run is free
    and never overwrites a record from ingest.
    """
    written = 0
    with db.connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, text_preview, metadata
              FROM source_spans
             WHERE text_preview LIKE '%intentionally omitted%'
            """
        ).fetchall()
        for row in rows:
            raw = row["metadata"]
            try:
                metadata = json.loads(raw) if raw else {}
            except (TypeError, ValueError):
                # A span whose metadata is unparseable is not silently replaced:
                # overwriting it would destroy whatever it holds. Skip and leave
                # it for `wiki lint`, which detects loss from text regardless.
                continue
            if not isinstance(metadata, dict) or metadata.get("loss"):
                continue
            loss = classify_span_loss(str(row["text_preview"] or ""))
            if loss is None:
                continue
            metadata["loss"] = loss
            conn.execute(
                "UPDATE source_spans SET metadata = ? WHERE id = ?",
                (json.dumps(metadata, ensure_ascii=False), row["id"]),
            )
            written += 1
    return written


@dataclass
class SpanRecord:
    """A deterministic source span before it is persisted."""

    span_type: str  # heading_section | paragraph | equation | code
    text: str
    content_hash: str
    page_number: int | None = None
    section_title: str | None = None
    toc_id: str | None = None
    loss: dict[str, Any] | None = None

    @property
    def text_preview(self) -> str:
        preview = " ".join(self.text.split())
        return preview[:_PREVIEW_CHARS]

    @property
    def metadata(self) -> dict[str, Any] | None:
        return {"loss": self.loss} if self.loss else None


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def markdown_regions(text: str) -> Iterator[tuple[int, int, bool]]:
    """Yield disjoint (start, end, fenced) ranges for heading and span extraction."""
    from .authored_topology import _fenced_region_end

    # Use the same fence rules as authored links, including longer closing
    # delimiters and an unfinished example extending to the end of the text.
    cursor = 0
    for marker in _FENCE_START.finditer(text):
        if marker.start() < cursor:
            continue
        end = _fenced_region_end(text, marker.start())
        if end is not None:
            yield cursor, marker.start(), False
            yield marker.start(), end, True
            cursor = end
    yield cursor, len(text), False


def markdown_blocks(text: str) -> list[tuple[int, int, str]]:
    """Return ordered ranges that heading inference must leave intact."""
    # Pair display delimiters only within one prose interval. Inline code
    # remains in its paragraph, but cannot open or close an equation.
    blocks: list[tuple[int, int, str]] = []
    for start, end, fenced in markdown_regions(text):
        if fenced:
            blocks.append((start, end, "code"))
            continue
        opening = None
        for marker in _INLINE_OR_DISPLAY.finditer(text, start, end):
            if marker["ticks"]:
                opening = None
            elif opening is None:
                opening = marker.start()
            else:
                blocks.append((opening, marker.end(), "equation"))
                opening = None
    return blocks


def _block_spans(
    text: str, *, page: int | None, title: str | None, toc_id: str | None
) -> list[SpanRecord]:
    """Pull fenced code and ``$$`` blocks out as spans, splitting the remaining
    prose into paragraph spans, preserving document order."""
    spans: list[SpanRecord] = []
    cursor = 0

    def _emit_prose(chunk: str) -> None:
        for para in re.split(r"\n\s*\n", chunk):
            para = para.strip()
            if para:
                spans.append(
                    SpanRecord(
                        "paragraph", para, _hash(para), page, title, toc_id,
                        classify_span_loss(para),
                    )
                )

    for start, end, kind in markdown_blocks(text):
        _emit_prose(text[cursor:start])
        block_text = text[start:end].strip()
        if block_text:
            spans.append(
                SpanRecord(
                    kind, block_text, _hash(block_text), page, title, toc_id,
                    classify_span_loss(block_text),
                )
            )
        cursor = end
    _emit_prose(text[cursor:])
    return spans


def spans_from_sections(sections: list[dict]) -> list[SpanRecord]:
    """Turn structural sections ({id, title, page, text}) into source spans.

    A section with no splittable content becomes a single ``heading_section``
    span; otherwise it yields paragraph / equation / code spans.
    """
    out: list[SpanRecord] = []
    for section in sections:
        text = str(section.get("text") or "").strip()
        title = section.get("title")
        toc_id = section.get("id")
        page = section.get("page")
        page_number = int(page) if isinstance(page, (int, str)) and str(page).isdigit() else None
        if not text:
            continue
        sub = _block_spans(text, page=page_number, title=title, toc_id=toc_id)
        if len(sub) <= 1 and not any(s.span_type in ("code", "equation") for s in sub):
            # Treat a single-chunk section as one section-level span.
            out.append(
                SpanRecord(
                    "heading_section", text, _hash(text), page_number, title, toc_id,
                    classify_span_loss(text),
                )
            )
        else:
            out.extend(sub)
    return out


def _pdf_page_spans(pages: list[dict]) -> list[SpanRecord]:
    """Match blocks across page breaks but never join their evidence text."""
    from bisect import bisect_right

    texts = [str(p.get("text") or "").strip() for p in pages]
    if sum("$$" in t or "```" in t or "~~~" in t for t in texts) < 2:
        return spans_from_sections(pages)

    # Scan delimiter pairs once in document order. A closing fence consumes
    # only its first newline. An unfinished one runs to the end of BOTH
    # trailing newlines, so it must stay within its original page.
    starts = [0]
    for text in texts:
        starts.append(starts[-1] + len(text) + 2)
    joined = "\n\n".join(texts) + "\n\n"
    fragments: dict[int, list[tuple[int, int, str]]] = {}
    for start, end, kind in markdown_blocks(joined):
        first = bisect_right(starts, start) - 1
        last = bisect_right(starts, end - 1) - 1
        if first == last or end == len(joined):
            continue
        if any(not pages[i]["page"] or pages[i]["page"] + 1 != pages[i + 1]["page"]
               for i in range(first, last)):
            continue
        # Prefer intact blocks on the later page. An unmatched opener
        # must not repurpose their opening delimiter as its own closer.
        if kind == "code":
            # If removing this marker leaves a previously paired local
            # fence unclosed, preserve that local pair instead.
            ending = texts[last] + "\n\n"
            suffix = ending[end - starts[last]:]
            if (any(b == len(suffix) and k == "code" for _, b, k in markdown_blocks(suffix))
                    and not any(b == len(ending) and k == "code" for _, b, k in markdown_blocks(ending))):
                continue
        else:
            if texts[last].count("$$") % 2 == 0:
                continue
            # Each partial display remains literal prose.
            kind = "paragraph"
        for i in range(first, last + 1):
            left = max(0, start - starts[i])
            right = min(len(texts[i]), end - starts[i])
            fragments.setdefault(i, []).append((left, right, kind))

    # Preserve ordinary page segmentation outside the clipped ranges.
    # Never feed a closing fence back to the parser as a new opener.
    out = []
    for i, page in enumerate(pages):
        if i not in fragments:
            out.extend(spans_from_sections([page]))
            continue
        number, title, toc = page["page"], page.get("title"), page.get("id")
        cursor = 0
        for left, right, kind in fragments[i]:
            out.extend(_block_spans(texts[i][cursor:left], page=number, title=title, toc_id=toc))
            piece = texts[i][left:right].strip()
            if piece:
                out.append(SpanRecord(kind, piece, _hash(piece), number, title, toc, classify_span_loss(piece)))
            cursor = right
        out.extend(_block_spans(texts[i][cursor:], page=number, title=title, toc_id=toc))
    return out


def spans_from_parsed(parsed: ParsedDocument, sections: list[dict]) -> list[SpanRecord]:
    """Build evidence from the physical pages behind a PDF navigation outline."""
    pages = parsed.metadata.get("pdf_pages") if parsed.file_type == "pdf" else None
    if not pages:
        return spans_from_sections(sections)

    # An outline may skip front matter, repeat a start page or cover many
    # pages. Use it for context only. Splitting the actual pages once keeps
    # every paragraph, even when an inferred heading cuts through one.
    physical = [
        {"page": int(p.get("page") or p.get("page_number") or 0) or None, "text": p.get("text")}
        for p in pages
    ]
    records = _pdf_page_spans(physical)
    if parsed.metadata.get("pdf_toc"):
        # Bookmarks identify page ranges only. Two starting on one page
        # cannot distinguish their paragraphs, even on continuation pages.
        starts: dict[int, list[dict]] = {}
        for section in sections:
            starts.setdefault(int(section.get("page") or 0), []).append(section)
        from bisect import bisect_right

        numbers = sorted(starts)
        for record in records:
            pos = bisect_right(numbers, record.page_number or 0)
            if not pos:
                record.section_title = f"Page {record.page_number}" if record.page_number else None
            elif len(group := starts[numbers[pos - 1]]) == 1:
                record.section_title = group[0].get("title")
                record.toc_id = group[0].get("id")
    else:
        # Layout inference partitions each page at line offsets. Only a
        # hash that belongs to one such interval proves a section. A
        # physical paragraph bridging two intervals keeps just the page.
        anchors: dict[tuple[int | None, str], set[tuple[str | None, str | None]]] = {}
        for candidate in spans_from_sections(sections):
            key = (candidate.page_number, candidate.content_hash)
            anchors.setdefault(key, set()).add((candidate.section_title, candidate.toc_id))
        for record in records:
            matches = anchors.get((record.page_number, record.content_hash))
            if matches and len(matches) == 1:
                record.section_title, record.toc_id = next(iter(matches))
    return records


def store_source_spans(
    db_path: Path, source_id: int, relpath: str, spans: list[SpanRecord]
) -> list[str]:
    """Persist spans to the DB. Returns the ordered list of SPAN- ids.

    Re-storing identical (source_id, content_hash) spans is idempotent, so a
    re-parse that produces the same text reuses the same ids."""
    if not spans:
        return []
    # Register in document order so the first occurrence keeps its page,
    # heading and loss record. Only the existing span identity may conflict.
    # One transaction avoids a schema check and commit per paragraph.
    with db.connect(db_path) as conn:
        conn.executemany(
            """
            INSERT INTO source_spans (
                id, source_id, relpath, span_type, page_number, section_title,
                toc_id, content_hash, text_preview, metadata, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, content_hash) DO NOTHING
            """,
            (
                (
                    _new_id("SPAN"), source_id, relpath, span.span_type,
                    span.page_number, span.section_title, span.toc_id, span.content_hash,
                    span.text_preview, json.dumps(span.metadata) if span.metadata else None,
                    db._now_iso(),
                )
                for span in spans
            ),
        )
        # One source-local lookup covers new, repeated and previously stored
        # spans without an IN parameter for each span of a long document.
        ids = dict(conn.execute(
            "SELECT content_hash, id FROM source_spans WHERE source_id = ?", (source_id,),
        ))
        return [ids[span.content_hash] for span in spans]
