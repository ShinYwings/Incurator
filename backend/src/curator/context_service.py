"""Unified context service boundary for agent-facing evidence packs."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

from . import config as cfg
from . import curate_yml, db, asset_identity
from .db.schema import _chunked
from .retrieval import evidence as evidence_mod
from .retrieval import router
from .source_identity import normalize_relpath
from .retrieval.models import EvidenceItem, EvidencePack, QueryRequest, StructuredLocator

__all__ = ["ContextService"]

_DEFAULT_BUDGET_LIMIT = 16000
_DEFAULT_RESERVED_TOKENS = 1000

# Plan F P8 route admission (SYSTEM_BEHAVIOR §31.8). ContextService serves every
# Plan-A route whose evidence is mapped into the progressive pack path. As of the
# explore-unification work (v0.20.0) `explore` is admitted: its grounding evidence
# flows through the shared pack path and its follow-up/insight generation is a
# synthesis-phase consumer (QueryOrchestrator), not a divergent retrieval pipeline.
# Any non-admitted or operationally disabled route degrades to `local`.
_ADMITTED_ROUTES = frozenset({"local", "source-section", "global", "explore"})
# Always-available safe baselines; never subject to rollback disabling.
_SAFE_ROUTES = frozenset({"local", "source-section"})
_DEGRADE_ROUTE = "local"
_DISABLED_ROUTES_ENV = "INCURATOR_DISABLED_ROUTES"


def _disabled_routes_from_env() -> frozenset[str]:
    raw = os.environ.get(_DISABLED_ROUTES_ENV, "")
    return frozenset(part.strip() for part in raw.split(",") if part.strip())


def _admit_route(
    route: str, reason: str, disabled_routes: frozenset[str]
) -> tuple[str, str, str | None]:
    """Gate the chosen route to the ContextService-admitted set.

    Returns ``(served_route, reason, downgraded_from)``. ``downgraded_from`` is the
    originally chosen route when it was rejected (experimental/unadmitted or rolled
    back), else ``None``. Safe baseline routes are never disabled. No retrieval runs
    for a rejected route — admission happens before `build_evidence`, so a rejected
    route never produces a second/divergent retrieval path.
    """
    if route not in _SAFE_ROUTES and route in disabled_routes:
        return _DEGRADE_ROUTE, f"{reason}; route '{route}' disabled (rollback) → local", route
    if route not in _ADMITTED_ROUTES:
        return _DEGRADE_ROUTE, f"{reason}; route '{route}' not admitted to ContextService → local", route
    return route, reason, None


# Locked feedback types (SYSTEM_BEHAVIOR §31.6). Append-only `FBK-*` events.
_FEEDBACK_TYPES = frozenset(
    {
        "relevant",
        "irrelevant",
        "incorrect",
        "stale",
        "insufficient",
        "duplicate",
        "new_insight",
        "correction",
        "promotion_request",
    }
)


def _new_prefixed_id(prefix: str, payload: str) -> str:
    return f"{prefix}-{hashlib.sha256(payload.encode('utf-8')).hexdigest()[:12]}"


def _question_hash(request: QueryRequest) -> str:
    raw = request.working_query.strip()
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _evidence_json(items: list[EvidenceItem]) -> list[dict[str, Any]]:
    return [
        {
            "id": item.id,
            "kind": item.kind,
            "title": item.title,
            "score": item.score,
            "source_span_ids": item.source_span_ids,
            "community_report_id": item.community_report_id,
            "synthesis_node_id": item.synthesis_node_id,
            "memory_path_id": item.memory_path_id,
        }
        for item in items
    ]


def _build_retrieval_trace(
    pack: EvidencePack,
    route: str,
    reason: str,
    *,
    selected_items: list[EvidenceItem],
    omitted_counts: dict[str, int],
) -> dict[str, Any]:
    base = pack.retrieval_trace.copy() if pack.retrieval_trace else {}
    base.update({
        "contract_version": "1",
        "retrieval_execution_id": pack.retrieval_execution_id,
        "route": {"selected": route, "reason": reason},
        "selection": {
            "candidate_count": len(pack.items) + sum(pack.omitted_counts.values()),
            "selected_count": len(selected_items),
            "omitted_counts": omitted_counts,
        },
        "warnings": pack.warnings,
    })
    return base


def _hash_epoch_rows(conn, sql: str) -> tuple[int, str]:
    hasher = hashlib.sha256()
    count = 0
    for row in conn.execute(sql):
        count += 1
        hasher.update(str(row[0]).encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(str(row[1] or "").encode("utf-8"))
        hasher.update(b"\n")
    return count, hasher.hexdigest()


def _source_epoch(paths: cfg.WikiPaths, conn: sqlite3.Connection | None = None) -> dict[str, Any]:
    # Both halves describe the same committed corpus. A child action already
    # owns the write transaction for its snapshot check and handle admission.
    with db._maybe_conn(paths.state_db, conn) as conn:
        if not conn.in_transaction:
            conn.execute("BEGIN")
        source_count, source_hash = _hash_epoch_rows(
            conn,
            "SELECT id, content_hash FROM sources ORDER BY id",
        )
        span_count, span_hash = _hash_epoch_rows(
            conn,
            "SELECT id, content_hash FROM source_spans ORDER BY id",
        )
    return {
        "algorithm": "id_content_hash_v1",
        "source_count": source_count,
        "span_count": span_count,
        "source_content_hash": source_hash,
        "span_content_hash": span_hash,
    }


def _digest(epoch: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(epoch, sort_keys=True).encode("utf-8")).hexdigest()


def _snapshot_scope(paths: cfg.WikiPaths, policy_hash: str, request: QueryRequest) -> str:
    # Preserve the original request scope without persisting the question
    # or raw source and workspace paths. Only the source epoch varies on rebase.
    closure: dict[str, Any] = {
        "contract_version": "1",
        "schema_version": db.SCHEMA_VERSION,
        "workspace_path": str(paths.root.resolve()),
        "policy_hash": policy_hash,
        "request": {
            "mode": request.mode,
            "source_key": request.source_key,
            "workspace_path": request.workspace_path,
        },
        "tokenizer": "conservative",
    }
    if request.knowledge_mode:
        closure["request"]["knowledge_mode"] = request.knowledge_mode
    return _digest(closure)


def _snapshot_id(scope: str, epoch: str) -> str:
    digest = _digest({"scope": scope, "source_epoch": epoch})
    return f"SNAP-{digest[:12]}"


def _snapshot(paths: cfg.WikiPaths, *, policy_hash: str, request: QueryRequest) -> dict[str, Any]:
    scope = _snapshot_scope(paths, policy_hash, request)
    epoch = _digest(_source_epoch(paths))
    return {
        "snapshot_id": _snapshot_id(scope, epoch),
        "source_epoch_hash": epoch,
        "db_schema_version": db.SCHEMA_VERSION,
        "policy_hash": policy_hash,
        "tokenizer": "conservative",
    }


def _estimate_tokens(text: str) -> int:
    char_estimate = (len(text) + 3) // 4
    byte_estimate = (len(text.encode("utf-8")) + 2) // 3
    return max(1, char_estimate, byte_estimate)


def _expansion_handle(item_id: str) -> str:
    return f"EXP-{hashlib.sha256(item_id.encode('utf-8')).hexdigest()[:12]}"


def _verification_handle(item_id: str) -> str:
    return f"VER-{hashlib.sha256(item_id.encode('utf-8')).hexdigest()[:12]}"


def _apply_budget(
    items: list[EvidenceItem],
    *,
    limit_tokens: int,
    max_items: int | None = None,
) -> tuple[list[EvidenceItem], list[EvidenceItem], dict[str, int | str]]:
    limit = max(0, limit_tokens)
    reserved = min(_DEFAULT_RESERVED_TOKENS, max(0, limit // 4))
    available = max(0, limit - reserved)
    selected: list[EvidenceItem] = []
    omitted: list[EvidenceItem] = []

    def current(it: EvidenceItem) -> bool:
        return (it.source_span_ids == [it.id] and it.evidence_status == "ok"
                and it.truth_status in ("", "source_supported") and bool(it.text.strip()))

    used = 0
    for item in items:
        if max_items is not None and len(selected) >= max_items:
            omitted.append(item)
            continue
        cost = _estimate_tokens(item.text)
        # A longer ranked quote may no longer fit beside its rule. Only
        # project a verified alternative when the rule survived admission.
        # Keep the original intact for expansion if neither version fits.
        if used + cost > available and item.compact_condition and current(item):
            anchor, excerpt = item.compact_condition
            if (excerpt and excerpt in item.text and any(it.id == anchor and current(it) for it in selected)
                    and used + (short_cost := _estimate_tokens(excerpt)) <= available):
                item = replace(item, text=excerpt, compact_condition=None)
                cost = short_cost
        # Only constrain admission after ranking. The original omitted order
        # and full payloads belong to this snapshot for later expansion.
        if used + cost <= available:
            selected.append(item)
            used += cost
        else:
            omitted.append(item)
    # A longer same-span preview must never cost a later passage its
    # place. Spend only what remains after the original admission pass.
    for i, item in enumerate(selected):
        expanded = item.expanded_claim
        if expanded and len(expanded) <= 1200 and current(item) and item.text in expanded:
            extra = _estimate_tokens(expanded) - _estimate_tokens(item.text)
            if used + extra <= available:
                selected[i] = replace(item, text=expanded, expanded_claim="")
                used += extra
    budget: dict[str, int | str] = {
        "limit_tokens": limit_tokens,
        "used_tokens": used,
        "reserved_tokens": reserved,
        "omitted_items": len(omitted),
        "estimation_mode": "conservative",
    }
    return selected, omitted, budget


def _selected_refs(items: list[EvidenceItem]) -> dict[str, list[str]]:
    source_span_ids: list[str] = []
    community_report_ids: list[str] = []
    synthesis_node_ids: list[str] = []
    memory_path_ids: list[str] = []
    seen_spans: set[str] = set()
    seen_reports: set[str] = set()
    seen_synthesis: set[str] = set()
    seen_paths: set[str] = set()
    for item in items:
        for span_id in item.source_span_ids:
            if span_id not in seen_spans:
                source_span_ids.append(span_id)
                seen_spans.add(span_id)
        if item.community_report_id and item.community_report_id not in seen_reports:
            community_report_ids.append(item.community_report_id)
            seen_reports.add(item.community_report_id)
        if item.synthesis_node_id and item.synthesis_node_id not in seen_synthesis:
            synthesis_node_ids.append(item.synthesis_node_id)
            seen_synthesis.add(item.synthesis_node_id)
        if item.memory_path_id and item.memory_path_id not in seen_paths:
            memory_path_ids.append(item.memory_path_id)
            seen_paths.add(item.memory_path_id)
    return {
        "source_span_ids": source_span_ids,
        "community_report_ids": community_report_ids,
        "synthesis_node_ids": synthesis_node_ids,
        "memory_path_ids": memory_path_ids,
    }


def _selected_refs_from_payloads(items: list[dict[str, Any]]) -> dict[str, list[str]]:
    source_span_ids: list[str] = []
    community_report_ids: list[str] = []
    synthesis_node_ids: list[str] = []
    memory_path_ids: list[str] = []
    seen_spans: set[str] = set()
    seen_reports: set[str] = set()
    seen_synthesis: set[str] = set()
    seen_paths: set[str] = set()
    for item in items:
        for sid in item.get("source_span_ids", []):
            sid_str = str(sid)
            if sid_str not in seen_spans:
                source_span_ids.append(sid_str)
                seen_spans.add(sid_str)
        report_id = item.get("community_report_id")
        if report_id:
            report_id_str = str(report_id)
            if report_id_str not in seen_reports:
                community_report_ids.append(report_id_str)
                seen_reports.add(report_id_str)
        synthesis_id = item.get("synthesis_node_id")
        if synthesis_id:
            synthesis_id_str = str(synthesis_id)
            if synthesis_id_str not in seen_synthesis:
                synthesis_node_ids.append(synthesis_id_str)
                seen_synthesis.add(synthesis_id_str)
        path_id = item.get("memory_path_id")
        if path_id:
            path_id_str = str(path_id)
            if path_id_str not in seen_paths:
                memory_path_ids.append(path_id_str)
                seen_paths.add(path_id_str)
    return {
        "source_span_ids": source_span_ids,
        "community_report_ids": community_report_ids,
        "synthesis_node_ids": synthesis_node_ids,
        "memory_path_ids": memory_path_ids,
    }


class _FileOnlyMarkdown(StructuredLocator):
    """Use the file name for display without altering the ranking title."""


class _FileOnlyMove(_FileOnlyMarkdown):
    """A verified destination whose original passage is still unverified."""


def _locator_from_span(
    span: dict[str, Any], source: dict[str, Any] | None, *, locator_type: type[StructuredLocator] = StructuredLocator,
) -> StructuredLocator:
    # Single identity authority (SYSTEM_BEHAVIOR §29.6): is_reference and the
    # authoritative external open target (abs_path) come from one place.
    ident = asset_identity.from_source_row(source)
    relpath = span.get("relpath") or ident.relpath
    file_type = (source or {}).get("file_type", "md")
    if file_type == "pdf":
        source_kind = "vault_pdf"
    elif ident.is_reference:
        source_kind = "external_uri"
    elif relpath and str(relpath).lstrip("/").startswith("02_Wiki/"):
        source_kind = "promoted_wiki"
    else:
        source_kind = "vault_markdown"

    logical = str((source or {}).get("logical_source_id") or "")
    external_uri = None
    if ident.is_reference:
        external_uri = (
            f"zotero://open-pdf/library/items/{logical.split(':', 1)[1]}"
            if logical.startswith("zotero:")
            else ((source or {}).get("external_ref") or (source or {}).get("import_origin_ref"))
        )

    heading = span.get("section_title")
    toc_id = span.get("toc_id")
    page_number = span.get("page_number")
    if not relpath:
        locator_status = "fallback_source"
    elif heading or toc_id or page_number:
        locator_status = "exact"
    else:
        locator_status = "fallback_file"

    return locator_type(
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


def _locator_map(db_path: Path, items: list[EvidenceItem]) -> dict[str, StructuredLocator]:
    span_ids = sorted({span_id for item in items for span_id in item.source_span_ids})
    if not span_ids:
        return {}
    from .db._entities import _loads_obj
    from .retrieval.materializer import pdf_page_revision

    # A span with a deleted parent cannot authorize a locator. Resolve
    # citations and source metadata together in one bounded read snapshot.
    spans = []
    sources = {}
    with db.connect(db_path) as conn:
        conn.execute("BEGIN")
        for chunk in _chunked(span_ids):
            marks = ",".join("?" for _ in chunk)
            rows = conn.execute(
                "SELECT s.id,s.relpath,s.span_type,s.section_title,s.page_number,s.toc_id,s.source_id,"
                "s.content_hash,src.content_hash AS source_hash,d.provenance_json,"
                "src.relpath AS current_path,src.file_type,src.external_ref,src.import_origin_ref,"
                "src.logical_source_id,src.is_reference FROM source_spans s "
                "JOIN sources src ON src.id=s.source_id "
                "LEFT JOIN search_documents d ON src.file_type='pdf' AND d.doc_id='DOC-source_span-'||s.id "
                "AND d.record_type='source_span' AND d.record_id=s.id AND d.source_id=s.source_id "
                f"WHERE s.id IN ({marks})", chunk,
            )
            for row in rows:
                span = dict(row)
                if row["file_type"] == "pdf":
                    # An indirect citation must not reopen every referenced
                    # PDF. Use only a proof from this indexed source revision.
                    proof = _loads_obj(row["provenance_json"])
                    page = proof.get("page_number") if isinstance(proof, dict) else None
                    file_only = isinstance(proof, dict) and proof.get("file_only") is True
                    if type(page) is not int or proof.get("pdf_page_revision") != pdf_page_revision(
                        span, row["source_hash"], page, file_only=file_only,
                    ):
                        page = None
                    target = evidence_mod._pdf_locator_span(span, row["current_path"], page, file_only=file_only)
                    if target is None:
                        continue
                    span = target
                spans.append(span)
                if row["source_id"] not in sources:
                    sources[row["source_id"]] = {**span, "id": row["source_id"], "relpath": row["current_path"]}
    # An indirect citation has no item locator of its own. Reverify only
    # the Markdown spans whose persisted path or section can be obsolete.
    locations: dict[str, dict] = {}
    candidates = [
        s["id"] for s in spans if (src := sources.get(s["source_id"]))
        and src["file_type"] == "md" and (
            s["span_type"] in ("heading_section", "code")
            # Even a short paragraph can cite an old Unicode spelling.
            # Only verified hydration may change the displayed link.
            or (not src["is_reference"] and s["relpath"] != src["relpath"])
            or normalize_relpath(s["relpath"]) != normalize_relpath(src["relpath"])
        )
    ]
    full = evidence_mod._hydrate_full_texts(db_path, candidates, locations) if candidates else {}
    result = {}
    for span in spans:
        sid = span["id"]
        source = sources[span["source_id"]]
        location = locations.get(sid, {})
        # A rejected spelling is an unresolved citation. Falling back to
        # the historical path could link a different registered owner.
        if evidence_mod._unverified_markdown_move(span, source, location):
            continue
        alias = evidence_mod._markdown_alias(span, source)
        if alias and (sid not in full or location.get("relpath") not in (span["relpath"], source["relpath"])):
            continue
        # A file-only move differs from an ordinary headingless passage.
        # The source was checked after the snapshot. Reject a concurrent
        # reassignment instead of mixing two sources in one citation.
        moved = location.get("file_only") is True and sid not in full
        if moved and (
            source["file_type"] != "md" or source["is_reference"] or source["id"] != location.get("source_id")
            or normalize_relpath(source["relpath"]) != normalize_relpath(location.get("relpath") or "")
        ):
            continue
        # The text hash can remain valid after a heading change. Such a
        # file link suppresses the old heading without marking the text stale.
        kind = StructuredLocator
        if moved:
            kind = _FileOnlyMove
        elif alias and "section_title" in location:
            kind = _FileOnlyMarkdown
        result[sid] = _locator_from_span({**span, **location}, source, locator_type=kind)
    return result


def _locator_payload(locator: StructuredLocator | None) -> dict[str, Any] | None:
    if locator is None:
        return None
    return {
        "source_id": locator.source_id,
        "source_kind": locator.source_kind,
        "relpath": locator.relpath,
        "heading": locator.heading,
        "block_id": locator.block_id,
        "page_number": locator.page_number,
        "toc_id": locator.toc_id,
        "external_uri": locator.external_uri,
        "locator_status": locator.locator_status,
    }


def _item_locator(
    item: EvidenceItem,
    locators_by_span: dict[str, StructuredLocator],
) -> StructuredLocator | None:
    # A direct locator can carry a proven moved path. Keep it only when
    # a cited span still belongs to that registered source.
    if item.locator and any(
        (current := locators_by_span.get(sid)) is not None and current.source_id == item.locator.source_id
        and (item.locator.source_kind != "vault_pdf" or (
            normalize_relpath(item.locator.relpath or "") == normalize_relpath(current.relpath or "")
            and item.locator.external_uri == current.external_uri
        ))
        for sid in item.source_span_ids
    ):
        # A cached exact anchor cannot override a fresh file-only proof
        # for that source, even when a report cites several of its spans.
        for sid in item.source_span_ids:
            ref = locators_by_span.get(sid)
            if isinstance(ref, _FileOnlyMove) and ref.source_id == item.locator.source_id:
                return ref
        # One valid citation cannot resurrect a rejected link from another
        # span on this note. Require the exact Markdown path and anchors.
        # A focused PDF excerpt retains its independently verified page.
        if item.locator.source_kind not in ("vault_markdown", "promoted_wiki") or any(
            item.locator == locators_by_span.get(sid) for sid in item.source_span_ids
        ):
            return item.locator
    for span_id in item.source_span_ids:
        locator = locators_by_span.get(span_id)
        if locator is not None and locator.source_id is not None:
            return locator
    if item.source_span_ids:
        return StructuredLocator(
            source_id=None,
            source_kind="vault_markdown",
            relpath=None,
            heading=None,
            block_id=None,
            page_number=None,
            toc_id=None,
            external_uri=None,
            locator_status="unavailable",
        )
    return None


def _item_payload(
    item: EvidenceItem,
    locators_by_span: dict[str, StructuredLocator],
) -> dict[str, Any]:
    locator = _locator_payload(_item_locator(item, locators_by_span))
    # Ranking can use an old section title, but a provider renders the
    # summary as a heading. Keep it only when the anchor is still valid.
    # Reference filenames have a separate, validated citation channel.
    title = item.title
    unverified_move = any(isinstance(locators_by_span.get(sid), _FileOnlyMove) for sid in item.source_span_ids)
    file_only = isinstance(locators_by_span.get(item.id), _FileOnlyMarkdown)
    if (locator and (locator["source_kind"] == "vault_pdf" or file_only) and not locator["heading"]
            and item.source_span_ids == [item.id] and item.kind in {"source_span", "search_hit"}):
        title = item.id if locator["external_uri"] else Path(locator["relpath"] or item.id).name
    # A representative link serves navigation only. Every declared span
    # must resolve before we can present a complete set of evidence.
    orphaned_support = any(
        (ref := locators_by_span.get(sid)) is None or ref.source_id is None
        or ref.locator_status in {"unavailable", "stale"}
        for sid in item.source_span_ids
    ) or (item.truth_status == "source_supported" and not item.source_span_ids)
    if orphaned_support:
        truth_state = "orphaned_support"
    elif item.community_report_id or item.synthesis_node_id:
        truth_state = "derived"
    else:
        truth_state = item.truth_status or ("source_supported" if item.source_span_ids else "derived")
    freshness_state = "stale" if orphaned_support or unverified_move else item.evidence_status
    return {
        "item_id": item.id,
        "record_id": item.id,
        "record_hash": hashlib.sha256(
            f"{item.kind}:{item.id}:{item.text}".encode("utf-8")
        ).hexdigest(),
        "kind": item.kind,
        "layer": item.kind,
        "summary": title,
        "detail": item.text,
        "title": title,
        "text": item.text,
        "score": item.score,
        "community_report_id": item.community_report_id,
        "synthesis_node_id": item.synthesis_node_id,
        "memory_path_id": item.memory_path_id,
        "authority_state": "derived",
        "truth_state": truth_state,
        # Claim support is served as a LABEL now that it no longer gates the
        # index. A reader (human or agent) must be able to tell a validated
        # claim from an unvalidated one; serving both without saying which is
        # which would trade a silent omission for a silent overstatement.
        #
        # Only knowledge units have claim support. Spans, entities, community
        # reports and synthesis nodes have none, and defaulting them to
        # "unchecked" would report a validation failure that never applied to
        # them — the same overstatement in the opposite direction.
        "support_state": item.support_status or "not_applicable",
        **({"formula_state": item.formula_status} if item.formula_status else {}),
        "freshness_state": freshness_state,
        "source_span_ids": item.source_span_ids,
        "locator": locator,
        "token_cost": _estimate_tokens(item.text),
        "expansion_handle": _expansion_handle(item.id),
        "verification_handle": _verification_handle(item.id),
    }


def _live_contradictions(conn: sqlite3.Connection, artifact: str) -> set[str]:
    """Check the artifact's own assertions in one batch under the verification snapshot."""
    from .db._entities import _graph_supports

    # A claim may lose its support before the graph is rebuilt. The edge
    # can still be valid for both endpoints through an independent claim.
    if artifact.startswith("KNU-"):
        ids = [row[0] for row in conn.execute(
            "SELECT DISTINCT r.id FROM graph_relations r JOIN graph_relation_supports s ON s.relation_id=r.id "
            "WHERE r.relation_type='contradicts' AND s.knowledge_unit_id=? AND s.support_status='verified'",
            (artifact,),
        )]
        live, _ = _graph_supports(conn, ids, serving=True)
        return {rid for rid, rows in live.items() if any(row["knowledge_unit_id"] == artifact for row in rows)}

    # Authored links do not carry extracted claim supports. Both endpoints
    # must still be canonical, including the one outside this item.
    edges = conn.execute(
        "SELECT r.id,r.edge_class FROM graph_relations r "
        "JOIN graph_entities a ON a.id=r.source_entity_id AND a.resolution_state='canonical' "
        "JOIN graph_entities b ON b.id=r.target_entity_id AND b.resolution_state='canonical' "
        "WHERE r.relation_type='contradicts' AND r.lifecycle_status='active' "
        "AND (r.source_entity_id=? OR r.target_entity_id=?)", (artifact, artifact),
    ).fetchall()
    live, _ = _graph_supports(conn, [rid for rid, kind in edges if kind == "extracted"], serving=True)
    return {rid for rid, kind in edges if kind == "authored" or rid in live}


def _recorded_links(
    path: Path, conn: sqlite3.Connection, context: dict, item: dict, candidates: list[dict],
) -> dict[str, list[str]] | None:
    """Check explicit links under the same writer as the matching snapshot."""
    warnings = ["checked recorded links only; semantic consistency not evaluated"]

    def ids(raw: str | None) -> set[str]:
        # Older atoms allow NULL. Malformed lists must never look like a
        # successful negative check or contribute arbitrary nested values.
        if raw is None:
            return set()
        try:
            values = json.loads(raw)
            if isinstance(values, list) and all(isinstance(v, str) and v.strip().encode() for v in values):
                return set(values)
        except (ValueError, RecursionError):
            pass
        warnings.append("recorded link list unreadable")
        return set()

    artifacts = context.get("artifact_ids", {})
    key = item["record_id"]
    artifact = artifacts.get(key, key)
    indexed = item["kind"] == "search_hit"

    def same_projection(title: str, body: str) -> bool:
        # Direct graph rows carry the complete display. Search previews
        # may be clipped inside an equation or omit a changed negation.
        # Compare their pre-clipping digest to the *authoritative* text,
        # since the index itself can still hold the previous revision.
        if not indexed:
            return item["title"] == title and item["detail"] == body
        digest = context.get("artifact_body_hashes", {}).get(key)
        return (item["title"] == (title.strip() or artifact)
                and digest == hashlib.sha256(body.strip().encode()).hexdigest())

    # A raw source span is its own evidence, never its own dependency.
    dependencies = set(item.get("source_span_ids", [])) - {artifact}
    dependencies.update(row[0] for row in conn.execute(
        "SELECT depends_on_id FROM artifact_dependencies WHERE artifact_id=?", (artifact,),
    ))
    # Generation changes can invalidate one item even if the source epoch
    # is unchanged. Reuse the same serving gates for L3 and the stamped L4
    # layer. Never resolve an old entity through a replacement's edges.
    spans = item.get("source_span_ids", [])
    # Sharing a span with another claim cannot establish a conflict.
    conflicts: set[str] = set()
    if item.get("synthesis_node_id"):
        from .pipeline.synthesis import current_synthesis_nodes
        from .retrieval.materializer import synthesis_document

        node = next((n for n in current_synthesis_nodes(path, conn=conn) if n["id"] == artifact), None)
        if not node or node["source_span_ids"] != spans:
            return None
        body = synthesis_document(node, {})["body"] if indexed else evidence_mod._synthesis_body(node)
        if not same_projection(node["title"], body):
            return None
        dependencies.update(node["community_report_ids"])
    elif item.get("community_report_id"):
        from .db._entities import _supported_reports
        from .retrieval.materializer import report_document

        reports = _supported_reports(conn, conn.execute("SELECT * FROM community_reports WHERE id=?", (artifact,)))
        if not reports or reports[0]["source_span_ids"] != spans:
            return None
        body = report_document(reports[0], {})["body"] if indexed else evidence_mod._report_body(reports[0])
        if not same_projection(reports[0]["title"], body):
            return None
        dependencies.update(reports[0]["entity_ids"])
        dependencies.update(reports[0]["relation_ids"])
    elif item["kind"] == "entity" or artifact.startswith("ENT-"):
        entity = conn.execute(
            "SELECT source_span_ids,knowledge_unit_ids,canonical_name,entity_type,description FROM graph_entities "
            "WHERE id=? AND resolution_state='canonical'", (artifact,),
        ).fetchone()
        if not entity or ids(entity["source_span_ids"]) != set(spans):
            return None
        name = entity["canonical_name"]
        title = name if indexed else f'{name} ({entity["entity_type"]})'
        if not same_projection(title, entity["description"]):
            return None
        dependencies.update(ids(entity["knowledge_unit_ids"]))
        conflicts = _live_contradictions(conn, artifact)
    elif artifact.startswith("REL-"):
        from .db._entities import _graph_supports, _supported_relations

        supports, _ = _graph_supports(conn, [artifact], serving=True)
        rows = conn.execute(
            "SELECT r.*,a.canonical_name AS lhs,b.canonical_name AS rhs FROM graph_relations r "
            "JOIN graph_entities a ON a.id=r.source_entity_id AND a.resolution_state='canonical' "
            "JOIN graph_entities b ON b.id=r.target_entity_id AND b.resolution_state='canonical' "
            "WHERE r.id=? AND r.lifecycle_status='active'", (artifact,),
        )
        relations = _supported_relations(conn, [dict(row) for row in rows], supports)
        if not relations or ids(relations[0]["source_span_ids"]) != set(spans):
            return None
        # Match the materializer after serving-time evidence can remove
        # stale descriptions and fall back to the proposition itself.
        relation = relations[0]
        title = f'{relation["lhs"]} {relation["relation_type"]} {relation["rhs"]}'.strip()
        if not same_projection(title, relation["description"] or title):
            return None
        dependencies.update(row["knowledge_unit_id"] for row in supports.get(artifact, []))
        if relation["relation_type"] == "contradicts":
            conflicts.add(artifact)

    if artifact.startswith("KNU-"):
        unit = conn.execute(
            "SELECT k.canonical_name,k.truth_status,k.support_status,k.formula_status,k.statement,k.source_span_ids,a.contradicts "
            "FROM knowledge_units k JOIN compiler_generations g ON g.id=k.generation_id AND g.source_id=k.source_id "
            "LEFT JOIN atoms a ON a.id=k.atom_node_id "
            "WHERE k.id=? AND k.retired_at IS NULL AND g.status='authoritative'", (artifact,),
        ).fetchone()
        if (not unit or not same_projection(unit["canonical_name"], unit["statement"])
                or ids(unit["source_span_ids"]) != set(spans)
                or item["support_state"] != unit["support_status"]
                or item.get("formula_state", unit["formula_status"]) != unit["formula_status"]
                or item["truth_state"] not in {unit["truth_status"], "orphaned_support"}):
            return None
        conflicts = _live_contradictions(conn, artifact)
        conflicts.update(ids(unit["contradicts"]))
        if unit["truth_status"] == "contradiction":
            conflicts.add(artifact)
    if "artifact_ids" not in context and item["kind"] == "search_hit":
        warnings.append("legacy search identity unavailable; refetch for complete links")

    # A scoped synthesis can depend on out-of-scope reports. Never reveal
    # their IDs through verification. Older traces have only a policy hash.
    if context.get("source_restricted", bool(context["snapshot"].get("policy_hash"))):
        allowed = {sid for row in candidates for sid in row.get("source_span_ids", [])}
        allowed.update(artifacts.get(row["record_id"], row["record_id"]) for row in candidates)
        dependencies.intersection_update(allowed)
        conflicts.intersection_update(allowed)
        warnings.append("links restricted to admitted pack records")
    return {
        "dependencies": sorted(dependencies),
        "contradictions": sorted(conflicts),
        "warnings": warnings,
    }


def _payload_token_cost(item: dict[str, Any]) -> int:
    return int(item.get("token_cost", _estimate_tokens(str(item.get("detail") or ""))))


def _budget_payloads(
    items: list[dict[str, Any]],
    *,
    limit_tokens: int,
    already_used: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int | str]]:
    """Pack ``items`` into the remaining budget.

    ``already_used`` is the token cost already consumed by items selected in prior
    operations on the same pack (e.g. a ``context_fetch`` selection that a later
    ``context_expand`` adds to). Seeding ``used`` with it keeps the *cumulative*
    selected set within ``limit_tokens`` instead of granting each expansion a fresh
    full budget, which would let the combined pack overflow the LLM window.

    The admission ceiling is the FULL ``limit_tokens``, not ``limit - reserved``.
    ``_apply_budget`` withholds the reserve at fetch time precisely so expansion
    has headroom; withholding it a second time here would spend nothing and make
    the reserve dead capital. Because both sides use the same cost function and
    ``used`` is monotonic, re-subtracting made every handle advertised in ``next``
    provably inadmissible at the budget that produced it: fetch omitted item *i*
    because ``used_i + cost_i > limit - reserved``, so ``already_used + cost_i``
    (with ``already_used >= used_i``) always exceeded that same ceiling. §31.1
    admits an expanded item "if it fits within ``limit_tokens`` alongside
    everything already selected" — ``limit_tokens``, not the reserved remainder.
    """
    limit = max(0, limit_tokens)
    available = limit
    selected: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []
    used = max(0, already_used)
    for item in items:
        cost = _payload_token_cost(item)
        if used + cost <= available:
            selected.append(item)
            used += cost
        else:
            omitted.append(item)
    budget: dict[str, int | str] = {
        "limit_tokens": limit_tokens,
        "used_tokens": used,
        # Nothing is withheld on the expand path — the fetch-time reserve is
        # exactly what this operation is spending.
        "reserved_tokens": 0,
        "omitted_items": len(omitted),
        "estimation_mode": "conservative",
    }
    return selected, omitted, budget


def _conflict_response(expected_snapshot_id: str, current_snapshot_id: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error_type": "snapshot_conflict",
        "expected_snapshot_id": expected_snapshot_id,
        "current_snapshot_id": current_snapshot_id,
        "resolution": "refetch_or_rebase",
    }


# Routes the router admits whatever the workspace says. Kept beside the summary
# because a divergence here silently turns the reported lens into a lie —
# `router.choose_route` owns the real rule and this must follow it.
_ALWAYS_ADMITTED_ROUTES = frozenset({"source-section"})


def _policy_summary(policy: "curate_yml.CurationPolicy") -> dict[str, Any]:
    """The curation lens, in the shape the spec already documented for it.

    `policy.applied_filters` / `policy.excluded` is not a shape invented here —
    it is what `docs/specs/system_behavior/context_service_fixtures/` has
    described since Plan F, and what the roadmap
    entry for this work named: *"once it emits `policy.applied_filters`, an inert
    lens becomes visible as an empty filter set rather than something that has to
    be inferred."* No code had ever emitted it. A first attempt here invented a
    parallel `policy` shape instead, which would have put two incompatible
    meanings on one key.

    **A filter is listed only if it actually narrows retrieval.** Every field of
    `CurationPolicy` was traced to its consumers: `source_include`,
    `source_exclude`, `allowed_routes`, `exploration_enabled`, and
    `max_explore_followups` reach `retrieval/`; the other ten are compiled and
    read nowhere on the answering path today, and every one of them goes under
    `declared`. Reporting a difference in an inert field as an applied filter
    would be the same false-visibility problem in reverse — the user telling the
    system which knob they turned, and the system telling them it did something
    with it. Dropping an inert field from the pack entirely is that problem
    again by omission, which an earlier version of this did to five of them.
    """
    default = curate_yml.resolve_curate_policy("")[0]
    applied: list[dict[str, Any]] = []
    excluded: list[str] = []

    if policy.source_include:
        applied.append({"filter": "source_include", "value": list(policy.source_include)})
    if policy.source_exclude:
        applied.append({"filter": "source_exclude", "value": list(policy.source_exclude)})
        excluded.extend(policy.source_exclude)
    # Report what the ROUTER honours, not what `curate.yml` asked for.
    # `router.choose_route` unconditionally re-admits `source-section` —
    # "a precise, always-safe scoped lookup of a named source, permitted
    # regardless of the workspace's reasoning allowed_modes" — so a workspace
    # that lists only `local` still gets source-scoped lookups served. Reporting
    # `allowed_routes=local` and `excluded=[source-section]` would overstate the
    # narrowing, which is this feature's own failure mode pointed the other way.
    effective_routes = policy.allowed_routes | _ALWAYS_ADMITTED_ROUTES
    default_routes = default.allowed_routes | _ALWAYS_ADMITTED_ROUTES
    if effective_routes != default_routes:
        applied.append({"filter": "allowed_routes", "value": sorted(effective_routes)})
        excluded.extend(sorted(default_routes - effective_routes))
    if policy.exploration_enabled != default.exploration_enabled:
        applied.append(
            {"filter": "exploration_enabled", "value": policy.exploration_enabled}
        )
        if not policy.exploration_enabled:
            excluded.append("explore")
    if policy.max_explore_followups != default.max_explore_followups:
        applied.append(
            {"filter": "max_explore_followups", "value": policy.max_explore_followups}
        )

    return {
        "workspace_id": policy.workspace_id,
        "project": policy.project,
        # An empty list is the signal for an inert lens, per the spec. It means
        # the lens ran and narrowed nothing — a different fact from no lens.
        "applied_filters": applied,
        "excluded": excluded,
        # Declared, but not filters: recorded so a reader can see what the
        # workspace asked for even where the answering path does not yet honour
        # it. Kept out of `applied_filters` precisely so it cannot be mistaken
        # for something that took effect.
        "declared": {
            "default_route": policy.default_route,
            "prompt_profile": policy.prompt_profile,
            "output_language": policy.output_language,
            "require_source_spans": policy.require_source_spans,
            "allow_general_knowledge": policy.allow_general_knowledge,
            "contradiction_policy": policy.contradiction_policy,
            "backprop_enabled": policy.backprop_enabled,
            "min_confidence": policy.min_confidence,
            "high_threshold": policy.high_threshold,
            "avoid_merges": list(policy.avoid_merges),
        },
    }


class ContextService:
    """Application façade for normalized context-pack operations."""

    def __init__(
        self,
        paths: cfg.WikiPaths,
        client: Any | None = None,
        *,
        disabled_routes: Iterable[str] | None = None,
        config: dict | None = None,
    ) -> None:
        self.paths = paths
        self.client = client
        # Take the config the caller already parsed, when it has one.
        #
        # An earlier version memoised this on the instance and claimed it saved a
        # read "per turn". It saved nothing: every call site builds a fresh
        # ContextService and calls it once, and the plugin spawns a new process
        # per turn on top of that, so the cache never once produced a hit. The
        # real duplication is at the boundary — `plugin_api/context.py` calls
        # `load_config` to build the LLM client and then hands us paths, so we
        # parsed the same YAML a second time. Passing it through is what actually
        # removes the read.
        self._config = config
        self._persona: dict[str, Any] | None = None
        # P8 rollback seam: a route can be disabled here (tests/programmatic) or via
        # the INCURATOR_DISABLED_ROUTES env var, degrading it to the safe local route.
        self.disabled_routes: frozenset[str] = (
            frozenset(disabled_routes)
            if disabled_routes is not None
            else _disabled_routes_from_env()
        )

    def _vault_persona(self) -> dict[str, Any]:
        """The vault persona.

        Uses the config the caller already parsed when one was passed, and reads
        it only when nobody did.

        The surface that writes the answer is handed the context pack and
        nothing else, so a persona that stops at retrieval shapes nothing the
        user reads. An unreadable config yields the built-in default rather than
        failing the fetch: a missing voice is a worse answer, not no answer.
        """
        if self._persona is None:
            try:
                config = self._config
                if config is None:
                    config = cfg.load_config(self.paths)
                self._persona = cfg.get_curator_persona(config)
            except Exception:  # noqa: BLE001 - a malformed config is `wiki lint`'s to report
                import logging

                logging.getLogger(__name__).debug(
                    "Could not load the vault persona", exc_info=True
                )
                self._persona = cfg.get_curator_persona({})
        return self._persona

    def context_fetch(
        self,
        request: QueryRequest,
        *,
        expected_snapshot_id: str | None = None,
        limit_tokens: int = _DEFAULT_BUDGET_LIMIT,
        max_items: int | None = None,
    ) -> dict[str, Any]:
        started = time.monotonic()
        policy, policy_hash = curate_yml.resolve_curate_policy(
            request.workspace_path
        )
        scope = _snapshot_scope(self.paths, policy_hash, request)
        snapshot = _snapshot(self.paths, policy_hash=policy_hash, request=request)
        if expected_snapshot_id and expected_snapshot_id != snapshot["snapshot_id"]:
            return _conflict_response(expected_snapshot_id, snapshot["snapshot_id"])

        # Imported here, not at module scope: `query` reaches `retrieval` and
        # this module is reached from `retrieval.orchestrator`, which is the
        # cycle the rest of this codebase also breaks with a local import.
        from . import query as query_mod

        # Derive here, in the one place every surface passes through.
        #
        # `choose_route` (below) reads `request.intent`, and `build_evidence`
        # reads `working_query` — this is the only point that dominates both.
        # Derivation lived at ONE boundary from v0.47.0 and four sibling surfaces
        # never caught up; the one that was filled in was filled in wrong
        # (`curator_query` passed the raw question as `english_query` until
        # v0.68.0). "Add it at each boundary" is this codebase's measured history,
        # not a hypothetical.
        #
        # Gated on the question not already being English, because the cost is
        # real and the benefit is not universal. `_fallback_search_terms` was
        # measured returning the same top results as the LLM across the same 28
        # sources "for none of the LLM's 12-50 s", so derivation buys nothing on
        # search TERMS — only `intent`. And on the CLI `english_query` is empty,
        # so `working_query` is the user's own words: for an English question the
        # signals read what was actually typed, which beats a paraphrase that
        # came out eight different ways for one question. A non-English question
        # cannot match the English-only signals at all, and that is the case
        # worth paying for.
        if (
            self.client is not None
            and request.knowledge_mode != "search"
            and request.english_query_status == "unset"
            # A caller may supply an english_query WITHOUT a status --
            # `plugin_api/query_api.py` does exactly that, from the plugin's
            # language bridge. Deriving over it would discard a translation the
            # boundary already made and pay 12-50 s to replace it with a
            # different one. Derive only when nobody has provided a query at all.
            and not request.english_query.strip()
            and request.question.strip()
            and not query_mod.is_probably_english(request.question)
        ):
            derived = query_mod.derive_search_query(
                self.paths.state_db, self.client, request.question
            )
            request = replace(
                request,
                english_query=derived.search_query,
                english_query_status=derived.status,
                intent=derived.intent,
                # Adopt the verdict ONLY from a real classification.
                #
                # On the provider-failure path `derive_search_query` returns
                # `DerivedQuery(terms, bool(terms), ..., status="fallback")` --
                # `is_knowledge_question` there is a GUESS derived from whether
                # scraping found any terms, not something a classifier said. And
                # `_fallback_search_terms` drops single characters, so a
                # maths-heavy message scrapes to "" and the guess becomes False:
                # measured, `L^T M(Q)L = 0` and `A B C` both yield "".
                #
                # Copying that into a gated field would turn a provider outage
                # into "not a knowledge question" and silently return an empty
                # pack for a real question, with a warning naming the wrong
                # cause. `None` is the honest answer: nobody classified it.
                is_knowledge_question=(
                    derived.is_knowledge_question
                    if derived.status == "derived"
                    else None
                ),
            )

        # A literal lookup never needs a graph census. Discovery can
        # override a lookup intent, but cannot override exploration policy.
        if request.knowledge_mode == "search":
            route, reason = "local", "Search: local source lookup"
        else:
            status = router.graph_status(self.paths.state_db)
            if request.knowledge_mode == "discovery":
                if policy.exploration_enabled and "explore" in policy.allowed_routes and status.has_relations:
                    route, reason = "explore", "Discovery: scoped exploration"
                else:
                    route, reason = "local", "Discovery: exploration unavailable under current policy or graph → local"
            else:
                route, reason = router.choose_route(request, policy, status)
        route, reason, downgraded_from = _admit_route(route, reason, self.disabled_routes)
        # A rollback to the safe local baseline still needs permission.
        # Never substitute a different, potentially expensive route for Search.
        if request.knowledge_mode and (route not in policy.allowed_routes or route == "source-section"):
            return {
                "ok": False, "operation": "context_fetch",
                "error": f"{request.knowledge_mode} cannot use route '{route}' under current workspace policy",
            }
        # What the derivation produced, recorded because it was measured wrong
        # twice (ROADMAP A7). Two single-run observations of one question showed
        # an empty derived search query, and a routing design was built on the
        # premise that empty was a stable, deliberate signal. Eight runs of the
        # same question gave 0/8 empty and a 6-in-8 route flip — a different bug
        # entirely. One sample was mistaken for a property because nothing stored
        # enough to check afterwards.
        #
        # `status` is what makes it checkable. "a derivation ran and legitimately
        # found no search terms" and "no derivation ran at all" are different
        # facts that both store `english_query == ""`, and confusing them is
        # exactly how the misdiagnosis happened.
        #
        # `routing_intent`, NOT `intent`: `retrieval_trace["intent"]` already
        # exists in this same document and is `ExpandedQuery.intent`
        # (definition/comparison/procedure/default) — the keyword-cue detector
        # that steers query EXPANSION. Different mechanism, different vocabulary.
        derivation = {
            "status": request.english_query_status,
            "search_query_empty": not request.english_query.strip(),
            "routing_intent": request.intent,
            "is_knowledge_question": request.is_knowledge_question,
        }
        route_admission = {
            "requested": downgraded_from or route,
            "served": route,
            "admitted_routes": sorted(_ADMITTED_ROUTES),
            "disabled_routes": sorted(self.disabled_routes),
            "downgraded": downgraded_from is not None,
        }
        if request.is_knowledge_question is False:
            # A classification ran and said this needs no stored knowledge -- a
            # translate/summarise/rewrite request, where the text to work on is
            # the message itself. Retrieval here selects evidence for a question
            # nobody asked, and because `working_query` falls back to
            # `question`, "no search terms" silently becomes "search for the
            # entire pasted body".
            #
            # `is False`, NOT `if not`: `None` means nobody classified it, and
            # that must still retrieve. See `QueryRequest.is_knowledge_question`.
            #
            # `plugin_api/context.py` has returned an empty pack here since
            # v0.69.0 and the funnel did not, so the same message got two
            # different answers depending on which surface asked. This is that
            # decision, made once.
            # A FIXED string, not `request.intent`. `intent` is the ROUTING
            # intent (lookup / synthesis / discovery) that steers query
            # expansion — interpolating it produced "no retrieval: lookup",
            # which names a mechanism the reader did not ask about and states
            # the wrong cause. The classifier's own `reason` lives on
            # `DerivedQuery` and never reaches the request, so the honest thing
            # to say here is the fact this branch actually knows.
            pack = evidence_mod.EvidencePack(
                route=route,
                warnings=["no retrieval: not a knowledge question"],
                # The trace must explain itself. `retrieval_execution_id` stays
                # empty because no retrieval executed, and an empty child_id in
                # the action list is otherwise a silent hole: this says why.
                retrieval_trace={"skipped": "not a knowledge question"},
            )
        else:
            pack = evidence_mod.build_evidence(self.paths, request, route, policy=policy)
        if request.knowledge_mode == "discovery" and route != "explore":
            # Keep rollback details in route_admission. Only this fixed
            # message is allowlisted for forwarding to an answer provider.
            pack.warnings.append("Discovery: exploration unavailable, using local retrieval")
        selected_items, budget_omitted_items, budget = _apply_budget(
            pack.items,
            limit_tokens=limit_tokens,
            max_items=max_items,
        )
        selected_refs = _selected_refs(selected_items)
        omitted_counts = {
            key: int(value)
            for key, value in pack.omitted_counts.items()
            if int(value) > 0
        }
        if budget_omitted_items:
            omitted_counts["budget"] = omitted_counts.get("budget", 0) + len(
                budget_omitted_items
            )
        locators_by_span = _locator_map(
            self.paths.state_db,
            [*selected_items, *budget_omitted_items],
        )
        selected_payloads = [
            _item_payload(item, locators_by_span) for item in selected_items
        ]
        # Never name a hidden anchor. Link only the projected summaries,
        # leaving both verbatim bodies and their independent handles intact.
        if pack.qualification:
            anchor, condition = pack.qualification
            visible = {it["record_id"]: it for it in selected_payloads
                       if it["truth_state"] == "source_supported" and it["freshness_state"] == "ok"
                       and it["locator"] and it["locator"]["source_kind"] == "vault_pdf"
                       and it["locator"]["locator_status"] == "exact" and it["locator"]["page_number"]}
            if anchor in visible and condition in visible:
                left, right = visible[anchor]["locator"], visible[condition]["locator"]
                if left["source_id"] == right["source_id"] and left["page_number"] != right["page_number"]:
                    row = visible[condition]
                    row["summary"] = f"Related condition for {anchor} — {row['summary']}"
        # Assess what the chat provider can actually read. A derived item
        # citing a span, or an original omitted for budget, is insufficient.
        if request.knowledge_mode in ("research", "discovery") and not any(
            item["source_span_ids"] == [item["record_id"]] and item["text"].strip()
            and item["freshness_state"] == "ok" and item["truth_state"] == "source_supported"
            for item in selected_payloads
        ):
            pack.warnings.append("no primary source passage in selected evidence")
        omitted_payloads = [
            _item_payload(item, locators_by_span) for item in budget_omitted_items
        ]
        trace_id = db.new_query_trace_id()
        pack_id = _new_prefixed_id("PACK", f"{trace_id}:{snapshot['snapshot_id']}")
        actions = [
            {
                "action_id": _new_prefixed_id("CTXA", f"{trace_id}:1:retrieval"),
                "trace_id": trace_id,
                "order": 1,
                "action_type": "retrieval",
                "child_id": pack.retrieval_execution_id,
            },
            {
                "action_id": _new_prefixed_id("CTXA", f"{trace_id}:2:pack_assembly"),
                "trace_id": trace_id,
                "order": 2,
                "action_type": "pack_assembly",
                "child_id": pack_id,
            },
            {
                "action_id": _new_prefixed_id("CTXA", f"{trace_id}:3:budget"),
                "trace_id": trace_id,
                "order": 3,
                "action_type": "budget",
                "child_id": pack_id,
            },
        ]
        retrieval_trace = _build_retrieval_trace(
            pack,
            route,
            reason,
            selected_items=selected_items,
            omitted_counts=omitted_counts,
        )
        retrieval_trace["context_service"] = {
            "contract_version": "1",
            "pack_id": pack_id,
            "snapshot": snapshot,
            "actions": actions,
            "budget": budget,
            "snapshot_scope_hash": scope,
            # Paths are presentation IDs. Keep the exact typed IDs for
            # later verification without guessing from filenames or spans.
            "artifact_ids": {it.id: it.artifact_id for it in pack.items if it.artifact_id and it.artifact_id != it.id},
            "artifact_body_hashes": {it.id: it.artifact_body_hash for it in pack.items if it.artifact_body_hash},
            "source_restricted": bool(policy.source_include or policy.source_exclude),
            "route_admission": route_admission,
            "derivation": derivation,
            "selected_items": selected_payloads,
            "omitted_items": omitted_payloads,
        }
        if request.knowledge_mode:
            retrieval_trace["context_service"]["knowledge_mode"] = request.knowledge_mode
        # A concurrent graph projection may hold SQLite's writer longer
        # than one busy timeout. Keep the same trace identity and pack for
        # each attempt. Repeating retrieval could mix two graph generations.
        write_trace = partial(
            db.insert_query_trace,
            self.paths.state_db,
            trace_id=trace_id,
            workspace_id=policy.workspace_id,
            question_hash=_question_hash(request),
            route=route,
            route_reason=reason,
            evidence=_evidence_json(selected_items),
            source_span_ids=selected_refs["source_span_ids"],
            community_report_ids=selected_refs["community_report_ids"],
            synthesis_node_ids=selected_refs["synthesis_node_ids"],
            memory_path_ids=selected_refs["memory_path_ids"],
            retrieval_trace=retrieval_trace,
            warnings=pack.warnings,
            latency_ms=int((time.monotonic() - started) * 1000),
        )

        for attempt in range(3):
            try:
                write_trace()
                break
            except sqlite3.OperationalError as exc:
                # Python 3.10 does not expose sqlite_errorname.
                busy = getattr(exc, "sqlite_errorname", "") == "SQLITE_BUSY" or str(exc) == "database is locked"
                if not busy or attempt == 2:
                    raise

        items = selected_payloads
        coverage = "partial" if pack.warnings or omitted_counts else "sufficient"
        next_actions = [
            {
                "handle": item["expansion_handle"],
                "reason": "budget",
                "item_id": item["record_id"],
                "snapshot_id": snapshot["snapshot_id"],
            }
            for item in omitted_payloads
        ]
        return {
            "ok": True,
            "contract_version": "1",
            "operation": "context_fetch",
            "pack_id": pack_id,
            "trace_id": trace_id,
            "retrieval_execution_id": pack.retrieval_execution_id,
            "snapshot": snapshot,
            "actions": actions,
            "route": route,
            "route_reason": reason,
            "route_admission": route_admission,
            # The query the system actually ran. `replace()` above rebinds a
            # local, so without this the orchestrator would keep echoing the raw
            # question and show the user a query that was never executed.
            "english_query": request.working_query,
            "workspace_id": policy.workspace_id,
            # What the curation lens actually did, and the persona the answer is
            # meant to be written in.
            #
            # Both already reached retrieval; neither reached the surface that
            # writes the answer. The plugin's chat model is handed this pack and
            # nothing else, so a persona absent from it shapes nothing a user
            # reads, and a lens that narrowed nothing was indistinguishable from
            # one that narrowed everything — the reader had to infer it from the
            # evidence. An empty `applied_filters` states it outright rather
            # than leaving a default policy to be recognised by its shape.
            "policy": _policy_summary(policy),
            "persona": self._vault_persona(),
            "budget": budget,
            "coverage": {
                "sufficiency": coverage,
                "omitted_counts": omitted_counts,
            },
            "items": items,
            "evidence": [
                {
                    "id": item.id,
                    "kind": item.kind,
                    "title": payload["title"] if isinstance(locators_by_span.get(item.id), _FileOnlyMarkdown) else item.title,
                    "text": item.text,
                    "score": item.score,
                    "source_span_ids": item.source_span_ids,
                    "community_report_id": item.community_report_id,
                    "synthesis_node_id": item.synthesis_node_id,
                    "memory_path_id": item.memory_path_id,
                    "locator": payload["locator"],
                }
                for item, payload in zip(selected_items, selected_payloads)
            ],
            "source_span_ids": selected_refs["source_span_ids"],
            "community_report_ids": selected_refs["community_report_ids"],
            "synthesis_node_ids": selected_refs["synthesis_node_ids"],
            "memory_path_ids": selected_refs["memory_path_ids"],
            "warnings": pack.warnings,
            "next": next_actions,
        }

    def context_manifest(self, *, limit_families: int = 5) -> dict[str, Any]:
        request = QueryRequest(question="", mode="auto")
        _policy, policy_hash = curate_yml.resolve_curate_policy("")
        snapshot = _snapshot(self.paths, policy_hash=policy_hash, request=request)
        with db.connect(self.paths.state_db) as conn:
            families = [
                {
                    "family": "sources",
                    "count": int(conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]),
                },
                {
                    "family": "source_spans",
                    "count": int(conn.execute("SELECT COUNT(*) FROM source_spans").fetchone()[0]),
                },
                {
                    "family": "entities",
                    "count": int(conn.execute("SELECT COUNT(*) FROM graph_entities").fetchone()[0]),
                },
                {
                    "family": "community_reports",
                    "count": int(conn.execute("SELECT COUNT(*) FROM community_reports").fetchone()[0]),
                },
                {
                    "family": "synthesis",
                    "count": int(conn.execute("SELECT COUNT(*) FROM synthesis_nodes").fetchone()[0]),
                },
            ][: max(0, limit_families)]
        return {
            "ok": True,
            "contract_version": "1",
            "operation": "context_manifest",
            "snapshot": snapshot,
            "families": families,
            "next": [
                {
                    "handle": _expansion_handle(f"manifest:{family['family']}"),
                    "family": family["family"],
                    "detail": "index",
                }
                for family in families
            ],
        }

    def context_expand(
        self,
        *,
        pack_id: str,
        handles: list[str],
        expected_snapshot_id: str,
        limit_tokens: int = _DEFAULT_BUDGET_LIMIT,
    ) -> dict[str, Any]:
        with self._pack_writer(pack_id) as (conn, trace, context):
            if trace is None or context is None:
                return {"ok": False, "error_type": "pack_not_found", "pack_id": pack_id}
            snapshot = context["snapshot"]
            if conflict := self._snapshot_conflict(conn, context, expected_snapshot_id):
                return conflict

            omitted_candidates = list(context.get("omitted_items", []))
            selected_candidates = list(context.get("selected_items", []))
            wanted = set(handles)
            matched = [
                item for item in omitted_candidates if item.get("expansion_handle") in wanted
            ]
            already_selected = [
                handle
                for handle in handles
                if any(
                    item.get("expansion_handle") == handle for item in selected_candidates
                )
            ]
            already_used = sum(_payload_token_cost(item) for item in selected_candidates)
            selected, omitted, budget = _budget_payloads(
                matched, limit_tokens=limit_tokens, already_used=already_used
            )
            if not selected and not omitted:
                warning = (
                    "expansion handles already selected"
                    if already_selected
                    else "no expansion handles matched"
                )
                return {
                    "ok": True,
                    "contract_version": "1",
                    "operation": "context_expand",
                    "root_pack_id": pack_id,
                    "pack_id": _new_prefixed_id(
                        "PACK",
                        f"{pack_id}:expand-empty:{','.join(handles)}",
                    ),
                    "trace_id": trace["trace_id"],
                    "snapshot": snapshot,
                    "budget": budget,
                    "items": [],
                    "source_span_ids": [],
                    "warnings": [warning],
                    "next": [],
                    "expansion_refused": [],
                }
            expanded_pack_id = _new_prefixed_id(
                "PACK",
                f"{pack_id}:expand:{','.join(handles)}:{len(context.get('actions', []))}",
            )
            selected_handles = {str(item.get("expansion_handle")) for item in selected}
            expansion_refused = [
                {
                    "handle": item["expansion_handle"],
                    "reason": "budget_exhausted",
                    "item_id": item["record_id"],
                    "snapshot_id": expected_snapshot_id,
                    "retry": "increase_limit_tokens_or_refetch",
                }
                for item in omitted
            ]
            if selected:
                selected_record_ids = {
                    str(item.get("record_id")) for item in selected_candidates
                }
                updated_selected = [
                    *selected_candidates,
                    *[
                        item
                        for item in selected
                        if str(item.get("record_id")) not in selected_record_ids
                    ],
                ]
                updated_omitted = [
                    item
                    for item in omitted_candidates
                    if str(item.get("expansion_handle")) not in selected_handles
                ]
                self._append_context_action(
                    trace,
                    context,
                    conn=conn,
                    action_type="expansion",
                    child_id=expanded_pack_id,
                    payload={
                        "handles": handles,
                        "selected_item_ids": [item["record_id"] for item in selected],
                        "omitted_item_ids": [item["record_id"] for item in omitted],
                        "budget": budget,
                        "expansion_refused": expansion_refused,
                    },
                    context_updates={
                        "selected_items": updated_selected,
                        "omitted_items": updated_omitted,
                    },
                )
            refs = _selected_refs_from_payloads(selected)
            return {
                "ok": True,
                "contract_version": "1",
                "operation": "context_expand",
                "root_pack_id": pack_id,
                "pack_id": expanded_pack_id,
                "trace_id": trace["trace_id"],
                "snapshot": snapshot,
                "budget": budget,
                "items": selected,
                "source_span_ids": refs["source_span_ids"],
                "warnings": [] if matched else ["no expansion handles matched"],
                "next": [],
                "expansion_refused": expansion_refused,
            }

    def context_verify(
        self,
        *,
        pack_id: str,
        verification_handle: str,
        expected_snapshot_id: str,
    ) -> dict[str, Any]:
        with self._pack_writer(pack_id) as (conn, trace, context):
            if trace is None or context is None:
                return {"ok": False, "error_type": "pack_not_found", "pack_id": pack_id}
            snapshot = context["snapshot"]
            if conflict := self._snapshot_conflict(conn, context, expected_snapshot_id):
                return conflict

            candidates = list(context.get("selected_items", [])) + list(
                context.get("omitted_items", [])
            )
            item = next(
                (
                    candidate
                    for candidate in candidates
                    if candidate.get("verification_handle") == verification_handle
                ),
                None,
            )
            if item is None:
                return {
                    "ok": False,
                    "error_type": "verification_handle_not_found",
                    "pack_id": pack_id,
                    "verification_handle": verification_handle,
                }

            links = _recorded_links(self.paths.state_db, conn, context, item, candidates)
            if links is None:
                # A new graph generation has no rebased source-only ID.
                # Refetch rather than appending a false verification.
                return _conflict_response(expected_snapshot_id, "")
            self._append_context_action(
                trace,
                context,
                conn=conn,
                action_type="verification",
                child_id=verification_handle,
                payload={"record_id": item["record_id"]},
            )
            return {
                "ok": True,
                "contract_version": "1",
                "operation": "context_verify",
                "pack_id": pack_id,
                "trace_id": trace["trace_id"],
                "snapshot": snapshot,
                "item": item,
                "source_span_ids": item.get("source_span_ids", []),
                "locator": item.get("locator"),
                **links,
            }

    def context_feedback(
        self,
        *,
        trace_id: str,
        pack_id: str,
        feedback_type: str,
        statement: str,
        client: str = "",
        purpose: str = "",
        target: dict[str, Any] | None = None,
        reviewed_source_span_ids: list[str] | None = None,
        review_status: str = "pending",
    ) -> dict[str, Any]:
        """Append a single append-only ``FBK-*`` feedback event to a pack's root.

        SYSTEM_BEHAVIOR §31.6 / SCHEMA §23.2: every event links to the root
        ``QTR-*``, ``PACK-*``, and ``SNAP-*`` and records client/purpose, target,
        reviewed evidence, statement, classification, review status, and any
        resulting lineage. Feedback is quarantined: it never mutates ranking,
        truth status, source files, or generated records here. The lineage fields
        stay unresolved until a separately specified reviewed policy applies them.
        """
        if feedback_type not in _FEEDBACK_TYPES:
            return {
                "ok": False,
                "error_type": "invalid_feedback_type",
                "feedback_type": feedback_type,
                "allowed": sorted(_FEEDBACK_TYPES),
            }
        with self._pack_writer(pack_id, trace_id=trace_id) as (conn, trace, context):
            if trace is None or context is None:
                return {
                    "ok": False,
                    "error_type": "pack_not_found",
                    "trace_id": trace_id,
                    "pack_id": pack_id,
                }

            snapshot = context["snapshot"]
            snapshot_id = str(snapshot["snapshot_id"])
            order = len(context.get("actions", [])) + 1
            feedback_id = _new_prefixed_id(
                "FBK",
                f"{trace['trace_id']}:{pack_id}:{feedback_type}:{order}:{statement}",
            )
            normalized_target = {
                "item_id": (target or {}).get("item_id"),
                "record_id": (target or {}).get("record_id"),
                "claim_id": (target or {}).get("claim_id"),
            }
            resulting_lineage: dict[str, Any] = {
                "insight_candidate_id": None,
                "promotion_relpath": None,
                "correction_node_ids": [],
            }
            event = {
                "feedback_id": feedback_id,
                "feedback_type": feedback_type,
                "trace_id": trace["trace_id"],
                "pack_id": pack_id,
                "snapshot_id": snapshot_id,
                "client": client,
                "purpose": purpose,
                "target": normalized_target,
                "reviewed_source_span_ids": list(reviewed_source_span_ids or []),
                "statement": statement,
                "review_status": review_status,
                # Quarantined: resolved only when a reviewed policy explicitly applies
                # the feedback (classification, insight candidate, promotion, or
                # correction). Recording feedback alone changes nothing downstream.
                "classification": None,
                "review_actor": None,
                "review_time": None,
                "resulting_lineage": resulting_lineage,
            }
            # Lifecycle integration (quarantined): a `new_insight` event records a
            # provisional `pending` insight candidate for later human review. This
            # never edits source truth, generated records, or ranking — it only
            # enqueues a candidate, exactly like `curator_propose_correction`.
            # `correction` patching and `02_Wiki/` promotion stay behind their
            # existing explicit human-approval tools.
            if feedback_type == "new_insight":
                from . import insight_lifecycle
                from .backprop_classifier import BackpropClassification

                record_id = normalized_target.get("record_id")
                affected_nodes = [str(record_id)] if record_id else []
                classification = BackpropClassification(
                    classification="derived_insight",
                    affected_nodes=affected_nodes,
                    recommended_action="create_insight_candidate",
                    reason="context_feedback new_insight",
                    # This event bypasses inference. Its feedback ID belongs
                    # only to source_event_id, never to prompt evidence.
                    ok=True,
                )
                candidate_id = insight_lifecycle.create_insight_from_classification(
                    self.paths.state_db,
                    classification,
                    statement=statement,
                    source_event_id=feedback_id,
                    conn=conn,
                    evidence=list(reviewed_source_span_ids or []),
                )
                event["resulting_lineage"]["insight_candidate_id"] = candidate_id
            self._append_context_action(
                trace,
                context,
                conn=conn,
                action_type="feedback",
                child_id=feedback_id,
                payload=event,
            )
            return {
                "ok": True,
                "contract_version": "1",
                "operation": "context_feedback",
                "feedback_id": feedback_id,
                "feedback_type": feedback_type,
                "trace_id": trace["trace_id"],
                "pack_id": pack_id,
                "snapshot": snapshot,
                "target": normalized_target,
                "reviewed_source_span_ids": list(reviewed_source_span_ids or []),
                "review_status": review_status,
                "resulting_lineage": event["resulting_lineage"],
                "ranking_or_truth_mutated": False,
            }

    @contextmanager
    def _pack_writer(
        self, pack_id: str, *, trace_id: str | None = None,
    ) -> Iterator[tuple[sqlite3.Connection, dict | None, dict | None]]:
        # Each CLI process has its own Python state. Acquire SQLite's writer
        # before reading the cumulative budget, remaining handles or event
        # order. The context manager commits only on a successful return.
        path = self.paths.state_db
        with db.connect(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            trace = (
                db.get_query_trace(path, trace_id, conn=conn) if trace_id is not None
                else db.get_query_trace_by_context_pack(path, pack_id, conn=conn)
            )
            context = ((trace or {}).get("retrieval_trace") or {}).get("context_service")
            if not isinstance(context, dict) or context.get("pack_id") != pack_id:
                context = None
            yield conn, trace, context

    def _snapshot_conflict(
        self, conn: sqlite3.Connection, context: dict, expected: str,
    ) -> dict[str, Any] | None:
        snapshot = context["snapshot"]
        stored = str(snapshot["snapshot_id"])
        # An echoed id alone proves nothing about changes since fetch.
        # Read both parts of the source epoch under the same writer lock as
        # the action. Older packs have no scope digest to rebase a changed
        # corpus. Require a fresh lookup in that case.
        epoch = _digest(_source_epoch(self.paths, conn))
        if epoch != snapshot.get("source_epoch_hash"):
            scope = context.get("snapshot_scope_hash")
            return _conflict_response(expected, _snapshot_id(scope, epoch) if scope else "")
        if stored != expected:
            return _conflict_response(expected, stored)
        return None

    def _append_context_action(
        self,
        trace: dict[str, Any],
        context: dict[str, Any],
        *,
        conn: sqlite3.Connection,
        action_type: str,
        child_id: str,
        payload: dict[str, Any],
        context_updates: dict[str, Any] | None = None,
    ) -> None:
        actions = list(context.get("actions", []))
        order = len(actions) + 1
        action = {
            "action_id": _new_prefixed_id(
                "CTXA",
                f"{trace['trace_id']}:{order}:{action_type}:{child_id}",
            ),
            "trace_id": trace["trace_id"],
            "order": order,
            "action_type": action_type,
            "child_id": child_id,
            "payload": payload,
        }
        actions.append(action)
        retrieval_trace = dict(trace.get("retrieval_trace") or {})
        updated_context = dict(context)
        if context_updates:
            updated_context.update(context_updates)
        updated_context["actions"] = actions
        retrieval_trace["context_service"] = updated_context
        # Only the action ledger and selection change. Preserve all other
        # root fields, including any citations already written by synthesis.
        conn.execute(
            "UPDATE query_traces SET retrieval_trace_json=? WHERE trace_id=?",
            (json.dumps(retrieval_trace), trace["trace_id"]),
        )
