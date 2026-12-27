"""Shared L4 Synthesis layer (corpus-wide cross-cutting insights).

The synthesis layer is the durable, workspace-INDEPENDENT top of the refined DAG:
it distills the community reports (L3) into a small set of cross-cutting,
source-grounded synthesized insights — like the "synthesis" tier in other LLM
wiki repos (Zettelkasten permanent/synthesis notes, RAPTOR roll-ups). It is NOT a
per-workspace artifact; the dynamic Curation lens sits ABOVE this layer and
selects/recombines synthesis nodes per workspace/query (never stored).

Synthesis is generated wholesale from all community reports and is content-
addressed by a corpus ``dependency_hash`` so it is skipped when nothing changed.
Synthesis nodes are stored in the ``synthesis_nodes`` DB table (authoritative) and
projected to ``.curator/Collections/04_Synthesis/SYN-*.md`` as disposable
corpus.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, cast

import yaml

from curator.prompt_lifetime import prompt_operation
from .. import config as cfg
from .. import constants as consts
from .. import db, prompting
from . import projection
from .community_reports import grounding_hashes

__all__ = ["corpus_dependency_hash", "generate_synthesis", "reemit_synthesis"]


#: Separator between the corpus hash and the layer's node count. `#` cannot occur
#: in a hex digest, so a stored value either carries a cardinality or is legacy.
_LAYER_CARDINALITY_SEP = "#"


def layer_dependency_hash(dep_hash: str, node_count: int) -> str:
    """The value stored in ``synthesis_nodes.dependency_hash``.

    The corpus hash alone cannot distinguish a complete layer from a truncated
    one. Before atomic replacement a crash between the clear and the last
    write could leave a partial layer whose every surviving node carried the
    current hash. Imported rows can also arrive as a partial set. A guard
    checking only that hash would never regenerate the missing nodes.

    Recording the intended cardinality alongside the hash makes that state
    detectable with no schema change (this codebase has no `ALTER TABLE` path, so
    a new column could not reach an existing vault). The value stays opaque and
    compared only for equality.
    """
    return f"{dep_hash}{_LAYER_CARDINALITY_SEP}{node_count}"


def layer_is_current(nodes: "list[dict]", dep_hash: str) -> bool:
    """True when the stored layer is complete AND built from this corpus.

    False for a truncated layer, a layer built from a different corpus, and for
    legacy rows that carry a bare hash with no cardinality — the last of those
    reads as unknown rather than current, which is how a vault frozen by the old
    behavior repairs itself on the next build.
    """
    if not nodes:
        return False
    expected = layer_dependency_hash(dep_hash, len(nodes))
    return all(n.get("dependency_hash") == expected for n in nodes)


def corpus_dependency_hash(reports: list[dict]) -> str:
    """Content-addressed hash of all community reports feeding the synthesis layer.

    Hashes the depended-on report content (not timestamps) so the synthesis layer
    is marked stale whenever any report's content changes.
    """
    payload = json.dumps(
        [
            (
                r["id"],
                r.get("title", ""),
                r.get("summary", ""),
                r.get("full_content", ""),
                r.get("dependency_hash", ""),
                r.get("source_span_ids") or [],
            )
            for r in sorted(reports, key=lambda x: x["id"])
        ],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def current_synthesis_nodes(
    path: Path, *, conn: sqlite3.Connection | None = None,
) -> list[dict]:
    """Serve a stamped layer only when its ready L3 inputs still match."""
    # A failed provider leaves the previous complete layer in storage. Check
    # all nodes together before applying a result limit. Unstamped historical
    # records have no layer cardinality and retain their original read path.
    with db._maybe_conn(path, conn) as reader:
        if conn is None:
            reader.execute("BEGIN")
        nodes = db.list_synthesis_nodes(path, conn=reader)
        if any(_LAYER_CARDINALITY_SEP in n["dependency_hash"] for n in nodes):
            return _validated_layer(nodes, db.list_community_reports(path, conn=reader))
        return nodes


def _validated_layer(nodes: list[dict], reports: list[dict]) -> list[dict]:
    # A corpus stamp covers all ready inputs, including reports outside the
    # requested workspace. Validate it before narrowing either evidence list.
    ready = [r for r in reports if str(r.get("full_content") or "").strip()]
    if not ready or not layer_is_current(nodes, corpus_dependency_hash(ready)):
        return []
    return nodes


def global_evidence_rows(path: Path) -> tuple[list[dict], list[dict]]:
    """Read L4 and its supporting reports from the same graph generation."""
    with db.connect(path) as reader:
        reader.execute("BEGIN")
        nodes = db.list_synthesis_nodes(path, conn=reader)
        reports = db.list_community_reports(path, conn=reader)
    if any(_LAYER_CARDINALITY_SEP in n["dependency_hash"] for n in nodes):
        nodes = _validated_layer(nodes, reports)
    return nodes, reports


def _reports_block(reports: list[dict]) -> str:
    # Keep each report's evidence beside its prose. The corpus-wide allowlist
    # alone gives the model no way to associate an opaque ID with a report.
    return "\n\n".join(
        (f'[{r["id"]}] {r.get("title","")}\n'
         f'Source span IDs: {" ".join(r.get("source_span_ids") or [])}\n'
         f'{r.get("summary","")}\n{r.get("full_content","")}').strip()
        for r in reports
    )


def _concept_ids_for_reports(
    paths: cfg.WikiPaths,
    report_ids: list[str],
    concept_ids_by_report: dict[str, str] | None = None,
) -> list[str]:
    mapping = dict(concept_ids_by_report or {})
    missing = set(report_ids) - set(mapping)
    if missing:
        for path in sorted(paths.concepts.glob(f"{consts.PREFIX_L3}-*.md")):
            try:
                page = yaml.safe_load(
                    path.read_text(encoding="utf-8").split("---", 2)[1]
                )
            except Exception:
                continue
            if not isinstance(page, dict):
                continue
            report_id = str(page.get("community_report_id") or "")
            concept_id = str(page.get("id") or path.stem)
            if report_id in missing and concept_id.startswith(f"{consts.PREFIX_L3}-"):
                mapping[report_id] = concept_id
    return sorted({mapping[rid] for rid in report_ids if mapping.get(rid)})


def _synthesis_snapshot(
    path: Path, conn: sqlite3.Connection,
) -> tuple[list[dict], list[dict], dict[str, str]]:
    # The exact reports, cited span content and current destination layer
    # must all belong to the same snapshot. A concurrent publisher may have
    # replaced L4 even if L3 did not move during inference.
    reports = [
        r for r in db.list_community_reports(path, conn=conn)
        if str(r.get("full_content") or "").strip()
    ]
    spans = sorted({sid for r in reports for sid in r["source_span_ids"]})
    return reports, db.list_synthesis_nodes(path, conn=conn), grounding_hashes(conn, spans)


@prompt_operation()
def generate_synthesis(
    paths: cfg.WikiPaths,
    client: Any,
    *,
    curate_spec_hash: str = "",
    max_syntheses: int = 6,
    concept_ids_by_report: dict[str, str] | None = None,
) -> list[str]:
    """Generate the shared synthesis layer from all community reports.

    Returns the list of SYN node ids. Skips (returns existing ids) when the corpus
    dependency hash is unchanged, so re-running without DAG changes costs no LLM.
    Source truth is never touched; every synthesis cites only allowed span ids.
    """
    # Synthesise over the reports that are READY, not over every row.
    #
    # A community report without prose has not finished its own layer -- prose is
    # precisely what the L3 pass adds (SYSTEM_BEHAVIOR §27.5); the row before it
    # is a deterministic skeleton carrying identity and grounding. Feeding those
    # skeletons would make L4's output depend on how far L3 happened to get
    # before the provider refused.
    #
    # This is safe to do EARLY rather than waiting for a complete corpus, because
    # `corpus_dependency_hash` below covers the set that was actually used: when
    # a pending report gains prose the hash changes and this layer re-runs. That
    # lifecycle is what `compile.py`'s `if not l3_errors:` gate prevented -- one
    # failed report out of 417 blocked L4 entirely, and across the vault's whole
    # history that list was never empty, so `synthesis_nodes` never had a row.
    with db.connect(paths.state_db) as conn:
        conn.execute("BEGIN")
        snapshot = _synthesis_snapshot(paths.state_db, conn)
    reports, existing, span_hashes = snapshot

    def check_publication(conn: sqlite3.Connection) -> None:
        conn.execute("BEGIN IMMEDIATE")
        if _synthesis_snapshot(paths.state_db, conn) != snapshot:
            raise RuntimeError("Synthesis inputs or previous layer changed during generation")

    if not reports:
        if existing:
            with db.connect(paths.state_db) as conn:
                check_publication(conn)
                db.clear_synthesis_nodes(paths.state_db, conn=conn)
        reemit_synthesis(paths)
        return []

    dep_hash = corpus_dependency_hash(reports)
    report_ids = [r["id"] for r in reports]
    concept_ids = _concept_ids_for_reports(paths, report_ids, concept_ids_by_report)

    if layer_is_current(existing, dep_hash):
        if any(list(n.get("concept_ids") or []) != concept_ids for n in existing):
            with db.connect(paths.state_db) as conn:
                check_publication(conn)
                conn.execute(
                    "UPDATE synthesis_nodes SET concept_ids = ?, updated_at = ?",
                    (json.dumps(concept_ids), db.strict_successor_timestamp(
                        *(n["updated_at"] for n in existing)
                    )),
                )
            reemit_synthesis(paths)
        return [n["id"] for n in existing]

    span_ids = sorted(span_hashes)

    contract = prompting.REGISTRY.get("curator.synthesis_write")
    input_obj = contract.input_model(
        reports_block=_reports_block(reports),
        valid_span_ids_block="\n".join(span_ids),
        max_syntheses=max_syntheses,
    )
    result = prompting.run_prompt(
        paths.state_db,
        client,
        contract,
        input_obj,
        validation_context={"valid_span_ids": set(span_ids)},
        source_span_ids=span_ids,
        curate_spec_hash=curate_spec_hash,
    )
    if not (result.ok and result.parsed is not None):
        errs = "; ".join(result.validation.errors) if getattr(result, "validation", None) else "Unknown LLM error"
        raise RuntimeError(f"Synthesis generation failed: {errs}")

    # Validate the entire replacement before retiring any nodes. The shared
    # span validator allows missing citations, but an L4 insight cannot
    # inherit unrelated evidence from the corpus-wide allowlist (F6).
    items = cast(Any, result.parsed).syntheses
    if not 1 <= len(items) <= max_syntheses:
        raise RuntimeError(f"Synthesis requires between 1 and {max_syntheses} insights")
    for item in items:
        if not item.title.strip() or not item.statement.strip():
            raise RuntimeError("Synthesis requires a nonblank title and statement")
        if not item.source_span_ids or any(
            not sid.strip() or sid not in span_hashes for sid in item.source_span_ids
        ):
            raise RuntimeError("Synthesis requires explicit allowed source span IDs for each insight")

    # Replacement, provenance and peer tombstones become visible together.
    # Retain the cardinality stamp for incomplete legacy and imported layers.
    node_ids: list[str] = []
    layer_hash = layer_dependency_hash(dep_hash, len(items))
    with db.connect(paths.state_db) as conn:
        check_publication(conn)
        db.clear_synthesis_nodes(paths.state_db, conn=conn)
        for item in items:
            item_spans = item.source_span_ids
            syn_id = db.upsert_synthesis_node(
                paths.state_db,
                title=item.title,
                statement=item.statement,
                full_content=item.full_content,
                community_report_ids=report_ids,
                concept_ids=concept_ids,
                source_span_ids=item_spans,
                confidence=float(item.confidence),
                dependency_hash=layer_hash,
                prompt_run_id=result.trace_id,
                conn=conn,
            )
            for span_id in item_spans:
                db.record_artifact_dependency(
                    paths.state_db,
                    artifact_id=syn_id,
                    artifact_type="synthesis_node",
                    depends_on_id=span_id,
                    depends_on_type="source_span",
                    dependency_hash=span_hashes[span_id],
                    conn=conn,
                )
            node_ids.append(syn_id)

    reemit_synthesis(paths)
    return node_ids


def reemit_synthesis(paths: cfg.WikiPaths) -> int:
    """Re-emit the derived SYN markdown corpus from authoritative DB rows.

    Deletes existing SYN-*.md projections, then re-emits from ``synthesis_nodes``
    so the derived projection always reflects the DB. Returns the count emitted.
    """
    out_dir: Path = paths.synthesis
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.glob(f"{consts.PREFIX_L4}-*.md"):
        stale.unlink()

    count = 0
    for node in current_synthesis_nodes(paths.state_db):
        page = projection.emit_synthesis_markdown(node)
        (out_dir / f"{node['id']}.md").write_text(page, encoding="utf-8")
        count += 1
    return count
