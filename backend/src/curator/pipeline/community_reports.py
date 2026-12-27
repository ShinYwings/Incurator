"""Community detection + GraphRAG-style report generation (L3).

Community detection is deterministic (connected components over
``graph_relations``, NO LLM). Report writing uses the registered
``curator.community_report_write`` contract. Reports are stored in the
``community_reports`` DB table with a ``dependency_hash`` of their inputs so
staleness is detectable.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from curator.prompt_lifetime import prompt_operation, require_prompt_runs
from .. import db, prompting
from ..db._entities import _graph_supports, _report_supported, _supported_relations
from ..db.schema import _chunked

__all__ = [
    "CommunityPlan",
    "detect_communities",
    "generate_community_report",
    "generate_report_prose",
]


@dataclass
class CommunityPlan:
    community_key: str
    entity_ids: list[str] = field(default_factory=list)
    relation_ids: list[str] = field(default_factory=list)


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[ra] = rb


def _community_key(entity_ids: list[str]) -> str:
    digest = hashlib.sha256("|".join(sorted(entity_ids)).encode("utf-8")).hexdigest()
    return f"comm-{digest[:12]}"


def detect_communities(db_path: Path) -> list[CommunityPlan]:
    """Group entities into communities by connected components over relations.

    Entities with no relations are not assigned a community (a single isolated
    node yields no useful global report). A later version may use Leiden.
    """
    with db.connect(db_path) as conn:
        rels = conn.execute(
            "SELECT id, source_entity_id, target_entity_id FROM graph_relations"
        ).fetchall()

    uf = _UnionFind()
    rel_by_pair: dict[str, list[str]] = {}
    for rel in rels:
        a, b = rel["source_entity_id"], rel["target_entity_id"]
        uf.union(a, b)
        rel_by_pair.setdefault(uf.find(a), [])  # ensure key exists later

    # Group entities and relations by component root.
    comp_entities: dict[str, set[str]] = {}
    comp_relations: dict[str, list[str]] = {}
    for rel in rels:
        root = uf.find(rel["source_entity_id"])
        comp_entities.setdefault(root, set()).update(
            (rel["source_entity_id"], rel["target_entity_id"])
        )
        comp_relations.setdefault(root, []).append(rel["id"])

    plans: list[CommunityPlan] = []
    for root, entities in comp_entities.items():
        entity_ids = sorted(entities)
        plans.append(
            CommunityPlan(
                community_key=_community_key(entity_ids),
                entity_ids=entity_ids,
                relation_ids=sorted(comp_relations.get(root, [])),
            )
        )
    plans.sort(key=lambda p: p.community_key)
    return plans


def _dependency_hash(entities: list[dict], relations: list[dict]) -> str:
    """Content-addressed hash of the report's inputs.

    Hashes the actual depended-on content (not timestamps) so the report is
    marked stale whenever an input entity/relation's content changes, regardless
    of timestamp resolution.
    """
    payload = json.dumps(
        {
            "entities": [
                (
                    e["id"],
                    e.get("canonical_name", ""),
                    e.get("entity_type", ""),
                    e.get("description", ""),
                    e.get("source_span_ids") or [],
                )
                for e in entities
            ],
            "relations": [
                (
                    r["id"],
                    r.get("relation_type", ""),
                    r.get("description", ""),
                    r.get("confidence", 0.0),
                    r.get("source_span_ids") or [],
                )
                for r in relations
            ],
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _entities_block(entities: list[dict]) -> str:
    return "\n".join(
        f'{e["id"]} ({e.get("entity_type","")}): {e.get("canonical_name","")} — {e.get("description","")}'
        for e in entities
    )


def _graph_rows(
    conn: sqlite3.Connection, table: str, ids: list[str],
    supports: dict[str, list[sqlite3.Row]] | None = None,
) -> list[dict]:
    # Fetch large components within SQLite's variable limit. Preserve the
    # compiler's deterministic id order in the rendered prompt.
    rows = {}
    for chunk in _chunked(ids):
        placeholders = ",".join("?" for _ in chunk)
        for row in conn.execute(f"SELECT * FROM {table} WHERE id IN ({placeholders})", chunk):
            rows[row["id"]] = dict(row)
    ordered = [rows[key] for key in ids if key in rows]
    return _supported_relations(conn, ordered, supports) if table == "graph_relations" else ordered


def _relations_block(rels: list[dict]) -> str:
    return "\n".join(
        f'{r["source_entity_id"]} --{r["relation_type"]}--> {r["target_entity_id"]} '
        f'(conf {r["confidence"]}): {r.get("description","")}'
        for r in rels
    )


def grounding_hashes(conn: sqlite3.Connection, span_ids: list[str]) -> dict[str, str]:
    """Pin the cited evidence for both prose passes, including span removal."""
    hashes: dict[str, str] = {}
    for chunk in _chunked(span_ids):
        placeholders = ",".join("?" for _ in chunk)
        hashes.update(conn.execute(
            f"SELECT id, content_hash FROM source_spans WHERE id IN ({placeholders})", chunk,
        ))
    if len(hashes) != len(set(span_ids)):
        raise RuntimeError("Report grounding changed: missing source span")
    return hashes


@prompt_operation()
def generate_community_report(
    db_path: Path,
    client: Any,
    plan: CommunityPlan,
    *,
    curate_spec_hash: str = "",
) -> str | None:
    """Generate and store one community report. Returns the REP- id or None."""
    entities = [
        e for e in (db.get_graph_entity(db_path, eid) for eid in plan.entity_ids) if e
    ]
    if not entities:
        return None
    with db.connect(db_path) as conn:
        rels = _graph_rows(conn, "graph_relations", plan.relation_ids)
    rel_block = _relations_block(rels)
    span_ids = sorted(
        {sid for e in entities for sid in (e.get("source_span_ids") or [])}
        | {sid for r in rels for sid in (r.get("source_span_ids") or [])}
    )

    contract = prompting.REGISTRY.get("curator.community_report_write")
    input_obj = contract.input_model(
        community_title=f"Community {plan.community_key}",
        entities_block=_entities_block(entities),
        relations_block=rel_block,
        valid_span_ids_block="\n".join(span_ids),
    )
    result = prompting.run_prompt(
        db_path,
        client,
        contract,
        input_obj,
        validation_context={"valid_span_ids": set(span_ids)},
        source_span_ids=span_ids,
        curate_spec_hash=curate_spec_hash,
    )
    if not (result.ok and result.parsed is not None):
        error_msg = "; ".join(result.validation.errors) if hasattr(result, "validation") and result.validation else "Unknown LLM error"
        raise RuntimeError(f"Community report generation failed: {error_msg}")

    parsed = result.parsed
    findings = [f.model_dump() for f in getattr(parsed, "findings", [])]
    return db.upsert_community_report(
        db_path,
        community_key=plan.community_key,
        title=getattr(parsed, "title", ""),
        summary=getattr(parsed, "summary", ""),
        full_content=getattr(parsed, "full_content", ""),
        dependency_hash=_dependency_hash(entities, rels),
        findings=findings,
        entity_ids=plan.entity_ids,
        relation_ids=plan.relation_ids,
        source_span_ids=getattr(parsed, "source_span_ids", []) or span_ids,
        rank=float(getattr(parsed, "rank", 0.0) or 0.0),
        prompt_run_id=result.trace_id,
    )


@prompt_operation()
def generate_report_prose(
    db_path: Path,
    client: Any,
    report: dict,
    *,
    curate_spec_hash: str = "",
) -> str | None:
    """Fill a claim-grounded report SKELETON with LLM prose (SYSTEM_BEHAVIOR §27.5).

    The deterministic ``db.rebuild_graph_generation`` already built the report's
    IDENTITY and GROUNDING (``community_key``, ``entity_ids``, the EXACT ``active``
    ``relation_ids``, the eligible-support ``source_span_ids``, and every identity/
    dependency hash). This pass updates only the prose on that exact live row.
    The report cites ONLY its active relations' eligible claim spans — there is no
    whole-community-span fallback (SYSTEM_BEHAVIOR §27.5). Returns the ``REP-`` id, or ``None``
    when the community has no resolvable entity."""
    entity_ids = report.get("entity_ids") or []
    relation_ids = report.get("relation_ids") or []
    if not entity_ids:
        return None
    # Ground prose strictly in the report's claim-grounded span closure (computed by
    # rebuild_graph_generation from the active verified support), never a broad set.
    span_ids = list(report.get("source_span_ids") or [])

    contract = prompting.REGISTRY.get("curator.community_report_write")

    def live_input(conn: sqlite3.Connection) -> tuple[BaseModel, dict[str, str]]:
        # Check every report field, including the previous run and clock.
        # Confidence and endpoints also shape the rendered relation block,
        # even though they do not appear in the stored dependency hash.
        current = db.get_community_report(db_path, report["id"], conn=conn)
        if current != report or report.get("retired_at") is not None:
            raise RuntimeError("Community report changed before publication")
        entities = _graph_rows(conn, "graph_entities", entity_ids)
        supports, _ = _graph_supports(conn, relation_ids, serving=True)
        relations = _graph_rows(conn, "graph_relations", relation_ids, supports)
        if (
            len(entities) != len(entity_ids) or len(relations) != len(relation_ids)
            or (relation_ids and not _report_supported(relation_ids, span_ids, supports))
            or any(e["resolution_state"] != "canonical" for e in entities)
            or any(r["lifecycle_status"] != "active" or r["edge_class"] != "extracted"
                   for r in relations)
        ):
            raise RuntimeError("Community report grounding changed before publication")
        return contract.input_model(
            community_title=f"Community {report['community_key']}",
            entities_block=_entities_block(entities),
            relations_block=_relations_block(relations),
            valid_span_ids_block="\n".join(span_ids),
        ), grounding_hashes(conn, span_ids)

    # Skip a report whose prose already matches these exact inputs (ROADMAP C1).
    #
    # L3 is a global pass, so one capacity refusal fails every source at once --
    # and with no skip, the retry re-sent every report the provider had already
    # written. Measured on the reference vault: 417 live reports, 238 of them
    # already had prose, so a retry burned its first 238 calls on finished work
    # and was refused again long before reaching the 179 still unwritten. All 36
    # sources stayed at l3_status='error' across runs that should have converged.
    #
    # What v0.62.0 gave L2 and v0.63.0 gave graph extraction, one layer up -- and
    # it needs no new table. `prompt_runs.input_hash` is the digest of the fully
    # rendered prompt, the same key those two use, and the report already stores
    # the `prompt_run_id` that produced its prose.
    #
    # Keyed on the RENDERED PROMPT, not on prose merely existing: a report whose
    # grounding moved has a different prompt and must be rewritten.
    # `curate_spec_hash` is compared separately because the curation policy shapes
    # the output without appearing in the prompt text.
    with db.connect(db_path) as conn:
        conn.execute("BEGIN")
        input_obj, span_hashes = live_input(conn)
        prior_run_id = str(report.get("prompt_run_id") or "")
        if str(report.get("full_content") or "").strip() and prior_run_id:
            prior = conn.execute(
                "SELECT input_hash, curate_spec_hash FROM prompt_runs WHERE trace_id=?",
                (prior_run_id,),
            ).fetchone()
            if (
                prior is not None
                and prior["input_hash"] == prompting.render_prompt(contract, input_obj).input_hash
                and (prior["curate_spec_hash"] or "") == (curate_spec_hash or "")
            ):
                return str(report["id"])

    result = prompting.run_prompt(
        db_path,
        client,
        contract,
        input_obj,
        validation_context={"valid_span_ids": set(span_ids)},
        source_span_ids=span_ids,
        curate_spec_hash=curate_spec_hash,
    )
    if not (result.ok and result.parsed is not None):
        error_msg = (
            "; ".join(result.validation.errors)
            if hasattr(result, "validation") and result.validation
            else "Unknown LLM error"
        )
        raise RuntimeError(f"Community report prose generation failed: {error_msg}")

    parsed = result.parsed
    findings = [f.model_dump() for f in getattr(parsed, "findings", [])]
    # Keep inference outside the writer lock. One final snapshot check and
    # UPDATE make a late answer incapable of reviving a deleted/retired row
    # or targeting a different replica's report with the same community key.
    with db.connect(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        if live_input(conn) != (input_obj, span_hashes):
            raise RuntimeError("Community report inputs changed before publication")
        require_prompt_runs(conn, result.trace_id)
        conn.execute(
            "UPDATE community_reports SET title=?, summary=?, full_content=?, "
            "finding_json=?, rank=?, prompt_run_id=?, updated_at=? WHERE id=?",
            (getattr(parsed, "title", ""), getattr(parsed, "summary", ""),
             getattr(parsed, "full_content", ""), json.dumps(findings),
             float(getattr(parsed, "rank", 0.0) or 0.0), result.trace_id,
             db.strict_successor_timestamp(report["updated_at"]), report["id"]),
        )
    return str(report["id"])
