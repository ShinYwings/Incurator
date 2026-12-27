"""End-to-end L2/L3 compile orchestration (the v0.3.1 `wiki build` core).

Drives the curation-native compile for sources whose L1 (source_spans) exists:

    per source : spans -> knowledge_units -> graph entities/relations
                 -> emit ATM projection pages, set l2_status
    global     : detect communities -> community reports
                 -> emit CON projection pages, set l3_status

The DB is the source of truth; ATM/CON markdown pages are derived projections
emitted for DB-native indexing (SYSTEM_BEHAVIOR.md §22). Source spans are
re-derived from the source here (the DB stores only previews) so units cite the
exact stored span ids.
"""

from __future__ import annotations

import json
import logging
import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from collections.abc import Callable
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Any

from curator.prompt_lifetime import prompt_operation
from .. import config as cfg
from .. import constants as consts
from .. import db, durable_io, parsers
from ..retrieval import materializer
from ..source_identity import normalize_relpath
from . import (
    authored_topology,
    community_reports,
    graph_index,
    knowledge_units,
    projection,
    source_spans,
    synthesis,
)
from .claim_support import (
    AuditReport,
    reconcile_source,
    run_compiler_audit,
    validate_claim_support,
)
from .formula_recovery import (
    classify_formula_loss,
    invalidate_formula_recoveries,
    recover_formula,
)

logger = logging.getLogger(__name__)

ProgressSink = Callable[[str, dict[str, object]], None]
"""``(kind, data) -> None``. Report that something happened during a compile.

Deliberately one verb rather than ``ingest_llm.IngestCallbacks``: that protocol
carries fourteen methods built for the interactive L1 flow (``on_stream_chunk``,
``ask_confirm``, ``on_curation_written``, …), and importing it here would drag an
interactive-CLI contract into a batch compiler and force every test double to
grow fourteen no-ops.

``kind`` uses the vocabulary the ``job_events`` schema already documents —
``status | extracted | page | chunk | error | done`` — so ``wiki jobs events``
needs no new rendering. See SYSTEM_BEHAVIOR §12.1.

A sink observes; it does not checkpoint. L2 extraction is all-or-nothing and
must stay that way.
"""


def _emit(sink: ProgressSink | None, kind: str, **data: object) -> None:
    """Call a progress sink, never letting it affect the compile.

    The guard belongs here and not only inside the sink: a sink is supplied by
    the caller and may be anything, so the compiler must not inherit its bugs.
    The sink's own writer keeps its own guard as defence in depth.
    """
    if sink is None:
        return
    try:
        sink(kind, data)
    except Exception:  # noqa: BLE001 - see docstring: observation is never fatal
        logger.debug("progress sink raised (non-fatal)", exc_info=True)


__all__ = [
    "CompileResult", "compile_source_l2", "compile_global_l3", "reemit_projections",
    "ProgressSink",
    # Plan B (v0.8.0) claim-support validation surface (SYSTEM_BEHAVIOR §26).
    "AuditReport", "validate_claim_support", "run_compiler_audit", "reconcile_source",
    "classify_formula_loss", "invalidate_formula_recoveries", "recover_formula",
    # Plan B (v0.8.0) full-span evidence hydration (SEARCH_ENGINE_SCHEMA §10.2 / F10).
    "SpanTextUnavailable", "hydrate_span_text", "hydrate_spans",
    # Plan B (v0.8.0) staged compiler generations + atomic publish (§26.3).
    "PROMPT_CONTRACT_VERSION", "recompile_source",
]

# The L2 knowledge-unit extraction prompt contract version (Plan B P4). Two
# compiles of the same source under the same contract version are an unchanged
# rebuild and must reuse the authoritative generation (§26.3).
PROMPT_CONTRACT_VERSION = "curator.knowledge_unit_extract@v3"
_POST_PUBLISH_PROJECTION_ERROR = f"{consts.POST_PUBLISH_PROJECTION_PREFIX} failed:"
_POST_PUBLISH_PROJECTION_PENDING = f"{consts.POST_PUBLISH_PROJECTION_PREFIX} pending"


@dataclass
class CompileResult:
    source_id: int
    atom_ids: list[str] = field(default_factory=list)
    concept_ids: list[str] = field(default_factory=list)
    knowledge_unit_ids: list[str] = field(default_factory=list)
    entity_ids: list[str] = field(default_factory=list)
    prompt_trace_ids: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def _source_records(paths: cfg.WikiPaths, relpath: str) -> tuple[str, list[source_spans.SpanRecord]]:
    """Compile the same page-local evidence that instant L1 registers."""
    from ..ingest_raw import _extract_structural_sections, _resolve_reference_source

    parsed = parsers.parse(_resolve_reference_source(paths, paths.root / relpath))
    return parsed.title, source_spans.spans_from_parsed(parsed, _extract_structural_sections(parsed))


def _audit_content_hash(generation: dict[str, Any]) -> str:
    """Read the recovery fingerprint from a generation audit, failing closed."""
    try:
        audit = json.loads(str(generation.get("audit_json") or "{}"))
    except (TypeError, ValueError):
        return ""
    return str(audit.get("content_hash") or "") if isinstance(audit, dict) else ""


# ---------------------------------------------------------------------------
# Full-span evidence hydration (F10 / SEARCH_ENGINE_SCHEMA §10.2).
#
# The DB stores only a 200-char `text_preview`; the full span text is hydrated
# on demand from the registered source file. Hydration re-parses the source with
# the SAME deterministic parser + `spans_from_parsed` that produced the stored
# spans, so every re-derived `content_hash` matches a stored span's hash — which
# IS the verification key. The preview is never silently substituted: an
# unreadable source or a content-hash drift raises `SpanTextUnavailable`, and
# evidence surfaces flag such items rather than passing the preview off as full
# evidence.
# ---------------------------------------------------------------------------


# Keep `IN (?, …)` parameter counts under SQLite's SQLITE_MAX_VARIABLE_NUMBER
# (999 on older builds) so a source with thousands of spans cannot crash bulk
# span queries.
_SQL_VAR_CHUNK = 900


def _source_ids_for_span_ids(conn: Any, span_ids: set[str]) -> set[int]:
    """Resolve span provenance without exceeding SQLite's variable limit."""
    ordered_ids = sorted(span_ids)
    source_ids: set[int] = set()
    for start in range(0, len(ordered_ids), _SQL_VAR_CHUNK):
        chunk = ordered_ids[start:start + _SQL_VAR_CHUNK]
        placeholders = ",".join("?" for _ in chunk)
        source_ids.update(
            int(row["source_id"])
            for row in conn.execute(
                f"SELECT DISTINCT source_id FROM source_spans "
                f"WHERE id IN ({placeholders})",
                tuple(chunk),
            ).fetchall()
        )
    return source_ids


def _atom_ids_for_report(paths: cfg.WikiPaths, report: dict) -> list[str]:
    """Resolve the ATM pages that support a community report's active relations."""
    relation_ids = [str(rid) for rid in (report.get("relation_ids") or []) if rid]
    if not relation_ids:
        return []
    atom_ids: set[str] = set()
    with db.connect(paths.state_db) as conn:
        for start in range(0, len(relation_ids), _SQL_VAR_CHUNK):
            chunk = relation_ids[start:start + _SQL_VAR_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"""
                SELECT DISTINCT ku.atom_node_id
                FROM graph_relation_supports grs
                JOIN knowledge_units ku ON ku.id = grs.knowledge_unit_id
                JOIN compiler_generations g ON g.id = ku.generation_id
                WHERE grs.relation_id IN ({placeholders})
                  AND grs.support_status = 'verified'
                  AND ku.support_status = 'verified'
                  AND ku.retired_at IS NULL
                  AND g.status = 'authoritative'
                  AND ku.atom_node_id IS NOT NULL
                  AND ku.atom_node_id != ''
                """,
                tuple(chunk),
            ).fetchall()
            atom_ids.update(str(row["atom_node_id"]) for row in rows)
    return sorted(atom_ids)


def _concept_id_for_report(report: dict) -> str:
    report_key = str(report.get("id") or report.get("community_key") or "")
    digest = hashlib.sha256(f"concept:{report_key}".encode("utf-8")).hexdigest()[:8]
    return f"{consts.PREFIX_L3}-{digest}"


class SpanTextUnavailable(Exception):
    """A source span's full text could not be hydrated and verified (F10)."""


def _paths_from_state_db(db_path: Path) -> cfg.WikiPaths:
    """Resolve the vault root from the machine-cache marker beside the DB."""
    marker = Path(db_path).resolve().parent / "vault_root"
    if not marker.exists():
        raise RuntimeError(f"Missing vault_root marker beside state DB: {marker}")
    root = Path(marker.read_text(encoding="utf-8").strip()).expanduser().resolve()
    return cfg.paths_from_config(root)


class _SpanTextIndex(dict[str, str]):
    """Full text and its independently verified first physical page, keyed by hash."""

    def __init__(self, texts: dict[str, str], pages: dict[str, int]) -> None:
        super().__init__(texts)
        self.pages = pages
        self.anchors: dict[str, list[str | None]] = {}


def _span_text_index(target: Path) -> _SpanTextIndex:
    from ..ingest_raw import _extract_structural_sections, _infer_sections_from_layout

    # Parse once. Keep the first physical occurrence for repeated text,
    # matching the source-local uniqueness constraint on registered spans.
    parsed = parsers.parse(target)
    sections = _extract_structural_sections(parsed)
    records = source_spans.spans_from_parsed(parsed, sections)
    index = _SpanTextIndex({record.content_hash: record.text for record in records}, {})
    pages = parsed.metadata.get("pdf_pages") if parsed.file_type == "pdf" else None
    if pages:
        for record in records:
            if record.page_number:
                index.pages.setdefault(record.content_hash, record.page_number)
                index.anchors.setdefault(record.content_hash, [record.section_title, record.toc_id])
        # Earlier releases split at inferred headings or joined whole pages
        # under a bookmark. Recover their exact text hashes for old citations
        # without treating a chapter start as the location of a passage.
        if not parsed.metadata.get("pdf_toc"):
            sections.extend(_infer_sections_from_layout(pages, legacy=True))
        for record in source_spans.spans_from_sections(sections):
            index.setdefault(record.content_hash, record.text)
    return index


def _pdf_digest(target: Path) -> bytes:
    # Cache hits must respect the parser's regular-file and cloud access checks.
    from .. import file_access

    if file_access.probe(target) is not file_access.Reachability.OK:
        raise SpanTextUnavailable(f"PDF unavailable: {target.name}")
    digest = hashlib.sha256()
    with target.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.digest()


def _pdf_cache_identity(target: Path, digest: bytes) -> str:
    # An unreadable or malformed distribution must disable reuse, not parsing.
    versions = []
    try:
        from packaging.version import Version

        for package in ("pymupdf", "pymupdf4llm"):
            version = metadata.version(package)
            if not isinstance(version, str):
                return ""
            Version(version)  # Validate but retain the exact version in the key.
            versions.append(version)
    except (ImportError, OSError, KeyError, ValueError):
        return ""
    # Bump the segmentation revision if the parser or span boundaries change.
    key = json.dumps(["pdf-spans-v4", *versions, str(target), digest.hex()])
    return hashlib.sha256(key.encode()).hexdigest()


def _read_pdf_map(cache: Path, identity: str) -> _SpanTextIndex | None:
    # Bind the complete map (including omissions) to the current PDF revision.
    # A partially copied map must never make a genuine citation look missing.
    try:
        checksum, body = cache.read_text(encoding="utf-8").split("\n", 1)
        if checksum != hashlib.sha256((identity + body).encode()).hexdigest():
            return None
        data = json.loads(body)
        if not isinstance(data, dict):
            return None
        index, pages = data.get("texts"), data.get("pages")
        if isinstance(index, dict) and isinstance(pages, dict) and all(
            isinstance(text, str) and source_spans._hash(text) == key for key, text in index.items()
        ) and all(
            key in index and type(page) is int and page > 0 for key, page in pages.items()
        ):
            anchors = data.get("anchors")
            if not isinstance(anchors, dict) or anchors.keys() != pages.keys() or not all(
                isinstance(pair, list) and len(pair) == 2
                and all(x is None or isinstance(x, str) for x in pair)
                for pair in anchors.values()
            ):
                return None
            result = _SpanTextIndex(index, pages)
            result.anchors = anchors
            return result
    except (OSError, ValueError, RecursionError):
        return None
    return None


@lru_cache(maxsize=8)
def _pdf_span_index(
    _source: Path, target: Path, digest: bytes, cache: Path | None, identity: str,
) -> _SpanTextIndex:
    # Each L2 publish hydrates the whole corpus. Keep only private span indexes,
    # isolated by registered path, and never cache a PDF that changed mid-parse.
    # Each Obsidian question starts a new CLI. Reuse exactly one disposable
    # per-source copy in the machine PDF cache, never in the synced vault.
    if cache:
        cached = _read_pdf_map(cache, identity)
        if cached is not None:
            return cached
    index = _span_text_index(target)
    if _pdf_digest(target) != digest:
        raise SpanTextUnavailable("PDF changed during hydration")
    if cache:
        body = json.dumps(
            {"texts": index, "pages": index.pages, "anchors": index.anchors},
            ensure_ascii=False, separators=(",", ":"),
        )
        checksum = hashlib.sha256((identity + body).encode()).hexdigest()
        try:
            durable_io.atomic_write_text(cache, checksum + "\n" + body, mode=0o600)
        except OSError:
            logger.warning("PDF hydration cache unavailable", exc_info=True)
    return index


def _reparse_hash_index(paths: cfg.WikiPaths, relpath: str) -> _SpanTextIndex:
    """Map content hashes to full text at the current reference target."""
    from ..ingest_raw import _resolve_reference_source

    source = paths.root / relpath
    target = _resolve_reference_source(paths, source)
    if target.suffix.lower() != ".pdf":
        return _span_text_index(target)
    resolved = target.resolve(strict=True)
    if resolved.suffix.lower() != ".pdf":
        # Preserve extension-based dispatch for a link to an extensionless file.
        return _span_text_index(target)
    cache = None
    if paths.config_file.is_file():
        name = hashlib.sha256(str(source).encode()).hexdigest()
        cache = paths.pdf_pages / "spans" / f"{name}.json"
    digest = _pdf_digest(resolved)
    identity = _pdf_cache_identity(resolved, digest)
    index = (
        _pdf_span_index(source, resolved, digest, cache, identity)
        if identity else _span_text_index(resolved)
    )
    if _resolve_reference_source(paths, source).resolve(strict=True) != resolved:
        raise SpanTextUnavailable("PDF reference changed during hydration")
    # Reading a large map can race an in-place edit even on a cache hit.
    if _pdf_digest(resolved) != digest:
        raise SpanTextUnavailable("PDF changed during hydration")
    return index


def hydrate_span_text(db_path: Path, span_id: str) -> str:
    """Return a source span's exact full text (SEARCH_ENGINE_SCHEMA §10.2 / F10).

    Re-parses the registered source and returns the span whose ``content_hash``
    matches the stored hash, verifying the hydrated text against it. The 200-char
    preview is never substituted. Raises :class:`SpanTextUnavailable` when the
    source is missing/unreadable or no current span matches the stored hash
    (content drift).
    """
    text = hydrate_spans(db_path, [span_id]).get(span_id)
    if text is None:
        raise SpanTextUnavailable(f"span {span_id} unavailable or no longer matches its source")
    return text


def _markdown_spelling(root: Path, current: str, *alternates: str) -> str | None:
    """Resolve equivalent spellings only if they identify one regular file."""
    from stat import S_ISREG
    from ..path_refs import _validate_relative

    # Prefer the registered form on normalization-insensitive volumes. A
    # Linux vault may instead have only the historical entry, or two files
    # sharing one NFC name. Never let a matching paragraph choose between them.
    found: Path | None = None
    try:
        for name in dict.fromkeys((current, *alternates)):
            _validate_relative(name)
            target = root / name
            if target.resolve() != target:
                return None
            try:
                info = target.stat()
            except FileNotFoundError:
                continue
            if not S_ISREG(info.st_mode) or (found and not found.samefile(target)):
                return None
            found = found or target
    except (OSError, RuntimeError, ValueError):
        return None
    return found.relative_to(root).as_posix() if found else None


def _unchanged_blocks(
    paths: cfg.WikiPaths, relpath: str, rows: list[Any], locations: dict[str, dict],
    *, parsed: parsers.ParsedDocument | None = None,
) -> dict[str, str]:
    """Recover exact Markdown blocks if the parser now splits them differently."""
    # A changed heading/fence boundary can leave the entire original passage
    # intact. Require one complete block in the unchanged registered source.
    # The preview checks identity only. Return the exact parsed block.
    root = paths.root.resolve()
    target = root / relpath
    if (target.suffix.lower() != ".md" or Path(relpath).is_absolute()
            or not target.is_relative_to(root) or target.resolve() != target):
        return {}
    with db.connect(paths.state_db) as conn:
        owners = [r for r in conn.execute("SELECT id, relpath FROM sources")
                  if normalize_relpath(r["relpath"]) == normalize_relpath(relpath)]
    if len(owners) != 1 or owners[0]["id"] != rows[0]["source_id"]:
        return {}
    if parsed is None:
        parsed = parsers.parse(target)
    if parsed.content_hash != rows[0]["source_hash"]:
        return {}
    blocks = [b.strip() for b in re.split(r"\n\s*\n", parsed.text) if b.strip()]
    counts = Counter(blocks)
    # A historical heading can be inside a code fence today. The hash
    # proves text, never its heading or role. Retain such a block as code
    # only. Do not infer structure for a block crossing a fence boundary.
    regions = list(source_spans.markdown_regions(parsed.text))
    wanted = {r["content_hash"]: r for r in rows}
    out: dict[str, str] = {}
    cursor = 0
    for block in blocks:
        start = parsed.text.index(block, cursor)
        cursor = start + len(block)
        row = wanted.get(source_spans._hash(block))
        if (not row or counts[block] != 1
                or " ".join(block.split())[:source_spans._PREVIEW_CHARS] != row["text_preview"]):
            continue
        fenced = next((code for a, b, code in regions if a <= start and cursor <= b), None)
        if fenced is None or (row["span_type"] == "code" and not fenced):
            continue
        locations[row["id"]] = {
            "section_title": None, "toc_id": None, "page_number": None,
            "span_type": "code" if fenced else row["span_type"],
        }
        out[row["id"]] = block
    return out


def _local_markdown_revision(target: Path, parsed: parsers.ParsedDocument) -> bool:
    """Check that the source is still local using its original YAML indentation."""
    from .. import page_writer

    # Normalization erases YAML indentation. Inspect the raw frontmatter
    # from the same revision so a nested type cannot hide a reference.
    # Bad date scalars can raise before the YAML parser reports a syntax
    # error. Isolate them here so other sources in this batch still hydrate.
    from ..parsers.base import normalize_text

    raw = target.read_text(encoding="utf-8", errors="replace")
    if normalize_text(raw) != parsed.text:
        return False
    try:
        page = page_writer.parse_page(raw)
    except (ValueError, OverflowError):
        return False
    return not page.is_invalid and page.frontmatter.get("type") != "reference"


def _alias_passages(
    paths: cfg.WikiPaths, relpath: str, rows: list[Any], locations: dict[str, dict],
) -> dict[str, str]:
    """Verify local Markdown text independently of its historical anchors."""
    from .. import ingest_raw

    # The registered owner is local. Never let a newly synced reference
    # stub redirect this read, even to an identical copy of the passage.
    target = paths.root.resolve() / relpath
    if target.suffix.lower() not in {".md", ".markdown"}:
        return {}
    parsed = parsers.parse(target)
    if (not rows[0]["source_hash"] or parsed.content_hash != rows[0]["source_hash"]
            or not _local_markdown_revision(target, parsed)):
        return {}

    # Ingestion deduplicates by text within a source. Keep every occurrence
    # here so a repeated paragraph cannot inherit an arbitrary heading.
    matches: dict[str, list[source_spans.SpanRecord]] = {}
    fenced_bodies: set[str] = set()
    for record in source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed)):
        matches.setdefault(record.content_hash, []).append(record)
        # A historical formula can now be the complete body of a fenced
        # example. Its inner hash can veto inference, never supply text.
        if record.span_type == "code":
            lines = record.text.strip().splitlines()
            # The parser also emits fences left open through EOF. Only
            # trim a closing run of the same marker at least as long.
            opener = re.match(r"`{3,}|~{3,}", lines[0]) if lines else None
            if opener and len(lines) > 1:
                marker = opener.group()
                end = lines[-1].strip()
                if end.startswith(marker) and not end.strip(marker[0]):
                    lines.pop()
                fenced_bodies.add(source_spans._hash("\n".join(lines[1:]).strip()))
    missing = [
        row for row in rows if row["content_hash"] not in matches
        and row["span_type"] in ("heading_section", "code") and not row["metadata"]
    ]
    out = _unchanged_blocks(paths, relpath, missing, locations, parsed=parsed) if missing else {}
    for sid in out:
        locations[sid]["relpath"] = relpath
    for row in rows:
        occurrences = matches.get(row["content_hash"])
        if not occurrences:
            if row["id"] not in out and row["content_hash"] in fenced_bodies:
                locations[row["id"]] = {"span_type": "code"}
            continue
        if any(r.text != occurrences[0].text for r in occurrences):
            continue
        passage = occurrences[0]
        sid = row["id"]
        out[sid] = passage.text
        location: dict[str, Any] = {"relpath": relpath}
        # Neither a former code role nor a current one can become prose
        # through a spelling repair. Keep the historical row immutable.
        if any(r.span_type == "code" for r in occurrences):
            location["span_type"] = "code"
        # A changed TOC key alone does not invalidate a verified heading.
        # Text without a unique matching location may open only the file.
        if len(occurrences) != 1 or any(
            row[k] != getattr(passage, k) for k in ("span_type", "section_title", "page_number", "text_preview")
        ):
            location.update(section_title=None, toc_id=None, page_number=None, file_only=True)
        elif row["toc_id"] != passage.toc_id:
            location["toc_id"] = None
        locations[sid] = location
    return out


def hydrate_spans(
    db_path: Path, span_ids: list[str], locations: dict[str, dict] | None = None,
    *, file_only_paths: dict[str, tuple[int, str]] | None = None,
) -> dict[str, str]:
    """Best-effort batch hydration, re-parsing each cited source only once.

    Returns ``span_id -> full text`` for every span that hydrates and verifies;
    spans whose source is unavailable or whose hash drifted are omitted, leaving
    the caller to flag them stale/unavailable (the preview is never silently
    presented as full evidence). Serving may separately request verified
    file destinations for ambiguous moves. These cannot enter the index.
    """
    if not span_ids:
        return {}
    # Location overrides belong to this proof only. Never mutate the
    # registered path or heading, which remain inputs to scope checks.
    if locations is None:
        locations = {}
    # Chunk the IN (...) parameter list under SQLite's variable cap so a source
    # with thousands of spans does not crash bulk hydration.
    rows: list[Any] = []
    with db.connect(db_path) as conn:
        for start in range(0, len(span_ids), _SQL_VAR_CHUNK):
            chunk = span_ids[start:start + _SQL_VAR_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            rows.extend(
                conn.execute(
                    "SELECT s.id, s.relpath, s.content_hash, s.text_preview, s.span_type, "
                    "s.source_id, s.metadata, s.section_title, s.toc_id, s.page_number, "
                    "src.relpath AS current_path, src.file_type, "
                    "src.is_reference, src.content_hash AS source_hash FROM source_spans s "
                    f"LEFT JOIN sources src ON src.id=s.source_id WHERE s.id IN ({placeholders})",
                    tuple(chunk),
                ).fetchall()
            )
    paths = _paths_from_state_db(db_path)
    by_relpath: dict[str, list[Any]] = {}
    aliases: dict[tuple[str, str], list[Any]] = {}
    moved: list[str] = []
    for row in rows:
        # An old section start is not proof of a physical location. Clear
        # it even when the file is missing, inaccessible or has drifted.
        if row["file_type"] == "pdf":
            locations[row["id"]] = {"page_number": None}
            if (not row["current_path"]
                    or normalize_relpath(row["relpath"]) != normalize_relpath(row["current_path"])):
                continue
        # Do not reparse a reassigned old path, even if the same paragraph
        # exists there. A move needs the same proof as a local query.
        if (row["current_path"] and row["file_type"] == "md"
                and normalize_relpath(row["relpath"]) != normalize_relpath(row["current_path"])):
            moved.append(row["id"])
        elif (row["file_type"] == "md" and not row["is_reference"]
              and row["current_path"] and row["current_path"] != row["relpath"]):
            aliases.setdefault((row["current_path"], row["relpath"]), []).append(row)
        else:
            by_relpath.setdefault(row["relpath"], []).append(row)

    # SQLite uniqueness is bytewise. Verify normalized ownership once for
    # this batch and resolve each alias pair once, before parsing any spans.
    out: dict[str, str] = {}
    if aliases and paths.state_db.resolve() == db_path.resolve():
        owners: dict[str, list[tuple]] = {}
        with db.connect(db_path) as conn:
            for owner in conn.execute("SELECT id, relpath, file_type, is_reference, content_hash FROM sources"):
                owners.setdefault(normalize_relpath(owner["relpath"]), []).append(tuple(owner))
        root = paths.root.resolve()
        for (current, stored), group in aliases.items():
            # A revision or reference-mode change between reads cancels the proof.
            owner_key = (group[0]["source_id"], current, "md", 0, group[0]["source_hash"])
            if owners.get(normalize_relpath(current)) != [owner_key]:
                continue
            spelling = _markdown_spelling(root, current, stored)
            if spelling:
                try:
                    out.update(_alias_passages(paths, spelling, group, locations))
                except (OSError, RuntimeError, parsers.ParserError):
                    logger.debug("Local Markdown unavailable for '%s'", spelling, exc_info=True)
    if moved and paths.state_db.resolve() == db_path.resolve():
        from ..retrieval.evidence import _moved_passages

        verified = _moved_passages(paths, moved, None, file_only_paths=file_only_paths)
        for sid in moved:
            item = verified.get(sid)
            if item and item.locator:
                out[sid] = item.text
                locations[sid] = {"relpath": item.locator.relpath}
    for relpath, group in by_relpath.items():
        try:
            index = _reparse_hash_index(paths, relpath)
            missing = [
                row for row in group if row["content_hash"] not in index
                and row["file_type"] == "md" and not row["is_reference"]
                and row["span_type"] in ("heading_section", "code")
                and not row["metadata"]
            ]
            if missing and paths.state_db.resolve() == db_path.resolve():
                out.update(_unchanged_blocks(paths, relpath, missing, locations))
        except Exception as e:
            # KEEP broad: best-effort batch hydration — a source that is missing
            # or unparseable just omits its spans (caller flags them); now logged
            # instead of swallowed silently.
            logger.debug("Span hydration skipped for '%s' (source unavailable): %s", relpath, e)
            continue
        for row in group:
            text = index.get(row["content_hash"])
            if text is not None:
                out[row["id"]] = text
                if row["file_type"] == "pdf":
                    location = locations[row["id"]]
                    location["page_number"] = index.pages.get(row["content_hash"])
                    # An exact page can still contain several sections. Do
                    # not grant the historical heading a stronger proof.
                    if (location["page_number"] and (row["section_title"] or row["toc_id"])
                            and index.anchors.get(row["content_hash"]) != [row["section_title"], row["toc_id"]]):
                        location["file_only"] = True
    return out


@prompt_operation()
def compile_source_l2(
    paths: cfg.WikiPaths,
    client: Any,
    source_id: int,
    *,
    curate_spec_hash: str = "",
    on_progress: ProgressSink | None = None,
) -> CompileResult:
    """Compile one source's L2: knowledge_units + graph, emit ATM pages.

    Re-derives source spans from the source (stable ids via content-hash dedup),
    extracts knowledge units, builds graph entities/relations, and emits one ATM
    projection page per unit. Sets the source's l2_status.

    ``on_progress`` is optional and defaults to ``None`` on purpose: this
    function has 28 call sites in ``test_authored_topology.py`` alone plus
    ``ingest_llm.py``, and a required parameter would rewrite all of them for no
    gain. When supplied (the background worker does), events are emitted at the
    boundaries below and — via ``extract_knowledge_units`` — once per extraction
    batch, which is where a long L2 actually spends its time.
    """
    with db.connect(paths.state_db) as conn:
        row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        if row is None:
            return CompileResult(source_id=source_id, error=f"no source id {source_id}")
        source = dict(row)
    relpath = source["relpath"]
    context_id = source.get("context_id") or ""
    prior_generation = db.get_authoritative_generation(paths.state_db, source_id)
    projection_state = str(source.get("layer_error") or "")
    if (
        prior_generation is not None
        and (
            projection_state == _POST_PUBLISH_PROJECTION_PENDING
            or (
                str(source.get("l2_status") or "") == "error"
                and projection_state.startswith(_POST_PUBLISH_PROJECTION_ERROR)
            )
        )
        and prior_generation["prompt_contract_version"] == PROMPT_CONTRACT_VERSION
        and _audit_content_hash(prior_generation) == source.get("content_hash")
    ):
        return _recover_published_source(
            paths,
            source_id=source_id,
            context_id=str(context_id),
        )
    db.set_source_layer_status(paths.state_db, source_id, "l2", "running")
    try:
        title, spans = _source_records(paths, relpath)
    except Exception as e:
        # KEEP broad: L2 parse boundary — any parse failure is surfaced (l2 status
        # set to error + returned as a CompileResult error), never swallowed.
        db.set_source_layer_status(paths.state_db, source_id, "l2", "error", error=str(e))
        return CompileResult(source_id=source_id, error=f"parse failed: {e}")

    span_ids = source_spans.store_source_spans(paths.state_db, source_id, relpath, spans)
    span_inputs = [
        {"id": span_ids[i], "text": spans[i].text, "section_title": spans[i].section_title}
        for i in range(len(span_ids))
    ]
    _emit(on_progress, "status", phase="l2", stage="spans_stored", spans=len(span_ids))

    # A generation still `staged` for this source belongs to a run that DIED —
    # the failure handler that releases its units lives in an `except` block, so
    # a SIGKILL or a power cut never reaches it. Measured: killing a compile
    # mid-graph left GEN-a3863b97 staged with all 5,358 extracted units pinned to
    # it and ZERO adoptable, so the next run would have re-paid 85 minutes of
    # extraction. Two compiles for one source never run concurrently, so any
    # pre-existing staged generation here is by definition abandoned.
    _release_orphaned_staged_generations(paths.state_db, source_id)

    ku_result = knowledge_units.extract_knowledge_units(
        paths.state_db,
        client,
        source_id=source_id,
        source_title=title,
        spans=span_inputs,
        curate_spec_hash=curate_spec_hash,
        on_progress=on_progress,
    )
    if not ku_result.ok:
        error_msg = "; ".join(ku_result.errors) or "knowledge unit extraction failed"
        materializer.materialize_search_documents(paths.state_db)
        db.set_source_layer_status(
            paths.state_db, source_id, "l2", "error",
            error=error_msg,
        )
        return CompileResult(
            source_id=source_id,
            prompt_trace_ids=[ku_result.trace_id] if ku_result.trace_id else [],
            error=error_msg,
        )

    _emit(on_progress, "status", phase="l2", stage="publishing",
          units=len(ku_result.unit_ids))

    # --- Copy-on-stage staging + atomic publish (SYSTEM_BEHAVIOR §26.3) ------
    # A fresh staged generation OWNS this compile's extracted units. They are
    # validated and gated BEFORE any served write: a blocked gate (or any error)
    # discards the staged units and leaves the prior authoritative generation —
    # its rows, ATM pages, graph, and search — completely untouched. No ATM page,
    # graph entity, or search doc is written for a staged generation.
    gen_id = db.create_compiler_generation(
        paths.state_db, prompt_contract_version=PROMPT_CONTRACT_VERSION, source_id=source_id
    )
    try:
        authored_data = authored_topology.empty_authored_topology(str(relpath))
        if authored_topology.is_markdown_path(str(relpath)):
            source_text = (paths.root / str(relpath)).read_text(
                encoding="utf-8", errors="replace"
            )
            authored_data = authored_topology.extract_authored_topology(
                paths.root,
                str(relpath),
                source_text,
            )
        db_path = paths.state_db
        with db.connect(db_path) as conn:
            conn.executemany(
                "UPDATE knowledge_units SET generation_id = ? WHERE id = ?",
                ((gen_id, uid) for uid in ku_result.unit_ids),
            )
        span_texts = {str(item["id"]): str(item["text"]) for item in span_inputs}
        # One transaction per group amortizes validation reads and writes
        # while releasing the writer between groups on book-length sources.
        # All groups remain staged and resumable until the publish gate.
        group_size = 256
        for start in range(0, len(ku_result.unit_ids), group_size):
            with db.connect(db_path) as conn:
                for uid in ku_result.unit_ids[start:start + group_size]:
                    validate_claim_support(db_path, uid, span_texts=span_texts, conn=conn)
        # Graph LLM extraction runs DURING staging (returning data IN MEMORY) so a
        # graph failure occurs BEHIND the publish gate: it discards the staged
        # units and never leaves a published generation without its graph (§26.3).
        # The persist (no LLM) happens only after the gate + flip.
        staged_units = db.list_generation_units(paths.state_db, gen_id)
        graph_data = graph_index.extract_graph_data(
            paths.state_db, client, units=staged_units,
            valid_span_ids=span_ids, curate_spec_hash=curate_spec_hash,
        )
        if not graph_data.ok:
            raise RuntimeError(
                "graph extraction failed: " + ("; ".join(graph_data.errors) or "unknown")
            )
        _run_publish_gate(paths.state_db, source_id)
        # Reconcile (carrying unchanged claims' stable ids into this generation),
        # persist the in-memory graph, and publish — ALL in ONE transaction, so
        # ANY exception (reconcile, graph persist, or the flip) rolls the prior
        # authoritative state AND the graph back unchanged (§26.3 atomic publish).
        # The outer except then discards only the still-staged candidates.
        fingerprint = _source_content_hash(paths.state_db, source_id)
        authored_graph = authored_topology.AuthoredPersistence()
        with db.connect(paths.state_db) as conn:
            # Bind graph support to the final ids of exactly the units the
            # extractor saw. A carried omission never asserted this relation.
            stable_ids: dict[str, str] = {}
            reconcile_source(
                paths.state_db, source_id,
                current_span_ids=span_ids, candidate_unit_ids=ku_result.unit_ids,
                generation_id=gen_id, stable_ids=stable_ids, conn=conn,
            )
            graph = graph_index.persist_graph_data(
                paths.state_db, graph_data, conn=conn, stable_ids=stable_ids,
                units=staged_units, source_lineage_hash=source["content_hash"],
            )
            authored_graph = authored_topology.persist_authored_topology(
                paths.state_db,
                authored_data,
                source_id=source_id,
                generation_id=gen_id,
                conn=conn,
            )
            # A full source extraction supersedes its old claims. The
            # DB-only revalidator, in contrast, cannot retire checkpoints.
            _retire_prior_generation_units(paths.state_db, source_id, gen_id, conn=conn)
            _publish_generation(
                paths.state_db,
                source_id,
                gen_id,
                fingerprint,
                authored_relation_ids=authored_graph.relation_ids,
                conn=conn,
            )
            # The staged graph batches have now been persisted into the graph and
            # published. Drop them INSIDE this transaction, so they disappear
            # exactly when the generation becomes authoritative — never before,
            # and never after a publish that rolled back.
            #
            # `conn` is not optional here, for TWO reasons. Semantically, a
            # delete that committed on its own would destroy the resume that a
            # rolled-back publish still needs. Mechanically, this transaction
            # holds the write lock: dropping `conn=conn` was measured to fail 12
            # tests on SQLite busy-timeouts, not on a wrong result.
            db.delete_graph_batch_results(paths.state_db, source_id, conn=conn)
            newly_active: list[str] = []
            for relation_id in authored_graph.relation_ids:
                status = db.compile_relation_lifecycle(
                    paths.state_db,
                    relation_id=relation_id,
                    conn=conn,
                )
                if (
                    status == "active"
                    and relation_id in authored_graph.activated_relation_ids
                ):
                    newly_active.append(relation_id)
            db.retire_community_reports_for_relation_endpoints_on_connection(
                conn,
                newly_active,
            )
            # This marker commits atomically with the authoritative generation.
            # If the process exits before the post-commit projection phase can
            # report success or failure, the next attempt recovers from the DB
            # instead of invoking the LLM again.
            conn.execute(
                "UPDATE sources SET layer_error = ? WHERE id = ?",
                (_POST_PUBLISH_PROJECTION_PENDING, source_id),
            )
    except Exception as e:
        # KEEP broad: transactional rollback boundary — ANY staged-compile failure
        # must discard the staged generation and surface (l2 error), so a partial
        # generation is never published.
        # NOT a delete: the extraction is the expensive half and it survives the
        # failure so the next run can adopt it (SYSTEM_BEHAVIOR L2 item 4).
        released = _release_staged_units_for_resume(paths.state_db, gen_id)
        db.discard_compiler_generation(paths.state_db, gen_id)
        if released:
            logger.info(
                "staged compile failed for source %s; kept %d extracted unit(s) "
                "for a resume", source_id, released,
            )
        db.set_source_layer_status(
            paths.state_db, source_id, "l2", "error", error=f"staged compile failed: {e}"
        )
        return CompileResult(
            source_id=source_id,
            prompt_trace_ids=[ku_result.trace_id] if ku_result.trace_id else [],
            error=f"staged compile failed: {e}",
        )

    # Canonical publish has committed. Stable projection identities and
    # dependencies are persisted before disposable markdown/search output.
    try:
        units = _finalize_published_source(
            paths,
            source_id=source_id,
            context_id=str(context_id),
            source_path=str(relpath),
        )
    except Exception as e:
        error_msg = f"{_POST_PUBLISH_PROJECTION_ERROR} {e}"
        db.set_source_layer_status(
            paths.state_db,
            source_id,
            "l2",
            "error",
            error=error_msg,
        )
        return CompileResult(
            source_id=source_id,
            prompt_trace_ids=[ku_result.trace_id] if ku_result.trace_id else [],
            error=error_msg,
        )

    atom_ids = [str(unit["atom_node_id"]) for unit in units]
    trace_ids = [t for t in (ku_result.trace_id, graph.trace_id) if t]
    l2_status = (
        "done" if db.list_serving_units(paths.state_db, source_id) else "skipped"
    )
    db.set_source_layer_status(paths.state_db, source_id, "l2", l2_status)
    return CompileResult(
        source_id=source_id,
        atom_ids=atom_ids,
        knowledge_unit_ids=[str(unit["id"]) for unit in units],
        entity_ids=sorted(
            graph.resolved_entity_ids | set(authored_graph.entity_ids)
        ),
        prompt_trace_ids=trace_ids,
    )


def _finalize_published_source(
    paths: cfg.WikiPaths,
    *,
    source_id: int,
    context_id: str,
    source_path: str = "",
    recover: bool = False,
) -> list[dict]:
    """Persist stable projection identity, then emit disposable output.

    A normal compile rewrites only this source's ATM pages and the DB-native
    search corpus. Recovery uses the workspace-wide DB re-emitter so any
    partially written ATM/CON/SYN projection is repaired without another LLM
    call or compiler generation.
    """
    units, all_source_atom_ids = _persist_source_projection_state(
        paths,
        source_id=source_id,
        context_id=context_id,
    )
    if recover:
        reemit_projections(paths)
        return units

    live_atom_ids = {str(unit["atom_node_id"]) for unit in units}
    paths.atoms.mkdir(parents=True, exist_ok=True)
    for stale_atom_id in sorted(all_source_atom_ids - live_atom_ids):
        (paths.atoms / f"{stale_atom_id}.md").unlink(missing_ok=True)
    for unit in units:
        atom_id = str(unit["atom_node_id"])
        page = projection.emit_atom_markdown(
            unit,
            atom_id,
            source_path=source_path,
        )
        (paths.atoms / f"{atom_id}.md").write_text(page, encoding="utf-8")
    materializer.materialize_search_documents(paths.state_db)
    return units


def _persist_source_projection_state(
    paths: cfg.WikiPaths,
    *,
    source_id: int,
    context_id: str,
) -> tuple[list[dict], set[str]]:
    """Persist stable ATM ids and canonical dependencies before file output."""
    from ..db_sync import (
        clear_row_tombstone_on_connection,
        delete_rows_with_tombstones_on_connection,
        record_row_tombstone_on_connection,
    )

    with db.connect(paths.state_db) as conn:
        rows = conn.execute(
            "SELECT ku.* FROM knowledge_units ku "
            "JOIN compiler_generations g ON g.id = ku.generation_id "
            "JOIN sources s ON s.id = ku.source_id AND s.id = g.source_id "
            "WHERE ku.source_id = ? AND ku.retired_at IS NULL "
            "AND ku.support_status = 'verified' AND g.status = 'authoritative' "
            "ORDER BY ku.created_at",
            (source_id,),
        ).fetchall()
        live_unit_ids: set[str] = set()
        live_atom_ids: set[str] = set()
        desired_edge_ids: set[str] = set()
        all_source_atom_ids = {
            str(row["atom_node_id"])
            for row in conn.execute(
                "SELECT atom_node_id FROM knowledge_units "
                "WHERE source_id = ? AND atom_node_id IS NOT NULL "
                "AND atom_node_id != ''",
                (source_id,),
            ).fetchall()
        }
        for row in rows:
            unit_id = str(row["id"])
            atom_id = str(row["atom_node_id"] or projection.new_atom_id())
            live_unit_ids.add(unit_id)
            live_atom_ids.add(atom_id)
            if not row["atom_node_id"]:
                revision = db.strict_successor_timestamp(row["updated_at"])
                conn.execute(
                    "UPDATE knowledge_units SET atom_node_id = ?, updated_at = ? "
                    "WHERE id = ?",
                    (atom_id, revision, unit_id),
                )
            if context_id:
                edge_id = f"{context_id}:{atom_id}"
                desired_edge_ids.add(edge_id)
                conn.execute(
                    "INSERT OR IGNORE INTO dag_edges "
                    "(id, from_id, to_id, edge_type, source_id, created_at) "
                    "VALUES (?, ?, ?, 'extracted_from', ?, ?)",
                    (
                        edge_id,
                        context_id,
                        atom_id,
                        source_id,
                        db._now_iso(),
                    ),
                )
                clear_row_tombstone_on_connection(
                    conn,
                    "dag_edges",
                    {"id": edge_id},
                )
            try:
                span_ids = json.loads(str(row["source_span_ids"] or "[]"))
            except (TypeError, ValueError):
                span_ids = []
            if not isinstance(span_ids, list):
                span_ids = []
            for span_id in span_ids:
                dependency_hash = str(row["prompt_run_id"] or "")
                existing = conn.execute(
                    "SELECT dependency_hash FROM artifact_dependencies "
                    "WHERE artifact_id = ? AND depends_on_id = ? "
                    "AND depends_on_type = 'source_span'",
                    (unit_id, str(span_id)),
                ).fetchone()
                if (
                    existing is not None
                    and str(existing["dependency_hash"]) == dependency_hash
                ):
                    continue
                db.record_artifact_dependency(
                    paths.state_db,
                    artifact_id=unit_id,
                    artifact_type="knowledge_unit",
                    depends_on_id=str(span_id),
                    depends_on_type="source_span",
                    dependency_hash=dependency_hash,
                    conn=conn,
                )

        stale_unit_ids = [
            str(row["id"])
            for row in conn.execute(
                "SELECT id FROM knowledge_units WHERE source_id = ?",
                (source_id,),
            ).fetchall()
            if str(row["id"]) not in live_unit_ids
        ]
        for start in range(0, len(stale_unit_ids), _SQL_VAR_CHUNK):
            chunk = stale_unit_ids[start:start + _SQL_VAR_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            dependency_rows = conn.execute(
                "SELECT created_at FROM artifact_dependencies "
                "WHERE artifact_type = 'knowledge_unit' "
                f"AND artifact_id IN ({placeholders})",
                tuple(chunk),
            ).fetchall()
            dependency_revision = db.strict_successor_timestamp(
                *(row["created_at"] for row in dependency_rows)
            )
            delete_rows_with_tombstones_on_connection(
                conn,
                "artifact_dependencies",
                "artifact_type = 'knowledge_unit' "
                f"AND artifact_id IN ({placeholders})",
                tuple(chunk),
                deleted_at=dependency_revision,
            )

        stale_edges = [
            row
            for row in conn.execute(
                "SELECT * FROM dag_edges WHERE source_id = ?",
                (source_id,),
            ).fetchall()
            if str(row["id"]) not in desired_edge_ids
        ]
        for row in stale_edges:
            record_row_tombstone_on_connection(
                conn,
                "dag_edges",
                row,
                deleted_at=db.strict_successor_timestamp(row["created_at"]),
            )
        if stale_edges:
            conn.executemany(
                "DELETE FROM dag_edges WHERE id = ?",
                [(row["id"],) for row in stale_edges],
            )

        stale_atom_ids = sorted(all_source_atom_ids - live_atom_ids)
        for start in range(0, len(stale_atom_ids), _SQL_VAR_CHUNK):
            chunk = stale_atom_ids[start:start + _SQL_VAR_CHUNK]
            placeholders = ",".join("?" for _ in chunk)
            for row in conn.execute(
                f"SELECT * FROM atoms WHERE id IN ({placeholders})",
                tuple(chunk),
            ).fetchall():
                record_row_tombstone_on_connection(
                    conn,
                    "atoms",
                    row,
                    deleted_at=db.strict_successor_timestamp(row["last_updated"]),
                )
            conn.execute(
                f"DELETE FROM atoms WHERE id IN ({placeholders})",
                tuple(chunk),
            )

    units = db.list_serving_units(paths.state_db, source_id)
    return units, all_source_atom_ids


def _recover_published_source(
    paths: cfg.WikiPaths,
    *,
    source_id: int,
    context_id: str,
) -> CompileResult:
    try:
        units = _finalize_published_source(
            paths,
            source_id=source_id,
            context_id=context_id,
            recover=True,
        )
    except Exception as e:
        error_msg = f"{_POST_PUBLISH_PROJECTION_ERROR} {e}"
        db.set_source_layer_status(
            paths.state_db,
            source_id,
            "l2",
            "error",
            error=error_msg,
        )
        return CompileResult(source_id=source_id, error=error_msg)
    db.set_source_layer_status(
        paths.state_db,
        source_id,
        "l2",
        "done" if units else "skipped",
    )
    return CompileResult(
        source_id=source_id,
        atom_ids=[str(unit["atom_node_id"]) for unit in units],
        knowledge_unit_ids=[str(unit["id"]) for unit in units],
    )


# ---------------------------------------------------------------------------
# Staged compiler generations + atomic publish (SYSTEM_BEHAVIOR §26.3, SCHEMA
# §20.3). A Plan-B-owned compile stages its claims in a `GEN-` generation that
# becomes authoritative only after the publish-gate audit passes; a failed
# compile discards the staged generation and leaves the prior authoritative one
# (and its served state) untouched — no partial authoritative publish.
# ---------------------------------------------------------------------------


def _source_content_hash(db_path: Path, source_id: int) -> str:
    with db.connect(db_path) as conn:
        row = conn.execute(
            "SELECT content_hash FROM sources WHERE id = ?", (source_id,)
        ).fetchone()
    return row["content_hash"] if row else ""


def _generation_summary(source_id: int, gen: dict) -> dict:
    """Deterministic, timestamp-free summary of an authoritative generation, so
    an unchanged rebuild returns a value equal to the prior publish (§26.3)."""
    audit = json.loads(gen.get("audit_json") or "{}")
    return {
        "source_id": source_id,
        "status": gen["status"],
        "prompt_contract_version": gen["prompt_contract_version"],
        "content_hash": audit.get("content_hash", ""),
        "unit_ids": audit.get("unit_ids", []),
        "unit_count": audit.get("unit_count", 0),
    }


def _run_publish_gate(
    db_path: Path, source_id: int, *, conn: Any = None
) -> None:
    """The publish gate (§26.3): raise if the compiler audit finds any
    structural violation that blocks publishing the served set. Pass ``conn`` to
    audit the caller's uncommitted transaction, so the gate checks the exact
    re-validated state about to be published."""
    report = run_compiler_audit(db_path, conn=conn)
    if report.publish_blocking:
        raise RuntimeError(
            f"compiler audit blocked publish for source {source_id}: "
            f"{report.publish_blocking}"
        )


def _release_orphaned_staged_generations(db_path: Path, source_id: int) -> int:
    """Release units pinned to a `staged` generation left by a killed run.

    `_release_staged_units_for_resume` runs in an `except` handler, so it covers
    every failure the process survives and none that it does not. A hard kill
    strands the extraction: the units keep a `generation_id`, which makes them
    invisible to `_adoptable_unit_ids`, and nothing else ever cleans them up.

    Returns the number of units released.
    """
    with db.connect(db_path) as conn:
        orphans = [
            str(r[0]) for r in conn.execute(
                "SELECT id FROM compiler_generations "
                "WHERE source_id = ? AND status = 'staged'",
                (source_id,),
            ).fetchall()
        ]
    released = 0
    for gen_id in orphans:
        released += _release_staged_units_for_resume(db_path, gen_id)
        db.discard_compiler_generation(db_path, gen_id)
        logger.info(
            "released orphaned staged generation %s for source %s", gen_id, source_id
        )
    return released


def _release_staged_units_for_resume(db_path: Path, generation_id: str) -> int:
    """Return a failed generation's extracted units to the resumable pool.

    Until v0.62.0 this DELETED the staged rows, and that is what made per-batch
    persistence worthless in the case it was built for. Measured live: a
    673-page source completed all 277 extraction batches (81.5 minutes, every
    run `ok`), the staged compile hit a 429, and this function removed every row
    the extraction had just written. A resume then found nothing.

    Setting `generation_id = NULL` leaves exactly the rows the resume predicate
    looks for (`_adoptable_unit_ids`), and leaves nothing servable: NULL is not
    an authoritative generation, search materialization joins
    `compiler_generations`, and the compiler audit filters on it (§20.1).

    The rows this touches are ONLY this run's extraction output. The stamp at
    the top of the staging block is the sole writer of `generation_id = gen_id`
    outside the publish transaction, and `reconcile_source`'s carry-forward runs
    inside `with db.connect(...)`, which rolls back before this handler runs —
    verified, not assumed. So a previously authoritative unit can never be
    un-published here.

    Claim supports are deliberately KEPT with their units: an adopted unit is
    adopted whole, and deleting supports whose units survive is what
    `dangling_supports` (publish-blocking) is designed to catch.

    Leftovers do not accumulate. The next extraction for the source either
    adopts them or deletes them by conditional discard, and any that survive to
    the next successful publish are retired by
    `_retire_prior_generation_units`, which retires `generation_id IS NULL`.
    """
    with db.connect(db_path) as conn:
        cursor = conn.execute(
            "UPDATE knowledge_units SET generation_id = NULL, updated_at = ? "
            "WHERE generation_id = ?",
            (db._now_iso(), generation_id),
        )
        return int(cursor.rowcount or 0)


def _retire_prior_generation_units(
    db_path: Path, source_id: int, generation_id: str, *, conn: Any = None
) -> None:
    """Retire the source's active units that are NOT part of the generation being
    published (their generation becomes 'discarded' on publish, so they leave
    serving; retiring also drops their claim_supports — §26.3, §20.5 #3).
    Pass ``conn`` to run inside a caller's transaction (atomic publish)."""
    with db._maybe_conn(db_path, conn) as c:
        prior = [
            str(r[0]) for r in c.execute(
                "SELECT id FROM knowledge_units WHERE source_id = ? AND retired_at IS NULL "
                "AND (generation_id IS NULL OR generation_id != ?)",
                (source_id, generation_id),
            ).fetchall()
        ]
    for uid in prior:
        db.retire_knowledge_unit(db_path, uid, conn=conn)


def _publish_generation(
    db_path: Path,
    source_id: int,
    generation_id: str,
    fingerprint: str,
    *,
    authored_relation_ids: tuple[str, ...] = (),
    conn: Any = None,
) -> None:
    """Record the verified set and flip ownership inside the caller's transaction."""
    verified_ids = sorted(
        str(u["id"]) for u in db.list_generation_units(db_path, generation_id, conn=conn)
    )
    audit_json = json.dumps(
        {
            "authored_relation_ids": sorted(set(authored_relation_ids)),
            "content_hash": fingerprint,
            "unit_ids": verified_ids,
            "unit_count": len(verified_ids),
        },
        sort_keys=True,
    )
    db.publish_compiler_generation(db_path, generation_id, audit_json=audit_json, conn=conn)


def _generation_authored_relation_ids(generation: dict | None) -> tuple[str, ...] | None:
    if generation is None:
        return None
    return db.generation_authored_relation_ids(generation.get("audit_json"))


def _reconcile_db_only_authored_membership(
    *,
    source_id: int,
    prior: dict | None,
    generation_id: str,
    fingerprint: str,
    conn: Any,
) -> tuple[str, ...]:
    source_owned_ids = {
        str(row[0])
        for row in conn.execute(
            "SELECT r.id FROM graph_relations r "
            "JOIN compiler_generations g ON g.id = r.generation_id "
            "WHERE r.edge_class = 'authored' AND g.source_id = ?",
            (source_id,),
        ).fetchall()
    }
    carried: tuple[str, ...] = ()
    if prior is not None:
        try:
            prior_audit = json.loads(prior.get("audit_json") or "{}")
        except (TypeError, ValueError):
            prior_audit = {}
        requested = _generation_authored_relation_ids(prior)
        prior_ids = {
            str(row[0])
            for row in conn.execute(
                "SELECT id FROM graph_relations "
                "WHERE edge_class = 'authored' AND generation_id = ?",
                (prior["id"],),
            ).fetchall()
        }
        if (
            isinstance(prior_audit, dict)
            and prior_audit.get("content_hash") == fingerprint
            and requested is not None
            and set(requested) == prior_ids
        ):
            carried = requested

    for relation_id in carried:
        conn.execute(
            "UPDATE graph_relations SET generation_id = ?, "
            "lifecycle_status = 'provisional', quarantine_reason = '', "
            "reeval_trigger = '', updated_at = ? WHERE id = ?",
            (generation_id, db._now_iso(), relation_id),
        )
    db.retire_graph_relations_on_connection(
        conn,
        source_owned_ids - set(carried),
    )
    return carried


def recompile_source(
    db_path: Path, source_id: int, *, _inject_failure: str | None = None
) -> dict:
    """Stage, validate, and atomically publish one source's compiled claims as a
    `GEN-` generation (SYSTEM_BEHAVIOR §26.3) — the DB-level re-publish path (no
    LLM). Revalidate published units plus unowned legacy seeds. Exclude
    interrupted checkpoints and discarded or in-flight generations.

    - Unchanged rebuild — same source `content_hash` + same prompt contract
      version — reuses the existing authoritative generation and returns the
      identical summary (no duplicate accumulation, no count amplification).
    - A failed compile (`_inject_failure`, an audit violation, or any raised
      error) discards the staged generation and re-raises; the prior
      authoritative generation, projections, and search state are untouched
      (the attribution and gate share one rollback boundary).

    `_inject_failure` is a test seam that simulates a failure at the staged
    compile boundary.
    """
    fingerprint = _source_content_hash(db_path, source_id)
    prior = db.get_authoritative_generation(db_path, source_id)
    if (
        prior is not None
        and _inject_failure is None
        and prior["prompt_contract_version"] == PROMPT_CONTRACT_VERSION
        and _audit_content_hash(prior) == fingerprint
    ):
        materializer.materialize_search_documents(db_path)
        return _generation_summary(source_id, prior)

    gen_id = db.create_compiler_generation(
        db_path, prompt_contract_version=PROMPT_CONTRACT_VERSION, source_id=source_id
    )
    try:
        if _inject_failure:
            raise RuntimeError(f"compile failure injected: {_inject_failure}")
        # Attribute exactly the claims being revalidated, then check their
        # uncommitted state. The discarded-history exemption must never
        # apply to an incoming claim. Legacy seeds lack a producer trace.
        with db.connect(db_path) as conn:
            conn.execute(
                "UPDATE knowledge_units SET generation_id = ? "
                "WHERE source_id = ? AND retired_at IS NULL AND ("
                "generation_id IN (SELECT id FROM compiler_generations WHERE source_id = ? "
                "AND status = 'authoritative') OR "
                "(generation_id IS NULL AND COALESCE(prompt_run_id, '') = ''))",
                (gen_id, source_id, source_id),
            )
            unit_ids = conn.execute(
                "SELECT id FROM knowledge_units WHERE generation_id = ? AND retired_at IS NULL "
                "ORDER BY created_at, id", (gen_id,),
            ).fetchall()
            for row in unit_ids:
                validate_claim_support(db_path, str(row[0]), conn=conn)
            _run_publish_gate(db_path, source_id, conn=conn)
            authored_relation_ids = _reconcile_db_only_authored_membership(
                source_id=source_id,
                prior=prior,
                generation_id=gen_id,
                fingerprint=fingerprint,
                conn=conn,
            )
            _publish_generation(
                db_path,
                source_id,
                gen_id,
                fingerprint,
                authored_relation_ids=authored_relation_ids,
                conn=conn,
            )
            for relation_id in authored_relation_ids:
                db.compile_relation_lifecycle(
                    db_path,
                    relation_id=relation_id,
                    conn=conn,
                )
    except Exception:
        # KEEP broad: transactional rollback — discard the staged generation on
        # any failure and re-raise so the caller sees the real error.
        db.discard_compiler_generation(db_path, gen_id)
        raise

    published = db.get_authoritative_generation(db_path, source_id)
    assert published is not None  # just published above
    materializer.materialize_search_documents(db_path)
    return _generation_summary(source_id, published)


def compile_global_l3(
    paths: cfg.WikiPaths,
    client: Any,
    *,
    curate_spec_hash: str = "",
) -> list[str]:
    """Global L3 (claim-grounded, SYSTEM_BEHAVIOR §27.5/§27.8): deterministically
    rebuild the authoritative community/report generation from ``active`` relations
    over canonical entities, fill each served report with LLM prose, and emit CON
    pages.

    A relation grounds a report once **≥1 independent source** asserts it (§27.2);
    only a relation with no verified support is excluded. There is still no broad
    community-span fallback (SYSTEM_BEHAVIOR §27.5). The deterministic
    ``db.rebuild_graph_generation`` builds the report identity + grounding and
    retires stale communities BEFORE this prose pass / synthesis consume them.

    Returns the list of concept (CON) page ids written. Sets l3_status='done'
    for sources whose L2 is done.
    """
    # (1) Deterministic claim-grounded compile: relation lifecycle -> active
    # topology -> community/report skeletons (identity, exact active relations,
    # eligible support spans, dependency hashes), retiring stale communities (§27.5).
    db.rebuild_graph_generation(paths.state_db)

    concept_ids: list[str] = []
    report_concept_ids: dict[str, str] = {}
    paths.concepts.mkdir(parents=True, exist_ok=True)
    l3_errors: list[str] = []
    l4_errors: list[str] = []
    # (2) Prose pass over each served report, guarded by exact revision.
    # rebuild_graph_generation already recorded the report's precise artifact
    # dependencies (report->relation, report->span), so the prose pass adds no
    # broad dependency rows.
    for report in db.list_community_reports(paths.state_db):
        try:
            rep_id = community_reports.generate_report_prose(
                paths.state_db, client, report, curate_spec_hash=curate_spec_hash
            )
            if not rep_id:
                continue
            full = db.get_community_report(paths.state_db, rep_id)
            if not full or full["retired_at"] is not None:
                continue
            concept_id = _concept_id_for_report(full)
            full["atom_ids"] = _atom_ids_for_report(paths, full)
            page = projection.emit_concept_markdown(full, concept_id)
            (paths.concepts / f"{concept_id}.md").write_text(page, encoding="utf-8")
            concept_ids.append(concept_id)
            report_concept_ids[rep_id] = concept_id
        except Exception as e:
            # KEEP broad: per-report prose is best-effort — collect the error and
            # continue so one bad report does not abort the whole L3 pass; the
            # synthesis below can still consume the completed reports.
            logger.warning("Community report prose failed: %s", e)
            l3_errors.append(str(e))

    # L4 Synthesis: distill all community reports into shared corpus-wide insights.
    # Skipped automatically when the report corpus is unchanged.
    # NO `if not l3_errors:` gate here (ROADMAP C2).
    #
    # That gate blocked L4 whenever ANY report's prose failed, and `l3_errors`
    # collects one entry per failed report. Across 417 reports with a provider
    # that refuses on capacity, it was never empty — so in the whole vault's
    # history `synthesis_nodes` never received a single row, while three
    # retrieval paths read that table.
    #
    # It was inherited rather than decided: f663a0a split a shared `errors` list
    # into l3/l4 while fixing status truthfulness and carried the condition over.
    # And it contradicted what it guarded — `generate_synthesis` hashes its corpus
    # and skips when unchanged, i.e. it is built to be re-run as the corpus fills,
    # which is exactly what the gate prevented.
    #
    # Synthesis now runs over the reports that HAVE prose and re-runs when more
    # gain it (see `pipeline/synthesis.py`), so a partial L3 yields a partial-but-
    # honest L4 that completes itself rather than nothing at all.
    try:
        # Return value intentionally unused: L4's per-source status is derived
        # below from what the synthesis nodes actually CITE, not from whether
        # this call returned ids — it returns the existing ids unchanged on its
        # skip path, which is precisely what made the old status line wrong.
        synthesis.generate_synthesis(
            paths, client, curate_spec_hash=curate_spec_hash,
            concept_ids_by_report=report_concept_ids,
        )
    except Exception as e:
        # KEEP broad: synthesis is the final best-effort L4 step; record the
        # error (surfaced via the errors list) rather than crashing L3.
        logger.warning("L4 synthesis failed: %s", e)
        l4_errors.append(str(e))

    # Mark L3 done for sources whose L2 is complete.
    with db.connect(paths.state_db) as conn:
        rows = conn.execute(
            f"SELECT id FROM sources WHERE l2_status = '{consts.STATUS_DONE}'"
        ).fetchall()
        l2_done_ids = [r["id"] for r in rows]
    
    # `layer_error` is ONE column shared by all four layers, so the two writes
    # below cannot each carry their own message — the second would clobber the
    # first. Compose a single layer-tagged message and write it once.
    #
    # The two error lists are kept apart because conflating them made both
    # statuses lie: a synthesis failure marked L3 `error` even though clustering
    # had succeeded, and the L4 message claimed "synthesis not attempted" in the
    # one case where it demonstrably had been attempted and had thrown.
    l3_error_msg = "; ".join(l3_errors) if l3_errors else None
    l4_error_msg = "; ".join(l4_errors) if l4_errors else None
    error_msg = "; ".join(
        part
        for part in (
            f"l3: {l3_error_msg}" if l3_error_msg else "",
            f"l4: {l4_error_msg}" if l4_error_msg else "",
        )
        if part
    ) or None

    live_reports = db.list_community_reports(paths.state_db)
    report_span_ids = {
        span_id
        for report in live_reports
        for span_id in (report.get("source_span_ids") or [])
    }
    # L4 reached a source only if a synthesis node actually CITES a report
    # carrying that source's spans -- derived the same way as
    # `_mark_clean_sync_status` below, which had it right all along.
    #
    # This used to be `report_source_ids if synthesis_ids else set()`, which was
    # safe only under the invariant v0.69.6 deliberately removed: L4 previously
    # ran only when EVERY report had prose, so "in a report" and "fed into
    # synthesis" were the same set. Since v0.69.6 synthesis skips prose-less
    # reports, and `generate_synthesis` returns the EXISTING node ids on its
    # unchanged-corpus path, so `synthesis_ids` is non-empty on almost every
    # round. A source whose report is still a bare skeleton was therefore marked
    # `l4_status='done'` in the same round it was marked `l3_status='error'`.
    synthesis_report_ids = {
        report_id
        for node in synthesis.current_synthesis_nodes(paths.state_db)
        for report_id in (node.get("community_report_ids") or [])
    }
    synthesis_span_ids = {
        span_id
        for report in live_reports
        if report.get("id") in synthesis_report_ids
        for span_id in (report.get("source_span_ids") or [])
    }
    report_source_ids: set[int] = set()
    synthesis_source_ids: set[int] = set()
    if report_span_ids or synthesis_span_ids:
        with db.connect(paths.state_db) as conn:
            if report_span_ids:
                report_source_ids = _source_ids_for_span_ids(conn, report_span_ids)
            if synthesis_span_ids:
                synthesis_source_ids = _source_ids_for_span_ids(conn, synthesis_span_ids)

    for sid in l2_done_ids:
        l3_status = "error" if l3_errors else (
            "done" if sid in report_source_ids else "skipped"
        )
        # SYSTEM_BEHAVIOR §4.1: a layer that was attempted and failed is
        # `error`, never `skipped`. `skipped` means "this source contributed
        # nothing to the layer" — a different, non-failing outcome. Reporting a
        # failure as `skipped` is what let a broken L4 read as an ordinary no-op.
        # L4's status reflects L4's OWN work, the same principle f663a0a applied
        # to L3. Now that a partial L3 no longer blocks synthesis, ORing in
        # `l3_errors` would report a layer that ran and succeeded as failed.
        source_l4_status = "error" if l4_errors else (
            "done" if sid in synthesis_source_ids else "skipped"
        )
        db.set_source_layer_status(
            paths.state_db, sid, "l3", l3_status, error=error_msg
        )
        # UNSET: the composed message written by the l3 call above already
        # covers both layers. Passing an error here would clobber it.
        db.set_source_layer_status(
            paths.state_db, sid, "l4", source_l4_status, error=db.UNSET
        )

    # L3 commits per report. Even if other reports failed, publish the
    # committed subset and drop invalidated search rows before reporting it.
    materializer.materialize_search_documents(paths.state_db)
    if l3_errors or l4_errors:
        raise RuntimeError(f"L3 global clustering encountered errors: {error_msg}")

    return concept_ids


def reemit_projections(paths: cfg.WikiPaths) -> dict[str, int]:
    """Re-emit the derived L2/L3 markdown corpus from the authoritative DB records.

    Realizes the compile-model invariant: the DB is the source of truth and the
    ``.curator/Collections`` markdown is a disposable projection. Existing ATM/CON
    projection files are deleted first, then re-emitted from current
    ``knowledge_units`` / ``community_reports`` rows — so the search projection always
    reflects the DB after any correction. Source truth (CTX/spans, 03_Notes,
    04_Resources) is never touched.

    Returns counts of emitted atom/concept pages.
    """
    with db.connect(paths.state_db) as conn:
        source_rows = conn.execute(
            "SELECT id, relpath, context_id FROM sources"
        ).fetchall()
    source_ids = [int(row["id"]) for row in source_rows]
    source_relpaths = {
        int(row["id"]): str(row["relpath"])
        for row in source_rows
    }
    for row in source_rows:
        _persist_source_projection_state(
            paths,
            source_id=int(row["id"]),
            context_id=str(row["context_id"] or ""),
        )

    live_reports = db.list_community_reports(paths.state_db)
    report_span_ids = {
        span_id
        for report in live_reports
        for span_id in (report.get("source_span_ids") or [])
    }
    synthesis_span_ids = {
        span_id
        for node in synthesis.current_synthesis_nodes(paths.state_db)
        for report_id in (node.get("community_report_ids") or [])
        for report in live_reports
        if report.get("id") == report_id
        for span_id in (report.get("source_span_ids") or [])
    }
    report_source_ids: set[int] = set()
    synthesis_source_ids: set[int] = set()
    with db.connect(paths.state_db) as conn:
        serving_source_ids = {
            int(row["source_id"])
            for row in conn.execute(
                """
                SELECT DISTINCT ku.source_id
                FROM knowledge_units ku
                JOIN compiler_generations g ON g.id = ku.generation_id
                JOIN sources s ON s.id = ku.source_id AND s.id = g.source_id
                WHERE ku.retired_at IS NULL
                  AND ku.support_status = 'verified'
                  AND g.status = 'authoritative'
                """
            ).fetchall()
        }
        if report_span_ids:
            report_source_ids = _source_ids_for_span_ids(conn, report_span_ids)
        if synthesis_span_ids:
            synthesis_source_ids = _source_ids_for_span_ids(conn, synthesis_span_ids)
        completed_rows = conn.execute(
            "SELECT id, l2_status, l3_status, l4_status, layer_error FROM sources "
            "WHERE l2_status IN ('done', 'skipped')"
        ).fetchall()
    for row in completed_rows:
        source_id = int(row["id"])
        has_layer_error = bool(row["layer_error"])
        desired_l2 = "done" if source_id in serving_source_ids else "skipped"
        if row["l2_status"] != desired_l2:
            db.set_source_layer_status(
                paths.state_db, source_id, "l2", desired_l2
            )
        if has_layer_error and row["l3_status"] == "error":
            desired_l3 = "error"
        elif desired_l2 == "skipped":
            desired_l3 = "skipped"
        else:
            desired_l3 = (
                "done"
                if desired_l2 == "done" and source_id in report_source_ids
                else "skipped"
            )
        if row["l3_status"] != desired_l3:
            db.set_source_layer_status(
                paths.state_db, source_id, "l3", desired_l3
            )
        if has_layer_error and row["l4_status"] == "error":
            desired_l4 = "error"
        elif desired_l2 == "skipped":
            desired_l4 = "skipped"
        else:
            desired_l4 = (
                "done"
                if desired_l2 == "done" and source_id in synthesis_source_ids
                else "skipped"
            )
        if row["l4_status"] != desired_l4:
            db.set_source_layer_status(
                paths.state_db, source_id, "l4", desired_l4
            )

    paths.contexts.mkdir(parents=True, exist_ok=True)
    with db.connect(paths.state_db) as conn:
        current_context_ids = {
            str(row["context_id"])
            for row in conn.execute(
                "SELECT context_id FROM sources "
                "WHERE context_id IS NOT NULL AND context_id != ''"
            ).fetchall()
        }
    for stale in paths.contexts.glob(f"{consts.PREFIX_L1}-*.md"):
        if stale.stem not in current_context_ids:
            stale.unlink()
            db.delete_page_hash(
                paths.state_db,
                f"{paths.contexts.name}/{stale.name}",
            )

    paths.atoms.mkdir(parents=True, exist_ok=True)
    paths.concepts.mkdir(parents=True, exist_ok=True)
    for stale in paths.atoms.glob(f"{consts.PREFIX_L2}-*.md"):
        stale.unlink()
    for stale in paths.concepts.glob(f"{consts.PREFIX_L3}-*.md"):
        stale.unlink()

    n_atoms = 0
    for sid in source_ids:
        # Serving projection rebuild: only authoritative-generation units (§26.3).
        for unit in db.list_serving_units(paths.state_db, sid):
            atom_id = unit.get("atom_node_id") or projection.new_atom_id()
            page = projection.emit_atom_markdown(
                unit, atom_id, source_path=source_relpaths.get(sid, "")
            )
            (paths.atoms / f"{atom_id}.md").write_text(page, encoding="utf-8")
            n_atoms += 1

    n_concepts = 0
    report_concept_ids: dict[str, str] = {}
    for report in db.list_community_reports(paths.state_db):
        concept_id = _concept_id_for_report(report)
        report["atom_ids"] = _atom_ids_for_report(paths, report)
        page = projection.emit_concept_markdown(report, concept_id)
        (paths.concepts / f"{concept_id}.md").write_text(page, encoding="utf-8")
        report_concept_ids[report["id"]] = concept_id
        n_concepts += 1

    synthesis_nodes = synthesis.current_synthesis_nodes(paths.state_db)
    with db.connect(paths.state_db) as conn:
        for node in synthesis_nodes:
            concept_ids = sorted(
                {
                    report_concept_ids[report_id]
                    for report_id in (node.get("community_report_ids") or [])
                    if report_id in report_concept_ids
                }
            )
            if list(node.get("concept_ids") or []) != concept_ids:
                conn.execute(
                    "UPDATE synthesis_nodes SET concept_ids = ?, updated_at = ? WHERE id = ?",
                    (json.dumps(concept_ids), db._now_iso(), node["id"]),
                )

    n_synthesis = synthesis.reemit_synthesis(paths)
    materializer.materialize_search_documents(paths.state_db)
    from .. import sync as sync_state

    sync_state.update_all_page_hashes(
        paths,
        layer_dirs=(paths.atoms, paths.concepts, paths.synthesis),
    )

    return {
        "contexts": len(list(paths.contexts.glob(f"{consts.PREFIX_L1}-*.md"))),
        "atoms": n_atoms,
        "concepts": n_concepts,
        "synthesis": n_synthesis,
    }
