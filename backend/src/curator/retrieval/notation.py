"""Bounded, literal equation lookup over the existing L1 search index."""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from itertools import zip_longest
from pathlib import Path

from .. import db
from ..db._entities import _loads_obj
from ..pipeline.claim_support import _formula_tokens

# Consume code before math so an example cannot seed a lookup. A display
# delimiter must close with another display delimiter. Preserve all original
# character offsets, including newlines and leading Unicode text. Obsidian
# separates a clipped selection from its question with a blank line.
_REGIONS = re.compile(
    r"(?P<fence>\x60{3}|~~~)[\s\S]*?(?:(?P=fence)|$)|\x60+[^\x60\n]*\x60+"
    r"|(?<![\\$])(?P<delimiter>\${1,2})(?!\$)"
    r"(?P<math>(?:\\.|(?!\n[ \t]*\r?\n)[^\\$])+)(?P=delimiter)(?!\$)"
)
# A suffix identifies a different equation. Keep its original case, admit
# Korean particles, and never interpret a malformed number as its prefix.
_NUMBER = r"(?P<number>[0-9]{1,4}(?:\.[0-9]{1,3})?[A-Za-z]?)"
_TAG = re.compile(r"\\tag\s*\{\s*" + _NUMBER + r"\s*\}")
_REFERENCE = re.compile(
    r"(?<![\w-])(?:(?i:eq(?:uation)?\.?)|수?식)\s*(?P<paren>\(\s*)?"
    + _NUMBER + r"(?(paren)\s*\)|(?!\s*\)))(?![A-Za-z0-9_(]|\.\d)"
)
_SUBSCRIPT = re.compile(r"_\s*\{\s*([a-zA-Z0-9])\s*\}")
_MAX_MATCHES = 8


def _file_only(raw: str) -> bool:
    projection = _loads_obj(raw)
    return isinstance(projection, dict) and projection.get("file_only") is True


def _projected_heading(title: str | None, raw: str) -> str | None:
    # A verified block may have outlived its original heading. Never give
    # a file-only match the rank of an explicit heading reference.
    return None if _file_only(raw) else title


def _register_code_guard(conn: sqlite3.Connection) -> None:
    # The hosting Python may lack SQLite JSON functions. Filter code in
    # the candidate query so it consumes none of the formula shortlist.
    def projected_code(raw: str) -> bool:
        projection = _loads_obj(raw)
        return isinstance(projection, dict) and projection.get("span_type") == "code"

    conn.create_function("projected_code", 1, projected_code, deterministic=True)
    conn.create_function("file_only", 1, _file_only, deterministic=True)


def _tokens(text: str) -> tuple[str, ...]:
    # A single subscript character has the same scope with or without
    # braces. Multi-token groups, signs and commands retain their structure.
    return _formula_tokens(_SUBSCRIPT.sub(r"_\1", text))


def _anchors(question: str) -> list[tuple[str, str]]:
    anchors: list[tuple[int, str, str]] = []
    for region in _REGIONS.finditer(question):
        if not (math := region["math"]) or (region.start() and question[region.start() - 1] == "-"):
            continue
        if len(math) > 1200 or "\x00" in math:
            continue
        # A lone variable or price does not identify an equation.
        tokens = _tokens(math)
        if (len(tokens) >= 3 and re.search(r"[=+\-*/^_{}<>≤≥≠]", math)
                and any(char.isalnum() for token in tokens for char in token)):
            anchors.append((region.start(), math, ""))

    # Mask code and math without changing offsets. A trailing equation
    # reference in the question takes priority over a pasted selection.
    prose = _REGIONS.sub(lambda m: "#" * len(m[0]), question)
    for pattern in (_TAG, _REFERENCE):
        for ref in pattern.finditer(prose):
            anchors.append((ref.start(), "", ref["number"]))
    return list(dict.fromkeys((math, tag) for _, math, tag in sorted(anchors, reverse=True)))[:2]


def has_notation(question: str) -> bool:
    return bool(_anchors(question))


def _probe(math: str, tag: str) -> str:
    # FTS ignores case and punctuation, and indexes underscores as part
    # of identifiers. Probe both subscript spellings and layout variants.
    # Each phrase is quoted as data. Only the ordered comparison below
    # can admit a candidate.
    if tag:
        return f'body : "tag {tag}"'
    tokens = _tokens(math)
    compact = "".join(tokens)
    braced = re.sub(r"_([a-zA-Z0-9])", r"_{\1}", compact)
    phrases = dict.fromkeys([math, compact, braced, " ".join(tokens)])
    probes = ['"' + p.replace('"', '""') + '"' for p in phrases]
    # A spacing command can itself be an indexed word between operands.
    # Recover candidates via co-occurrence, still verifying the whole formula.
    words = list(dict.fromkeys(re.findall(r"[^\W_]+", compact)))[:8]
    if len(words) >= 2:
        probes.append("(" + " AND ".join(f'"{word}"' for word in words) + ")")
    return "body : (" + " OR ".join(probes) + ")"


def formula_matches(
    db_path: Path, question: str, *, source_ids: set[int] | None = None,
    heading_matches: Callable[[int, str | None], bool] | None = None,
) -> list[tuple[str, int, int]]:
    """Return span ids and half-open offsets including both delimiters."""
    anchors = _anchors(question)
    if not anchors or source_ids == set():
        return []
    # Restrict the candidate pool before ranking. An excluded source or
    # a derived claim cannot displace eligible L1 text from the shortlist.
    ids = sorted(source_ids or ())
    scope = "AND s.source_id IN (" + ",".join("?" for _ in ids) + ")" if ids else ""
    if heading_matches is not None:
        scope += " AND heading_matches(s.source_id, s.section_title, d.provenance_json)"
    sql = f"""
        SELECT s.id, d.body
        FROM search_documents_fts AS f
        JOIN search_documents AS d ON d.doc_id = f.doc_id
        JOIN source_spans AS s ON s.id = d.record_id
        WHERE search_documents_fts MATCH ?
          AND d.record_type = 'source_span' AND s.span_type <> 'code'
          AND NOT projected_code(d.provenance_json)
          AND (d.source_id IS NULL OR d.source_id = s.source_id)
          {scope}
        ORDER BY bm25(search_documents_fts), s.id LIMIT 32
    """
    groups: list[list[tuple[str, int, int]]] = []
    seen: set[str] = set()
    with db.connect(db_path) as conn:
        _register_code_guard(conn)
        if heading_matches is not None:
            conn.create_function(
                "heading_matches", 3,
                lambda sid, title, raw: heading_matches(sid, _projected_heading(title, raw)),
                deterministic=True,
            )
        for math, tag in anchors:
            expected = _tokens(math)
            hits: list[tuple[str, int, int]] = []
            for span_id, body in conn.execute(sql, (_probe(math, tag), *ids)):
                if span_id in seen:
                    continue
                for region in _REGIONS.finditer(body):
                    if not (candidate := region["math"]):
                        continue
                    if tag:
                        if tag not in _TAG.findall(candidate):
                            continue
                    elif _tokens(candidate) != expected:
                        continue
                    hits.append((span_id, *region.span()))
                    seen.add(span_id)
                    break
                if len(hits) == _MAX_MATCHES:
                    break
            groups.append(hits)
    # A frequent equation must not consume the entire allowance before
    # the second requested expression receives its first result.
    return [hit for batch in zip_longest(*groups) for hit in batch if hit][:_MAX_MATCHES]
