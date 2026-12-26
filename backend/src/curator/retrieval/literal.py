"""Resolve explicit note and formula references against the indexed L1 revision."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .. import db
from ..curate_yml import CurationPolicy
from ..pipeline.source_spans import _PREVIEW_CHARS
from ..source_identity import normalize_relpath
from .notation import _projected_heading, formula_matches, has_notation

_LINK = re.compile(r"(?<![-\\])\[\[([^\[\]\n]{1,512})\]\]")


@dataclass(frozen=True)
class SourceMatch:
    doc_id: str
    span_id: str
    path: str
    title: str
    body: str
    focus: tuple[int, int] | None


def _key(text: str) -> str:
    # Obsidian can report decomposed filename characters on macOS.
    return normalize_relpath(text.strip()).casefold()


def _resolve(links: list[str], sources: dict[int, str], warnings: list[str]) -> dict[int, set[str]]:
    targets: dict[int, set[str]] = {}
    for link in links:
        note, _, heading = link.split("|", 1)[0].partition("#")
        name = _key(note).removesuffix(".md")
        matches = []
        for sid, path in sources.items():
            candidate = _key(path).removesuffix(".md")
            if name == candidate or ("/" not in name and name == candidate.rsplit("/", 1)[-1]):
                matches.append(sid)
        if len(matches) != 1 or heading.startswith("^"):
            warnings.append("Note reference unavailable or ambiguous. Specify its registered path and heading.")
            continue
        targets.setdefault(matches[0], set()).add(_key(heading))
    return targets


def _current(row: dict) -> bool:
    # Small indexed spans use the compiler's whitespace-collapsed preview.
    # A capped preview cannot certify the full equation. Longer bodies must
    # match the registered content hash, not just a projected CTX filename.
    body = row["body"]
    if len(body) < _PREVIEW_CHARS and row["text_preview"] == body:
        return True
    return hashlib.sha256(body.encode()).hexdigest()[:16] == row["content_hash"]


def source_matches(
    db_path: Path, raw: str, working: str, policy: CurationPolicy | None, warnings: list[str],
) -> list[SourceMatch]:
    """Give explicit source references a small share of a single ranked result."""
    # No index walk for ordinary prose. Restrict link parsing to non-code
    # content so a fenced example does not become a source instruction.
    raw = raw[-8192:]
    parts = re.finditer(r"(?s)(`{3}|~~~).*?(?:\1|$)|`[^`\n]*`|" + _LINK.pattern, raw)
    links = [part[2] for part in parts if part[2]][-3:]
    math = has_notation(raw)
    if not links and not math:
        return []
    with db.connect(db_path) as conn:
        sources = {
            row["id"]: row["relpath"] for row in conn.execute("SELECT id, relpath FROM sources")
            if policy is None or policy.allows_source(normalize_relpath(row["relpath"]))
        }
    targets = _resolve(links, sources, warnings)
    allowed = set(targets if links else sources)
    if not allowed:
        return []

    # Reuse the exact same Unicode comparison in SQLite before the FTS
    # cutoff and on projected rows. Other sections can repeat this formula.
    def heading_matches(source_id: int, title: str | None) -> bool:
        headings = targets.get(source_id)
        return not headings or "" in headings or _key(title or "") in headings

    # Resolve labels and structure before choosing a document. A note title
    # or equation number alone never licenses another note's definition.
    focuses = {sid: (a, b) for sid, a, b in formula_matches(
        db_path, raw, source_ids=allowed, heading_matches=heading_matches if targets else None,
    )} if math else {}
    if math and not focuses:
        warnings.append("No exact indexed expression found. Other results are related evidence only.")
        return []
    ids = tuple(focuses) if math else tuple(targets)
    column = "s.id" if math else "s.source_id"
    marks = ",".join("?" for _ in ids)
    with db.connect(db_path) as conn:
        rows = conn.execute(
            f"""SELECT d.doc_id, d.body, d.title, d.projection_path, d.provenance_json, s.id, s.source_id,
                       s.section_title, s.content_hash, s.text_preview, s.relpath
                FROM source_spans s JOIN search_documents d ON d.record_id=s.id
                WHERE d.record_type='source_span' AND {column} IN ({marks})
                AND (d.source_id IS NULL OR d.source_id=s.source_id)
                ORDER BY s.id""", ids,
        ).fetchall()

    # A newer indexed path cannot authorize an old record by itself.
    # Repeat the same unique-owner, unchanged-source and policy checks
    # used to serve moved passages, once per set of candidate notes.
    changed = [r["id"] for r in rows if r["source_id"] in allowed
               and normalize_relpath(r["relpath"]) != normalize_relpath(sources[r["source_id"]])]
    moved = {}
    if changed:
        from ..pipeline.compile import _paths_from_state_db
        from .evidence import _moved_passages

        try:
            paths = _paths_from_state_db(db_path)
        except RuntimeError:
            # An isolated index has no registered vault to prove a move.
            pass
        else:
            if paths.state_db.resolve() == db_path.resolve():
                moved = _moved_passages(paths, changed, policy)

    terms = set(re.findall(r"\w{3,}", _key(_LINK.sub(" ", working))))
    by_source: dict[int, list[tuple[int, SourceMatch]]] = {}
    for row in rows:
        source = row["source_id"]
        if source not in allowed:
            continue
        if row["id"] not in moved and normalize_relpath(row["relpath"]) != normalize_relpath(sources[source]):
            continue
        if not heading_matches(source, _projected_heading(row["section_title"], row["provenance_json"])):
            continue
        if not _current(row):
            continue
        # Preserve question order for math. For a link choose a passage in
        # the named section using the working query, never SQL insertion order.
        sid = row["id"]
        rank = ids.index(sid) if math else -len(terms.intersection(
            re.findall(r"\w{3,}", _key(row["title"] + " " + row["body"]))
        ))
        match = SourceMatch(
            row["doc_id"], sid, row["projection_path"] or f"source_span/{sid}",
            row["title"] or sources[source], row["body"], focuses.get(sid),
        )
        by_source.setdefault(source, []).append((rank, match))
    if not by_source:
        warnings.append("No complete indexed passage matches the requested reference.")
        return []
    if math and len(by_source) > 1:
        warnings.append("Matching notation occurs in multiple sources. Keep their definitions separate.")
    # Prefer coverage across matching notes, then allow a second equation
    # from a previously represented note. Leave space for semantic matches.
    ranked = [(i, rank, hit) for group in by_source.values()
              for i, (rank, hit) in enumerate(sorted(group, key=lambda pair: pair[0]))]
    return [hit for _, _, hit in sorted(ranked, key=lambda entry: entry[:2])[:4]]
