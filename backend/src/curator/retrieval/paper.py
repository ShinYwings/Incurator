"""Verify a named paper's indexed method paragraphs before replacing a global search."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..db._entities import _loads_obj
from ..path_refs import _validate_relative
from ..pipeline.source_spans import classify_span_loss
from ..source_identity import normalize_relpath
from .materializer import pdf_page_revision
from .models import EvidenceItem, QueryRequest
from .natural import _DOCUMENT, _FIELDS, _SOURCES, _usable
from .notation import _register_code_guard

_CONSTRAINED = re.compile(
    r'(?:^|\s)-\S|["`]|\[\[|\b(?:papers|studies|versus|vs|except|excluding|figures?|tables?|pages?)\b'
    r'|\b(?:fig|tab|p)\.\s*\d|\d+\s*(?:쪽|페이지)|(?:그림|도표|표)\s*\d|논문들|다른\s*논문'
    r'|\b(?:contradict\w*|conflict\w*|survey|overview|without|ignore|exclude)\b'
    r'|모순|상충|(?:논문|[a-z0-9+#])(?:은|는|을|를|만)?\s*(?:제외|빼고|말고|대신)', re.I,
)
_NON_PROSE = re.compile(
    r'^(?:\||[-*]?\s*\[\d+\]|(?:fig(?:ure)?|table)\.?\s*(?:\d+|[IVX]+)\b)',
    re.I,
)
_HEADING = re.compile(r"^(?:\*\*|_)([^*_.:]{3,70})[.:](?:\*\*|_)\s+")


def secondary_passage(text: str) -> bool:
    # An explicit figure label can repeat many terms without explaining
    # the mechanism. A prose reference to a figure remains eligible.
    if re.match(r"\s*(?:\*\*-+ Start of picture text|Fig(?:ure)?\.?\s+\d+[.:])", text, re.I):
        return True
    # An inferred reference heading can label the paper's actual conclusion.
    # Require an isolated author list, publication year and venue or pages.
    line = text.strip()
    return bool(
        "\n" not in line
        and re.match(r"^-\s+(?:\[\d+\]\s+)?[A-Z][\w .'-]{1,60},\s+[A-Z][\w .'-]{1,60},", line)
        and re.search(r"\b(?:19|20)\d{2}\b", line)
        and re.search(r"_[A-Z][^_]+_|\bpp\.\s*\d+|\barXiv:\d{4}\.\d{4,5}\b", line)
    )


def _words(text: str) -> set[str]:
    # Fold regular plurals and adverbs in titles, terms and body alike.
    return {w[:-2] if len(w) >= 7 and w.endswith("ally") else
            w[:-3] + "y" if w.endswith("ies") and len(w) > 4 else
            w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall("[a-z]{3,}", text.lower())}


_GENERIC = _words(
    "paper study method research result experiment compare explain work model previous other using "
    "can proposed new algorithm used better worse than those these earlier prior existing current "
    "this that the which how when where with from for are and does have has their they more less"
)


def _paper(conn: sqlite3.Connection, question: str, policy: CurationPolicy | None) -> tuple[int, str] | None:
    # Only the user's original words can scope the lookup. PDF projections
    # may be named .md and have a separate Markdown note with the same title.
    raw = re.findall("[a-zA-Z0-9]+[+#]*|[가-힣]+", question)
    query = " " + " ".join(raw).lower() + " "
    rows = conn.execute("SELECT id,relpath FROM sources WHERE file_type='pdf' LIMIT 4097").fetchall()
    if len(rows) > 4096:
        return None
    found = []
    for sid, path in rows:
        # Imported reference names may append a publication year directly
        # to the final word. Do not count the author or parent folder.
        name = re.split(r"(?:19|20)\d\d\b| - ", Path(path).stem, maxsplit=1)[0]
        title = re.findall("[a-zA-Z0-9]+[+#]*|[가-힣]+", name)
        if not title:
            continue
        # A three-word sequence, distinctive two-word ending or exact
        # mixed-case method name can resolve a title. Never break ties by ID.
        words = [w.lower() for w in title]
        if (any(f" {a} {b} {c} " in query for a, b, c in zip(words, words[1:], words[2:]))
                or (len(title) >= 2 and (len(title) == 2 or f" {words[-3]} " not in query)
                    and min(map(len, title[-2:])) >= 4
                    and f" {words[-2]} {words[-1]} " in query)
                or (len(title[0]) >= 5 and re.search("[a-z][A-Z]", title[0]) and title[0] in raw)):
            # A matching prefix cannot disambiguate a conflicting edition.
            # Refuse completion of the title by extending one of its tokens.
            for a, b in zip(words, words[1:]):
                if re.search(rf" {re.escape(a)} {re.escape(b)}[a-z0-9+#]", query):
                    return None
            # A pair of names elsewhere may be local experiment names.
            # Only the resolved title can introduce the other subject here.
            if re.search(rf" {re.escape(words[-1])} (?:v\d+ |(?:과|와) [a-z])", query):
                return None
            found.append((sid, normalize_relpath(path)))
    if len(found) != 1:
        return None
    sid, path = found[0]
    try:
        _validate_relative(path)
    except ValueError:
        return None
    return (sid, path) if policy is None or policy.allows_source(path) else None


def _verified_page(row: sqlite3.Row, policy: CurationPolicy | None) -> int | None:
    # A verified physical page can supersede an old section page. Suppress
    # the latter's heading when the resolver has only page-level proof.
    proof = _loads_obj(row["provenance_json"])
    page = proof.get("page_number") if isinstance(proof, dict) else None
    if type(page) is not int or page <= 0 or not _usable(row, policy, {}):
        return None
    revision = pdf_page_revision(
        {**row, "section_title": row["original_heading"]}, row["source_hash"], page,
        file_only=proof.get("file_only") is True,
    )
    return page if revision == proof.get("pdf_page_revision") else None


def named_passages(
    path: Path, request: QueryRequest, policy: CurationPolicy | None,
) -> list[EvidenceItem]:
    """Supply a method ranking only when multiple topic words survive in current L1 text."""
    from .lexical import parse_query

    # A second method can be absent from the index. Do not mistake its
    # absence for a uniquely scoped request.
    if (request.source_key or request.is_knowledge_question is False
            or re.search(r"\b(?:compar|contrast)\w*\b.*\b(?:with|to|against|and)\b", request.question, re.I | re.S)
            or _CONSTRAINED.search(request.question) or _CONSTRAINED.search(request.working_query)):
        return []
    with db.connect(path) as conn:
        conn.execute("BEGIN")
        paper = _paper(conn, request.question, policy)
        if paper is None:
            return []
        sid, name = paper
        terms = " ".join(parse_query(f"{request.question} {request.working_query}").terms)
        topics = _words(terms) - _words(Path(name).stem) - _GENERIC
        if len(topics) < 2:
            return []
        # Keep code suppression and revision checks identical to other
        # source-span reads. Never infer relevance from a partial scan.
        _register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        rows = conn.execute(
            f"""SELECT {_FIELDS}, s.source_id, s.toc_id, s.page_number, s.section_title AS original_heading,
                       src.content_hash AS source_hash, d.provenance_json
                {_SOURCES} {_DOCUMENT}
                WHERE s.source_id=? AND s.span_type='paragraph' AND d.doc_id='DOC-source_span-'||s.id
                  AND length(d.body) BETWEEN 60 AND 1200 LIMIT 1025""", (sid,),
        ).fetchall()
    if len(rows) > 1024:
        return []
    native = _words(request.question)
    ranked = []
    for row in rows:
        text = row["body"].strip()
        if _NON_PROSE.match(text) or secondary_passage(text) or classify_span_loss(text):
            continue
        heading = _HEADING.match(text)
        hits = topics & _words(text[heading.end():] if heading else text)
        if not hits or not (page := _verified_page(row, policy)):
            continue
        # Count a heading when a topic recurs in the explanation or the
        # user names the method with two words and prose backs another term.
        head = topics & _words(heading[1]) if heading else set()
        direct = head if len(head & native) >= 2 else head & hits
        rank = (len(direct), len(hits), bool(heading), -page, len(text), row["id"])
        ranked.append((rank, row, hits, page))
    ranked.sort(key=lambda item: item[0], reverse=True)
    if ranked and ranked[0][0][0]:
        # The definition and a separate explanation often share a page.
        # Prefer a standalone passage to a lower-case column fragment.
        # A "where" clause after a display often defines its variables.
        # Break ties using overlap with the definition, then topic rank.
        _, anchor, _, page = ranked[0]
        context = _words(anchor["body"]) - {"the", "with", "for", "that", "from", "and", "are", "this"}

        def overlap(body: str) -> float:
            terms = _words(body)
            shared = context & terms
            return len(shared) / len(context | terms) if len(shared) >= 2 else 0.0

        ranked[1:] = sorted(ranked[1:], key=lambda it: (
            it[3] == page and not re.match(r"(?!where\b)[a-z]", it[1]["body"].lstrip()),
            overlap(it[1]["body"]) if it[3] == page else 0, it[0],
        ), reverse=True)
    best = ranked[:3]
    if len(best) < 2:
        return []
    if len(set().union(*(hits for _, _, hits, _ in best))) < 2:
        # Page-local context cannot crowd out the corroborating topic.
        extras = [item for item in ranked[3:] if item[2] - best[0][2]]
        if not extras:
            return []
        best[-1] = max(extras, key=lambda it: it[0])
    return [EvidenceItem(
        id=row["id"], artifact_id=row["id"], kind="source_span", source_span_ids=[row["id"]],
        title=(row["section_title"] if page == row["page_number"] else None) or name, text=row["body"],
    ) for _, row, _, page in best]
