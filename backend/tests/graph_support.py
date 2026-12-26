"""Complete claim provenance for synthetic topology and reconciliation tests."""

import json
import sqlite3
from pathlib import Path

from curator import db


def support_existing(path: Path, relation_id: str, spans: list[str]) -> None:
    """Ground a synthetic active edge in an existing source and its real span hashes."""
    with db.connect(path) as conn:
        source, lineage = conn.execute(
            "SELECT s.id, s.content_hash FROM sources s JOIN source_spans p ON s.id=p.source_id "
            "WHERE p.id=?", (spans[0],),
        ).fetchone()
    generation = db.create_compiler_generation(path, source_id=source, prompt_contract_version="test")
    unit = db.upsert_knowledge_unit(
        path, unit_type="claim", canonical_name="test", statement="fact", source_id=source,
        source_span_ids=spans,
    )
    with db.connect(path) as conn:
        conn.execute(
            "UPDATE knowledge_units SET generation_id=?,support_status='verified' WHERE id=?",
            (generation, unit),
        )
        for sid in spans:
            digest = conn.execute("SELECT content_hash FROM source_spans WHERE id=?", (sid,)).fetchone()[0]
            db.upsert_claim_support(
                path, knowledge_unit_id=unit, source_span_id=sid, support_role="primary",
                support_status="verified", evidence_hash=digest, conn=conn,
            )
    db.publish_compiler_generation(path, generation)
    db.upsert_graph_relation_support(
        path, relation_id=relation_id, knowledge_unit_id=unit, source_span_ids=spans,
        source_lineage_hash=lineage,
    )


def add_support(
    conn: sqlite3.Connection, relation_id: str, knu: str, lineage: str,
    support_hash: str, status: str = "verified", *, span: str = "",
) -> None:
    # Give copied sources separate owners but the same content lineage.
    # Keep exact caller-specified span ids for the escaping and prefix tests.
    span = span or f"SPAN-{knu}"
    spans = json.dumps([span])
    relpath = f"{knu}.md"
    source = conn.execute(
        "INSERT INTO sources(relpath, content_hash, file_type, bytes, added_at) VALUES (?, ?, 'md', 1, 't')",
        (relpath, lineage),
    ).lastrowid
    generation = f"GEN-{knu}"
    conn.execute(
        "INSERT INTO compiler_generations(id, source_id, status, prompt_contract_version, created_at) "
        "VALUES (?, ?, 'authoritative', 'test', 't')", (generation, source),
    )
    conn.execute(
        "INSERT INTO source_spans(id, source_id, relpath, span_type, content_hash, created_at) "
        "VALUES (?, ?, ?, 'paragraph', 'proof', 't')", (span, source, relpath),
    )
    conn.execute(
        "INSERT INTO knowledge_units(id, unit_type, canonical_name, statement, source_span_ids, "
        "source_id, generation_id, support_status, created_at, updated_at) "
        "VALUES (?, 'claim', 'term', 'fact', ?, ?, ?, 'verified', 't', 't')",
        (knu, spans, source, generation),
    )
    conn.execute(
        "INSERT INTO claim_supports(knowledge_unit_id, source_span_id, support_role, support_status, "
        "evidence_hash, created_at, updated_at) VALUES (?, ?, 'primary', 'verified', 'proof', 't', 't')",
        (knu, span),
    )
    conn.execute(
        "INSERT INTO graph_relation_supports(relation_id, knowledge_unit_id, source_span_ids, "
        "assertion_source, confidence, support_status, support_hash, source_lineage_hash, created_at, updated_at) "
        "VALUES (?, ?, ?, 'source_states', 0.9, ?, ?, ?, 't', 't')",
        (relation_id, knu, spans, status, support_hash, lineage),
    )
