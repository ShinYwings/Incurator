"""Verify the full source passage independently of stale preview locations."""

from pathlib import Path

import pytest

from curator import config as cfg
from curator import db, ingest_raw, parsers
from curator.pipeline import compile as compiler
from curator.pipeline import source_spans as spans
from curator.retrieval import materializer


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    paths = cfg.WikiPaths(tmp_path)
    db.init_db(paths.state_db)
    monkeypatch.setattr(compiler, "_paths_from_state_db", lambda _: paths)
    return paths


def _register(vault, note: Path):
    parsed = parsers.parse(note)
    with db.connect(vault.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES (?, ?, 'md', 1, 'now')", (note.name, parsed.content_hash),
        )
    return parsed


def _check(vault, sid, expected):
    # Single-span verification and index hydration must agree on exact text.
    result = compiler.hydrate_spans(vault.state_db, [sid])
    if expected is None:
        assert not result
        with pytest.raises(compiler.SpanTextUnavailable):
            compiler.hydrate_span_text(vault.state_db, sid)
    else:
        assert result == {sid: expected}
        assert compiler.hydrate_span_text(vault.state_db, sid) == expected
        materializer.materialize_search_documents(vault.state_db)
        with db.connect(vault.state_db) as conn:
            assert conn.execute(
                "SELECT body FROM search_documents WHERE record_id=?", (sid,)
            ).fetchone()[0] == expected


@pytest.mark.parametrize("fault", ["", "changed", "ambiguous", "other_owner", "heading"])
def test_moved_paragraph_requires_unique_ownership_and_structure(vault, fault):
    note = vault.root / "New.md"
    paragraph = "Full explanation of a difficult proof. " * 9 + "Last term."
    note.write_text("# Example\n\n" + paragraph + ("\n\n" + paragraph if fault == "ambiguous" else ""))
    parsed = _register(vault, note)
    records = spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
    sid = spans.store_source_spans(vault.state_db, 1, "Old.md", records)[0]
    if fault == "changed":
        note.write_text(note.read_text() + "\n\nOther edit.")
    if fault == "other_owner":
        (vault.root / "Old.md").write_text(note.read_text())
    if fault == "heading":
        with db.connect(vault.state_db) as conn:
            conn.execute("UPDATE source_spans SET section_title='Other'")
    _check(vault, sid, None if fault else paragraph)
    assert db.get_source_spans_by_ids(vault.state_db, [sid])[0]["relpath"] == "Old.md"


@pytest.mark.parametrize("fault", ["", "duplicate", "drift", "prefix", "symlink", "reference", "loss", "raw"])
def test_changed_parser_boundaries_require_exact_code_in_unchanged_local_note(vault, fault):
    # The newer parser sees the surrounding fence. Recover a previous block
    # only if the complete hash in the parser’s text domain and file agree.
    block = "    y = x * x\n    # sample\n" * 12 + "    return y"
    block = block.strip()
    note = vault.root / "Kernel.md"
    body = block + ("\n\n" + block if fault == "duplicate" else "")
    note.write_text("# Kernel\n\n```python\n\n" + body + "\n\n```")
    parsed = _register(vault, note)
    # Ingest hashes parser output, including its whitespace normalization.
    # An unnormalized block cannot be substituted under a different hash.
    if fault != "raw":
        block = parsed.text.split("\n\n")[2]
    sid = db.upsert_source_span(
        vault.state_db, source_id=1, relpath=note.name, span_type="code",
        content_hash=spans._hash(block + ("!" if fault == "prefix" else "")),
        text_preview=" ".join(block.split())[:200], section_title="Kernel",
        metadata={"loss": {"verdict": "image_only"}} if fault == "loss" else None,
    )
    if fault == "drift":
        note.write_text(note.read_text() + "\n\nChanged.")
    if fault == "symlink":
        target = note.rename(vault.root / "Other.md")
        note.symlink_to(target)
    if fault == "reference":
        with db.connect(vault.state_db) as conn:
            conn.execute("UPDATE sources SET is_reference=1")
    _check(vault, sid, None if fault else block)
